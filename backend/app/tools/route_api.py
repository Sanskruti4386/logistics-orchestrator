# app/tools/route_api.py
from __future__ import annotations
import math
import requests
from typing import List, Tuple, Dict, Any, Optional

Coord = Tuple[float, float]  # (lon, lat)

def haversine_km(a: Coord, b: Coord) -> float:
    R = 6371.0088
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    return 2 * R * math.asin(math.sqrt(h))

def sum_distance_km(coords: List[Coord]) -> float:
    if len(coords) < 2:
        return 0.0
    total = 0.0
    for i in range(len(coords) - 1):
        total += haversine_km(coords[i], coords[i+1])
    return total

def _to_feature_collection(line_coords: List[Coord], properties: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": line_coords},
            "properties": properties or {}
        }]
    }

def get_mapbox_route(coords: List[Coord], token: str) -> Tuple[Dict[str, Any], float, float]:
    """
    Returns (geojson, distance_km, duration_min) using Mapbox Directions.
    coords are (lon, lat).
    """
    if len(coords) < 2:
        return _to_feature_collection(coords, {"source": "mapbox-empty"}), 0.0, 0.0

    coords_path = ";".join([f"{lon},{lat}" for lon, lat in coords])
    url = (
        f"https://api.mapbox.com/directions/v5/mapbox/driving/{coords_path}"
        f"?overview=full&geometries=geojson&steps=false&access_token={token}"
    )
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not data.get("routes"):
        raise RuntimeError("Mapbox returned no routes")

    route = data["routes"][0]
    geom = route["geometry"]  # GeoJSON LineString
    distance_km = float(route.get("distance", 0.0)) / 1000.0
    duration_min = float(route.get("duration", 0.0)) / 60.0
    geojson = _to_feature_collection(geom["coordinates"], {"source": "mapbox"})
    return geojson, distance_km, duration_min

def get_osrm_route(coords: List[Coord]) -> Tuple[Dict[str, Any], float, float]:
    """
    Returns (geojson, distance_km, duration_min) using free OSRM public server.
    coords are (lon, lat).
    """
    if len(coords) < 2:
        return _to_feature_collection(coords, {"source": "osrm-empty"}), 0.0, 0.0

    coords_path = ";".join([f"{lon},{lat}" for lon, lat in coords])
    url = (
        f"https://router.project-osrm.org/route/v1/driving/{coords_path}"
        f"?overview=full&geometries=geojson&steps=false"
    )
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    data = r.json()
    if not data.get("routes"):
        raise RuntimeError("OSRM returned no routes")

    route = data["routes"][0]
    geom = route["geometry"]  # GeoJSON LineString
    distance_km = float(route.get("distance", 0.0)) / 1000.0
    duration_min = float(route.get("duration", 0.0)) / 60.0
    geojson = _to_feature_collection(geom["coordinates"], {"source": "osrm"})
    return geojson, distance_km, duration_min

def get_best_route(coords: List[Coord], *, mapbox_token: Optional[str]) -> Tuple[Dict[str, Any], float, float, str]:
    """
    Try Mapbox if token is present; otherwise OSRM; otherwise haversine fallback.
    Returns (geojson, distance_km, duration_min, source_label)
    """
    # 1) Mapbox
    if mapbox_token:
        try:
            gj, dist, dur = get_mapbox_route(coords, mapbox_token)
            return gj, dist, dur, "mapbox"
        except Exception:
            pass

    # 2) OSRM public
    try:
        gj, dist, dur = get_osrm_route(coords)
        return gj, dist, dur, "osrm"
    except Exception:
        pass

    # 3) Haversine fallback
    dist = sum_distance_km(coords)
    # naive duration: assume 25 km/h driving
    duration_min = (dist / 25.0) * 60.0
    gj = _to_feature_collection(coords, {"source": "haversine"})
    return gj, dist, duration_min, "haversine"
