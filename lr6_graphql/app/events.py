import asyncio
from collections import defaultdict
from dataclasses import dataclass

from app.db import PostStatus


@dataclass(frozen=True)
class PostStatusChanged:
    post_id: int
    status: PostStatus


_queues: dict[int, set[asyncio.Queue]] = defaultdict(set)


def subscribe(post_id: int) -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue()
    _queues[post_id].add(queue)
    return queue


def unsubscribe(post_id: int, queue: asyncio.Queue) -> None:
    _queues[post_id].discard(queue)
    if not _queues[post_id]:
        del _queues[post_id]


def publish(event: PostStatusChanged) -> None:
    for queue in list(_queues.get(event.post_id, ())):
        queue.put_nowait(event)
