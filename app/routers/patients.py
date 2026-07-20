from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional
from app.middleware.auth import get_current_user
from app.database import get_supabase
from app.models.patient import PatientCreate, PatientUpdate
from app.plans import check_limit, get_plan

router = APIRouter()


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


@router.get("")
async def list_patients(
    search: Optional[str] = Query(None),
    psychologist_id: Optional[str] = Query(None),
    active: Optional[bool] = Query(True),
    user=Depends(get_current_user),
):
    db = get_supabase()
    q = db.table("patients").select("*").eq("tenant_id", user["tenant_id"])

    if active is not None:
        q = q.eq("active", active)
    if psychologist_id:
        q = q.eq("psychologist_id", psychologist_id)
    if search:
        q = q.or_(f"full_name.ilike.%{search}%,phone.ilike.%{search}%")

    result = q.order("full_name").execute()
    return ok(result.data)


@router.get("/{patient_id}")
async def get_patient(patient_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    result = (
        db.table("patients")
        .select("*")
        .eq("id", patient_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Paciente não encontrado")

    # historico
    apts = (
        db.table("appointments")
        .select("*, payments(*)")
        .eq("patient_id", patient_id)
        .order("scheduled_at", desc=True)
        .execute()
    )

    patient = result.data
    patient["appointments"] = apts.data or []
    return ok(patient)


@router.post("")
async def create_patient(body: PatientCreate, user=Depends(get_current_user)):
    db = get_supabase()

    # Verifica limite de pacientes do plano
    plan_key = user.get("plan", "trial")
    current_count = (
        db.table("patients")
        .select("id", count="exact")
        .eq("tenant_id", user["tenant_id"])
        .eq("active", True)
        .execute()
        .count or 0
    )
    if not check_limit(plan_key, "max_patients", current_count):
        plan = get_plan(plan_key)
        raise HTTPException(
            403,
            f"Limite de {plan['max_patients']} pacientes atingido no plano {plan['name']}. "
            "Faça upgrade para continuar adicionando pacientes."
        )

    data = body.model_dump(exclude_none=True)
    data["tenant_id"] = user["tenant_id"]
    if not data.get("psychologist_id"):
        data["psychologist_id"] = user["psychologist_id"]
    if "birth_date" in data and data["birth_date"]:
        data["birth_date"] = str(data["birth_date"])

    result = db.table("patients").insert(data).execute()
    return ok(result.data[0], "Paciente criado com sucesso")


@router.put("/{patient_id}")
async def update_patient(patient_id: str, body: PatientUpdate, user=Depends(get_current_user)):
    db = get_supabase()
    # verifica ownership
    existing = (
        db.table("patients").select("id").eq("id", patient_id).eq("tenant_id", user["tenant_id"]).single().execute()
    )
    if not existing.data:
        raise HTTPException(404, "Paciente não encontrado")

    data = body.model_dump(exclude_none=True)
    if "birth_date" in data and data["birth_date"]:
        data["birth_date"] = str(data["birth_date"])

    result = db.table("patients").update(data).eq("id", patient_id).execute()
    return ok(result.data[0], "Paciente atualizado")


@router.delete("/{patient_id}")
async def delete_patient(patient_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    existing = (
        db.table("patients").select("id").eq("id", patient_id).eq("tenant_id", user["tenant_id"]).single().execute()
    )
    if not existing.data:
        raise HTTPException(404, "Paciente não encontrado")

    db.table("patients").update({"active": False}).eq("id", patient_id).execute()
    return ok(None, "Paciente desativado")
