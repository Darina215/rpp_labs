import pytest
from graphql import GraphQLError

from app import db, events
from app.schema import Subscription


async def test_subscription_flow():
    a = await db.insert_author("A")
    p = await db.insert_post(a, "S", db.PostStatus.DRAFT)

    sub = Subscription()
    gen = sub.post_status_changed(str(p))

    first = await gen.__anext__()
    assert first.status == db.PostStatus.DRAFT

    events.publish(
        events.PostStatusChanged(post_id=p, status=db.PostStatus.PUBLISHED)
    )
    second = await gen.__anext__()
    assert second.status == db.PostStatus.PUBLISHED

    events.publish(
        events.PostStatusChanged(post_id=p, status=db.PostStatus.ARCHIVED)
    )
    third = await gen.__anext__()
    assert third.status == db.PostStatus.ARCHIVED

    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()


async def test_subscription_already_final():
    a = await db.insert_author("A")
    p = await db.insert_post(a, "S", db.PostStatus.ARCHIVED)

    sub = Subscription()
    gen = sub.post_status_changed(str(p))
    first = await gen.__anext__()
    assert first.status == db.PostStatus.ARCHIVED
    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()


async def test_subscription_not_found():
    sub = Subscription()
    gen = sub.post_status_changed("9999")
    with pytest.raises(GraphQLError) as exc:
        await gen.__anext__()
    assert exc.value.extensions["code"] == "NOT_FOUND"


async def test_subscription_uses_event_status_not_db():
    """
    Если быстро перевести DRAFT->PUBLISHED->ARCHIVED, подписка должна
    показать PUBLISHED (из события), а не сразу ARCHIVED (из БД).
    """
    a = await db.insert_author("A")
    p = await db.insert_post(a, "S", db.PostStatus.DRAFT)

    sub = Subscription()
    gen = sub.post_status_changed(str(p))

    first = await gen.__anext__()
    assert first.status == db.PostStatus.DRAFT

    events.publish(
        events.PostStatusChanged(post_id=p, status=db.PostStatus.PUBLISHED)
    )
    events.publish(
        events.PostStatusChanged(post_id=p, status=db.PostStatus.ARCHIVED)
    )
    await db.update_post_status(p, db.PostStatus.ARCHIVED)

    second = await gen.__anext__()
    assert second.status == db.PostStatus.PUBLISHED  # из события, не из БД

    third = await gen.__anext__()
    assert third.status == db.PostStatus.ARCHIVED

    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()
