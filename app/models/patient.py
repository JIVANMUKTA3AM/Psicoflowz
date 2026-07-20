from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import date, datetime
import uuid


class PatientCreate(BaseModel):
    full_name: str
    phone: str
    email: Optional[str] = None
    birth_date: Optional[date] = None
    cpf: Optional[str] = None
    notes: Optional[str] = None
    psychologist_id: Optional[str] = None  # se omitido, usa o do token


class PatientUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    birth_date: Optional[date] = None
    cpf: Optional[str] = None
    notes: Optional[str] = None
    active: Optional[bool] = None


class PatientResponse(BaseModel):
    id: str
    tenant_id: str
    psychologist_id: str
    full_name: str
    phone: str
    email: Optional[str]
    birth_date: Optional[date]
    cpf: Optional[str]
    notes: Optional[str]
    active: bool
    created_at: datetime
