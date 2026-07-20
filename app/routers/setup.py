from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
import httpx
from config import get_settings
from app.database import get_supabase

router = APIRouter()

def verify_setup_key(x_setup_key: str = Header(...)):
    settings = get_settings()
    if x_setup_key != settings.api_secret_key:
        raise HTTPException(status_code=403, detail="Invalid Setup Key")
    return True

class TenantCreate(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    plan: Optional[str] = "basic"
    waha_session: Optional[str] = None
    mp_access_token: Optional[str] = None
    mp_public_key: Optional[str] = None

class PsychologistCreate(BaseModel):
    tenant_id: str
    user_id: str
    full_name: str
    crp: Optional[str] = None
    specialty: Optional[str] = None
    session_duration_minutes: Optional[int] = 50
    session_price: Optional[float] = 0.0

def ok(data, message="OK"):
    return {"success": True, "data": data, "message": message}

@router.post("/tenant", dependencies=[Depends(verify_setup_key)])
async def create_tenant(body: TenantCreate):
    db = get_supabase()
    data = body.model_dump(exclude_none=True)
    
    # Adicionando default para active
    data["active"] = True

    result = db.table("tenants").insert(data).execute()
    if not result.data:
        raise HTTPException(status_code=400, detail="Failed to create tenant")
    return ok(result.data[0], "Tenant criado com sucesso")

@router.post("/psychologist", dependencies=[Depends(verify_setup_key)])
async def create_psychologist(body: PsychologistCreate):
    db = get_supabase()
    data = body.model_dump(exclude_none=True)
    
    # Adicionando default para active
    data["active"] = True

    result = db.table("psychologists").insert(data).execute()
    if not result.data:
        raise HTTPException(status_code=400, detail="Failed to create psychologist")
    return ok(result.data[0], "Psicólogo criado com sucesso")

@router.get("/health-check/{tenant_id}", dependencies=[Depends(verify_setup_key)])
async def health_check(tenant_id: str):
    db = get_supabase()
    settings = get_settings()
    
    status = {
        "tenant_active": False,
        "waha_active": False,
        "mp_configured": False
    }

    # 1. Verifica se o tenant existe e está ativo
    tenant_result = db.table("tenants").select("*").eq("id", tenant_id).single().execute()
    if not tenant_result.data:
        raise HTTPException(status_code=404, detail="Tenant não encontrado")
        
    tenant = tenant_result.data
    status["tenant_active"] = tenant.get("active", False)
    
    # 2. Verifica configuração do MP
    if tenant.get("mp_access_token"):
        status["mp_configured"] = True

    # 3. Verifica sessão do WAHA
    waha_session = tenant.get("waha_session")
    if waha_session:
        async with httpx.AsyncClient() as client:
            try:
                waha_url = f"{settings.waha_base_url}/api/sessions/{waha_session}"
                headers = {"accept": "application/json"}
                if settings.waha_api_key:
                    headers["X-Api-Key"] = settings.waha_api_key
                
                response = await client.get(waha_url, headers=headers, timeout=5.0)
                if response.status_code == 200:
                    session_data = response.json()
                    status["waha_active"] = session_data.get("status") == "WORKING"
            except Exception:
                pass # Em caso de erro na requisição, waha_active continua False

    return ok(status, "Health check finalizado")
