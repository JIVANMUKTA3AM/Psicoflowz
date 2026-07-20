from fastapi import APIRouter, Request, HTTPException
from app.database import get_supabase
from app.services.mercadopago_service import get_payment_status, process_webhook
from config import get_settings
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/mercadopago")
async def mercadopago_webhook(request: Request):
    data = await request.json()
    logger.info(f"[Webhook MP] Recebido: {data}")

    settings = get_settings()
    parsed = process_webhook(data, settings.mp_webhook_secret)

    if parsed["topic"] != "payment" or not parsed["payment_id"]:
        return {"status": "ignored"}

    mp_payment_id = parsed["payment_id"]
    db = get_supabase()

    # encontra o payment pelo mp_payment_id ou pela external_reference
    external_ref = data.get("data", {}).get("external_reference") or ""
    payment_r = db.table("payments").select("*, tenants(mp_access_token)").eq("mp_payment_id", mp_payment_id).maybe_single().execute()

    # se não achou pelo mp_payment_id, tenta pela preference (webhook pode chegar antes de salvar o payment_id)
    if not payment_r.data and external_ref:
        parts = external_ref.split(":")
        if len(parts) == 2:
            tenant_id, appointment_id = parts
            payment_r = (
                db.table("payments")
                .select("*, tenants(mp_access_token)")
                .eq("appointment_id", appointment_id)
                .eq("tenant_id", tenant_id)
                .eq("status", "pending")
                .maybe_single()
                .execute()
            )

    if not payment_r.data:
        logger.warning(f"[Webhook MP] Payment não encontrado para mp_payment_id={mp_payment_id}")
        return {"status": "not_found"}

    payment = payment_r.data
    mp_token = payment.get("tenants", {}).get("mp_access_token")

    try:
        status_data = await get_payment_status(mp_token, mp_payment_id)
        update = {
            "status": status_data["status"],
            "mp_payment_id": mp_payment_id,
        }
        if status_data.get("paid_at"):
            update["paid_at"] = status_data["paid_at"]
        if status_data.get("payment_method"):
            update["payment_method"] = status_data["payment_method"]

        db.table("payments").update(update).eq("id", payment["id"]).execute()
        logger.info(f"[Webhook MP] Payment {payment['id']} atualizado para {status_data['status']}")
    except Exception as e:
        logger.error(f"[Webhook MP] Erro ao processar: {e}")

    return {"status": "ok"}


@router.post("/waha")
async def waha_webhook(request: Request):
    """Recebe eventos do WAHA (status de entrega de mensagens etc.)"""
    data = await request.json()
    logger.info(f"[Webhook WAHA] Recebido: {data}")

    event = data.get("event")
    if event in ["message.ack", "message"]:
        waha_id = data.get("id") or data.get("payload", {}).get("id")
        ack = data.get("ack") or data.get("payload", {}).get("ack")
        status_map = {1: "sent", 2: "delivered", 3: "read"}
        status = status_map.get(ack)

        if waha_id and status:
            db = get_supabase()
            db.table("whatsapp_messages").update({"status": status}).eq("waha_message_id", waha_id).execute()

    return {"status": "ok"}
