# PsicoFlowz API 🧠

Backend para gestão de consultas psicológicas com integração WhatsApp e pagamentos via Mercado Pago.

## Stack
- **FastAPI** — API REST
- **Supabase** — banco de dados + auth
- **WAHA** — WhatsApp HTTP API
- **Mercado Pago** — pagamentos (Pix + cartão)
- **APScheduler** — lembretes automáticos

## Configuração

```bash
cp .env.example .env
# Preencha as variáveis no .env

pip install -r requirements.txt
uvicorn main:app --reload
```

## Endpoints principais

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | /api/v1/patients | Lista pacientes |
| POST | /api/v1/patients | Cadastrar paciente |
| GET | /api/v1/appointments | Lista consultas |
| POST | /api/v1/appointments | Criar consulta + enviar confirmação WA |
| PUT | /api/v1/appointments/{id} | Atualizar consulta |
| GET | /api/v1/payments | Lista pagamentos |
| GET | /api/v1/reports/financial/summary | Resumo financeiro |
| GET | /api/v1/reports/financial/monthly | Receita mensal |
| GET | /api/v1/reports/appointments/calendar | Calendário (FullCalendar) |
| POST | /api/v1/whatsapp/send | Mensagem customizada |
| GET | /api/v1/whatsapp/status | Status sessão WAHA |
| POST | /api/v1/webhooks/mercadopago | Webhook MP |
| POST | /api/v1/webhooks/waha | Webhook WAHA |

## Deploy (EasyPanel / Docker)

```bash
docker compose up -d
```

## Docs interativa

Acesse `/docs` para o Swagger UI completo.
