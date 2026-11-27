"""
Дополнительная обработка маршрутов для четвёртой версии.
Критерий выбора совпадает с остальными версиями:
20 маршрутов с минимальной общей стоимостью.
"""


def process_routes(routes: list[dict], limit: int = 20) -> list[dict]:
    routes.sort(key=lambda route: float(route["total_price"]))
    return routes[:limit]