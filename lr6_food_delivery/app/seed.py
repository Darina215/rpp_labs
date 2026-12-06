import asyncio
import random
from decimal import Decimal
from datetime import datetime, timedelta
from app import db

async def seed():
    await db.create_tables()
    async with db.async_session() as session:
        # Очистка
        from sqlalchemy import delete
        await session.execute(delete(db.OrderItem))
        await session.execute(delete(db.Order))
        await session.execute(delete(db.Dish))
        await session.execute(delete(db.Restaurant))
        await session.commit()

        # 5 ресторанов, по 10 блюд
        restaurants = []
        for i in range(1, 6):
            r = db.Restaurant(name=f"Ресторан {i}", address=f"Улица {i}, дом {i}")
            session.add(r)
            restaurants.append(r)
        await session.flush()

        dishes = []
        for r in restaurants:
            for j in range(1, 11):
                d = db.Dish(restaurant_id=r.id, name=f"Блюдо {j} в ресторане {r.id}", price=Decimal(random.randint(100, 1000)))
                session.add(d)
                dishes.append(d)
        await session.flush()

        # 100 заказов в разных состояниях
        statuses = list(db.OrderStatus)
        for i in range(100):
            r = random.choice(restaurants)
            status = random.choice(statuses)
            
            # Выбираем от 1 до 3 блюд из этого ресторана
            r_dishes = [d for d in dishes if d.restaurant_id == r.id]
            order_dishes = random.sample(r_dishes, k=random.randint(1, 3))
            
            total = Decimal("0.00")
            items = []
            for d in order_dishes:
                qty = random.randint(1, 5)
                total += d.price * qty
                items.append(db.OrderItem(dish_id=d.id, quantity=qty, price=d.price))
            
            reason = "Клиент передумал" if status == db.OrderStatus.CANCELLED else None
            
            o = db.Order(
                restaurant_id=r.id, customer_name=f"Клиент {i}", delivery_address=f"Адрес {i}",
                status=status, total=total, created_at=datetime.utcnow() - timedelta(hours=random.randint(1, 100)),
                cancel_reason=reason
            )
            session.add(o)
            await session.flush()
            
            for item in items:
                item.order_id = o.id
                session.add(item)
        
        await session.commit()
        print("База данных заполнена: 5 ресторанов, 50 блюд, 100 заказов.")

if __name__ == "__main__":
    asyncio.run(seed())
