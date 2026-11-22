from datetime import datetime, timezone
from decimal import Decimal

from . import repository
from .domain import OperationCommand, evaluate


def parse_command(payload: dict) -> OperationCommand:
    amount_raw = payload.get("amount")
    points_raw = payload.get("points")
    return OperationCommand(
        operation_id=payload["operation_id"],
        type=payload["type"],
        customer_id=payload["customer_id"],
        store_id=payload["store_id"],
        check_number=payload["check_number"],
        amount=Decimal(str(amount_raw)) if amount_raw is not None else None,
        points=int(points_raw) if points_raw is not None else None,
        occurred_at=datetime.fromisoformat(payload["occurred_at"]),
    )


def event_from_row(row) -> dict:
    return {
        "operation_id": row.operation_id,
        "type": row.type,
        "customer_id": row.customer_id,
        "store_id": row.store_id,
        "status": row.status,
        "points_delta": row.points_delta,
        "balance_after": row.balance_after,
        "reject_reason": row.reject_reason,
        "processed_at": row.processed_at.astimezone(timezone.utc).isoformat(),
    }


async def handle_operation(session_factory, payload: dict) -> dict:
    """Обрабатывает операцию в одной транзакции и возвращает событие."""
    command = parse_command(payload)

    async with session_factory() as session:
        async with session.begin():
            existing = await repository.get_operation(session, command.operation_id)
            if existing is not None:
                return event_from_row(existing)

            account = await repository.get_or_create_account(session, command.customer_id)
            purchase = await repository.load_purchase_state(session, command)
            decision = evaluate(command, account.balance, purchase)
            account.balance = decision.balance_after

            row = await repository.save_operation(
                session, command, decision, datetime.now(timezone.utc)
            )
            return event_from_row(row)