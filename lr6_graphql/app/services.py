from app import db, events


class NotFound(Exception):
    pass


class TransitionNotAllowed(Exception):
    pass


class PostValidationError(Exception):
    pass


async def create_post(author_id: int, title: str) -> db.PostRow:
    if not title or not title.strip():
        raise PostValidationError("Название публикации не может быть пустым")
    author = await db.get_author(author_id)
    if author is None:
        raise NotFound(f"Автор {author_id} не найден")
    post_id = await db.insert_post(author_id, title, db.PostStatus.DRAFT)
    post = await db.get_post(post_id)
    assert post is not None
    return post


async def publish(post_id: int) -> db.PostRow:
    post = await db.get_post(post_id)
    if post is None:
        raise NotFound(f"Публикация {post_id} не найдена")
    if post.status != db.PostStatus.DRAFT:
        raise TransitionNotAllowed(
            f"Событие publish недопустимо в состоянии {post.status.value}"
        )
    await db.update_post_status(post_id, db.PostStatus.PUBLISHED)
    updated = await db.get_post(post_id)
    assert updated is not None
    events.publish(
        events.PostStatusChanged(post_id=updated.id, status=updated.status)
    )
    return updated


async def archive(post_id: int) -> db.PostRow:
    post = await db.get_post(post_id)
    if post is None:
        raise NotFound(f"Публикация {post_id} не найдена")
    if post.status != db.PostStatus.PUBLISHED:
        raise TransitionNotAllowed(
            f"Событие archive недопустимо в состоянии {post.status.value}"
        )
    await db.update_post_status(post_id, db.PostStatus.ARCHIVED)
    updated = await db.get_post(post_id)
    assert updated is not None
    events.publish(
        events.PostStatusChanged(post_id=updated.id, status=updated.status)
    )
    return updated
