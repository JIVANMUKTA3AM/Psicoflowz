"""
Gerenciamento de sessões WAHA por tenant.
Cada tenant tem uma sessão nomeada (waha_session no tenant).
O WAHA Pro suporta múltiplas sessões na mesma instância.
"""
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from config import get_settings
from app.middleware.auth import get_current_user
from app.database import get_supabase

router = APIRouter()


def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}


def _waha_headers() -> dict:
    settings = get_settings()
    h = {"Content-Type": "application/json"}
    if settings.waha_api_key:
        h["X-Api-Key"] = settings.waha_api_key
    return h


async def _waha_get(path: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{settings.waha_base_url}{path}", headers=_waha_headers())
        r.raise_for_status()
        return r.json()


async def _waha_post(path: str, body: dict = None) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            f"{settings.waha_base_url}{path}",
            json=body or {},
            headers=_waha_headers(),
        )
        r.raise_for_status()
        return r.json()


async def _waha_delete(path: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.delete(f"{settings.waha_base_url}{path}", headers=_waha_headers())
        r.raise_for_status()
        return r.json() if r.content else {}


def _get_tenant_session(user: dict) -> str:
    """Retorna o nome da sessão WAHA do tenant, ou cria um padrão."""
    db = get_supabase()
    t = db.table("tenants").select("waha_session").eq("id", user["tenant_id"]).single().execute()
    session = t.data.get("waha_session") if t.data else None
    if not session:
        raise HTTPException(400, "Sessão WAHA não configurada. Configure um nome de sessão nas configurações.")
    return session


# ─── Leitura de status ─────────────────────────────────────────────────────

@router.get("/status")
async def session_status(user=Depends(get_current_user)):
    session = _get_tenant_session(user)
    try:
        data = await _waha_get(f"/api/sessions/{session}")
        return ok({
            "session": session,
            "status": data.get("status"),
            "active": data.get("status") == "WORKING",
            "me": data.get("me"),
        })
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return ok({"session": session, "status": "NOT_STARTED", "active": False})
        raise HTTPException(502, f"Erro ao consultar WAHA: {e}")


@router.get("/qr")
async def get_qr_code(user=Depends(get_current_user)):
    """Retorna o QR code para autenticar a sessão."""
    session = _get_tenant_session(user)
    try:
        data = await _waha_get(f"/api/{session}/auth/qr")
        return ok({
            "qr": data.get("value") or data.get("qr"),
            "format": "base64",
        })
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(400, "Sessão não iniciada. Inicie a sessão primeiro.")
        raise HTTPException(502, f"Erro ao obter QR: {e}")


# ─── Controle de sessão ────────────────────────────────────────────────────

@router.post("/start")
async def start_session(user=Depends(get_current_user)):
    """Cria/inicia a sessão WAHA do tenant."""
    session = _get_tenant_session(user)
    settings = get_settings()

    webhook_url = f"{settings.api_base_url}/api/v1/webhooks/waha"

    try:
        body = {
            "name": session,
            "config": {
                "webhooks": [
                    {
                        "url": webhook_url,
                        "events": [
                            "message",
                            "message.ack",
                            "session.status",
                        ],
                        "retries": {
                            "policy": "linear",
                            "delaySeconds": 2,
                            "attempts": 3,
                        },
                    }
                ],
                "noweb": {
                    "store": {
                        "enabled": True,
                        "fullSync": False,
                    }
                },
            },
        }
        data = await _waha_post("/api/sessions", body)
        return ok({"session": session, "result": data}, "Sessão iniciada com sucesso")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 422:
            # Sessão já existe — tenta apenas iniciar
            try:
                data = await _waha_post(f"/api/sessions/{session}/start")
                return ok({"session": session, "result": data}, "Sessão reiniciada")
            except Exception:
                pass
        raise HTTPException(502, f"Erro ao iniciar sessão: {e}")


@router.post("/stop")
async def stop_session(user=Depends(get_current_user)):
    """Para a sessão sem deletar."""
    session = _get_tenant_session(user)
    try:
        data = await _waha_post(f"/api/sessions/{session}/stop")
        return ok(data, "Sessão parada")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Erro ao parar sessão: {e}")


@router.post("/logout")
async def logout_session(user=Depends(get_current_user)):
    """Desconecta o WhatsApp e limpa a autenticação (será necessário escanear QR novamente)."""
    session = _get_tenant_session(user)
    try:
        data = await _waha_post(f"/api/sessions/{session}/logout")
        return ok(data, "Sessão desconectada. Escaneie o QR code para reconectar.")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Erro ao desconectar: {e}")


@router.delete("/delete")
async def delete_session(user=Depends(get_current_user)):
    """Remove completamente a sessão do WAHA."""
    if user.get("role") != "admin":
        raise HTTPException(403, "Apenas administradores podem deletar sessões.")
    session = _get_tenant_session(user)
    try:
        await _waha_delete(f"/api/sessions/{session}")
        return ok(None, "Sessão deletada")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Erro ao deletar sessão: {e}")


# ─── Configuração de webhook ───────────────────────────────────────────────

@router.post("/webhook/configure")
async def configure_webhook(user=Depends(get_current_user)):
    """Configura o webhook do WAHA para apontar para o backend."""
    session = _get_tenant_session(user)
    settings = get_settings()
    webhook_url = f"{settings.api_base_url}/api/v1/webhooks/waha"

    try:
        body = {
            "config": {
                "webhooks": [
                    {
                        "url": webhook_url,
                        "events": ["message", "message.ack", "session.status"],
                        "retries": {"policy": "linear", "delaySeconds": 2, "attempts": 3},
                    }
                ]
            }
        }
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.patch(
                f"{settings.waha_base_url}/api/sessions/{session}",
                json=body,
                headers=_waha_headers(),
            )
            r.raise_for_status()
        return ok({"webhook_url": webhook_url}, "Webhook configurado com sucesso")
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Erro ao configurar webhook: {e}")


# ─── Admin: listar todas as sessões ────────────────────────────────────────

@router.get("/sessions/all")
async def list_all_sessions(user=Depends(get_current_user)):
    """Somente admin do sistema — lista todas as sessões WAHA ativas."""
    if user.get("role") != "admin":
        raise HTTPException(403, "Acesso restrito")
    try:
        data = await _waha_get("/api/sessions?all=true")
        return ok(data)
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Erro ao listar sessões: {e}")
