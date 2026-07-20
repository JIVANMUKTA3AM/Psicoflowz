from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import pytz

from app.middleware.auth import get_current_user
from app.database import get_supabase
from app.plans import check_limit, get_plan, PLANS

router = APIRouter()
TIMEZONE = pytz.timezone("America/Sao_Paulo")


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    crp: Optional[str] = None
    specialty: Optional[str] = None
    session_duration_minutes: Optional[int] = None
    session_price: Optional[float] = None


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    waha_session: Optional[str] = None
    mp_access_token: Optional[str] = None
    mp_public_key: Optional[str] = None


@router.get("")
async def list_psychologists(user=Depends(get_current_user)):
    db = get_supabase()
    tenant_id = user["tenant_id"]

    result = (
        db.table("psychologists")
        .select("*")
        .eq("tenant_id", tenant_id)
        .order("full_name")
        .execute()
    )
    psychologists = result.data or []

    now = datetime.now(TIMEZONE)
    month_start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()

    enriched = []
    for p in psychologists:
        apts = (
            db.table("appointments")
            .select("id, status")
            .eq("tenant_id", tenant_id)
            .eq("psychologist_id", p["id"])
            .gte("scheduled_at", month_start)
            .execute()
            .data or []
        )
        apt_ids = [a["id"] for a in apts]
        monthly_revenue = 0.0
        if apt_ids:
            pays = (
                db.table("payments")
                .select("amount")
                .eq("tenant_id", tenant_id)
                .eq("status", "approved")
                .in_("appointment_id", apt_ids)
                .execute()
                .data or []
            )
            monthly_revenue = sum(pay["amount"] for pay in pays)

        enriched.append({
            **p,
            "monthly_appts": len(apts),
            "monthly_revenue": monthly_revenue,
        })

    return ok(enriched)


@router.put("/profile")
async def update_profile(body: ProfileUpdate, user=Depends(get_current_user)):
    db = get_supabase()
    psychologist_id = user.get("psychologist_id")
    if not psychologist_id:
        raise HTTPException(404, "Perfil de psicólogo não encontrado")

    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(400, "Nenhum campo para atualizar")

    result = (
        db.table("psychologists")
        .update(data)
        .eq("id", psychologist_id)
        .eq("tenant_id", user["tenant_id"])
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Psicólogo não encontrado")

    return ok(result.data[0], "Perfil atualizado com sucesso")


@router.put("/tenant")
async def update_tenant(body: TenantUpdate, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Apenas administradores podem editar dados da clínica")

    db = get_supabase()
    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(400, "Nenhum campo para atualizar")

    result = (
        db.table("tenants")
        .update(data)
        .eq("id", user["tenant_id"])
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Clínica não encontrada")

    return ok(result.data[0], "Clínica atualizada com sucesso")


@router.put("/{psychologist_id}")
async def update_psychologist(psychologist_id: str, body: ProfileUpdate, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Apenas administradores podem editar outras psicólogas")

    db = get_supabase()
    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(400, "Nenhum campo para atualizar")

    result = (
        db.table("psychologists")
        .update(data)
        .eq("id", psychologist_id)
        .eq("tenant_id", user["tenant_id"])
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Psicólogo não encontrado")

    return ok(result.data[0], "Psicólogo atualizado com sucesso")


@router.get("/plan/info")
async def get_plan_info(user=Depends(get_current_user)):
    db = get_supabase()
    tenant_id = user["tenant_id"]
    plan_key = user.get("plan", "trial")
    plan = get_plan(plan_key)

    # Contagens atuais
    patient_count = (
        db.table("patients").select("id", count="exact")
        .eq("tenant_id", tenant_id).eq("active", True).execute().count or 0
    )
    psychologist_count = (
        db.table("psychologists").select("id", count="exact")
        .eq("tenant_id", tenant_id).eq("active", True).execute().count or 0
    )
    from datetime import datetime
    import pytz
    now = datetime.now(pytz.timezone("America/Sao_Paulo"))
    month_start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()
    appt_count = (
        db.table("appointments").select("id", count="exact")
        .eq("tenant_id", tenant_id).gte("scheduled_at", month_start).execute().count or 0
    )

    return ok({
        "current_plan": plan_key,
        "plan": plan,
        "all_plans": PLANS,
        "usage": {
            "patients": patient_count,
            "psychologists": psychologist_count,
            "appointments_this_month": appt_count,
        },
    })


@router.patch("/{psychologist_id}/toggle-active")
async def toggle_active(psychologist_id: str, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Apenas administradores podem ativar/desativar psicólogas")

    db = get_supabase()
    current = (
        db.table("psychologists")
        .select("active")
        .eq("id", psychologist_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not current.data:
        raise HTTPException(404, "Psicólogo não encontrado")

    new_active = not current.data["active"]
    result = (
        db.table("psychologists")
        .update({"active": new_active})
        .eq("id", psychologist_id)
        .execute()
    )
    return ok(result.data[0], "Status atualizado")
