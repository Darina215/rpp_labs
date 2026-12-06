import logging
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator
import strawberry
from graphql import GraphQLError
from strawberry.dataloader import DataLoader
from strawberry.types import Info
from sqlalchemy.ext.asyncio import AsyncSession
from app import db, events, services

log = logging.getLogger(__name__)
OrderStatus = strawberry.enum(db.OrderStatus)

async def get_db(info: Info) -> AsyncSession:
    return info.context["session"]

# --- Типы ---

@strawberry.type
class Restaurant:
    id: strawberry.ID
    name: str
    address: str
    
    @strawberry.field
    async def dishes(self, info: Info) -> list["Dish"]:
        session = await get_db(info)
        dishes = await db.list_dishes(session, int(self.id))
        return [to_dish(d) for d in dishes]

@strawberry.type
class Dish:
    id: strawberry.ID
    name: str
    price: Decimal
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        row = await info.context["restaurants"].load(self.restaurant_id)
        if not row: raise GraphQLError("Ресторан не найден", extensions={"code": "NOT_FOUND"})
        return to_restaurant(row)

@strawberry.type
class OrderItem:
    id: strawberry.ID
    quantity: int
    price: Decimal
    amount: Decimal
    dish_id: strawberry.Private[int]

    @strawberry.field
    async def dish(self, info: Info) -> Dish:
        row = await info.context["dishes"].load(self.dish_id)
        if not row: raise GraphQLError("Блюдо не найдено", extensions={"code": "NOT_FOUND"})
        return to_dish(row)

@strawberry.type
class Order:
    id: strawberry.ID
    status: OrderStatus
    total: Decimal
    created_at: datetime
    customer_name: str
    delivery_address: str
    cancel_reason: str | None
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        row = await info.context["restaurants"].load(self.restaurant_id)
        if not row: raise GraphQLError("Ресторан не найден", extensions={"code": "NOT_FOUND"})
        return to_restaurant(row)

    @strawberry.field
    async def items(self, info: Info) -> list[OrderItem]:
        rows = await info.context["items"].load(int(self.id))
        return [to_item(r) for r in rows]

def to_restaurant(r: db.Restaurant) -> Restaurant:
    return Restaurant(id=strawberry.ID(str(r.id)), name=r.name, address=r.address)

def to_dish(d: db.Dish) -> Dish:
    return Dish(id=strawberry.ID(str(d.id)), name=d.name, price=d.price, restaurant_id=d.restaurant_id)

def to_item(i: db.OrderItem) -> OrderItem:
    return OrderItem(id=strawberry.ID(str(i.id)), quantity=i.quantity, price=i.price, amount=i.price * i.quantity, dish_id=i.dish_id)

def to_order(o: db.Order) -> Order:
    return Order(
        id=strawberry.ID(str(o.id)), status=o.status, total=o.total, created_at=o.created_at,
        customer_name=o.customer_name, delivery_address=o.delivery_address,
        cancel_reason=o.cancel_reason, restaurant_id=o.restaurant_id
    )

# --- Загрузчики ---

async def load_restaurants(ids: list[int], session) -> list[db.Restaurant | None]:
    found = await db.get_restaurants(session, ids)
    return [found.get(i) for i in ids]

async def load_dishes(ids: list[int], session) -> list[db.Dish | None]:
    found = await db.get_dishes(session, ids)
    return [found.get(i) for i in ids]

async def load_items(order_ids: list[int], session) -> list[list[db.OrderItem]]:
    found = await db.get_items_by_orders(session, order_ids)
    return [found.get(i, []) for i in order_ids]

# --- Входные типы ---
@strawberry.input
class CreateOrderItemInput:
    dish_id: strawberry.ID
    quantity: int

@strawberry.input
class CreateOrderInput:
    restaurant_id: strawberry.ID
    customer_name: str
    delivery_address: str
    items: list[CreateOrderItemInput]

# --- Ошибки ---
ERROR_CODES = {
    services.NotFound: "NOT_FOUND",
    services.TransitionNotAllowed: "TRANSITION_NOT_ALLOWED",
    services.OrderValidationError: "VALIDATION_ERROR",
}

async def call(coro):
    try:
        return await coro
    except tuple(ERROR_CODES) as e:
        raise GraphQLError(str(e), extensions={"code": ERROR_CODES[type(e)]})
    except Exception:
        log.exception("Error")
        raise GraphQLError("Internal error", extensions={"code": "INTERNAL_ERROR"})

# --- Query / Mutation ---
@strawberry.type
class Query:
    @strawberry.field
    async def order(self, id: strawberry.ID, info: Info) -> Order | None:
        session = await get_db(info)
        row = await db.get_order(session, int(id))
        return to_order(row) if row else None

    @strawberry.field
    async def orders(self, info: Info, status: OrderStatus | None = None) -> list[Order]:
        session = await get_db(info)
        rows = await db.list_orders(session, status)
        return [to_order(r) for r in rows]

    @strawberry.field
    async def restaurants(self, info: Info) -> list[Restaurant]:
        session = await get_db(info)
        # Для простоты получаем все рестораны (предполагая, что ID идут от 1)
        # В реальном проекте нужен list_restaurants
        res = await session.execute(db.select(db.Restaurant))
        return [to_restaurant(r) for r in res.scalars().all()]

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_order(self, input: CreateOrderInput, info: Info) -> Order | None:
        session = await get_db(info)
        items_data = [{"dish_id": int(i.dish_id), "quantity": i.quantity} for i in input.items]
        row = await call(services.create_order(
            session, int(input.restaurant_id), input.customer_name, input.delivery_address, items_data
        ))
        return to_order(row)

    @strawberry.mutation
    async def accept_order(self, id: strawberry.ID, info: Info) -> Order | None:
        session = await get_db(info)
        return to_order(await call(services.accept(session, int(id))))

    @strawberry.mutation
    async def mark_order_ready(self, id: strawberry.ID, info: Info) -> Order | None:
        session = await get_db(info)
        return to_order(await call(services.mark_ready(session, int(id))))

    @strawberry.mutation
    async def mark_order_delivered(self, id: strawberry.ID, info: Info) -> Order | None:
        session = await get_db(info)
        return to_order(await call(services.mark_delivered(session, int(id))))

    @strawberry.mutation
    async def cancel_order(self, id: strawberry.ID, reason: str, info: Info) -> Order | None:
        session = await get_db(info)
        return to_order(await call(services.cancel(session, int(id), reason)))

# --- Подписка ---
FINAL_STATES = {db.OrderStatus.DELIVERED, db.OrderStatus.CANCELLED}

@strawberry.type
class Subscription:
    @strawberry.subscription
    async def order_status_changed(self, order_id: strawberry.ID, info: Info) -> AsyncGenerator[Order, None]:
        oid = int(order_id)
        queue = events.subscribe(oid)
        try:
            session = await get_db(info)
            row = await db.get_order(session, oid)
            if not row:
                raise GraphQLError(f"Заказ {oid} не найден", extensions={"code": "NOT_FOUND"})
            
            yield to_order(row)
            status = row.status
            while status not in FINAL_STATES:
                event = await queue.get()
                status = event.status
                fresh = await db.get_order(session, oid)
                if fresh:
                    order = to_order(fresh)
                    order.status = status
                    yield order
        finally:
            events.unsubscribe(oid, queue)

schema = strawberry.Schema(query=Query, mutation=Mutation, subscription=Subscription)
