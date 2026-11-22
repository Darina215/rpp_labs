"""
Составление маршрутов (Задача 3.3, п.4).
Чистая функция: не обращается к сети и БД.
"""
from datetime import datetime
from typing import List, Dict, Any


MIN_TRANSFER_H = 1
MAX_TRANSFER_H = 6


def build_routes(flights: List[Dict[str, Any]],
                 origin: str,
                 destination: str,
                 limit: int = 20) -> List[Dict[str, Any]]:
    """
    Возвращает до 20 самых дешёвых маршрутов:
    прямые и с 1–2 пересадками.
    """
    parsed = []
    for f in flights:
        try:
            dep = datetime.fromisoformat(f["departure_time"].replace("Z", ""))
            arr = datetime.fromisoformat(f["arrival_time"].replace("Z", ""))
        except (ValueError, KeyError, TypeError):
            continue
        parsed.append({**f, "_dep": dep, "_arr": arr})

    by_origin: Dict[str, List[Dict]] = {}
    for f in parsed:
        by_origin.setdefault(f["origin"], []).append(f)

    def route_obj(chain):
        return {
            "flights": [
                {k: v for k, v in f.items() if not k.startswith("_")}
                for f in chain
            ],
            "total_price": round(sum(f["price"] for f in chain), 2),
            "stops": len(chain) - 1,
        }

    def in_window(a: datetime, b: datetime) -> bool:
        delta_h = (b - a).total_seconds() / 3600.0
        return MIN_TRANSFER_H <= delta_h <= MAX_TRANSFER_H

    routes = []

    # --- прямые ---
    for f in by_origin.get(origin, []):
        if f["destination"] == destination:
            routes.append(route_obj([f]))

    # --- 1 пересадка ---
    for f1 in by_origin.get(origin, []):
        mid = f1["destination"]
        if mid in (origin, destination):
            continue
        for f2 in by_origin.get(mid, []):
            if f2["destination"] != destination:
                continue
            if in_window(f1["_arr"], f2["_dep"]):
                routes.append(route_obj([f1, f2]))

    # --- 2 пересадки ---
    for f1 in by_origin.get(origin, []):
        mid1 = f1["destination"]
        if mid1 in (origin, destination):
            continue
        for f2 in by_origin.get(mid1, []):
            mid2 = f2["destination"]
            if mid2 in (origin, destination, mid1):
                continue
            if not in_window(f1["_arr"], f2["_dep"]):
                continue
            for f3 in by_origin.get(mid2, []):
                if f3["destination"] != destination:
                    continue
                if in_window(f2["_arr"], f3["_dep"]):
                    routes.append(route_obj([f1, f2, f3]))

    routes.sort(key=lambda r: r["total_price"])

    if limit is None:
        return routes

    return routes[:limit]