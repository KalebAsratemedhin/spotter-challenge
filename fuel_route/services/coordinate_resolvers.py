import time
from typing import Optional

from django.conf import settings


def get_coordinate_resolver():
    resolver_name = getattr(settings, 'FUEL_COORDINATE_RESOLVER', 'geocode')
    if resolver_name == 'geocode':
        return GeocodeByAddressResolver()
    if resolver_name == 'city_state':
        path = getattr(settings, 'FUEL_CITIES_CSV_PATH', None)
        return CityStateResolver(cities_path=path)
    return GeocodeByAddressResolver()


class GeocodeByAddressResolver:

    def __init__(self):
        from geopy.geocoders import Nominatim
        user_agent = getattr(settings, 'FUEL_GEOCODE_USER_AGENT', 'SpotterFuelRoute/1.0')
        self._geolocator = Nominatim(user_agent=user_agent)
        self._last_call = 0.0
        self._min_interval = 1.1

    def resolve(self, address: str, city: str, state: str) -> Optional[tuple[float, float]]:
        address = (address or '').strip()
        city = (city or '').strip()
        state = (state or '').strip().upper()
        if not city and not state:
            return None
        query = f'{address}, {city}, {state}, USA'
        query = ' '.join(query.split())
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.monotonic()
        try:
            location = self._geolocator.geocode(query)
            if location:
                return (location.latitude, location.longitude)
        except Exception:
            pass
        return None


class CityStateResolver:

    def __init__(self, cities_path=None):
        self._cache = {}
        if cities_path and getattr(cities_path, 'exists', lambda: False) and cities_path.exists():
            self._load_cities(cities_path)

    def _load_cities(self, path):
        import csv
        with open(path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                city = (row.get('city') or row.get('City') or '').strip()
                state = (row.get('state') or row.get('State') or '').strip().upper()
                lat = row.get('lat') or row.get('latitude')
                lon = row.get('lon') or row.get('longitude') or row.get('lng')
                if city and state and lat and lon:
                    try:
                        self._cache[(city, state)] = (float(lat), float(lon))
                    except ValueError:
                        pass

    def resolve(self, address: str, city: str, state: str) -> Optional[tuple[float, float]]:
        city = (city or '').strip()
        state = (state or '').strip().upper()
        return self._cache.get((city, state))
