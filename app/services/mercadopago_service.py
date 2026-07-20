import mercadopago
import httpx
import hashlib
import hmac
from datetime import datetime, timedelta
from config import get_settings


def _get_sdk(access_token: str):
    sdk = mercadopago.SDK(access_token)
    return sdk


async def create_payment_preference(
    access_token: str,
    amount: float,
    patient_name: str,
    patient_email: str,
    appointment_id: str,
    tenant_id: str,
    description: str = "Consulta psicológica",
) -> dict:
    settings = get_settings()
    sdk = _get_sdk(access_token)

    expiration = (datetime.utcnow() + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S.000-03:00")

    preference_data = {
        "items": [
            {
                "title": description,
                "quantity": 1,
                "unit_price": amount,
                "currency_id": "BRL",
            }
        ],
        "payer": {
            "name": patient_name,
            "email": patient_email or "paciente@psicoflowz.com.br",
        },
        "payment_methods": {
            "excluded_payment_types": [],
            "installments": 1,
        },
        "back_urls": {
            "success": f"{settings.frontend_url}/pagamento/sucesso",
            "failure": f"{settings.frontend_url}/pagamento/erro",
            "pending": f"{settings.frontend_url}/pagamento/pendente",
        },
        "auto_return": "approved",
        "notification_url": f"https://api.psicoflowz.com.br/api/v1/webhooks/mercadopago",
        "external_reference": f"{tenant_id}:{appointment_id}",
        "expires": True,
        "expiration_date_to": expiration,
        "statement_descriptor": "PsicoFlowz",
    }

    result = sdk.preference().create(preference_data)
    response = result.get("response", {})

    if result.get("status") not in [200, 201]:
        raise Exception(f"Erro ao criar preferência MP: {response}")

    return {
        "preference_id": response.get("id"),
        "payment_link": response.get("init_point"),
        "sandbox_link": response.get("sandbox_init_point"),
    }


async def get_payment_status(access_token: str, payment_id: str) -> dict:
    sdk = _get_sdk(access_token)
    result = sdk.payment().get(payment_id)
    response = result.get("response", {})
    return {
        "id": str(response.get("id")),
        "status": response.get("status"),
        "status_detail": response.get("status_detail"),
        "payment_method": response.get("payment_type_id"),
        "amount": response.get("transaction_amount"),
        "paid_at": response.get("date_approved"),
    }


def process_webhook(data: dict, webhook_secret: str = None) -> dict:
    """Processa payload do webhook do Mercado Pago."""
    topic = data.get("type") or data.get("topic")
    resource_id = None

    if topic == "payment":
        resource_id = data.get("data", {}).get("id") or data.get("id")
    elif topic == "merchant_order":
        pass  # ignorar merchant_order por ora

    return {
        "topic": topic,
        "payment_id": str(resource_id) if resource_id else None,
    }


async def refund_payment(access_token: str, payment_id: str, amount: float = None) -> dict:
    sdk = _get_sdk(access_token)
    body = {"amount": amount} if amount else {}
    result = sdk.refund().create(payment_id, body)
    response = result.get("response", {})
    if result.get("status") not in [200, 201]:
        raise Exception(f"Erro ao reembolsar: {response}")
    return {"success": True, "refund_id": response.get("id")}
