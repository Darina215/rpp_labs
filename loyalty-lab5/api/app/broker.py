import aio_pika
from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel

from .config import OPERATIONS_EXCHANGE, OPERATIONS_QUEUE, OPERATIONS_ROUTING_KEY

QUORUM = {"x-queue-type": "quorum"}


async def connect(url: str):
    return await aio_pika.connect_robust(url)


async def declare_operations(channel: AbstractChannel):
    exchange = await channel.declare_exchange(
        OPERATIONS_EXCHANGE, ExchangeType.DIRECT, durable=True
    )
    queue = await channel.declare_queue(OPERATIONS_QUEUE, durable=True, arguments=QUORUM)
    await queue.bind(exchange, routing_key=OPERATIONS_ROUTING_KEY)
    return exchange, queue