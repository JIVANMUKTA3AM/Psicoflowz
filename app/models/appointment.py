from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class AppointmentCreate(BaseModel):
    patient_id: str
    psychologist_id: Optional[str] = None
    scheduled_at: datetime
    duration_minutes: int = 50
    price: float
    session_notes: Optional[str] = None


class AppointmentUpdate(BaseModel):
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    status: Optional[str] = None
    session_notes: Optional[str] = None
    price: Optional[float] = None


class AppointmentResponse(BaseModel):
    id: str
    tenant_id: str
    psychologist_id: str
    patient_id: str
    scheduled_at: datetime
    duration_minutes: int
    status: str
    session_notes: Optional[str]
    price: float
    reminder_sent: bool
    created_at: datetime
