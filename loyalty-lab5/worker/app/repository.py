from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .domain import STATUS_APPLIED, Decision, OperationCommand, PurchaseState
from .models import Account, Operation


async def get_operation(session: AsyncSession, operation_id: str) -> Optional[Operation]:
    return await session.get(Operation, operation_id)


async def get_or_create_account(session: AsyncSession, customer_id: str) -> Account:
    account = await session.get(Account, customer_id, with_for_update=True)
    if account is None:
        account = Account(customer_id=customer_id, balance=0)
        session.add(account)
        await session.flush()
    return account


async def load_purchase_state(session: AsyncSession, command: OperationCommand) -> Optional[PurchaseState]:
    if command.type not in ("purchase", "return"):
        return None

    purchase = await session.scalar(
        select(Operation)
        .where(
            Operation.type == "purchase",
            Operation.status == STATUS_APPLIED,
            Operation.check_number == command.check_number,
        )
        .limit(1)
    )
    if purchase is None:
        return None

    has_return = await session.scalar(
        select(Operation.operation_id)
        .where(
            Operation.type == "return",
            Operation.status == STATUS_APPLIED,
            Operation.check_number == command.check_number,
        )
        .limit(1)
    ) is not None

    return PurchaseState(
        customer_id=purchase.customer_id,
        points_accrued=purchase.points_delta,
        returned=has_return,
    )


async def save_operation(
    session: AsyncSession,
    command: OperationCommand,
    decision: Decision,
    processed_at: datetime,
) -> Operation:
    operation = Operation(
        operation_id=command.operation_id,
        type=command.type,
        customer_id=command.customer_id,
        store_id=command.store_id,
        check_number=command.check_number,
        amount=command.amount,
        points_delta=decision.points_delta,
        balance_after=decision.balance_after,
        status=decision.status,
        reject_reason=decision.reject_reason,
        occurred_at=command.occurred_at,
        processed_at=processed_at,
    )
    session.add(operation)
    await session.flush()
    return operation