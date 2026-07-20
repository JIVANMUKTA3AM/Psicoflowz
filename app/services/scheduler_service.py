from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime, timedelta
import pytz
import logging

from app.database import get_supabase
from app.services import whatsapp_service

logger = logging.getLogger(__name__)
TIMEZONE = pytz.timezone("America/Sao_Paulo")


async def send_appointment_reminders():
    """Roda a cada hora — envia lembretes 24h antes da consulta."""
    logger.info("[Scheduler] Verificando lembretes de consulta...")
    db = get_supabase()

    now = datetime.now(TIMEZONE)
    window_start = now + timedelta(hours=23)
    window_end = now + timedelta(hours=25)

    result = (
        db.table("appointments")
        .select("*, patients(full_name, phone, tenant_id), psychologists(full_name), tenants(waha_session)")
        .in_("status", ["scheduled", "confirmed"])
        .eq("reminder_sent", False)
        .gte("scheduled_at", window_start.isoformat())
        .lte("scheduled_at", window_end.isoformat())
        .execute()
    )

    appointments = result.data or []
    logger.info(f"[Scheduler] {len(appointments)} lembretes para enviar")

    for apt in appointments:
        try:
            patient = apt.get("patients", {})
            psychologist = apt.get("psychologists", {})
            tenant = apt.get("tenants", {})
            session = tenant.get("waha_session")

            if not session or not patient.get("phone"):
                continue

            scheduled_at = datetime.fromisoformat(apt["scheduled_at"])

            await whatsapp_service.send_appointment_reminder(
                session=session,
                tenant_id=apt["tenant_id"],
                patient_id=apt["patient_id"],
                phone=patient["phone"],
                patient_name=patient["full_name"],
                psychologist_name=psychologist.get("full_name", ""),
                scheduled_at=scheduled_at,
                appointment_id=apt["id"],
            )

            db.table("appointments").update({"reminder_sent": True}).eq("id", apt["id"]).execute()
            logger.info(f"[Scheduler] Lembrete enviado: {apt['id']}")
        except Exception as e:
            logger.error(f"[Scheduler] Erro no lembrete {apt.get('id')}: {e}")


async def check_pending_payments():
    """Roda a cada 6h — reenvia link de pagamento para pendentes."""
    logger.info("[Scheduler] Verificando pagamentos pendentes...")
    db = get_supabase()

    cutoff = (datetime.now(TIMEZONE) - timedelta(hours=2)).isoformat()

    result = (
        db.table("payments")
        .select("*, patients(full_name, phone), appointments(scheduled_at), tenants(waha_session, mp_access_token)")
        .eq("status", "pending")
        .lt("reminder_count", 2)
        .lt("created_at", cutoff)
        .execute()
    )

    payments = result.data or []
    logger.info(f"[Scheduler] {len(payments)} pagamentos pendentes")

    for pay in payments:
        try:
            patient = pay.get("patients", {})
            appointment = pay.get("appointments", {})
            tenant = pay.get("tenants", {})
            session = tenant.get("waha_session")

            if not session or not patient.get("phone") or not pay.get("payment_link"):
                continue

            scheduled_at = datetime.fromisoformat(appointment["scheduled_at"])

            await whatsapp_service.send_payment_link(
                session=session,
                tenant_id=pay["tenant_id"],
                patient_id=pay["patient_id"],
                phone=patient["phone"],
                patient_name=patient["full_name"],
                amount=pay["amount"],
                payment_link=pay["payment_link"],
                appointment_date=scheduled_at,
                appointment_id=pay["appointment_id"],
                payment_id=pay["id"],
            )

            db.table("payments").update(
                {"reminder_count": pay["reminder_count"] + 1}
            ).eq("id", pay["id"]).execute()

        except Exception as e:
            logger.error(f"[Scheduler] Erro no reenvio de pagamento {pay.get('id')}: {e}")


async def mark_no_shows():
    """Roda diariamente às 23h — marca no-show consultas não realizadas."""
    logger.info("[Scheduler] Marcando no-shows...")
    db = get_supabase()

    today_end = datetime.now(TIMEZONE).replace(hour=23, minute=59, second=59).isoformat()
    today_start = datetime.now(TIMEZONE).replace(hour=0, minute=0, second=0).isoformat()

    result = (
        db.table("appointments")
        .select("id")
        .in_("status", ["scheduled", "confirmed"])
        .gte("scheduled_at", today_start)
        .lte("scheduled_at", today_end)
        .execute()
    )

    ids = [r["id"] for r in (result.data or [])]
    if ids:
        db.table("appointments").update({"status": "no_show"}).in_("id", ids).execute()
        logger.info(f"[Scheduler] {len(ids)} consultas marcadas como no_show")


async def cleanup_expired_preferences():
    """Roda diariamente — cancela payments pendentes com mais de 24h."""
    logger.info("[Scheduler] Limpando preferências expiradas...")
    db = get_supabase()

    cutoff = (datetime.now(TIMEZONE) - timedelta(hours=24)).isoformat()

    db.table("payments").update({"status": "cancelled"}).eq("status", "pending").lt(
        "created_at", cutoff
    ).execute()
    logger.info("[Scheduler] Limpeza concluída")


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=TIMEZONE)

    scheduler.add_job(send_appointment_reminders, IntervalTrigger(hours=1), id="reminders")
    scheduler.add_job(check_pending_payments, IntervalTrigger(hours=6), id="pending_payments")
    scheduler.add_job(mark_no_shows, CronTrigger(hour=23, minute=0), id="no_shows")
    scheduler.add_job(cleanup_expired_preferences, CronTrigger(hour=2, minute=0), id="cleanup")

    return scheduler
