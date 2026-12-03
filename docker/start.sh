#!/bin/sh
set -e

# Migrations antes de subir a API, para o schema estar sempre atualizado.
alembic upgrade head

# exec troca o shell pelo uvicorn, que passa a receber o SIGTERM do Docker e desliga
# fechando as conexões. PORT é definida por plataformas como Render e Railway.
# --no-access-log: o log de acesso é feito pelo middleware da app, em JSON e com request_id.
# --no-server-header: não revela qual servidor está rodando.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --no-access-log --no-server-header
