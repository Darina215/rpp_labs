from app import db
from app.schema import load_authors, load_comments


async def test_load_authors_preserves_order():
    a1 = await db.insert_author("A")
    a2 = await db.insert_author("B")

    result = await load_authors([a2, a1, 9999])
    assert len(result) == 3
    assert [r.id if r else None for r in result] == [a2, a1, None]


async def test_load_comments_preserves_order():
    a = await db.insert_author("A")
    p1 = await db.insert_post(a, "P1")
    p2 = await db.insert_post(a, "P2")
    await db.insert_comment(p1, a, "c1")
    await db.insert_comment(p2, a, "c2")

    result = await load_comments([p2, p1, 9999])
    assert len(result) == 3
    assert [c.text for c in result[0]] == ["c2"]
    assert [c.text for c in result[1]] == ["c1"]
    assert result[2] == []


async def test_authors_loader_caches_within_request():
    """Один и тот же ключ грузится один раз в рамках одного DataLoader'а."""
    from app import schema as schema_module
    from strawberry.dataloader import DataLoader

    a = await db.insert_author("A")

    call_count = {"n": 0}
    original = schema_module.load_authors

    async def counting_load_authors(ids):
        call_count["n"] += 1
        return await original(ids)

    loader = DataLoader(load_fn=counting_load_authors)
    r1 = await loader.load(a)
    r2 = await loader.load(a)  # тот же ключ — из кэша
    assert r1.id == r2.id == a
    assert call_count["n"] == 1, "Один ключ должен загружаться один раз"
