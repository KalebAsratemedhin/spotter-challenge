_stations: list[dict] = []


def get_stations() -> list[dict]:
    return _stations


def set_stations(stations: list[dict]) -> None:
    global _stations
    _stations = list(stations)