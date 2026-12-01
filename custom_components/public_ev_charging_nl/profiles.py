"""Resolve geographic search profiles and select stations deterministically."""

from hashlib import sha256
from math import isfinite
from typing import Any

from .matching import distance


def coordinates(latitude: Any, longitude: Any) -> tuple[float, float]:
    """Validate numeric geographic coordinates, including zero."""
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError("Invalid coordinates")
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError, OverflowError) as err:
        raise ValueError("Missing or invalid coordinates") from err
    if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    return lat, lon


def resolve_location(hass, config: dict) -> tuple[float, float]:
    """Resolve the current source; never fall back to home for a lost tracker."""
    source = config.get("source_type", "coordinates")
    if source == "coordinates":
        return coordinates(config["latitude"], config["longitude"])
    if source not in {"zone", "device_tracker"}:
        raise ValueError("Invalid location source")
    entity_id = config["source_entity"]
    if not entity_id.startswith(f"{source}."):
        raise ValueError("Invalid location source domain")
    state = hass.states.get(entity_id)
    if state is None or state.state in ("unknown", "unavailable"):
        raise ValueError("Location source is unavailable")
    # GPS trackers can report a zone name as state. Use only actual coordinates.
    return coordinates(state.attributes.get("latitude"), state.attributes.get("longitude"))


def ranked(features: dict[str, dict], limit: int = 0) -> dict[str, dict]:
    """Return nearest stations first; zero means unlimited."""
    ordered = sorted(features.items(), key=lambda item: (item[1]["distance_m"], item[0]))
    return dict(ordered[:limit] if limit else ordered)


def enrich_location(features: dict[str, dict], lat: float, lon: float) -> dict[str, dict]:
    """Attach straight-line distance and maximum connector power."""
    for feature in features.values():
        feature["distance_m"] = round(distance([lon, lat], feature["coordinates"]))
        powers = [
            group.get("power_max")
            for group in feature["availabilities"]
            if isinstance(group, dict)
        ]
        valid = [
            float(power) for power in powers
            if type(power) in (float, int) and isfinite(power) and power > 0
        ]
        feature["max_power_kw"] = round(max(valid) / 1000, 3) if valid else None
    return features


def select_fixed(
    records: dict[str, dict], live: dict[str, dict], automatic: bool, limit: int = 0
) -> None:
    """Keep selected fixed stations, filling unused capacity nearest first.

    Temporarily missing stations count toward the cap. A reduced cap retains the
    nearest live stations first; records and UUIDs are retained for re-selection.
    Manual selections are not limited by this automatic-discovery cap.
    """
    if not automatic:
        return
    selected = [uid for uid, record in records.items() if record["selected"]]
    selected.sort(key=lambda uid: (live.get(uid, {}).get("distance_m", float("inf")), uid))
    if limit:
        for uid in selected[limit:]:
            records[uid]["selected"] = False
        selected = selected[:limit]
    for uid in ranked(live):
        if limit and len(selected) >= limit:
            break
        record = records[uid]
        if not record["selected"] and not record.get("excluded"):
            record["selected"] = True
            selected.append(uid)


def nearby_entity_prefix(entry_id: str) -> str:
    """Namespace transient station identities within one mobile search hub."""
    return f"{entry_id}_nearby_"


def desired_entities(
    entry_id: str, records: dict[str, dict], live: dict[str, dict], moving: bool
) -> dict[str, str]:
    """Map entity unique IDs to live result IDs, without persisting mobile records."""
    if not moving:
        return {uid: uid for uid, record in records.items() if record["selected"]}
    prefix = nearby_entity_prefix(entry_id)
    return {
        prefix + sha256(station_id.encode()).hexdigest()[:20]: station_id
        for station_id in live
    }


def merge_preview_selection(
    records: dict[str, dict], selected: list[str], preview: dict[str, dict]
) -> set[str]:
    """Merge newly selected preview identities without overwriting existing UUIDs.

    Polling may have discovered a station while the options form was open. Prefer
    that existing identity when the current or historical ID and location agree.
    """
    result = set()
    for uid in selected:
        if uid in records:
            result.add(uid)
            continue
        candidate = preview.get(uid)
        if candidate is None:
            continue
        known = [
            existing_uid for existing_uid, record in records.items()
            if candidate["ndw_id"] in [record["ndw_id"], *record.get("previous_ndw_ids", [])]
            and distance(candidate["coordinates"], record["coordinates"]) <= 10
        ]
        if len(known) == 1:
            result.add(known[0])
        elif not known:
            records[uid] = candidate.copy()
            result.add(uid)
        # Do not silently select an ambiguous identity.
    return result
