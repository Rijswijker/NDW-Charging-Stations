"""Parse NDW data and conservatively reconcile persistent fixed stations."""

from collections import defaultdict
from datetime import datetime, timezone
from math import asin, cos, isfinite, radians, sin, sqrt
import re
from typing import Any
from uuid import uuid4

MATCH_RADIUS_METERS = 10
EARTH_RADIUS_METERS = 6_371_000


def timestamp(value: Any) -> str | None:
    """Normalize Unix seconds or offset-aware ISO 8601 to UTC."""
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            parsed = datetime.fromtimestamp(float(value), timezone.utc)
        else:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc).isoformat() if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        return None


def normalize(address: str) -> str:
    """Normalize whitespace, case and leading house numbers."""
    normalized = " ".join(address.casefold().split())
    match = re.fullmatch(r"(\d+\w?) (.+)", normalized)
    return f"{match[2]} {match[1]}" if match else normalized


def distance(a: list[float], b: list[float]) -> float:
    """Calculate great-circle distance in meters (longitude, latitude)."""
    lon_a, lat_a = map(radians, a)
    lon_b, lat_b = map(radians, b)
    haversine = (
        sin((lat_b - lat_a) / 2) ** 2
        + cos(lat_a) * cos(lat_b) * sin((lon_b - lon_a) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_METERS * asin(sqrt(min(1, max(0, haversine))))


def _valid_group(group: Any) -> bool:
    """Check connector counts without coercing booleans or missing values."""
    return (
        isinstance(group, dict)
        and type(group.get("available")) is int
        and type(group.get("total")) is int
        and 0 <= group["available"] <= group["total"]
    )


def _parse_feature(raw: dict) -> dict | None:
    """Normalize one GeoJSON feature or reject an invalid location."""
    properties = raw["properties"]
    longitude, latitude = raw["geometry"]["coordinates"][:2]
    if isinstance(longitude, bool) or isinstance(latitude, bool):
        return None
    longitude, latitude = float(longitude), float(latitude)
    if not (
        isfinite(longitude) and isfinite(latitude)
        and -180 <= longitude <= 180 and -90 <= latitude <= 90
    ):
        return None
    station_id, address = raw["id"], properties["address"]
    if not isinstance(station_id, str) or not station_id:
        return None
    if not isinstance(address, str) or not address.strip():
        return None

    groups = properties.get("availabilities") or []
    if not isinstance(groups, list):
        groups = []
    valid_counts = bool(groups) and all(_valid_group(group) for group in groups)
    total = sum(group["total"] for group in groups) if valid_counts else None
    available = (
        sum(group["available"] for group in groups) if valid_counts and total else None
    )
    prefix = station_id.split("-", 1)[0].upper()
    country = properties.get("country_code") or (
        prefix if len(prefix) == 2 and prefix.isalpha() else "NL"
    )
    return {
        "ndw_id": station_id,
        "address": address,
        "coordinates": [longitude, latitude],
        "operator": properties.get("operator_name"),
        "cpo_id": properties.get("cpo_id"),
        "country_code": country,
        "last_updated": timestamp(properties.get("last_updated")),
        "available": available,
        "total": total,
        "availabilities": groups,
    }


def parse(payload: Any) -> dict[str, dict]:
    """Parse a FeatureCollection and reject conflicting duplicate identifiers."""
    if (
        not isinstance(payload, dict)
        or payload.get("type") != "FeatureCollection"
        or not isinstance(payload.get("features"), list)
    ):
        raise ValueError("Invalid NDW FeatureCollection")
    result = {}
    for raw in payload["features"]:
        try:
            feature = _parse_feature(raw)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
        if feature is None:
            continue
        station_id = feature["ndw_id"]
        if station_id in result and result[station_id] != feature:
            raise ValueError("Conflicting duplicate NDW identifier")
        result[station_id] = feature
    if payload["features"] and not result:
        raise ValueError("No valid NDW objects in nonempty response")
    return result


def new_station(feature: dict) -> dict:
    """Create a persistent identity independent of the current provider ID."""
    return {
        "uid": uuid4().hex,
        "name": normalize(feature["address"]).title(),
        "address": feature["address"],
        "coordinates": feature["coordinates"],
        "ndw_id": feature["ndw_id"],
        "previous_ndw_ids": [],
        "selected": False,
        "excluded": False,
    }


def _same_location(first: dict, second: dict) -> bool:
    return distance(first["coordinates"], second["coordinates"]) <= MATCH_RADIUS_METERS


def _migration_alternative(candidate: dict, current: dict) -> bool:
    """Recognize an overlapping operator change with newer valid data."""
    return (
        candidate["coordinates"] == current["coordinates"]
        and candidate["cpo_id"] != current["cpo_id"]
        and candidate["last_updated"] is not None
        and candidate["available"] is not None
        and candidate["last_updated"] > (current["last_updated"] or "")
    )


def reconcile(
    records: dict[str, dict], features: dict[str, dict], automatic: bool = False
) -> dict[str, dict]:
    """Preserve UUIDs; prefer known IDs and reject ambiguous spatial matches."""
    live: dict[str, dict] = {}
    used: set[str] = set()
    current_owners = defaultdict(set)
    historical_owners = defaultdict(set)
    features_by_address = defaultdict(list)
    records_by_address = defaultdict(list)

    for uid, record in records.items():
        current_owners[record["ndw_id"]].add(uid)
        records_by_address[normalize(record["address"])].append((uid, record))
        for station_id in record.get("previous_ndw_ids", []):
            historical_owners[station_id].add(uid)
    for feature in features.values():
        features_by_address[normalize(feature["address"])].append(feature)
    reserved = set(current_owners) | set(historical_owners)

    for uid, record in records.items():
        address_key = normalize(record["address"])

        def permitted(feature: dict) -> bool:
            station_id = feature["ndw_id"]
            return (
                station_id == record["ndw_id"]
                or station_id not in reserved
                or (
                    historical_owners.get(station_id) == {uid}
                    and not current_owners.get(station_id, set()) - {uid}
                )
            )

        candidates = [
            feature for feature in features_by_address[address_key]
            if permitted(feature) and _same_location(feature, record)
        ]
        current = features.get(record["ndw_id"])
        if (
            current
            and current_owners[record["ndw_id"]] == {uid}
            and _same_location(current, record)
        ):
            choice = current
            alternatives = [
                feature for feature in candidates
                if _migration_alternative(feature, current)
            ]
            if len(alternatives) == 1:
                choice = alternatives[0]
        else:
            known = [
                features[station_id] for station_id in record.get("previous_ndw_ids", [])
                if station_id in features
                and permitted(features[station_id])
                and _same_location(features[station_id], record)
            ]
            exact = [
                feature for feature in candidates
                if feature["coordinates"] == record["coordinates"]
            ]
            pool = known or exact or candidates
            choice = pool[0] if len(pool) == 1 else None

        if not choice or choice["ndw_id"] in used:
            continue
        station_id = choice["ndw_id"]
        if station_id != record["ndw_id"] and any(
            other_uid != uid and _same_location(other, choice)
            for other_uid, other in records_by_address[normalize(choice["address"])]
        ):
            continue
        if station_id != record["ndw_id"]:
            history = record.get("previous_ndw_ids", []) + [record["ndw_id"]]
            record["previous_ndw_ids"] = list(dict.fromkeys(history))
            record["ndw_id"] = station_id
        live[uid] = choice
        used.add(station_id)
        used.update(
            feature["ndw_id"] for feature in candidates
            if feature["coordinates"] == choice["coordinates"]
            and feature["cpo_id"] != choice["cpo_id"]
        )

    # Prefer valid, recent records when new operator feeds overlap exactly.
    ordered_features = sorted(
        features.items(),
        key=lambda item: (item[1]["available"] is not None, item[1]["last_updated"] or ""),
        reverse=True,
    )
    for station_id, feature in ordered_features:
        if station_id in used or station_id in reserved:
            continue
        address_key = normalize(feature["address"])
        if any(
            uid not in live and _same_location(record, feature)
            for uid, record in records_by_address[address_key]
        ):
            continue
        record = new_station(feature)
        record["selected"] = automatic
        uid = record["uid"]
        records[uid] = record
        records_by_address[address_key].append((uid, record))
        live[uid] = feature
        used.add(station_id)
        used.update(
            candidate["ndw_id"] for candidate in features_by_address[address_key]
            if candidate["coordinates"] == feature["coordinates"]
            and candidate["cpo_id"] != feature["cpo_id"]
        )
    return live
