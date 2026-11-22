import asyncio
import contextlib
import json
import logging
import os
from contextlib import asynccontextmanager

import aio_pika
from aio_pika import ExchangeType
from fastapi import FastAPI, HTTPException

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("analytics")

RABBITMQ_URL = os.environ["RABBITMQ_URL"]
EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "analytics.events"
QUORUM = {"x-queue-type": "quorum"}

_stores: dict[str, dict] = {}
_received = 0
_lock = asyncio.Lock()


def _blank(store_id: str) -> dict:
    return {
        "store_id": store_id,
        "applied": {"purchase": 0, "return": 0, "redeem": 0},
        "rejected": 0,
        "accrued_points": 0,
        "returned_points": 0,
        "redeemed_points": 0,
    }


async def handle_event(event: dict) -> None:
    global _received
    store_id = event["store_id"]

    async with _lock:
        _received += 1
        store = _stores.setdefault(store_id, _blank(store_id))

        if event["status"] == "applied":
            op_type = event["type"]
            store["applied"][op_type] += 1
            delta = int(event["points_delta"])
            if op_type == "purchase":
                store["accrued_points"] += delta
            elif op_type == "return":
                store["returned_points"] += abs(delta)
            elif op_type == "redeem":
                store["redeemed_points"] += abs(delta)
        else:
            store["rejected"] += 1


async def consumer_loop() -> None:
    """Фоновый цикл: подключаемся к RabbitMQ с ретраями и слушаем очередь."""
    while True:
        try:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1)
            exchange = await channel.declare_exchange(
                EVENTS_EXCHANGE, ExchangeType.FANOUT, durable=True
            )
            queue = await channel.declare_queue(QUEUE_NAME, durable=True, arguments=QUORUM)
            await queue.bind(exchange)

            async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
                async with message.process(requeue=True):
                    await handle_event(json.loads(message.body))

            await queue.consume(on_message)
            logger.info("analytics is consuming %s", QUEUE_NAME)

            # держим задачу живой до отмены при shutdown
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("analytics consumer failed: %s; retrying in 3s", exc)
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(consumer_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Analytics", lifespan=lifespan)


@app.get("/stores")
async def list_stores():
    async with _lock:
        return list(_stores.values())


@app.get("/stores/{store_id}")
async def get_store(store_id: str):
    async with _lock:
        store = _stores.get(store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="store not found")
    return store


@app.get("/stats")
async def get_stats():
    async with _lock:
        return {"received_events": _received}