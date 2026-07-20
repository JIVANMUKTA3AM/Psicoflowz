import httpx
from datetime import datetime
from config import get_settings
from app.database import get_supabase


def _format_phone(phone: str) -> str:
    """Converte telefone para formato chatId do WhatsApp."""
    digits = "".join(filter(str.isdigit, phone))
    if not digits.startswith("55"):
        digits = "55" + digits
    return f"{digits}@c.us"


async def _send(session: str, phone: str, text: str) -> dict:
    settings = get_settings()
    chat_id = _format_phone(phone)
    url = f"{settings.waha_base_url}/api/sendText"
    headers = {"X-Api-Key": settings.waha_api_key} if settings.waha_api_key else {}

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            url,
            json={"chatId": chat_id, "text": text, "session": session},
            headers=headers,
        )
        response.raise_for_status()
        return response.json()


def _save_message(
    tenant_id: str,
    patient_id: str,
    message_type: str,
    content: str,
    appointment_id: str = None,
    payment_id: str = None,
    waha_message_id: str = None,
    status: str = "sent",
):
    db = get_supabase()
    db.table("whatsapp_messages").insert({
        "tenant_id": tenant_id,
        "patient_id": patient_id,
        "appointment_id": appointment_id,
        "payment_id": payment_id,
        "direction": "outbound",
        "message_type": message_type,
        "content": content,
        "waha_message_id": waha_message_id,
        "status": status,
    }).execute()


async def send_appointment_confirmation(
    session: str, tenant_id: str, patient_id: str,
    phone: str, patient_name: str, psychologist_name: str,
    scheduled_at: datetime, duration: int, appointment_id: str = None
):
    date_str = scheduled_at.strftime("%d/%m/%Y às %H:%M")
    text = (
        f"✅ *Consulta confirmada!*\n\n"
        f"Olá, *{patient_name}*! Sua consulta foi agendada com sucesso.\n\n"
        f"👩‍⚕️ *Psicóloga:* {psychologist_name}\n"
        f"📅 *Data e hora:* {date_str}\n"
        f"⏱️ *Duração:* {duration} minutos\n\n"
        f"Em caso de cancelamento ou reagendamento, entre em contato com antecedência.\n\n"
        f"_PsicoFlowz_ 💙"
    )
    try:
        result = await _send(session, phone, text)
        waha_id = result.get("id")
        _save_message(tenant_id, patient_id, "confirmation", text, appointment_id, waha_message_id=waha_id)
        return {"success": True}
    except Exception as e:
        _save_message(tenant_id, patient_id, "confirmation", text, appointment_id, status="failed")
        return {"success": False, "error": str(e)}


async def send_appointment_reminder(
    session: str, tenant_id: str, patient_id: str,
    phone: str, patient_name: str, psychologist_name: str,
    scheduled_at: datetime, appointment_id: str = None
):
    date_str = scheduled_at.strftime("%d/%m/%Y às %H:%M")
    text = (
        f"⏰ *Lembrete de consulta*\n\n"
        f"Olá, *{patient_name}*! Passando para lembrar da sua consulta amanhã.\n\n"
        f"👩‍⚕️ *Psicóloga:* {psychologist_name}\n"
        f"📅 *Data e hora:* {date_str}\n\n"
        f"Qualquer dúvida, estamos à disposição!\n\n"
        f"_PsicoFlowz_ 💙"
    )
    try:
        result = await _send(session, phone, text)
        waha_id = result.get("id")
        _save_message(tenant_id, patient_id, "reminder", text, appointment_id, waha_message_id=waha_id)
        return {"success": True}
    except Exception as e:
        _save_message(tenant_id, patient_id, "reminder", text, appointment_id, status="failed")
        return {"success": False, "error": str(e)}


async def send_payment_link(
    session: str, tenant_id: str, patient_id: str,
    phone: str, patient_name: str, amount: float,
    payment_link: str, appointment_date: datetime,
    appointment_id: str = None, payment_id: str = None
):
    date_str = appointment_date.strftime("%d/%m/%Y")
    amount_str = f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    text = (
        f"💳 *Link de pagamento*\n\n"
        f"Olá, *{patient_name}*! Segue o link para pagamento da sua consulta.\n\n"
        f"📅 *Consulta:* {date_str}\n"
        f"💰 *Valor:* {amount_str}\n\n"
        f"👇 *Clique para pagar:*\n{payment_link}\n\n"
        f"O link aceita Pix e cartão de crédito/débito.\n"
        f"Válido por 24 horas.\n\n"
        f"_PsicoFlowz_ 💙"
    )
    try:
        result = await _send(session, phone, text)
        waha_id = result.get("id")
        _save_message(tenant_id, patient_id, "payment_link", text, appointment_id, payment_id, waha_id)
        return {"success": True}
    except Exception as e:
        _save_message(tenant_id, patient_id, "payment_link", text, appointment_id, payment_id, status="failed")
        return {"success": False, "error": str(e)}


async def send_appointment_cancellation(
    session: str, tenant_id: str, patient_id: str,
    phone: str, patient_name: str, psychologist_name: str,
    scheduled_at: datetime, reason: str = None, appointment_id: str = None
):
    date_str = scheduled_at.strftime("%d/%m/%Y às %H:%M")
    reason_text = f"\n\n📝 *Motivo:* {reason}" if reason else ""
    text = (
        f"❌ *Consulta cancelada*\n\n"
        f"Olá, *{patient_name}*. Informamos que sua consulta foi cancelada.{reason_text}\n\n"
        f"👩‍⚕️ *Psicóloga:* {psychologist_name}\n"
        f"📅 *Data e hora:* {date_str}\n\n"
        f"Entre em contato para reagendar quando quiser.\n\n"
        f"_PsicoFlowz_ 💙"
    )
    try:
        result = await _send(session, phone, text)
        waha_id = result.get("id")
        _save_message(tenant_id, patient_id, "cancellation", text, appointment_id, waha_message_id=waha_id)
        return {"success": True}
    except Exception as e:
        _save_message(tenant_id, patient_id, "cancellation", text, appointment_id, status="failed")
        return {"success": False, "error": str(e)}


async def send_custom_message(
    session: str, tenant_id: str, patient_id: str, phone: str, message: str
):
    try:
        result = await _send(session, phone, message)
        waha_id = result.get("id")
        _save_message(tenant_id, patient_id, "custom", message, waha_message_id=waha_id)
        return {"success": True}
    except Exception as e:
        _save_message(tenant_id, patient_id, "custom", message, status="failed")
        return {"success": False, "error": str(e)}


async def check_session_status(session: str) -> bool:
    settings = get_settings()
    url = f"{settings.waha_base_url}/api/sessions/{session}"
    headers = {"X-Api-Key": settings.waha_api_key} if settings.waha_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url, headers=headers)
            data = response.json()
            return data.get("status") == "WORKING"
    except Exception:
        return False
