from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import get_settings
from app.services.scheduler_service import create_scheduler
from app.routers import patients, appointments, payments, reports, whatsapp, webhooks, setup, psychologists, waha_admin

import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

scheduler = create_scheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    logging.info("Scheduler iniciado")
    yield
    scheduler.shutdown()
    logging.info("Scheduler encerrado")


settings = get_settings()

app = FastAPI(
    title="PsicoFlowz API",
    version="1.0.0",
    description="Backend para gestão de consultas psicológicas via WhatsApp",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PREFIX = "/api/v1"

app.include_router(patients.router,     prefix=f"{PREFIX}/patients",     tags=["Pacientes"])
app.include_router(appointments.router, prefix=f"{PREFIX}/appointments", tags=["Consultas"])
app.include_router(payments.router,     prefix=f"{PREFIX}/payments",     tags=["Pagamentos"])
app.include_router(reports.router,      prefix=f"{PREFIX}/reports",      tags=["Relatórios"])
app.include_router(whatsapp.router,     prefix=f"{PREFIX}/whatsapp",     tags=["WhatsApp"])
app.include_router(webhooks.router,     prefix=f"{PREFIX}/webhooks",     tags=["Webhooks"])
app.include_router(setup.router,          prefix=f"{PREFIX}/setup",          tags=["Setup"])
app.include_router(psychologists.router,  prefix=f"{PREFIX}/psychologists",  tags=["Psicólogas"])
app.include_router(waha_admin.router,     prefix=f"{PREFIX}/waha",           tags=["WAHA Admin"])


@app.get("/health")
async def health():
    return {"status": "ok", "service": "psicoflowz-api"}


@app.get("/")
async def root():
    return {"message": "PsicoFlowz API v1.0.0 🧠"}
