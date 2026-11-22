import asyncio
import contextlib
import json
import logging
from contextlib import asynccontextmanager

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from fastapi import FastAPI, HTTPException, Request, status
from sqlalchemy import select, text

from .config import (
    OPERATIONS_EXCHANGE,
    OPERATIONS_QUEUE,
    OPERATIONS_ROUTING_KEY,
    RABBITMQ_URL,
)
from .db import SessionFactory
from .models import Account, Operation
from .schemas import OperationIn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")

QUORUM = {"x-queue-type": "quorum"}


async def broker_setup_loop(state: dict) -> None:
    """Подключается к брокеру в фоне; при сбое повторяет попытку."""
    while True:
        try:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            channel = await connection.channel(
                publisher_confirms=True, on_return_raises=True
            )
            exchange = await channel.declare_exchange(
                OPERATIONS_EXCHANGE, ExchangeType.DIRECT, durable=True
            )
            queue = await channel.declare_queue(
                OPERATIONS_QUEUE, durable=True, arguments=QUORUM
            )
            await queue.bind(exchange, routing_key=OPERATIONS_ROUTING_KEY)

            state["connection"] = connection
            state["exchange"] = exchange
            logger.info("api is connected to rabbitmq")

            # Держим задачу живой; connect_robust переподключается сам.
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("api broker setup failed: %s; retrying in 3s", exc)
            state["connection"] = None
            state["exchange"] = None
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    state: dict = {"connection": None, "exchange": None}
    app.state.broker = state
    task = asyncio.create_task(broker_setup_loop(state))
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        conn = state.get("connection")
        if conn is not None:
            await conn.close()


app = FastAPI(title="Loyalty API", lifespan=lifespan)


@app.post("/operations", status_code=status.HTTP_202_ACCEPTED)
async def create_operation(payload: OperationIn, request: Request):
    exchange = request.app.state.broker.get("exchange")
    if exchange is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="broker unavailable",
        )

    body = json.dumps(
        {
            "operation_id": payload.operation_id,
            "type": payload.type,
            "customer_id": payload.customer_id,
            "store_id": payload.store_id,
            "check_number": payload.check_number,
            "amount": str(payload.amount) if payload.amount is not None else None,
            "points": payload.points,
            "occurred_at": payload.occurred_at.isoformat(),
        }
    ).encode()

    try:
        await exchange.publish(
            Message(
                body=body,
                delivery_mode=DeliveryMode.PERSISTENT,
                message_id=payload.operation_id,
                content_type="application/json",
            ),
            routing_key=OPERATIONS_ROUTING_KEY,
        )
    except Exception:
        logger.exception("publish failed for %s", payload.operation_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="broker unavailable",
        )

    return {"operation_id": payload.operation_id}


@app.get("/operations/{operation_id}")
async def get_operation(operation_id: str):
    async with SessionFactory() as session:
        row = await session.get(Operation, operation_id)
        if row is None:
            raise HTTPException(status_code=404, detail="operation not processed yet")
        return {
            "operation_id": row.operation_id,
            "status": row.status,
            "points_delta": row.points_delta,
            "balance_after": row.balance_after,
            "reject_reason": row.reject_reason,
        }


def _operation_dict(row: Operation) -> dict:
    return {
        "operation_id": row.operation_id,
        "type": row.type,
        "store_id": row.store_id,
        "check_number": row.check_number,
        "amount": str(row.amount) if row.amount is not None else None,
        "points_delta": row.points_delta,
        "balance_after": row.balance_after,
        "status": row.status,
        "reject_reason": row.reject_reason,
        "occurred_at": row.occurred_at.isoformat(),
        "processed_at": row.processed_at.isoformat(),
    }


@app.get("/accounts/{customer_id}")
async def get_account(customer_id: str):
    async with SessionFactory() as session:
        account = await session.get(Account, customer_id)
        if account is None:
            raise HTTPException(status_code=404, detail="account not found")

        rows = (
            await session.scalars(
                select(Operation)
                .where(Operation.customer_id == customer_id)
                .order_by(Operation.processed_at.desc(), Operation.operation_id.desc())
                .limit(20)
            )
        ).all()

        return {
            "customer_id": account.customer_id,
            "balance": account.balance,
            "operations": [_operation_dict(r) for r in rows],
        }


@app.get("/health")
async def health(request: Request):
    try:
        async with SessionFactory() as session:
            await session.execute(text("SELECT 1"))
        conn = request.app.state.broker.get("connection")
        if conn is None or conn.is_closed:
            raise RuntimeError("rabbitmq connection is closed")
    except Exception:
        raise HTTPException(status_code=503, detail="unhealthy")
    return {"status": "ok"}