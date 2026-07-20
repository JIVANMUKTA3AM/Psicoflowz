from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional
from app.middleware.auth import get_current_user
from app.database import get_supabase
from app.services.mercadopago_service import get_payment_status, refund_payment

router = APIRouter()


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


@router.get("")
async def list_payments(
    status: Optional[str] = Query(None),
    patient_id: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    limit: Optional[int] = Query(None),
    user=Depends(get_current_user),
):
    db = get_supabase()
    q = (
        db.table("payments")
        .select("*, patients(full_name, phone), appointments(scheduled_at, psychologist_id)")
        .eq("tenant_id", user["tenant_id"])
    )
    if status:
        q = q.eq("status", status)
    if patient_id:
        q = q.eq("patient_id", patient_id)
    if start_date:
        q = q.gte("created_at", start_date)
    if end_date:
        q = q.lte("created_at", f"{end_date}T23:59:59")
    if limit:
        q = q.limit(limit)

    result = q.order("created_at", desc=True).execute()
    return ok(result.data)


@router.get("/{payment_id}")
async def get_payment(payment_id: str, user=Depends(get_current_user)):
    db = get_supabase()
    result = (
        db.table("payments")
        .select("*, patients(*), appointments(*)")
        .eq("id", payment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Pagamento não encontrado")
    return ok(result.data)


@router.post("/{payment_id}/sync")
async def sync_payment_status(payment_id: str, user=Depends(get_current_user)):
    """Consulta status atualizado no Mercado Pago."""
    db = get_supabase()
    pay_r = (
        db.table("payments")
        .select("mp_payment_id")
        .eq("id", payment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not pay_r.data or not pay_r.data.get("mp_payment_id"):
        raise HTTPException(404, "Pagamento ou ID do MP não encontrado")

    tenant_r = db.table("tenants").select("mp_access_token").eq("id", user["tenant_id"]).single().execute()
    mp_token = tenant_r.data.get("mp_access_token") if tenant_r.data else None

    if not mp_token:
        raise HTTPException(400, "Token do Mercado Pago não configurado")

    status_data = await get_payment_status(mp_token, pay_r.data["mp_payment_id"])

    update = {"status": status_data["status"]}
    if status_data.get("paid_at"):
        update["paid_at"] = status_data["paid_at"]
    if status_data.get("payment_method"):
        update["payment_method"] = status_data["payment_method"]

    db.table("payments").update(update).eq("id", payment_id).execute()
    return ok(status_data, "Status sincronizado")


@router.post("/{payment_id}/refund")
async def refund(payment_id: str, amount: Optional[float] = None, user=Depends(get_current_user)):
    db = get_supabase()
    pay_r = (
        db.table("payments")
        .select("mp_payment_id, status")
        .eq("id", payment_id)
        .eq("tenant_id", user["tenant_id"])
        .single()
        .execute()
    )
    if not pay_r.data:
        raise HTTPException(404, "Pagamento não encontrado")
    if pay_r.data["status"] != "approved":
        raise HTTPException(400, "Apenas pagamentos aprovados podem ser reembolsados")

    tenant_r = db.table("tenants").select("mp_access_token").eq("id", user["tenant_id"]).single().execute()
    mp_token = tenant_r.data.get("mp_access_token") if tenant_r.data else None

    result = await refund_payment(mp_token, pay_r.data["mp_payment_id"], amount)
    db.table("payments").update({"status": "refunded"}).eq("id", payment_id).execute()
    return ok(result, "Reembolso realizado")
