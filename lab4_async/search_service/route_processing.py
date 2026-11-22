
# route_processing.py

def get_route_category(route: dict) -> int:
    """
    Определяет категорию маршрута по количеству пересадок:
    0 — прямой, 1 — одна пересадка, 2 — две пересадки.
    """
    flights = (
        route.get("flights")
        or route.get("legs")
        or route.get("segments")
        or []
    )

    if flights:
        return max(0, len(flights) - 1)

    # Если количество рейсов не сохранено, используем поле transfers,
    # если оно есть в объекте маршрута.
    return int(route.get("transfers", 0))


def process_routes(routes: list[dict], limit: int = 20) -> list[dict]:
    """
    Сортирует маршруты сначала по категории, затем по стоимости.
    Возвращает limit лучших маршрутов.
    """
    for route in routes:
        route["category"] = get_route_category(route)

    routes.sort(
        key=lambda route: (
            route["category"],
            float(route["total_price"])
        )
    )

    return routes[:limit]
