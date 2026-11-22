"""
Нагрузочный скрипт (Задача 3.5).
Режимы:
  closed — C клиентов, каждый шлёт следующий запрос после ответа;
  open   — запросы с экспоненциальными интервалами.
Опрос /health каждые 100 мс.
Запуск (с хоста, при поднятом docker compose):
  python scripts/load_test.py closed --c 10 --duration 60 --warmup 10
  python scripts/load_test.py open   --rate 5 --duration 60 --warmup 10
"""
import argparse
import asyncio
import random
import sys
import time

import httpx

SEARCH_URL_TMPL = "http://localhost:8000/search?origin={o}&destination={d}&date={dt}"
HEALTH_URL = "http://localhost:8000/health"


def _pct(data, p):
    if not data:
        return 0.0
    s = sorted(data)
    idx = int(p / 100 * len(s))
    if idx >= len(s):
        idx = len(s) - 1
    return s[idx]


def _fmt(lat):
    if not lat:
        return "n/a"
    return (f"p50={_pct(lat,50):.1f} p95={_pct(lat,95):.1f} "
            f"p99={_pct(lat,99):.1f} max={max(lat):.1f}")


def _report(mode_label, rps, lat, err, h_lat, h_err, total_time):
    err_pct = (err / len(lat) * 100) if lat else 0
    h_err_pct = (h_err / len(h_lat) * 100) if h_lat else 0
    print(f"\n=== {mode_label} ===")
    print(f"duration={total_time:.1f}s  requests={len(lat)}  RPS={rps:.2f}  errors={err_pct:.2f}%")
    print(f"  /search  {_fmt(lat)}")
    print(f"  /health  n={len(h_lat)}  errors={h_err_pct:.2f}%  {_fmt(h_lat)}")


async def _warmup(url, n, timeout):
    async with httpx.AsyncClient(timeout=timeout) as c:
        await asyncio.gather(*[c.get(url) for _ in range(n)], return_exceptions=True)


async def _health_loop(stop_event, out_lat, out_err, timeout):
    async with httpx.AsyncClient(timeout=timeout) as c:
        while not stop_event.is_set():
            try:
                t0 = time.monotonic()
                r = await c.get(HEALTH_URL)
                lat = (time.monotonic() - t0) * 1000
                if r.status_code >= 400:
                    out_err[0] += 1
                out_lat.append(lat)
            except Exception:
                out_err[0] += 1
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.1)
            except asyncio.TimeoutError:
                pass


async def run_closed(url, c_count, duration, warmup, timeout):
    if warmup > 0:
        await _warmup(url, c_count, timeout)
    lat, errs, h_lat, h_err, stop = [], [0], [], [0], asyncio.Event()

    async def worker():
        async with httpx.AsyncClient(timeout=timeout) as c:
            while not stop.is_set():
                try:
                    t0 = time.monotonic()
                    r = await c.get(url)
                    lat.append((time.monotonic() - t0) * 1000)
                    if r.status_code >= 400:
                        errs[0] += 1
                except Exception:
                    errs[0] += 1

    tasks = [asyncio.create_task(worker()) for _ in range(c_count)]
    tasks.append(asyncio.create_task(_health_loop(stop, h_lat, h_err, timeout)))
    t0 = time.monotonic()
    await asyncio.sleep(duration)
    stop.set()
    await asyncio.gather(*tasks, return_exceptions=True)
    total = time.monotonic() - t0
    _report(f"closed C={c_count}", len(lat) / total, lat, errs[0], h_lat, h_err[0], total)


async def run_open(url, rate, duration, warmup, timeout):
    if warmup > 0:
        await _warmup(url, max(1, int(rate)), timeout)

    lat, errs, h_lat, h_err = [], [0], [], [0]
    stop = asyncio.Event()
    request_tasks = []

    async def send_one(c):
        try:
            t0 = time.monotonic()
            r = await c.get(url)
            lat.append((time.monotonic() - t0) * 1000)
            if r.status_code >= 400:
                errs[0] += 1
        except Exception:
            errs[0] += 1

    async def sender(c):
        while not stop.is_set():
            interval = random.expovariate(rate)
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
                return
            except asyncio.TimeoutError:
                pass

            if not stop.is_set():
                request_tasks.append(
                    asyncio.create_task(send_one(c))
                )

    async with httpx.AsyncClient(timeout=timeout) as c:
        sender_task = asyncio.create_task(sender(c))
        health_task = asyncio.create_task(
            _health_loop(stop, h_lat, h_err, timeout)
        )

        t0 = time.monotonic()
        await asyncio.sleep(duration)
        measurement_time = time.monotonic() - t0

        stop.set()

        await asyncio.gather(sender_task, health_task)

        if request_tasks:
            await asyncio.gather(*request_tasks)

    _report(
        f"open rate={rate} rps",
        len(lat) / measurement_time,
        lat, errs[0], h_lat, h_err[0], measurement_time
    )


def _random_search_url(rng: random.Random) -> str:
    o = f"A{rng.randint(1, 30):02d}"
    d = f"A{rng.randint(1, 30):02d}"
    while d == o:
        d = f"A{rng.randint(1, 30):02d}"
    return SEARCH_URL_TMPL.format(o=o, d=d, dt="2026-01-15")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["closed", "open"])
    p.add_argument("--c", type=int, default=10, help="concurrency (closed)")
    p.add_argument("--rate", type=float, default=5.0, help="rps (open)")
    p.add_argument("--duration", type=int, default=60)
    p.add_argument("--warmup", type=int, default=10)
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--seed", type=int, default=42, help="seed для выбора запросов")
    args = p.parse_args()

    rng = random.Random(args.seed)
    url = _random_search_url(rng)

    if args.mode == "closed":
        asyncio.run(run_closed(url, args.c, args.duration, args.warmup, args.timeout))
    else:
        asyncio.run(run_open(url, args.rate, args.duration, args.warmup, args.timeout))