from typing import Optional

from geopy.distance import distance as geopy_distance
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points

FUEL_MAX_RANGE_MILES = 500
FUEL_MPG = 10
MAX_DISTANCE_FROM_ROUTE_MILES = 25


def _distance_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return geopy_distance((lat1, lon1), (lat2, lon2)).miles


def _station_to_route_distance_and_cumulative(
    station_lat: float,
    station_lon: float,
    coords: list,
    cum_miles: list[float],
) -> tuple[float, float]:
    point = Point(station_lon, station_lat)
    best_dist_mi = float('inf')
    best_cum = 0.0

    for j in range(len(coords) - 1):
        seg = LineString([coords[j], coords[j + 1]])
        nearest = nearest_points(point, seg)[1]
        lat_n, lon_n = nearest.y, nearest.x
        d_mi = _distance_miles(station_lat, station_lon, lat_n, lon_n)
        if d_mi < best_dist_mi:
            best_dist_mi = d_mi
            seg_len_mi = cum_miles[j + 1] - cum_miles[j]
            if seg_len_mi > 0:
                start_to_nearest_mi = _distance_miles(
                    coords[j][1], coords[j][0],
                    lat_n, lon_n,
                )
                fraction = min(1.0, max(0.0, start_to_nearest_mi / seg_len_mi))
            else:
                fraction = 0.0
            best_cum = cum_miles[j] + fraction * seg_len_mi

    return best_dist_mi, best_cum


def compute_fuel_stops(
    route: dict,
    stations: list[dict],
    max_range_miles: float = FUEL_MAX_RANGE_MILES,
    mpg: float = FUEL_MPG,
) -> dict:
    coords = route.get('coordinates') or []
    total_miles = route.get('total_distance_miles', 0)
    if not coords or total_miles <= 0:
        return {'fuel_stops': [], 'total_fuel_cost': 0.0}

    cum_miles = [0.0]
    for i in range(1, len(coords)):
        cum_miles.append(
            cum_miles[-1]
            + _distance_miles(coords[i - 1][1], coords[i - 1][0], coords[i][1], coords[i][0])
        )

    waypoints = route.get('waypoints') or []
    route_segments = [
        {'lat': w['lat'], 'lon': w['lon'], 'cumulative_miles': w['cumulative_miles']}
        for w in waypoints
    ]
    if not route_segments:
        return {'fuel_stops': [], 'total_fuel_cost': 0.0}

    stations_along = []
    for s in stations:
        try:
            lat, lon = float(s['lat']), float(s['lon'])
            price = float(s['price'])
        except (KeyError, TypeError, ValueError):
            continue
        dist_mi, cum_mi = _station_to_route_distance_and_cumulative(lat, lon, coords, cum_miles)
        if dist_mi <= MAX_DISTANCE_FROM_ROUTE_MILES:
            stations_along.append({
                'lat': lat,
                'lon': lon,
                'price': price,
                'name': s.get('name', ''),
                'address': s.get('address', ''),
                'city': s.get('city', ''),
                'state': s.get('state', ''),
                'distance_from_route_miles': round(dist_mi, 2),
                'cumulative_miles': cum_mi,
            })

    fuel_stops = []
    position_miles = 0.0
    range_left = max_range_miles
    total_cost = 0.0

    while position_miles < total_miles:
        max_reach = position_miles + range_left
        if max_reach >= total_miles:
            break

        candidates = [
            st for st in stations_along
            if position_miles <= st['cumulative_miles'] <= max_reach
        ]
        if not candidates:
            candidates = [
                st for st in stations_along
                if st['cumulative_miles'] >= position_miles
                and _distance_miles(
                    route_segments[0]['lat'], route_segments[0]['lon'],
                    st['lat'], st['lon'],
                ) <= max_range_miles
            ]
        if not candidates:
            candidates = [
                st for st in stations_along
                if position_miles < st['cumulative_miles'] <= position_miles + max_range_miles
            ]
        if not candidates:
            break

        best = min(candidates, key=lambda x: x['price'])
        stop_miles = best['cumulative_miles']
        miles_to_stop = stop_miles - position_miles
        gallons_to_stop = miles_to_stop / mpg
        range_gallons = range_left / mpg
        miles_after_stop = total_miles - stop_miles

        if range_gallons < gallons_to_stop:
            gallons_to_fill = gallons_to_stop - range_gallons
        else:
            if miles_after_stop <= max_range_miles:
                gallons_to_fill = (miles_to_stop + miles_after_stop) / mpg - range_gallons
            else:
                gallons_to_fill = max_range_miles / mpg - (range_left - miles_to_stop) / mpg
        gallons_to_fill = max(0.01, gallons_to_fill)
        if gallons_to_fill > max_range_miles / mpg:
            gallons_to_fill = max_range_miles / mpg

        cost = round(gallons_to_fill * best['price'], 2)
        total_cost += cost
        fuel_stops.append({
            'lat': best['lat'],
            'lon': best['lon'],
            'name': best['name'],
            'address': best.get('address', ''),
            'city': best.get('city', ''),
            'state': best.get('state', ''),
            'gallons': round(gallons_to_fill, 2),
            'price_per_gallon': best['price'],
            'cost': cost,
            'distance_from_start_miles': round(stop_miles, 2),
        })
        position_miles = stop_miles
        range_left = max_range_miles

    return {'fuel_stops': fuel_stops, 'total_fuel_cost': round(total_cost, 2)}
