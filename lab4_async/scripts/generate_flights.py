"""
Генератор рейсов собственной БД (120 дней × 1500 рейсов).
Детерминирован: при повторном запуске — те же рейсы.
Запуск:
  docker compose run --rm search_service python scripts/generate_flights.py
или локально:
  python scripts/generate_flights.py
"""
import os
import random
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text

DB_URL = os.getenv("DB_URL", "postgresql+psycopg://postgres:postgres@db:5432/flights")
DAYS = 120
FLIGHTS_PER_DAY = 1500
START_DATE = datetime(2026, 1, 1)
AIRPORTS = [f"A{i:02d}" for i in range(1, 31)]
CARRIERS = ["SU", "S7", "U6", "DP", "FV"]

DDL = """
CREATE TABLE IF NOT EXISTS flights (
    id BIGSERIAL PRIMARY KEY,
    carrier VARCHAR(4) NOT NULL,
    flight_number VARCHAR(20) NOT NULL,
    origin VARCHAR(4) NOT NULL,
    destination VARCHAR(4) NOT NULL,
    departure_time TIMESTAMP NOT NULL,
    arrival_time TIMESTAMP NOT NULL,
    price NUMERIC(10, 2) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flights_departure_time ON flights (departure_time);
"""


def _gen_one_day(day: datetime, rng: random.Random):
    rows = []
    for _ in range(FLIGHTS_PER_DAY):
        origin = rng.choice(AIRPORTS)
        destination = rng.choice([a for a in AIRPORTS if a != origin])
        dep_h, dep_m = rng.randint(0, 23), rng.randint(0, 59)
        duration_h = rng.randint(1, 6)
        dep = day.replace(hour=dep_h, minute=dep_m, second=0, microsecond=0)
        arr = dep + timedelta(hours=duration_h)
        rows.append((
            rng.choice(CARRIERS),
            f"OWN-{rng.randint(1000, 9999)}",
            origin, destination, dep, arr,
            round(rng.uniform(3000, 30000), 2),
        ))
    return rows


def main():
    engine = create_engine(DB_URL)
    with engine.begin() as conn:
        for stmt in DDL.strip().split(";"):
            if stmt.strip():
                conn.execute(text(stmt))

    # Пере-создаём данные: очищаем и вставляем
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE flights RESTART IDENTITY"))
        for day_offset in range(DAYS):
            day = START_DATE + timedelta(days=day_offset)
            rng = random.Random(f"own-{day.date().isoformat()}")  # детерминизм
            rows = _gen_one_day(day, rng)
            conn.execute(
                text(
                    "INSERT INTO flights (carrier, flight_number, origin, "
                    "destination, departure_time, arrival_time, price) "
                    "VALUES (:c, :fn, :o, :d, :dt, :at, :p)"
                ),
                [{"c": r[0], "fn": r[1], "o": r[2], "d": r[3],
                  "dt": r[4], "at": r[5], "p": r[6]} for r in rows],
            )
            print(f"  {day.date()}  +{len(rows)} рейсов")
    print(f"Готово: {DAYS} дней × {FLIGHTS_PER_DAY} = {DAYS * FLIGHTS_PER_DAY} рейсов.")


if __name__ == "__main__":
    main()