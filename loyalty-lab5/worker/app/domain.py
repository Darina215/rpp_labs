from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_DOWN
from typing import Optional

PURCHASE = "purchase"
RETURN = "return"
REDEEM = "redeem"

STATUS_APPLIED = "applied"
STATUS_REJECTED = "rejected"

REJECT_DUPLICATE_PURCHASE = "duplicate_purchase"
REJECT_PURCHASE_NOT_FOUND = "purchase_not_found"
REJECT_CUSTOMER_MISMATCH = "customer_mismatch"
REJECT_ALREADY_RETURNED = "already_returned"
REJECT_LIMIT_EXCEEDED = "limit_exceeded"
REJECT_INSUFFICIENT_BALANCE = "insufficient_balance"

PURCHASE_RATE = Decimal("0.05")
REDEEM_LIMIT_RATE = Decimal("0.30")


@dataclass(frozen=True)
class OperationCommand:
    operation_id: str
    type: str
    customer_id: str
    store_id: str
    check_number: str
    amount: Optional[Decimal]
    points: Optional[int]
    occurred_at: datetime          # ← добавлено


@dataclass(frozen=True)
class PurchaseState:
    customer_id: str
    points_accrued: int
    returned: bool


@dataclass(frozen=True)
class Decision:
    status: str
    points_delta: int
    balance_after: int
    reject_reason: Optional[str]


def _reject(reason: str, balance: int) -> Decision:
    return Decision(STATUS_REJECTED, 0, balance, reason)


def _apply(delta: int, balance: int) -> Decision:
    return Decision(STATUS_APPLIED, delta, balance + delta, None)


def evaluate(command: OperationCommand, balance: int, purchase: Optional[PurchaseState]) -> Decision:
    """Возвращает решение по операции. Порядок причин отказа — по таблице 3."""
    if command.type == PURCHASE:
        if purchase is not None:
            return _reject(REJECT_DUPLICATE_PURCHASE, balance)
        accrued = int((command.amount * PURCHASE_RATE).to_integral_value(rounding=ROUND_DOWN))
        return _apply(accrued, balance)

    if command.type == RETURN:
        if purchase is None:
            return _reject(REJECT_PURCHASE_NOT_FOUND, balance)
        if purchase.customer_id != command.customer_id:
            return _reject(REJECT_CUSTOMER_MISMATCH, balance)
        if purchase.returned:
            return _reject(REJECT_ALREADY_RETURNED, balance)
        return _apply(-purchase.points_accrued, balance)

    if command.type == REDEEM:
        limit = command.amount * REDEEM_LIMIT_RATE
        if Decimal(command.points) > limit:
            return _reject(REJECT_LIMIT_EXCEEDED, balance)
        if command.points > balance:
            return _reject(REJECT_INSUFFICIENT_BALANCE, balance)
        return _apply(-command.points, balance)

    raise ValueError(f"unknown operation type: {command.type}")