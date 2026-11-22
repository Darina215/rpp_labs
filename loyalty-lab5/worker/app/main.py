import asyncio
import json
import logging

import aio_pika
from aio_pika import DeliveryMode, Message

from . import broker
from .config import RABBITMQ_URL
from .db import SessionFactory, engine
from .models import Base
from .processing import handle_operation

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("worker")


async def setup_database(attempts: int = 30, delay: float = 2.0) -> None:
    """Создать таблицы с ретраями — postgres может быть ещё не готов."""
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("database schema is ready")
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(
                "db setup failed (%s/%s): %s", attempt, attempts, exc
            )
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc


async def main() -> None:
    await setup_database()

    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
    await channel.set_qos(prefetch_count=1)

    _, events_exchange, operations_queue = await broker.setup_topology(channel)
    logger.info("topology declared")

    async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process(requeue=True):
            payload = json.loads(message.body)
            event = await handle_operation(SessionFactory, payload)

            await events_exchange.publish(
                Message(
                    body=json.dumps(event).encode(),
                    delivery_mode=DeliveryMode.PERSISTENT,
                    message_id=event["operation_id"],
                    content_type="application/json",
                ),
                routing_key="",
            )
            logger.info("processed %s -> %s", event["operation_id"], event["status"])

    await operations_queue.consume(on_message)
    logger.info("worker is consuming operations")

    stop = asyncio.Event()
    try:
        await stop.wait()
    finally:
        await connection.close()


if __name__ == "__main__":
    asyncio.run(main())