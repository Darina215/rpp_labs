from contextlib import asynccontextmanager
from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from app import db
from app.schema import schema, load_restaurants, load_dishes, load_items
from strawberry.dataloader import DataLoader

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.create_tables()
    yield

async def get_context():
    # Создаем сессию на время одного GraphQL-запроса и закрываем её после
    async with db.async_session() as session:
        yield {
            "session": session,
            "restaurants": DataLoader(load_fn=lambda ids: load_restaurants(ids, session)),
            "dishes": DataLoader(load_fn=lambda ids: load_dishes(ids, session)),
            "items": DataLoader(load_fn=lambda ids: load_items(ids, session)),
        }

graphql_router = GraphQLRouter(schema, context_getter=get_context, graphql_ide="graphiql")
app = FastAPI(lifespan=lifespan)
app.include_router(graphql_router, prefix="/graphql")

@app.get("/")
async def root():
    return {"message": "Food Delivery GraphQL API. Go to /graphql"}
