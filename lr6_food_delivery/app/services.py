from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from app import db, events

class NotFound(Exception): pass
class TransitionNotAllowed(Exception): pass
class OrderValidationError(Exception): pass

async def create_order(session: AsyncSession, restaurant_id: int, customer_name: str, delivery_address: str, items_data: list[dict]) -> db.Order:
    restaurant = await db.get_restaurant(session, restaurant_id)
    if not restaurant:
        raise NotFound(f"Ресторан {restaurant_id} не найден")
    
    if not (1 <= len(items_data) <= 10):
        raise OrderValidationError("В заказе должно быть от 1 до 10 позиций")
    
    dish_ids = [item["dish_id"] for item in items_data]
    if len(set(dish_ids)) != len(dish_ids):
        raise OrderValidationError("Блюда не должны дублироваться в заказе")
    
    dishes = await db.get_dishes(session, dish_ids)
    
    total = Decimal("0.00")
    order_items = []
    
    for item in items_data:
        dish = dishes.get(item["dish_id"])
        if not dish:
            raise NotFound(f"Блюдо {item['dish_id']} не найдено")
        if dish.restaurant_id != restaurant_id:
            raise OrderValidationError(f"Блюдо {dish.name} не принадлежит ресторану {restaurant.name}")
        if not (1 <= item["quantity"] <= 20):
            raise OrderValidationError("Количество порций должно быть от 1 до 20")
        
        item_total = dish.price * item["quantity"]
        total += item_total
        order_items.append(db.OrderItem(
            dish_id=dish.id,
            quantity=item["quantity"],
            price=dish.price
        ))
    
    order = db.Order(
        restaurant_id=restaurant_id,
        customer_name=customer_name,
        delivery_address=delivery_address,
        status=db.OrderStatus.CREATED,
        total=total
    )
    session.add(order)
    await session.flush()
    
    for oi in order_items:
        oi.order_id = order.id
        session.add(oi)
    
    await session.commit()
    return order

async def accept(session: AsyncSession, order_id: int) -> db.Order:
    order = await db.get_order(session, order_id)
    if not order:
        raise NotFound(f"Заказ {order_id} не найден")
    if order.status != db.OrderStatus.CREATED:
        raise TransitionNotAllowed(f"Событие accept недопустимо в состоянии {order.status.value}")
    order.status = db.OrderStatus.ACCEPTED
    await session.commit()
    events.publish(events.OrderStatusChanged(order.id, order.status))
    return order

async def mark_ready(session: AsyncSession, order_id: int) -> db.Order:
    order = await db.get_order(session, order_id)
    if not order:
        raise NotFound(f"Заказ {order_id} не найден")
    if order.status != db.OrderStatus.ACCEPTED:
        raise TransitionNotAllowed(f"Событие mark_ready недопустимо в состоянии {order.status.value}")
    order.status = db.OrderStatus.READY
    await session.commit()
    events.publish(events.OrderStatusChanged(order.id, order.status))
    return order

async def mark_delivered(session: AsyncSession, order_id: int) -> db.Order:
    order = await db.get_order(session, order_id)
    if not order:
        raise NotFound(f"Заказ {order_id} не найден")
    if order.status != db.OrderStatus.READY:
        raise TransitionNotAllowed(f"Событие mark_delivered недопустимо в состоянии {order.status.value}")
    order.status = db.OrderStatus.DELIVERED
    await session.commit()
    events.publish(events.OrderStatusChanged(order.id, order.status))
    return order

async def cancel(session: AsyncSession, order_id: int, reason: str) -> db.Order:
    order = await db.get_order(session, order_id)
    if not order:
        raise NotFound(f"Заказ {order_id} не найден")
    if order.status not in (db.OrderStatus.CREATED, db.OrderStatus.ACCEPTED):
        raise TransitionNotAllowed(f"Событие cancel недопустимо в состоянии {order.status.value}")
    if not (3 <= len(reason) <= 200):
        raise OrderValidationError("Причина отмены должна быть от 3 до 200 символов")
    order.status = db.OrderStatus.CANCELLED
    order.cancel_reason = reason
    await session.commit()
    events.publish(events.OrderStatusChanged(order.id, order.status))
    return order
