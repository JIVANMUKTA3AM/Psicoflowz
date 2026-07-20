from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import httpx
from config import get_settings
from app.database import get_supabase

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
):
    token = credentials.credentials
    settings = get_settings()

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{settings.supabase_url}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": settings.supabase_anon_key
            }
        )
        
        if response.status_code != 200:
            raise HTTPException(status_code=401, detail="Token inválido ou expirado")
            
        user_data = response.json()
        user_id = user_data.get("id")

    if not user_id:
        raise HTTPException(status_code=401, detail="Token inválido")

    db = get_supabase()
    result = (
        db.table("psychologists")
        .select("id, tenant_id, full_name, crp, specialty, session_duration_minutes, session_price, role, active")
        .eq("user_id", user_id)
        .eq("active", True)
        .single()
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=403, detail="Psicólogo não encontrado ou inativo")

    psych = result.data

    # Busca plano do tenant
    tenant_r = (
        db.table("tenants")
        .select("plan, name, waha_session")
        .eq("id", psych["tenant_id"])
        .single()
        .execute()
    )
    tenant = tenant_r.data or {}

    return {
        "user_id": user_id,
        "psychologist_id": psych["id"],
        "tenant_id": psych["tenant_id"],
        "full_name": psych["full_name"],
        "crp": psych.get("crp"),
        "specialty": psych.get("specialty"),
        "session_duration_minutes": psych.get("session_duration_minutes", 50),
        "session_price": psych.get("session_price", 0.0),
        "role": psych.get("role", "psychologist"),
        "plan": tenant.get("plan", "trial"),
        "tenant_name": tenant.get("name"),
        "waha_session": tenant.get("waha_session"),
    }
