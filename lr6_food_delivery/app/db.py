import enum
import os
import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator

from sqlalchemy import String, ForeignKey, Numeric, DateTime, Enum as SQLEnum, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

log = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/food_delivery")

class Base(DeclarativeBase):
    pass

class OrderStatus(enum.Enum):
    CREATED = "CREATED"
    ACCEPTED = "ACCEPTED"
    READY = "READY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"

class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(200))
    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")

class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(100))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    restaurant: Mapped["Restaurant"] = relationship(back_populates="dishes")

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    customer_name: Mapped[str] = mapped_column(String(100))
    delivery_address: Mapped[str] = mapped_column(String(200))
    status: Mapped[OrderStatus] = mapped_column(SQLEnum(OrderStatus))
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int] = mapped_column()
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

# ВАЖНО: timeout=3 и ssl=False
engine = create_async_engine(
    DATABASE_URL, 
    echo=True, 
    connect_args={"ssl": False, "timeout": 3}
)
async_session = async_sessionmaker(engine, expire_on_commit=False)

async def create_tables(max_retries: int = 10, delay: int = 2):
    for attempt in range(max_retries):
        try:
            print(f">>> Попытка подключения к БД {attempt+1}/{max_retries}...")
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print(">>> ТАБЛИЦЫ УСПЕШНО СОЗДАНЫ! <<<")
            return
        except Exception as e:
            log.warning(f"Ожидание базы (попытка {attempt+1}/{max_retries}): {repr(e)}")
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(delay)

async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session

# --- Функции чтения ---
async def get_restaurant(session: AsyncSession, rid: int) -> Restaurant | None:
    return await session.get(Restaurant, rid)

async def get_dish(session: AsyncSession, did: int) -> Dish | None:
    return await session.get(Dish, did)

async def get_order(session: AsyncSession, oid: int) -> Order | None:
    return await session.get(Order, oid)

async def list_dishes(session: AsyncSession, rid: int) -> list[Dish]:
    res = await session.execute(select(Dish).where(Dish.restaurant_id == rid))
    return list(res.scalars().all())

async def list_orders(session: AsyncSession, status: OrderStatus | None) -> list[Order]:
    stmt = select(Order).order_by(Order.created_at.desc())
    if status:
        stmt = stmt.where(Order.status == status)
    res = await session.execute(stmt)
    return list(res.scalars().all())

async def get_restaurants(session: AsyncSession, ids: list[int]) -> dict[int, Restaurant]:
    res = await session.execute(select(Restaurant).where(Restaurant.id.in_(ids)))
    return {r.id: r for r in res.scalars().all()}

async def get_dishes(session: AsyncSession, ids: list[int]) -> dict[int, Dish]:
    res = await session.execute(select(Dish).where(Dish.id.in_(ids)))
    return {d.id: d for d in res.scalars().all()}

async def get_items_by_orders(session: AsyncSession, order_ids: list[int]) -> dict[int, list[OrderItem]]:
    res = await session.execute(select(OrderItem).where(OrderItem.order_id.in_(order_ids)))
    items = res.scalars().all()
    result = {oid: [] for oid in order_ids}
    for item in items:
        result[item.order_id].append(item)
    return result

async def get_items(session: AsyncSession, order_id: int) -> list[OrderItem]:
    res = await session.execute(select(OrderItem).where(OrderItem.order_id == order_id))
    return list(res.scalars().all())
