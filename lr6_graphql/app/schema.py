import logging
from datetime import datetime
from typing import AsyncGenerator

import strawberry
from graphql import GraphQLError
from strawberry.dataloader import DataLoader
from strawberry.types import Info

from app import db, events, services

log = logging.getLogger(__name__)

PostStatus = strawberry.enum(db.PostStatus)


# ---------- Типы ----------

@strawberry.type
class Author:
    id: strawberry.ID
    name: str


@strawberry.type
class Comment:
    text: str
    author_id: strawberry.Private[int]

    @strawberry.field
    async def author(self, info: Info) -> Author:
        row = await info.context["authors"].load(self.author_id)
        if row is None:
            raise GraphQLError(f"Автор {self.author_id} не найден",
                                extensions={"code": "NOT_FOUND"})
        return Author(id=strawberry.ID(str(row.id)), name=row.name)


@strawberry.type
class Post:
    id: strawberry.ID
    title: str
    status: PostStatus
    created_at: datetime
    author_id: strawberry.Private[int]

    @strawberry.field
    async def author(self, info: Info) -> Author:
        row = await info.context["authors"].load(self.author_id)
        if row is None:
            raise GraphQLError(f"Автор {self.author_id} не найден",
                                extensions={"code": "NOT_FOUND"})
        return Author(id=strawberry.ID(str(row.id)), name=row.name)

    @strawberry.field
    async def comments(self, info: Info) -> list[Comment]:
        rows = await info.context["comments"].load(int(self.id))
        return [Comment(text=r.text, author_id=r.author_id) for r in rows]


def to_post(row: db.PostRow) -> Post:
    return Post(
        id=strawberry.ID(str(row.id)),
        title=row.title,
        status=row.status,
        created_at=row.created_at,
        author_id=row.author_id,
    )


# ---------- Загрузчики ----------

async def load_authors(ids: list[int]) -> list[db.AuthorRow | None]:
    found = await db.get_authors(ids)
    return [found.get(i) for i in ids]


async def load_comments(post_ids: list[int]) -> list[list[db.CommentRow]]:
    found = await db.get_comments_by_posts(post_ids)
    return [found.get(i, []) for i in post_ids]


async def get_context() -> dict:
    # вызывается для каждого GraphQL-запроса
    return {
        "authors": DataLoader(load_fn=load_authors),
        "comments": DataLoader(load_fn=load_comments),
    }


# ---------- Входные типы ----------

@strawberry.input
class CreatePostInput:
    author_id: strawberry.ID
    title: str


# ---------- Преобразование исключений ----------

ERROR_CODES = {
    services.NotFound: "NOT_FOUND",
    services.TransitionNotAllowed: "TRANSITION_NOT_ALLOWED",
    services.PostValidationError: "VALIDATION_ERROR",
}


async def call(operation):
    try:
        return await operation
    except tuple(ERROR_CODES) as exc:
        raise GraphQLError(str(exc), extensions={"code": ERROR_CODES[type(exc)]})
    except Exception:
        log.exception("Ошибка при выполнении операции")
        raise GraphQLError(
            "Internal error", extensions={"code": "INTERNAL_ERROR"}
        )


# ---------- Query / Mutation ----------

@strawberry.type
class Query:
    @strawberry.field
    async def post(self, id: strawberry.ID) -> Post | None:
        row = await db.get_post(int(id))
        return to_post(row) if row else None

    @strawberry.field
    async def posts(self, status: PostStatus | None = None) -> list[Post]:
        return [to_post(r) for r in await db.list_posts(status)]


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_post(self, input: CreatePostInput) -> Post | None:
        row = await call(services.create_post(int(input.author_id), input.title))
        return to_post(row)

    @strawberry.mutation
    async def publish_post(self, id: strawberry.ID) -> Post | None:
        return to_post(await call(services.publish(int(id))))

    @strawberry.mutation
    async def archive_post(self, id: strawberry.ID) -> Post | None:
        return to_post(await call(services.archive(int(id))))


# ---------- Subscription ----------

FINAL_STATES = {db.PostStatus.ARCHIVED}


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def post_status_changed(
        self, post_id: strawberry.ID
    ) -> AsyncGenerator[Post, None]:
        pid = int(post_id)
        # Подписка регистрируется ДО чтения текущего состояния,
        # чтобы не потерять событие между чтением и регистрацией.
        queue = events.subscribe(pid)
        try:
            row = await db.get_post(pid)
            if row is None:
                raise GraphQLError(
                    f"Публикация {pid} не найдена",
                    extensions={"code": "NOT_FOUND"},
                )
            yield to_post(row)  # текущее состояние
            status = row.status
            while status not in FINAL_STATES:
                event = await queue.get()  # ждём событие
                status = event.status
                # состояние берём из события, объект — из БД
                fresh = await db.get_post(pid)
                if fresh is None:
                    break
                post = to_post(fresh)
                post.status = status
                yield post
        finally:
            events.unsubscribe(pid, queue)


schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    subscription=Subscription,
)
