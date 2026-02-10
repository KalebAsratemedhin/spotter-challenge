from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from fuel_route.data import get_stations
from fuel_route.services.routing import get_route
from fuel_route.services.fuel_optimizer import compute_fuel_stops


def _validate_coords(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None, 'Invalid coordinates'
    bounds = getattr(settings, 'FUEL_USA_BOUNDS', {})
    lat_min = bounds.get('lat_min', 24)
    lat_max = bounds.get('lat_max', 50)
    lon_min = bounds.get('lon_min', -125)
    lon_max = bounds.get('lon_max', -66)
    if not (lat_min <= lat <= lat_max and lon_min <= lon <= lon_max):
        return None, 'Coordinates must be within USA'
    return (lat, lon), None


@require_GET
def route_view(request):
    start_lat = request.GET.get('start_lat')
    start_lon = request.GET.get('start_lon')
    end_lat = request.GET.get('end_lat')
    end_lon = request.GET.get('end_lon')
    if None in (start_lat, start_lon, end_lat, end_lon):
        return JsonResponse({'error': 'Missing start_lat, start_lon, end_lat, end_lon'}, status=400)
    start, err = _validate_coords(start_lat, start_lon)
    if err:
        return JsonResponse({'error': err}, status=400)
    end, err = _validate_coords(end_lat, end_lon)
    if err:
        return JsonResponse({'error': err}, status=400)
    start_lat, start_lon = start
    end_lat, end_lon = end

    try:
        route = get_route(start_lon, start_lat, end_lon, end_lat)
    except Exception as e:
        return JsonResponse({'error': f'Routing failed: {str(e)}'}, status=502)

    stations = get_stations()
    if not stations:
        return JsonResponse({'error': 'Fuel stations not loaded. Run load_fuel_prices.'}, status=503)

    max_range = getattr(settings, 'FUEL_MAX_RANGE_MILES', 500)
    mpg = getattr(settings, 'FUEL_MPG', 10)
    result = compute_fuel_stops(route, stations, max_range_miles=max_range, mpg=mpg)

    coordinates = route.get('coordinates', [])
    geojson = {
        'type': 'Feature',
        'geometry': {'type': 'LineString', 'coordinates': coordinates},
        'properties': {},
    }
    fuel_stops_geojson = {
        'type': 'FeatureCollection',
        'features': [
            {
                'type': 'Feature',
                'geometry': {'type': 'Point', 'coordinates': [s['lon'], s['lat']]},
                'properties': {'name': s['name'], 'cost': s['cost'], 'gallons': s['gallons']},
            }
            for s in result['fuel_stops']
        ],
    }

    return JsonResponse({
        'route': geojson,
        'fuel_stops': result['fuel_stops'],
        'fuel_stops_geojson': fuel_stops_geojson,
        'total_fuel_cost': result['total_fuel_cost'],
        'total_distance_miles': round(route['total_distance_miles'], 2),
        'map': geojson,
    })
