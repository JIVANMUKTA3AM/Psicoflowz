from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional
from datetime import datetime, date
import pytz

from app.middleware.auth import get_current_user
from app.database import get_supabase
from app.models.appointment import AppointmentCreate, AppointmentUpdate
from app.services import whatsapp_service
from app.services.mercadopago_service import create_payment_preference

router = APIRouter()
TIMEZONE = pytz.timezone("America/Sao_Paulo")


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


def _get_tenant_waha(db, tenant_id: str) -> dict:
    result = db.table("tenants").select("waha_session, mp_access_token").eq("id", tenant_id).single().execute()
    return result.data or {}


@router.get("")
async def list_appointments(
    status: Optional[str] = Query(None),
    psychologist_id: Optional[str] = Query(None),
    patient_id: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    user=Depends(get_current_user),
):
    db = get_supabase()
    q = (
        db.table("appointments")
        .select("*, patients(full_name, phone), psychologists(full_name)")
        .eq("tenant_id", user["tenant_id"])
    )
    if status:
        q = q.eq("status", status)
    if psychologist_id:
        q = q.eq("psychologist_id", psychologist_id)
    if patient_id:
        q = q.eq("patient_id", patient_id)
    if start_date:
        q = q.gte("scheduled_at", start_date.isoformat())
    if end_date:
        q = q.lte("scheduled_at", f"{end_date}T23:59:59")

    result = q.order("scheduled_at", desc=True).execute()
    return ok(result.data)


@router.get("/today")
async def list_today(user=Depends(get_current_user)):
    db = get_supabase()
    now = datetime.now(TIMEZONE)
    today_start = now.replace(hour=0, minute=0, second=0).isoformat()
    today_end = now.replace(hour=23, minute=59, second=59).isoformat()

    result = (
        db.table("appointments")
        .select("*, patients(full_name, phone), psychologists(full_name)")
        .eq("tenant_id", user["tenant_id"])
        .gte("scheduled_at", today_start)
        .lte("scheduled_at", today_end)
        .order("scheduled_at")
        .execute()
    )
    return ok(result.data)


@router.get("/{appointment_id}")
async def get_appointment(appointment_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    result = (
        db.table("appointments")
        .select("*, patients(*), psychologists(full_name, crp), payments(*)")
        .eq("id", appointment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Consulta não encontrada")
    return ok(result.data)


@router.post("")
async def create_appointment(body: AppointmentCreate, user=Depends(get_current_user)):
    db = get_supabase()
    data = body.model_dump()
    data["tenant_id"] = user["tenant_id"]
    if not data.get("psychologist_id"):
        data["psychologist_id"] = user["psychologist_id"]
    data["scheduled_at"] = data["scheduled_at"].isoformat()

    result = db.table("appointments").insert(data).execute()
    appointment = result.data[0]

    # busca dados do paciente e psicólogo para enviar WA
    patient = db.table("patients").select("full_name, phone").eq("id", body.patient_id).single().execute().data
    psych = db.table("psychologists").select("full_name").eq("id", appointment["psychologist_id"]).single().execute().data
    tenant = _get_tenant_waha(db, user["tenant_id"])

    if tenant.get("waha_session") and patient:
        await whatsapp_service.send_appointment_confirmation(
            session=tenant["waha_session"],
            tenant_id=user["tenant_id"],
            patient_id=body.patient_id,
            phone=patient["phone"],
            patient_name=patient["full_name"],
            psychologist_name=psych.get("full_name", "") if psych else "",
            scheduled_at=body.scheduled_at,
            duration=body.duration_minutes,
            appointment_id=appointment["id"],
        )

    return ok(appointment, "Consulta criada com sucesso")


@router.put("/{appointment_id}")
async def update_appointment(appointment_id: str, body: AppointmentUpdate, user=Depends(get_current_user)):
    db = get_supabase()

    existing_r = (
        db.table("appointments")
        .select("*, patients(full_name, phone), psychologists(full_name)")
        .eq("id", appointment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not existing_r.data:
        raise HTTPException(404, "Consulta não encontrada")

    existing = existing_r.data
    tenant = _get_tenant_waha(db, user["tenant_id"])

    data = body.model_dump(exclude_none=True)
    if "scheduled_at" in data:
        data["scheduled_at"] = data["scheduled_at"].isoformat()

    result = db.table("appointments").update(data).eq("id", appointment_id).execute()
    updated = result.data[0]

    patient = existing.get("patients", {})
    psych = existing.get("psychologists", {})
    session = tenant.get("waha_session")

    new_status = body.status
    scheduled_at = datetime.fromisoformat(existing["scheduled_at"])

    # Cancelamento
    if new_status == "cancelled" and session and patient:
        await whatsapp_service.send_appointment_cancellation(
            session=session,
            tenant_id=user["tenant_id"],
            patient_id=existing["patient_id"],
            phone=patient["phone"],
            patient_name=patient["full_name"],
            psychologist_name=psych.get("full_name", ""),
            scheduled_at=scheduled_at,
            appointment_id=appointment_id,
        )

    # Consulta concluída → criar pagamento e enviar link
    if new_status == "completed" and session and patient:
        price = body.price or existing["price"]
        mp_token = tenant.get("mp_access_token")
        payment_link = None
        preference_id = None

        if mp_token:
            try:
                pref = await create_payment_preference(
                    access_token=mp_token,
                    amount=price,
                    patient_name=patient["full_name"],
                    patient_email="",
                    appointment_id=appointment_id,
                    tenant_id=user["tenant_id"],
                    description=f"Consulta psicológica — {scheduled_at.strftime('%d/%m/%Y')}",
                )
                payment_link = pref["payment_link"]
                preference_id = pref["preference_id"]
            except Exception as e:
                pass  # não bloqueia o fluxo

        pay_result = db.table("payments").insert({
            "tenant_id": user["tenant_id"],
            "appointment_id": appointment_id,
            "patient_id": existing["patient_id"],
            "amount": price,
            "status": "pending",
            "mp_preference_id": preference_id,
            "payment_link": payment_link,
        }).execute()

        if payment_link:
            await whatsapp_service.send_payment_link(
                session=session,
                tenant_id=user["tenant_id"],
                patient_id=existing["patient_id"],
                phone=patient["phone"],
                patient_name=patient["full_name"],
                amount=price,
                payment_link=payment_link,
                appointment_date=scheduled_at,
                appointment_id=appointment_id,
                payment_id=pay_result.data[0]["id"],
            )

    return ok(updated, "Consulta atualizada")


@router.delete("/{appointment_id}")
async def cancel_appointment(appointment_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    existing_r = (
        db.table("appointments")
        .select("*, patients(full_name, phone), psychologists(full_name)")
        .eq("id", appointment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not existing_r.data:
        raise HTTPException(404, "Consulta não encontrada")

    existing = existing_r.data
    tenant = _get_tenant_waha(db, user["tenant_id"])
    patient = existing.get("patients", {})
    psych = existing.get("psychologists", {})

    db.table("appointments").update({"status": "cancelled"}).eq("id", appointment_id).execute()

    if tenant.get("waha_session") and patient:
        await whatsapp_service.send_appointment_cancellation(
            session=tenant["waha_session"],
            tenant_id=user["tenant_id"],
            patient_id=existing["patient_id"],
            phone=patient["phone"],
            patient_name=patient["full_name"],
            psychologist_name=psych.get("full_name", ""),
            scheduled_at=datetime.fromisoformat(existing["scheduled_at"]),
            appointment_id=appointment_id,
        )

    return ok(None, "Consulta cancelada")
