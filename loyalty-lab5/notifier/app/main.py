import asyncio
import contextlib
import json
import logging
import os
import random
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import aio_pika
from aio_pika import ExchangeType
from fastapi import FastAPI, Query

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("notifier")

RABBITMQ_URL = os.environ["RABBITMQ_URL"]
MIN_DELAY_MS = int(os.environ.get("MIN_DELAY_MS", "200"))
MAX_DELAY_MS = int(os.environ.get("MAX_DELAY_MS", "1500"))
UNSUBSCRIBED = {c.strip() for c in os.environ.get("UNSUBSCRIBED", "").split(",") if c.strip()}

EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "notifier.events"
QUORUM = {"x-queue-type": "quorum"}

_state = {
    "notifications": [],
    "received": 0,
    "sent": 0,
}
_lock = asyncio.Lock()


def build_text(event: dict) -> str:
    if event["status"] == "applied":
        delta = int(event["points_delta"])
        balance = int(event["balance_after"])
        if delta >= 0:
            return f"Начислено {delta} баллов, баланс {balance}"
        return f"Списано {abs(delta)} баллов, баланс {balance}"
    return f"Операция отклонена: {event['reject_reason']}"


async def handle_event(event: dict) -> None:
    async with _lock:
        _state["received"] += 1

    customer_id = event["customer_id"]
    if customer_id in UNSUBSCRIBED:
        logger.info("customer %s is unsubscribed; notification skipped", customer_id)
        return

    delay_ms = random.uniform(MIN_DELAY_MS, MAX_DELAY_MS)
    await asyncio.sleep(delay_ms / 1000.0)

    text = build_text(event)
    notification = {
        "customer_id": customer_id,
        "operation_id": event["operation_id"],
        "message": text,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    async with _lock:
        _state["notifications"].append(notification)
        _state["sent"] += 1
    logger.info("notification to %s (%.0f ms): %s", customer_id, delay_ms, text)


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
            logger.info("notifier is consuming %s", QUEUE_NAME)

            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("notifier consumer failed: %s; retrying in 3s", exc)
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


app = FastAPI(title="Notifier", lifespan=lifespan)


@app.get("/notifications")
async def get_notifications(customer_id: str = Query(...)):
    async with _lock:
        items = [n for n in _state["notifications"] if n["customer_id"] == customer_id]
    return items


@app.get("/stats")
async def get_stats():
    async with _lock:
        return {
            "received_events": _state["received"],
            "sent_notifications": _state["sent"],
        }