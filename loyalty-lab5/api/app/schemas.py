from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class OperationIn(BaseModel):
    operation_id: str = Field(min_length=1)
    type: Literal["purchase", "return", "redeem"]
    customer_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    check_number: str = Field(min_length=1)
    amount: Optional[Decimal] = None
    points: Optional[int] = None
    occurred_at: datetime

    @model_validator(mode="after")
    def validate_by_type(self):
        if self.type == "purchase":
            if self.amount is None or self.amount <= 0:
                raise ValueError("amount is required and must be positive for purchase")
            if self.points is not None:
                raise ValueError("points is not allowed for purchase")
        elif self.type == "return":
            if self.amount is not None:
                raise ValueError("amount is not allowed for return")
            if self.points is not None:
                raise ValueError("points is not allowed for return")
        elif self.type == "redeem":
            if self.amount is None or self.amount <= 0:
                raise ValueError("amount is required and must be positive for redeem")
            if self.points is None or self.points <= 0:
                raise ValueError("points is required and must be positive for redeem")
        return self