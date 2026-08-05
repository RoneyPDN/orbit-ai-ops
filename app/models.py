from pydantic import BaseModel, Field


class CustomerIn(BaseModel):
    name: str = Field(min_length=2)
    email: str
    segment: str = "SMB"


class OpportunityIn(BaseModel):
    customer_id: int
    title: str
    value: float = Field(ge=0)
    stage: str = "qualification"
    probability: float = Field(ge=0, le=1)


class ProductIn(BaseModel):
    sku: str
    name: str
    price: float = Field(ge=0)
    stock: int = Field(ge=0)


class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class OrderIn(BaseModel):
    customer_id: int
    items: list[OrderItemIn] = Field(min_length=1)


class AIRequest(BaseModel):
    question: str = Field(min_length=3)
    force_failure: bool = False
    provider: str = Field(default="deterministic", pattern="^(deterministic|local_llm)$")


class FeedbackIn(BaseModel):
    run_id: str
    rating: int = Field(ge=1, le=5)
    comment: str | None = None


class LoginIn(BaseModel):
    email: str
    password: str


class ContactIn(BaseModel):
    customer_id: int
    name: str = Field(min_length=2)
    email: str | None = None
    phone: str | None = None
    title: str | None = None


class InteractionIn(BaseModel):
    customer_id: int
    contact_id: int | None = None
    channel: str = Field(pattern="^(email|phone|meeting|chat)$")
    summary: str = Field(min_length=3)


class NoteIn(BaseModel):
    customer_id: int
    body: str = Field(min_length=2)


class FollowupIn(BaseModel):
    customer_id: int
    title: str = Field(min_length=2)
    due_date: str
    status: str = Field(default="open", pattern="^(open|done|cancelled)$")


class SupplierIn(BaseModel):
    name: str = Field(min_length=2)
    tax_id: str | None = None
    email: str | None = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class PurchaseItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    unit_cost: float = Field(ge=0)


class PurchaseIn(BaseModel):
    supplier_id: int
    due_date: str
    items: list[PurchaseItemIn] = Field(min_length=1)


class PayableIn(BaseModel):
    supplier_id: int | None = None
    description: str = Field(min_length=2)
    amount: float = Field(ge=0)
    due_date: str
    status: str = Field(default="open", pattern="^(open|paid|overdue|cancelled)$")


class ReceivableIn(BaseModel):
    customer_id: int | None = None
    description: str = Field(min_length=2)
    amount: float = Field(ge=0)
    due_date: str
    status: str = Field(default="open", pattern="^(open|received|overdue|cancelled)$")


class KnowledgeDocumentIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str | None = Field(default=None, max_length=500_000)
    file_path: str | None = None
    access_role: str = Field(default="all", pattern="^(all|admin|operations)$")
