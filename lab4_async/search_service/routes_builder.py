"""
Построение маршрутов (используется всеми четырьмя версиями).
Функция формирует прямые маршруты и маршруты с 1–2 пересадками.
При limit=None возвращает все найденные маршруты без ограничения.
При числовом limit сортирует по общей стоимости и возвращает limit самых дешёвых.
"""
from datetime import datetime
from typing import List, Dict, Any, Optional

MIN_TRANSFER_H = 1
MAX_TRANSFER_H = 6


def build_routes(
    flights: List[Dict[str, Any]],
    origin: str,
    destination: str,
    limit: Optional[int] = 20,
) -> List[Dict[str, Any]]:
    parsed = []
    for flight in flights:
        try:
            departure = datetime.fromisoformat(
                flight["departure_time"].replace("Z", "")
            )
            arrival = datetime.fromisoformat(
                flight["arrival_time"].replace("Z", "")
            )
        except (ValueError, KeyError, TypeError):
            continue
        parsed.append({**flight, "_dep": departure, "_arr": arrival})

    by_origin: Dict[str, List[Dict[str, Any]]] = {}
    for flight in parsed:
        by_origin.setdefault(flight["origin"], []).append(flight)

    def route_object(chain: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "flights": [
                {key: value for key, value in flight.items() if not key.startswith("_")}
                for flight in chain
            ],
            "total_price": round(sum(flight["price"] for flight in chain), 2),
            "stops": len(chain) - 1,
        }

    def transfer_is_valid(arrival: datetime, departure: datetime) -> bool:
        hours = (departure - arrival).total_seconds() / 3600.0
        return MIN_TRANSFER_H <= hours <= MAX_TRANSFER_H

    routes: List[Dict[str, Any]] = []

    # Прямые маршруты.
    for first in by_origin.get(origin, []):
        if first["destination"] == destination:
            routes.append(route_object([first]))

    # Маршруты с одной пересадкой.
    for first in by_origin.get(origin, []):
        middle = first["destination"]
        if middle in (origin, destination):
            continue
        for second in by_origin.get(middle, []):
            if second["destination"] != destination:
                continue
            if transfer_is_valid(first["_arr"], second["_dep"]):
                routes.append(route_object([first, second]))

    # Маршруты с двумя пересадками.
    for first in by_origin.get(origin, []):
        middle1 = first["destination"]
        if middle1 in (origin, destination):
            continue
        for second in by_origin.get(middle1, []):
            middle2 = second["destination"]
            if middle2 in (origin, destination, middle1):
                continue
            if not transfer_is_valid(first["_arr"], second["_dep"]):
                continue
            for third in by_origin.get(middle2, []):
                if third["destination"] != destination:
                    continue
                if transfer_is_valid(second["_arr"], third["_dep"]):
                    routes.append(route_object([first, second, third]))

    # В версиях 1–3 сортировка и ограничение выполняются здесь.
    # В версии 4 limit=None передаёт все маршруты в отдельный модуль обработки.
    if limit is None:
        return routes

    routes.sort(key=lambda route: route["total_price"])
    return routes[:limit]
