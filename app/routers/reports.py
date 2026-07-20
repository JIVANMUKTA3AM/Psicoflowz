from fastapi import APIRouter, Depends, Query
from typing import Optional
from datetime import date
from app.middleware.auth import get_current_user
from app.database import get_supabase

router = APIRouter()


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


@router.get("/financial/summary")
async def financial_summary(
    month: Optional[str] = Query(None, description="Formato YYYY-MM"),
    psychologist_id: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    db = get_supabase()
    tenant_id = user["tenant_id"]

    # define período
    if month:
        year, m = month.split("-")
        start = f"{year}-{m}-01"
        # último dia do mês
        import calendar
        last_day = calendar.monthrange(int(year), int(m))[1]
        end = f"{year}-{m}-{last_day}T23:59:59"
    else:
        from datetime import datetime
        now = datetime.utcnow()
        start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()
        end = now.isoformat()

    q_apt = (
        db.table("appointments")
        .select("id, status, price")
        .eq("tenant_id", tenant_id)
        .gte("scheduled_at", start)
        .lte("scheduled_at", end)
    )
    if psychologist_id:
        q_apt = q_apt.eq("psychologist_id", psychologist_id)

    apts = q_apt.execute().data or []

    total = len(apts)
    completed = sum(1 for a in apts if a["status"] == "completed")
    cancelled = sum(1 for a in apts if a["status"] == "cancelled")
    no_show = sum(1 for a in apts if a["status"] == "no_show")

    apt_ids = [a["id"] for a in apts]
    total_billed = 0.0
    total_pending = 0.0
    average_ticket = 0.0

    if apt_ids:
        pays = (
            db.table("payments")
            .select("amount, status")
            .eq("tenant_id", tenant_id)
            .in_("appointment_id", apt_ids)
            .execute()
            .data or []
        )
        approved = [p["amount"] for p in pays if p["status"] == "approved"]
        pending = [p["amount"] for p in pays if p["status"] == "pending"]
        total_billed = sum(approved)
        total_pending = sum(pending)
        average_ticket = round(total_billed / len(approved), 2) if approved else 0.0

    active_patients = (
        db.table("patients")
        .select("id", count="exact")
        .eq("tenant_id", tenant_id)
        .eq("active", True)
        .execute()
        .count or 0
    )

    pending_count = (
        db.table("payments")
        .select("id", count="exact")
        .eq("tenant_id", tenant_id)
        .eq("status", "pending")
        .execute()
        .count or 0
    )

    return ok({
        "period": {"start": start, "end": end},
        "total_appointments": total,
        "completed_appointments": completed,
        "cancelled_appointments": cancelled,
        "no_show_appointments": no_show,
        "cancellation_rate": round(cancelled / total * 100, 1) if total else 0,
        "total_billed": total_billed,
        "monthly_revenue": total_billed,
        "total_pending": total_pending,
        "pending_amount": total_pending,
        "average_ticket": average_ticket,
        "active_patients": active_patients,
        "pending_payments_count": pending_count,
        "revenue_variation": None,
    })


@router.get("/financial/monthly")
async def financial_monthly(
    year: int = Query(...),
    psychologist_id: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    db = get_supabase()
    tenant_id = user["tenant_id"]
    import calendar

    months = []
    for m in range(1, 13):
        last_day = calendar.monthrange(year, m)[1]
        start = f"{year}-{m:02d}-01"
        end = f"{year}-{m:02d}-{last_day}T23:59:59"

        q = db.table("appointments").select("id, status").eq("tenant_id", tenant_id).gte("scheduled_at", start).lte("scheduled_at", end)
        if psychologist_id:
            q = q.eq("psychologist_id", psychologist_id)
        apts = q.execute().data or []

        apt_ids = [a["id"] for a in apts]
        revenue = 0.0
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
            revenue = sum(p["amount"] for p in pays)

        months.append({
            "month": m,
            "month_label": calendar.month_abbr[m],
            "total_appointments": len(apts),
            "completed": sum(1 for a in apts if a["status"] == "completed"),
            "cancelled": sum(1 for a in apts if a["status"] == "cancelled"),
            "revenue": revenue,
        })

    return ok(months)


@router.get("/financial/payments")
async def list_financial_payments(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    psychologist_id: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    db = get_supabase()
    q = (
        db.table("payments")
        .select("*, patients(full_name), appointments(scheduled_at, psychologist_id, psychologists(full_name))")
        .eq("tenant_id", user["tenant_id"])
    )
    if status:
        q = q.eq("status", status)
    if start_date:
        q = q.gte("created_at", start_date)
    if end_date:
        q = q.lte("created_at", f"{end_date}T23:59:59")

    result = q.order("created_at", desc=True).execute()
    data = result.data or []

    if psychologist_id:
        data = [p for p in data if p.get("appointments", {}).get("psychologist_id") == psychologist_id]

    return ok(data)


@router.get("/appointments/calendar")
async def calendar_appointments(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    psychologist_id: Optional[str] = Query(None),
    user=Depends(get_current_user),
):
    from datetime import timedelta

    db = get_supabase()
    range_start = start_date or start
    range_end = end_date or end

    if not range_start or not range_end:
        raise HTTPException(400, "Parâmetros start/end obrigatórios")

    q = (
        db.table("appointments")
        .select("id, scheduled_at, duration_minutes, status, price, session_notes, patients(full_name), psychologists(full_name)")
        .eq("tenant_id", user["tenant_id"])
        .gte("scheduled_at", range_start)
        .lte("scheduled_at", range_end if "T" in range_end else f"{range_end}T23:59:59")
    )
    if psychologist_id:
        q = q.eq("psychologist_id", psychologist_id)

    result = q.order("scheduled_at").execute()

    events = []
    for a in result.data or []:
        patient = a.get("patients") or {}
        psych = a.get("psychologists") or {}
        color_map = {
            "scheduled": "#3B82F6",
            "confirmed": "#10B981",
            "completed": "#6B7280",
            "cancelled": "#EF4444",
            "no_show": "#F59E0B",
        }
        start_dt = datetime.fromisoformat(a["scheduled_at"].replace("Z", "+00:00"))
        end_dt = start_dt + timedelta(minutes=a.get("duration_minutes", 50))

        events.append({
            "id": a["id"],
            "title": patient.get("full_name", "Paciente"),
            "patient_name": patient.get("full_name", "Paciente"),
            "start": a["scheduled_at"],
            "end": end_dt.isoformat(),
            "status": a["status"],
            "duration_minutes": a.get("duration_minutes", 50),
            "session_price": a.get("price"),
            "notes": a.get("session_notes"),
            "backgroundColor": color_map.get(a["status"], "#3B82F6"),
            "extendedProps": {
                "status": a["status"],
                "psychologist": psych.get("full_name"),
                "price": a.get("price"),
                "duration_minutes": a.get("duration_minutes", 50),
            },
        })

    return ok(events)


@router.get("/patients/retention")
async def patient_retention(user=Depends(get_current_user)):
    db = get_supabase()
    tenant_id = user["tenant_id"]
    from datetime import datetime
    import calendar

    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()

    total_active = db.table("patients").select("id", count="exact").eq("tenant_id", tenant_id).eq("active", True).execute().count or 0
    new_this_month = db.table("patients").select("id", count="exact").eq("tenant_id", tenant_id).gte("created_at", month_start).execute().count or 0

    # pacientes que tiveram mais de 1 consulta (retorno)
    apts = db.table("appointments").select("patient_id").eq("tenant_id", tenant_id).eq("status", "completed").execute().data or []
    from collections import Counter
    counts = Counter(a["patient_id"] for a in apts)
    returning = sum(1 for v in counts.values() if v > 1)
    total_with_apts = len(counts)
    retention_rate = round(returning / total_with_apts * 100, 1) if total_with_apts else 0

    return ok({
        "total_active_patients": total_active,
        "new_this_month": new_this_month,
        "returning_patients": returning,
        "retention_rate": retention_rate,
    })
