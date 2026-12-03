import os

# Definido antes de qualquer import do app: as settings são lidas na importação de
# app.database, e variáveis de ambiente têm prioridade sobre o .env.
# Os testes nunca usam a chave real nem o banco de desenvolvimento.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://payments:payments@localhost:5433/payments_test"
)
ASAAS_TEST_URL = "https://asaas.test/v3"

os.environ.update(
    {
        "DATABASE_URL": TEST_DATABASE_URL,
        "API_KEY": "chave-falsa-da-api-para-testes-0123456789",
        "ASAAS_BASE_URL": ASAAS_TEST_URL,
        "ASAAS_API_KEY": "$aact_hmlg_chave_falsa_para_teste",
        "ASAAS_WEBHOOK_TOKEN": "token-falso-do-webhook-para-testes-0123456789",
        "PAYMENT_DUE_DAYS": "1",
    }
)
