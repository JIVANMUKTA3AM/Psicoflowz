from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.middleware.auth import get_current_user
from app.database import get_supabase
from app.services import whatsapp_service

router = APIRouter()


class CustomMessageBody(BaseModel):
    patient_id: str
    message: str


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


@router.get("/status")
async def wha_status(user=Depends(get_current_user)):
    db = get_supabase()
    tenant_r = db.table("tenants").select("waha_session").eq("id", user["tenant_id"]).single().execute()
    session = tenant_r.data.get("waha_session") if tenant_r.data else None

    if not session:
        raise HTTPException(400, "Sessão WAHA não configurada")

    active = await whatsapp_service.check_session_status(session)
    return ok({"session": session, "active": active})


@router.post("/send")
async def send_custom(body: CustomMessageBody, user=Depends(get_current_user)):
    db = get_supabase()
    patient_r = (
        db.table("patients")
        .select("full_name, phone")
        .eq("id", body.patient_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not patient_r.data:
        raise HTTPException(404, "Paciente não encontrado")

    tenant_r = db.table("tenants").select("waha_session").eq("id", user["tenant_id"]).single().execute()
    session = tenant_r.data.get("waha_session") if tenant_r.data else None
    if not session:
        raise HTTPException(400, "Sessão WAHA não configurada")

    result = await whatsapp_service.send_custom_message(
        session=session,
        tenant_id=user["tenant_id"],
        patient_id=body.patient_id,
        phone=patient_r.data["phone"],
        message=body.message,
    )
    return ok(result)


@router.get("/messages/{patient_id}")
async def get_messages(patient_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    result = (
        db.table("whatsapp_messages")
        .select("*")
        .eq("patient_id", patient_id)
        .eq("tenant_id", user["tenant_id"])
        .order("sent_at")
        .execute()
    )
    return ok(result.data)


@router.get("/history/{patient_id}")
async def get_history(patient_id: str, user=Depends(get_current_user)):
    return await get_messages(patient_id, user)
