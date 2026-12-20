from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Persona = Literal["gentle", "direct", "strict"]


class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    target_amount: float = Field(gt=0, le=1e13)
    current_amount: float = Field(default=0, ge=0, le=1e13)
    deadline: date | None = None
    note: str = Field(default="", max_length=1000)


class SavingsGoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    target_amount: float | None = Field(default=None, gt=0, le=1e13)
    current_amount: float | None = Field(default=None, ge=0, le=1e13)
    deadline: date | None = None
    note: str | None = Field(default=None, max_length=1000)


class SavingsGoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    target_amount: float
    current_amount: float
    remaining: float
    progress_percent: float
    monthly_required: float | None
    months_left: int | None
    deadline: date | None
    note: str
    created_at: datetime
    updated_at: datetime


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    severity: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class AlertListOut(BaseModel):
    items: list[AlertOut]
    total: int
    unread: int


class ReceiptItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    quantity: float
    unit: str
    unit_price: float
    total_price: float


class ReceiptItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1, gt=0, le=10000)
    unit: str = Field(default="", max_length=30)
    unit_price: float = Field(default=0, ge=0, le=1e13)
    total_price: float | None = Field(default=None, ge=0, le=1e13)


class ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    store_name: str
    purchase_date: date | None
    total_amount: float | None
    image_path: str
    raw_text: str
    ocr_engine: str
    status: str
    warnings: list[str]
    items: list[ReceiptItemOut]
    created_at: datetime
    updated_at: datetime


class ReceiptScanOut(BaseModel):
    receipt: ReceiptOut
    extracted: dict
    warnings: list[str]
    duplicate: bool
    ai_used: bool


class ReceiptConfirmIn(BaseModel):
    store_name: str = Field(min_length=1, max_length=200)
    purchase_date: date
    category_id: str
    total_amount: float = Field(gt=0, le=1e13)
    items: list[ReceiptItemInput] = Field(min_length=1)
    note: str = Field(default="", max_length=1000)


class ReceiptUpdateIn(BaseModel):
    store_name: str | None = Field(default=None, max_length=200)
    purchase_date: date | None = None
    total_amount: float | None = Field(default=None, gt=0, le=1e13)
    items: list[ReceiptItemInput] | None = None


class ChatMessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    sources: list = Field(default_factory=list)
    created_at: datetime


class AIActionOut(BaseModel):
    id: str
    conversation_id: str
    action_type: str
    payload: dict = Field(default_factory=dict)
    preview: str = ""
    status: str = "pending"
    question: str = ""
    result: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ChatReplyOut(BaseModel):
    conversation_id: str
    message: ChatMessageOut
    persona: str
    ai_available: bool
    fallback: bool = False
    intent: str | None = None
    action: AIActionOut | None = None


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageOut] = Field(default_factory=list)


class FoodProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="kg", max_length=30)
    category: str = Field(default="Khác", max_length=80)
    calories: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    carbs: float | None = Field(default=None, ge=0)
    description: str = Field(default="", max_length=2000)
    price: float | None = Field(default=None, ge=0, le=1e13)
    price_source: str = Field(default="Người dùng nhập", max_length=120)


class FoodProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    unit: str | None = Field(default=None, max_length=30)
    category: str | None = Field(default=None, max_length=80)
    calories: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    carbs: float | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=2000)


class FoodPriceCreate(BaseModel):
    price: float = Field(gt=0, le=1e13)
    source: str = Field(default="Người dùng nhập", max_length=120)
    source_url: str = Field(default="", max_length=500)
    is_estimated: bool = False


class FoodPriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    price: float
    source: str
    source_url: str
    is_estimated: bool
    updated_at: datetime


class FoodProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    unit: str
    category: str
    calories: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    description: str
    latest_price: float | None = None
    price_source: str | None = None
    price_is_estimated: bool = False
    price_updated_at: datetime | None = None


class RecipeIngredientIn(BaseModel):
    product_id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(gt=0, le=10000)
    unit: str = Field(default="", max_length=30)
    note: str = Field(default="", max_length=200)


class RecipeIngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str | None
    name: str
    quantity: float
    unit: str
    note: str
    unit_price: float | None = None
    line_cost: float | None = None
    price_is_estimated: bool = False
    price_source: str | None = None


class RecipeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    image_url: str = Field(default="", max_length=500)
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] = "lunch"
    cook_minutes: int = Field(default=20, ge=1, le=600)
    servings: int = Field(default=1, ge=1, le=50)
    instructions: list[str] = Field(default_factory=list)
    calories: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    carbs: float | None = Field(default=None, ge=0)
    tags: list[str] = Field(default_factory=list)
    ingredients: list[RecipeIngredientIn] = Field(default_factory=list)


class RecipeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    image_url: str | None = Field(default=None, max_length=500)
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] | None = None
    cook_minutes: int | None = Field(default=None, ge=1, le=600)
    servings: int | None = Field(default=None, ge=1, le=50)
    instructions: list[str] | None = None
    calories: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    carbs: float | None = Field(default=None, ge=0)
    tags: list[str] | None = None
    ingredients: list[RecipeIngredientIn] | None = None


class RecipeOut(BaseModel):
    id: str
    name: str
    description: str
    image_url: str
    meal_type: str
    cook_minutes: int
    servings: int
    instructions: list[str]
    calories: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    tags: list[str]
    ingredients: list[RecipeIngredientOut] = Field(default_factory=list)
    estimated_cost: float = 0
    cost_is_estimated: bool = True
    created_at: datetime
    updated_at: datetime


class MealPlanGenerateIn(BaseModel):
    start_date: date | None = None
    days: Literal[1, 3, 7] = 7
    people_count: int = Field(default=1, ge=1, le=30)
    daily_budget: float | None = Field(default=None, ge=0, le=1e13)
    total_budget: float | None = Field(default=None, ge=0, le=1e13)
    available_ingredients: list[str] = Field(default_factory=list)
    preferred_foods: list[str] = Field(default_factory=list)
    disliked_foods: list[str] = Field(default_factory=list)
    max_cook_minutes: int = Field(default=60, ge=1, le=600)
    goal: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=200)
    use_ai: bool = False  # AI chỉ gợi ý/điều chỉnh; backend vẫn kiểm tra ngân sách
    meal_types: list[Literal["breakfast", "lunch", "dinner"]] = Field(
        default_factory=lambda: ["breakfast", "lunch", "dinner"]
    )
    use_food_budget: bool = True  # nếu không truyền ngân sách → dùng ngân sách danh mục Ăn uống còn lại


class MealPlanItemOut(BaseModel):
    id: str
    day_date: date
    meal_type: str
    recipe_id: str | None
    custom_name: str
    name: str
    servings: int
    estimated_cost: float
    cost_is_estimated: bool
    cook_minutes: int | None
    image_url: str | None
    notes: str
    ingredients: list[dict] = Field(default_factory=list)


class MealPlanOut(BaseModel):
    id: str
    title: str
    start_date: date
    days: int
    people_count: int
    budget: float | None
    estimated_cost: float
    budget_remaining: float | None
    within_budget: bool
    status: str
    notes: str
    items: list[MealPlanItemOut]
    food_budget: dict | None = None
    budget_warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ShoppingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str | None
    name: str
    quantity: float
    unit: str
    estimated_price: float
    price_is_estimated: bool
    is_checked: bool
    note: str


class ShoppingListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    meal_plan_id: str | None
    title: str
    status: str
    estimated_total: float
    items: list[ShoppingItemOut]
    created_at: datetime
    updated_at: datetime


class ShoppingItemUpdate(BaseModel):
    quantity: float | None = Field(default=None, gt=0, le=10000)
    estimated_price: float | None = Field(default=None, ge=0, le=1e13)
    is_checked: bool | None = None
    note: str | None = Field(default=None, max_length=200)


class ShoppingItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1, gt=0, le=10000)
    unit: str = Field(default="", max_length=30)
    estimated_price: float = Field(default=0, ge=0, le=1e13)
    product_id: str | None = None
    note: str = Field(default="", max_length=200)
