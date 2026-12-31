import math
import re
from typing import Iterable


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9\u0900-\u097F]{2,}", text.lower())}


def token_similarity(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def find_nearby_duplicate(
    title: str,
    description: str,
    department_name: str,
    lat: float | None,
    lng: float | None,
    active_grievances: Iterable,
    radius_meters: float = 650.0,
) -> dict | None:
    if lat is None or lng is None:
        return None
    query_blob = f"{title} {description}"
    best_match = None
    best_score = 0.0

    for g in active_grievances:
        if g.status == "Citizen Resolved":
            continue
        if g.department and g.department.name != department_name:
            continue
        if g.latitude is None or g.longitude is None:
            continue
        dist_m = haversine_meters(lat, lng, g.latitude, g.longitude)
        if dist_m > radius_meters:
            continue
        sim = token_similarity(query_blob, f"{g.title} {g.description}")
        geo_score = max(0.0, 1.0 - (dist_m / radius_meters))
        combined = 0.65 * geo_score + 0.35 * sim
        if combined > best_score:
            best_score = combined
            best_match = {
                "grievance_id": g.source_id or f"NIV-{g.id}",
                "incident_id": g.incident_id or f"INC-{200 + g.id}",
                "title": g.title,
                "distance_meters": round(dist_m),
                "similarity": round(combined, 2),
            }
    return best_match
