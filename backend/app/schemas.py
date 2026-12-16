"""Pydantic request/response models (the API contract)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
HEX_COLOR = r"^#[0-9a-fA-F]{6}$"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth / users ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    currency: str = Field("INR", min_length=3, max_length=3)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: str
    name: str
    currency: str
    locale: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    currency: str | None = Field(None, min_length=3, max_length=3)
    locale: str | None = Field(None, min_length=2, max_length=20)

    @field_validator("currency")
    @classmethod
    def upper(cls, v: str | None) -> str | None:
        return v.upper() if v else v


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------- accounts ----------
AccountType = Literal["bank", "credit_card", "cash", "wallet"]


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: AccountType = "bank"


class AccountOut(ORM):
    id: int
    name: str
    type: str


# ---------- categories & rules ----------
CategoryKind = Literal["expense", "income", "transfer"]


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: CategoryKind = "expense"
    color: str = Field("#6b8fb5", pattern=HEX_COLOR)
    icon: str = Field("tag", max_length=40)


class CategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    kind: CategoryKind | None = None
    color: str | None = Field(None, pattern=HEX_COLOR)
    icon: str | None = Field(None, max_length=40)


class CategoryOut(ORM):
    id: int
    name: str
    kind: str
    color: str
    icon: str


class RuleIn(BaseModel):
    pattern: str = Field(min_length=1, max_length=200)
    match_type: Literal["contains", "starts_with", "regex"] = "contains"
    category_id: int
    priority: int = Field(100, ge=0, le=10000)
    apply_to_existing: bool = True


class RuleOut(ORM):
    id: int
    pattern: str
    match_type: str
    priority: int
    category: CategoryOut


# ---------- transactions ----------
class TransactionOut(ORM):
    id: int
    transaction_date: date
    description: str
    merchant: str
    amount: float
    notes: str | None
    categorized_by: str
    is_duplicate_candidate: bool
    excluded: bool
    category: CategoryOut | None
    account: AccountOut | None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


class TransactionIn(BaseModel):
    transaction_date: date
    description: str = Field(min_length=1, max_length=500)
    amount: float = Field(description="Positive = expense, negative = income")
    category_id: int | None = None
    account_id: int | None = None
    notes: str | None = Field(None, max_length=2000)

    @field_validator("amount")
    @classmethod
    def non_zero(cls, v: float) -> float:
        if v == 0:
            raise ValueError("amount must not be zero")
        return v


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    clear_category: bool = False
    merchant: str | None = Field(None, min_length=1, max_length=200)
    notes: str | None = Field(None, max_length=2000)
    excluded: bool | None = None
    is_duplicate_candidate: bool | None = None


class BulkCategorize(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)
    category_id: int | None


# ---------- imports ----------
class ColumnMapping(BaseModel):
    date: str | None = None
    description: str | None = None
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    account: str | None = None


class ImportPreview(BaseModel):
    columns: list[str]
    detected: ColumnMapping
    sample_rows: list[dict[str, str]]
    row_count: int


class ImportResult(BaseModel):
    batch_id: int | None
    filename: str
    rows_seen: int
    imported: int
    duplicates: int
    zero_amount: int
    invalid_rows: int
    errors: list[dict]


class ImportBatchOut(ORM):
    id: int
    filename: str
    rows_seen: int
    imported: int
    duplicates: int
    invalid: int
    created_at: datetime


# ---------- budgets ----------
class BudgetIn(BaseModel):
    month: str = Field(pattern=MONTH_PATTERN)
    category_id: int
    limit_amount: float = Field(gt=0)


class BudgetOut(ORM):
    id: int
    month: str
    limit_amount: float
    category: CategoryOut


class BudgetCopy(BaseModel):
    from_month: str = Field(pattern=MONTH_PATTERN)
    to_month: str = Field(pattern=MONTH_PATTERN)


# ---------- subscriptions ----------
class SubscriptionOut(ORM):
    id: int
    merchant: str
    typical_amount: float
    cadence: str
    last_charge: date
    next_expected: date
    occurrence_count: int
    status: str


class SubscriptionUpdate(BaseModel):
    status: Literal["active", "inactive", "dismissed"]


# ---------- goals ----------
class GoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    target_amount: float = Field(gt=0)
    saved_amount: float = Field(0, ge=0)
    target_date: date | None = None
    color: str = Field("#3f8f5f", pattern=HEX_COLOR)


class GoalUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    target_amount: float | None = Field(None, gt=0)
    saved_amount: float | None = Field(None, ge=0)
    target_date: date | None = None
    color: str | None = Field(None, pattern=HEX_COLOR)


class GoalContribution(BaseModel):
    amount: float = Field(description="Positive to add savings, negative to withdraw")


class GoalOut(ORM):
    id: int
    name: str
    target_amount: float
    saved_amount: float
    target_date: date | None
    color: str
    created_at: datetime


# ---------- AI ----------
class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class AskOut(BaseModel):
    answer: str


class AICategorizeOut(BaseModel):
    reviewed: int
    categorized: int
    rules_created: int
