import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from fuel_route.data import set_stations
from fuel_route.services.coordinate_resolvers import get_coordinate_resolver


def normalize_key(row):
    address = (row.get('Address') or '').strip()
    city = (row.get('City') or '').strip()
    state = (row.get('State') or '').strip().upper()
    return (address, city, state)


class Command(BaseCommand):
    help = 'Load fuel stations from CSV and resolve coordinates.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=0, help='Limit number of unique stations to process (0 = all)')

    def handle(self, *args, **options):
        csv_path = getattr(settings, 'FUEL_CSV_PATH')
        if not csv_path or not Path(csv_path).exists():
            self.stderr.write(self.style.ERROR(f'CSV not found: {csv_path}'))
            return

        groups = {}
        with open(csv_path, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                key = normalize_key(row)
                if not key[1] and not key[2]:
                    continue
                try:
                    price = float(row.get('Retail Price', 0))
                except (TypeError, ValueError):
                    continue
                if key not in groups or price < groups[key]['price']:
                    groups[key] = {
                        'address': key[0],
                        'city': key[1],
                        'state': key[2],
                        'name': (row.get('Truckstop Name') or '').strip(),
                        'price': price,
                    }

        resolver = get_coordinate_resolver()
        stations = []
        limit = options['limit']
        for i, (key, data) in enumerate(groups.items()):
            if limit and i >= limit:
                break
            coords = resolver.resolve(data['address'], data['city'], data['state'])
            if coords:
                stations.append({
                    'lat': coords[0],
                    'lon': coords[1],
                    'name': data['name'],
                    'address': data['address'],
                    'city': data['city'],
                    'state': data['state'],
                    'price': data['price'],
                })
            if (i + 1) % 50 == 0:
                self.stdout.write(f'Processed {i + 1} stations, {len(stations)} with coordinates')

        set_stations(stations)
        self.stdout.write(self.style.SUCCESS(f'Loaded {len(stations)} stations with coordinates.'))
