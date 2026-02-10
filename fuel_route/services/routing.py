import requests
from django.conf import settings
from geopy.distance import distance as geopy_distance


def get_route(origin_lon: float, origin_lat: float, dest_lon: float, dest_lat: float) -> dict:
    url = getattr(settings, 'FUEL_ROUTING_API_URL', 'https://api.openrouteservice.org/v2/directions/driving-car')
    api_key = getattr(settings, 'FUEL_ROUTING_API_KEY', '') or None
    headers = {}
    if api_key:
        headers['Authorization'] = api_key

    body = {
        'coordinates': [[origin_lon, origin_lat], [dest_lon, dest_lat]],
    }
    resp = requests.post(url, json=body, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    if not data.get('features'):
        raise ValueError('No route in response')
    feat = data['features'][0]
    geom = feat.get('geometry')
    if geom is None:
        raise ValueError('No geometry in route')
    coords = geom.get('coordinates') or []
    if not coords:
        raise ValueError('Empty coordinates')

    if isinstance(coords, str):
        coords = _decode_polyline_to_coords(coords)

    total_m = 0.0
    for i in range(1, len(coords)):
        total_m += geopy_distance(
            (coords[i - 1][1], coords[i - 1][0]),
            (coords[i][1], coords[i][0]),
        ).meters
    total_miles = total_m / 1609.344

    cum_m = 0.0
    step_m = 8046.72
    waypoints = []
    for i in range(1, len(coords)):
        seg_m = geopy_distance(
            (coords[i - 1][1], coords[i - 1][0]),
            (coords[i][1], coords[i][0]),
        ).meters
        while cum_m + seg_m >= step_m and step_m > 0:
            t = (step_m - cum_m) / seg_m if seg_m else 1
            lat = coords[i - 1][1] + t * (coords[i][1] - coords[i - 1][1])
            lon = coords[i - 1][0] + t * (coords[i][0] - coords[i - 1][0])
            waypoints.append({'lon': lon, 'lat': lat, 'cumulative_miles': step_m / 1609.344})
            step_m += 8046.72
        cum_m += seg_m
    waypoints.append({
        'lon': coords[-1][0],
        'lat': coords[-1][1],
        'cumulative_miles': total_miles,
    })

    return {
        'coordinates': coords,
        'total_distance_miles': total_miles,
        'waypoints': waypoints,
    }


def _decode_polyline_to_coords(encoded: str) -> list:
    try:
        import polyline
        decoded = polyline.decode(encoded)
        return [[lon, lat] for lat, lon in decoded]
    except Exception:
        raise ValueError('Could not decode polyline; install "polyline" or ensure API returns coordinates array')
