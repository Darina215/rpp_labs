from app import db
from tests.conftest import gql


async def test_create_and_query_post(client):
    author_id = await db.insert_author("Alice")

    data = await gql(
        client,
        """
        mutation($input: CreatePostInput!) {
            createPost(input: $input) { id title status }
        }
        """,
        {"input": {"authorId": str(author_id), "title": "Первый пост"}},
    )
    assert "errors" not in data, data
    created = data["data"]["createPost"]
    assert created["title"] == "Первый пост"
    assert created["status"] == "DRAFT"

    post_id = created["id"]
    data = await gql(
        client, '{ post(id: "%s") { id title status author { name } } }' % post_id
    )
    assert "errors" not in data, data
    assert data["data"]["post"]["author"]["name"] == "Alice"


async def test_posts_filter_and_nested(client):
    a1 = await db.insert_author("A")
    a2 = await db.insert_author("B")
    p1 = await db.insert_post(a1, "P1", db.PostStatus.DRAFT)
    p2 = await db.insert_post(a2, "P2", db.PostStatus.PUBLISHED)
    await db.insert_comment(p1, a2, "comment1")
    await db.insert_comment(p2, a1, "comment2")

    data = await gql(
        client,
        """
        query {
            posts { title status author { name } comments { text author { name } } }
        }
        """,
    )
    assert "errors" not in data, data
    posts = data["data"]["posts"]
    assert len(posts) == 2
    by_title = {p["title"]: p for p in posts}
    assert by_title["P1"]["author"]["name"] == "A"
    assert by_title["P1"]["comments"][0]["text"] == "comment1"
    assert by_title["P1"]["comments"][0]["author"]["name"] == "B"
    assert by_title["P2"]["comments"][0]["author"]["name"] == "A"

    # Фильтр по статусу
    data = await gql(client, 'query { posts(status: PUBLISHED) { title } }')
    assert "errors" not in data
    assert [p["title"] for p in data["data"]["posts"]] == ["P2"]


async def test_publish_archive_flow_and_errors(client):
    a = await db.insert_author("Alice")
    p = await db.insert_post(a, "T", db.PostStatus.DRAFT)

    data = await gql(client, 'mutation { publishPost(id: "%s") { status } }' % p)
    assert "errors" not in data, data
    assert data["data"]["publishPost"]["status"] == "PUBLISHED"

    data = await gql(client, 'mutation { publishPost(id: "%s") { status } }' % p)
    assert "errors" in data
    assert data["data"]["publishPost"] is None
    assert data["errors"][0]["extensions"]["code"] == "TRANSITION_NOT_ALLOWED"

    data = await gql(client, 'mutation { archivePost(id: "%s") { status } }' % p)
    assert "errors" not in data
    assert data["data"]["archivePost"]["status"] == "ARCHIVED"

    data = await gql(client, 'mutation { archivePost(id: "%s") { status } }' % p)
    assert "errors" in data
    assert data["errors"][0]["extensions"]["code"] == "TRANSITION_NOT_ALLOWED"


async def test_not_found_and_validation(client):
    data = await gql(client, 'mutation { publishPost(id: "9999") { status } }')
    assert data["data"]["publishPost"] is None
    assert data["errors"][0]["extensions"]["code"] == "NOT_FOUND"

    data = await gql(
        client,
        """
        mutation($input: CreatePostInput!) {
            createPost(input: $input) { id }
        }
        """,
        {"input": {"authorId": "9999", "title": "T"}},
    )
    assert data["data"]["createPost"] is None
    assert data["errors"][0]["extensions"]["code"] == "NOT_FOUND"

    author_id = await db.insert_author("A")
    data = await gql(
        client,
        """
        mutation($input: CreatePostInput!) {
            createPost(input: $input) { id }
        }
        """,
        {"input": {"authorId": str(author_id), "title": "   "}},
    )
    assert data["data"]["createPost"] is None
    assert data["errors"][0]["extensions"]["code"] == "VALIDATION_ERROR"


async def test_nullable_post_returns_null(client):
    await db.insert_author("A")
    data = await gql(
        client,
        """
        query {
            ok: posts { title }
            bad: post(id: "12345") { title }
        }
        """,
    )
    assert "errors" not in data
    assert data["data"]["bad"] is None
    assert isinstance(data["data"]["ok"], list)


async def test_non_null_author_error_bubbles_to_parent(client):
    """
    Author! → Post! → posts: [Post!]! — ошибка поднимается до корня,
    поэтому весь data обнуляется (data is None).
    """
    a = await db.insert_author("A")
    await db.insert_post(a, "T")
    await db.delete_author(a)

    data = await gql(client, "query { posts { title author { name } } }")
    assert "errors" in data
    assert data["errors"][0]["extensions"]["code"] == "NOT_FOUND"
    # Всё дерево data обнулено из-за non-null по цепочке Author! → Post! → [Post!]!
    assert data["data"] is None