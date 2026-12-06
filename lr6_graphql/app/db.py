import enum
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

# Файл БД лежит рядом с db.py — не зависит от cwd
DB_PATH = str(Path(__file__).resolve().parent.parent / "blog.db")


class PostStatus(enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


@dataclass
class AuthorRow:
    id: int
    name: str


@dataclass
class PostRow:
    id: int
    title: str
    status: PostStatus
    created_at: datetime
    author_id: int


@dataclass
class CommentRow:
    post_id: int
    author_id: int
    text: str


def _row_to_post(row: aiosqlite.Row) -> PostRow:
    return PostRow(
        id=row["id"],
        title=row["title"],
        status=PostStatus(row["status"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        author_id=row["author_id"],
    )


def _row_to_author(row: aiosqlite.Row) -> AuthorRow:
    return AuthorRow(id=row["id"], name=row["name"])


# ---------- Схема ----------

async def create_tables() -> None:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS authors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                author_id INTEGER NOT NULL REFERENCES authors(id)
            );
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL REFERENCES posts(id),
                author_id INTEGER NOT NULL REFERENCES authors(id),
                text TEXT NOT NULL
            );
            """
        )
        await conn.commit()


# ---------- Чтение ----------

async def get_post(post_id: int) -> PostRow | None:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            "SELECT * FROM posts WHERE id = ?", (post_id,)
        ) as cur:
            row = await cur.fetchone()
            return _row_to_post(row) if row else None


async def get_author(author_id: int) -> AuthorRow | None:
    print(f"  SQL: get_author({author_id})")
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            "SELECT * FROM authors WHERE id = ?", (author_id,)
        ) as cur:
            row = await cur.fetchone()
            return _row_to_author(row) if row else None


async def list_posts(status: PostStatus | None = None) -> list[PostRow]:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        if status is None:
            sql, params = "SELECT * FROM posts ORDER BY id", ()
        else:
            sql, params = (
                "SELECT * FROM posts WHERE status = ? ORDER BY id",
                (status.value,),
            )
        async with conn.execute(sql, params) as cur:
            rows = await cur.fetchall()
            return [_row_to_post(r) for r in rows]


async def get_authors(ids: list[int]) -> dict[int, AuthorRow]:
    print(f"  SQL: get_authors({ids})")  
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            f"SELECT * FROM authors WHERE id IN ({placeholders})", tuple(ids)
        ) as cur:
            rows = await cur.fetchall()
            return {r["id"]: _row_to_author(r) for r in rows}


async def get_comments_by_posts(
    post_ids: list[int],
) -> dict[int, list[CommentRow]]:
    print(f"  SQL: get_comments_by_posts({post_ids})")
    if not post_ids:
        return {}
    placeholders = ",".join("?" for _ in post_ids)
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            f"SELECT * FROM comments WHERE post_id IN ({placeholders}) ORDER BY id",
            tuple(post_ids),
        ) as cur:
            rows = await cur.fetchall()
    result: dict[int, list[CommentRow]] = {}
    for r in rows:
        result.setdefault(r["post_id"], []).append(
            CommentRow(
                post_id=r["post_id"],
                author_id=r["author_id"],
                text=r["text"],
            )
        )
    return result


# ---------- Запись ----------

async def update_post_status(post_id: int, status: PostStatus) -> None:
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "UPDATE posts SET status = ? WHERE id = ?",
            (status.value, post_id),
        )
        await conn.commit()


async def insert_author(name: str) -> int:
    async with aiosqlite.connect(DB_PATH) as conn:
        cur = await conn.execute(
            "INSERT INTO authors(name) VALUES (?)", (name,)
        )
        await conn.commit()
        return cur.lastrowid


async def insert_post(
    author_id: int, title: str, status: PostStatus = PostStatus.DRAFT
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as conn:
        cur = await conn.execute(
            "INSERT INTO posts(title, status, created_at, author_id) "
            "VALUES (?, ?, ?, ?)",
            (title, status.value, now, author_id),
        )
        await conn.commit()
        return cur.lastrowid


async def insert_comment(post_id: int, author_id: int, text: str) -> None:
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "INSERT INTO comments(post_id, author_id, text) VALUES (?, ?, ?)",
            (post_id, author_id, text),
        )
        await conn.commit()


async def delete_author(author_id: int) -> None:
    """Используется в тестах для проверки поведения при отсутствующем авторе."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "DELETE FROM authors WHERE id = ?", (author_id,)
        )
        await conn.commit()


async def reset_db() -> None:
    """Удаляет все данные (для тестов)."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.executescript(
            "DELETE FROM comments; DELETE FROM posts; DELETE FROM authors;"
        )
        await conn.commit()