from typing import Optional

PLANS: dict[str, dict] = {
    "trial": {
        "name": "Trial",
        "price_brl": 0,
        "max_psychologists": 1,
        "max_patients": 20,
        "max_appointments_per_month": 30,
        "whatsapp_enabled": True,
        "mercadopago_enabled": True,
        "reports_enabled": False,
        "priority_support": False,
        "trial_days": 14,
    },
    "solo": {
        "name": "Solo",
        "price_brl": 349,
        "max_psychologists": 1,
        "max_patients": 150,
        "max_appointments_per_month": 120,
        "whatsapp_enabled": True,
        "mercadopago_enabled": True,
        "reports_enabled": True,
        "priority_support": False,
        "trial_days": 0,
    },
    "pro": {
        "name": "Pro",
        "price_brl": 549,
        "max_psychologists": 5,
        "max_patients": 500,
        "max_appointments_per_month": 500,
        "whatsapp_enabled": True,
        "mercadopago_enabled": True,
        "reports_enabled": True,
        "priority_support": False,
        "trial_days": 0,
    },
    "clinic": {
        "name": "Clínica",
        "price_brl": 899,
        "max_psychologists": None,   # ilimitado
        "max_patients": None,
        "max_appointments_per_month": None,
        "whatsapp_enabled": True,
        "mercadopago_enabled": True,
        "reports_enabled": True,
        "priority_support": True,
        "trial_days": 0,
    },
}

DEFAULT_PLAN = "trial"


def get_plan(plan_key: str) -> dict:
    return PLANS.get(plan_key, PLANS[DEFAULT_PLAN])


def check_limit(plan_key: str, limit_key: str, current_count: int) -> bool:
    """Retorna True se ainda está dentro do limite, False se estourou."""
    plan = get_plan(plan_key)
    limit = plan.get(limit_key)
    if limit is None:
        return True  # ilimitado
    return current_count < limit


def plan_allows(plan_key: str, feature_key: str) -> bool:
    """Retorna True se o plano permite a feature."""
    plan = get_plan(plan_key)
    return bool(plan.get(feature_key, False))
