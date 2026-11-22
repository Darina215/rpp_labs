from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel

from .config import (
    ANALYTICS_QUEUE,
    EVENTS_EXCHANGE,
    NOTIFIER_QUEUE,
    OPERATIONS_EXCHANGE,
    OPERATIONS_QUEUE,
    OPERATIONS_ROUTING_KEY,
)

QUORUM = {"x-queue-type": "quorum"}


async def setup_topology(channel: AbstractChannel):
    operations_exchange = await channel.declare_exchange(
        OPERATIONS_EXCHANGE, ExchangeType.DIRECT, durable=True
    )
    operations_queue = await channel.declare_queue(
        OPERATIONS_QUEUE, durable=True, arguments=QUORUM
    )
    await operations_queue.bind(operations_exchange, routing_key=OPERATIONS_ROUTING_KEY)

    events_exchange = await channel.declare_exchange(
        EVENTS_EXCHANGE, ExchangeType.FANOUT, durable=True
    )
    notifier_queue = await channel.declare_queue(
        NOTIFIER_QUEUE, durable=True, arguments=QUORUM
    )
    analytics_queue = await channel.declare_queue(
        ANALYTICS_QUEUE, durable=True, arguments=QUORUM
    )
    await notifier_queue.bind(events_exchange)
    await analytics_queue.bind(events_exchange)

    return operations_exchange, events_exchange, operations_queue