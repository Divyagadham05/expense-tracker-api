import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class ExpenseCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    amount: float = Field(..., gt=0)          # must be greater than 0
    category: str = Field(..., min_length=1, max_length=50)
    date: datetime.date
    note: Optional[str] = None


class ExpensePatch(BaseModel):                # for PATCH: every field optional
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    amount: Optional[float] = Field(None, gt=0)
    category: Optional[str] = Field(None, min_length=1, max_length=50)
    date: Optional[datetime.date] = None
    note: Optional[str] = None


class ExpenseOut(ExpenseCreate):              # what the API returns
    id: int
    model_config = ConfigDict(from_attributes=True)