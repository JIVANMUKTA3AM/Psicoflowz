from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class PaymentCreate(BaseModel):
    appointment_id: str
    patient_id: str
    amount: float


class PaymentResponse(BaseModel):
    id: str
    tenant_id: str
    appointment_id: str
    patient_id: str
    mp_preference_id: Optional[str]
    mp_payment_id: Optional[str]
    amount: float
    status: str
    payment_method: Optional[str]
    payment_link: Optional[str]
    reminder_count: int
    paid_at: Optional[datetime]
    created_at: datetime
