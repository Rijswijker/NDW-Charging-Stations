"""Parse OCPI tariffs and estimate simple sessions without inventing costs."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from math import isfinite
from typing import Any

TariffKey = tuple[str, str, str]
TariffIndex = dict[TariffKey, dict]
PRICE_TYPES = {"ENERGY", "FLAT", "TIME", "PARKING_TIME"}


def number(value: Any) -> bool:
    """Accept only finite numeric values, excluding booleans and strings."""
    return type(value) in (int, float) and isfinite(value)


def tariff_index(payload: Any) -> TariffIndex:
    """Index tariffs by country, operator and ID; reject conflicting duplicates."""
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("tariffs"))
    if isinstance(payload, dict):
        payload = payload.get("tariffs", payload.get("data"))
    if not isinstance(payload, list):
        raise ValueError("Unexpected OCPI tariff dataset")
    index: TariffIndex = {}
    ambiguous: set[TariffKey] = set()
    for tariff in payload:
        if not isinstance(tariff, dict):
            continue
        country, party, tariff_id = (
            tariff.get(key) for key in ("country_code", "party_id", "id")
        )
        if not all(isinstance(value, str) and value for value in (country, party, tariff_id)):
            continue
        key = (country.upper(), party.upper(), tariff_id.casefold())
        if key in index and index[key] != tariff:
            ambiguous.add(key)
        index[key] = tariff
    for key in ambiguous:
        index.pop(key, None)
    if not index:
        raise ValueError("No valid OCPI tariffs")
    return index


def tariff_components(tariff: dict) -> list[dict] | None:
    """Preserve all pricing dimensions, billing steps, VAT and restrictions."""
    result = []
    elements = tariff.get("elements")
    if not isinstance(elements, list) or not elements:
        return None
    for element in elements:
        if not isinstance(element, dict):
            return None
        components = element.get("price_components")
        restrictions = element.get("restrictions") or {}
        if not isinstance(components, list) or not components or not isinstance(restrictions, dict):
            return None
        for component in components:
            if not isinstance(component, dict) or not number(component.get("price")):
                return None
            kind = component.get("type")
            if kind not in PRICE_TYPES:
                return None
            result.append({
                "type": kind,
                "price": component["price"],
                "vat": component.get("vat"),
                "step_size": component.get("step_size"),
                "restrictions": restrictions,
            })
    return result


def tariff_current(tariff: dict, now: datetime | None = None) -> bool:
    """Check the advertised validity window, not individual tariff restrictions."""
    now = now or datetime.now(timezone.utc)
    try:
        start = tariff.get("start_date_time")
        end = tariff.get("end_date_time")
        if start is not None and now < datetime.fromisoformat(start.replace("Z", "+00:00")):
            return False
        if end is not None and now >= datetime.fromisoformat(end.replace("Z", "+00:00")):
            return False
    except (ValueError, TypeError, AttributeError):
        return False
    return True


def simple_estimate(
    tariff: dict, components: list[dict], energy_kwh: float, now: datetime | None = None
) -> float | None:
    """Estimate an unrestricted EUR ENERGY/FLAT tariff at current prices.

    Return no estimate for time or parking fees, unknown VAT, restrictive
    components, ambiguous energy dimensions or minimum/maximum price clauses.
    A cost estimate does not include a driver's charging subscription or roaming fees.
    """
    if (
        not number(energy_kwh) or energy_kwh <= 0
        or tariff.get("currency") != "EUR"
        or not tariff_current(tariff, now)
        or any(tariff.get(key) is not None for key in ("min_price", "max_price"))
    ):
        return None
    kinds = [component["type"] for component in components]
    flat_only = kinds == ["FLAT"]
    if not flat_only and (
        kinds.count("ENERGY") != 1 or kinds.count("FLAT") > 1
        or any(kind not in {"ENERGY", "FLAT"} for kind in kinds)
    ):
        return None
    if any(
        component["restrictions"] or not number(component["vat"])
        or component["vat"] < 0 or component["price"] < 0
        or type(component["step_size"]) is not int or component["step_size"] <= 0
        or (component["type"] == "FLAT" and component["step_size"] != 1)
        for component in components
    ):
        return None
    total = Decimal(0)
    for component in components:
        quantity = Decimal(1)
        if component["type"] == "ENERGY":
            step = Decimal(component["step_size"])
            watt_hours = Decimal(str(energy_kwh)) * 1000
            units = (watt_hours / step).to_integral_value(rounding=ROUND_CEILING)
            quantity = units * step / 1000
        price = Decimal(str(component["price"]))
        vat = Decimal(str(component["vat"]))
        total += quantity * price * (1 + vat / 100)
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _energy_components(tariff: dict, components: list[dict]) -> list[dict]:
    """Find unrestricted EUR energy components, not complete session prices."""
    if tariff.get("currency") != "EUR":
        return []
    return [
        component for component in components
        if component["type"] == "ENERGY"
        and not component["restrictions"] and component["price"] >= 0
    ]


def _gross_price(component: dict) -> float | None:
    """Calculate an inclusive price only when VAT is supplied."""
    vat = component["vat"]
    if not number(vat) or vat < 0:
        return None
    return component["price"] * (1 + vat / 100)


def _minimum(values: list[float], decimals: int = 5) -> float | None:
    return round(min(values), decimals) if values else None


def enrich_tariffs(feature: dict, index: TariffIndex, energy_kwh: float) -> dict:
    """Enrich station connector groups using operator-scoped tariff references."""
    party = feature.get("cpo_id")
    country = feature.get("country_code") or "NL"
    matched: dict[TariffKey, dict] = {}
    prices, gross_prices, estimates = [], [], []
    available_prices, available_estimates = [], []
    now = datetime.now(timezone.utc)

    for group in feature.get("availabilities") or []:
        if not isinstance(group, dict):
            continue
        tariff_ids = group.get("tariff_ids") or []
        if not isinstance(tariff_ids, list):
            continue
        # Do not advertise a connector as free if its counts are invalid.
        free = (
            type(group.get("available")) is int
            and type(group.get("total")) is int
            and 0 < group["available"] <= group["total"]
            and feature.get("available") is not None
        )
        for tariff_id in tariff_ids:
            if not all(isinstance(value, str) for value in (party, country, tariff_id)):
                continue
            key = (country.upper(), party.upper(), tariff_id.casefold())
            tariff = index.get(key)
            if tariff is None:
                continue
            components = tariff_components(tariff)
            if components is None:
                continue
            current = tariff_current(tariff, now)
            estimate = simple_estimate(tariff, components, energy_kwh, now)
            if current:
                for component in _energy_components(tariff, components):
                    prices.append(component["price"])
                    gross = _gross_price(component)
                    if gross is not None:
                        gross_prices.append(gross)
                        if free:
                            available_prices.append(gross)
            if estimate is not None:
                estimates.append(estimate)
                if free:
                    available_estimates.append(estimate)
            if key in matched:
                matched[key]["has_available_connector"] |= free
                continue
            matched[key] = {
                "id": tariff_id,
                "country_code": key[0],
                "party_id": key[1],
                "currency": tariff.get("currency"),
                "type": tariff.get("type"),
                "last_updated": tariff.get("last_updated"),
                "start_date_time": tariff.get("start_date_time"),
                "end_date_time": tariff.get("end_date_time"),
                "min_price": tariff.get("min_price"),
                "max_price": tariff.get("max_price"),
                "is_current": current,
                "has_available_connector": free,
                "components": components,
                "estimated_cost_eur": estimate,
            }
    feature.update(
        tariffs=list(matched.values()),
        min_energy_price_excl_vat_eur_kwh=_minimum(prices),
        min_energy_price_incl_vat_eur_kwh=_minimum(gross_prices),
        min_available_energy_price_incl_vat_eur_kwh=_minimum(available_prices),
        estimate_energy_kwh=energy_kwh,
        estimated_min_cost_eur=_minimum(estimates, 2),
        estimated_min_available_cost_eur=_minimum(available_estimates, 2),
    )
    return feature
