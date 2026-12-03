# Integração de Pagamento

[![CI](https://github.com/kaiquedu/integracao-pagamento/actions/workflows/ci.yml/badge.svg)](https://github.com/kaiquedu/integracao-pagamento/actions/workflows/ci.yml)

API back-end de pagamentos para uma loja de produtos digitais, integrada ao sandbox do
[Asaas](https://docs.asaas.com). Permite cadastrar produtos, criar pedidos e cobrá-los por
PIX ou boleto, acompanhando o status do pagamento pelos webhooks do Asaas.

Projeto de portfólio. O objetivo é mostrar a construção de uma API com persistência,
integração com um serviço externo tratando falhas e segurança, testes e organização em
camadas.

## Sumário

- [Tecnologias](#tecnologias)
- [Arquitetura](#arquitetura)
- [Fluxo de pagamento e estados](#fluxo-de-pagamento-e-estados)
- [Como rodar](#como-rodar)
- [Variáveis de ambiente](#variáveis-de-ambiente)
- [Testando pelo Swagger](#testando-pelo-swagger)
- [Simulando o pagamento no sandbox](#simulando-o-pagamento-no-sandbox)
- [Testes automatizados](#testes-automatizados)
- [Endpoints e erros](#endpoints-e-erros)
- [Decisões técnicas](#decisões-técnicas)
- [Limitações conhecidas](#limitações-conhecidas)
- [Uso de IA](#uso-de-ia)

## Tecnologias

| Uso | Ferramenta |
|---|---|
| Linguagem e framework | Python 3.12, FastAPI |
| Banco de dados | PostgreSQL 16, SQLAlchemy 2 (async, driver asyncpg), Alembic |
| Validação e configuração | Pydantic v2, pydantic-settings |
| Cliente HTTP do Asaas | httpx |
| Testes | pytest, pytest-asyncio, respx (mock do Asaas), pytest-cov |
| Qualidade | Ruff (lint e formatação) |
| Dependências | uv |
| Infra | Docker, Docker Compose, GitHub Actions |

## Arquitetura

O código é dividido em camadas. Cada uma só conhece a camada abaixo dela:

```
app/
├── api/            # HTTP: rotas, autenticação, middleware, formato de erro e docs do Swagger
├── schemas/        # Pydantic: o que entra e o que sai da API
├── services/       # Regras de negócio e transações (pedidos, pagamentos, webhooks)
├── domain/         # Regras puras, sem framework: estados do pagamento, CPF, erros de negócio
├── gateways/
│   ├── base.py     # Interface PaymentGateway e os tipos que ela usa
│   └── asaas/      # Única parte que conhece a API do Asaas
├── models/         # Tabelas (SQLAlchemy)
├── config.py       # Variáveis de ambiente
├── database.py     # Conexão com o banco
└── logging_config.py
migrations/         # Alembic
tests/
├── unit/           # Domínio, mapper e client do Asaas (sem banco)
└── integration/    # API completa com Postgres real e Asaas mockado
```

Os services dependem da interface `PaymentGateway` (um `typing.Protocol`), e não do Asaas.
Para trocar de gateway (por exemplo, Mercado Pago), basta criar `gateways/mercadopago/` com
os mesmos métodos e uma rota de webhook; services, banco e rotas de pagamento não mudam.

### Banco de dados

| Tabela | Conteúdo | Restrições principais |
|---|---|---|
| `products` | Catálogo | `price_cents > 0` |
| `customers` | Clientes, identificados pelo CPF | unique em `cpf` e em `gateway_customer_id` |
| `orders` | Pedido de um produto, com o preço copiado no momento da compra | FK para cliente e produto |
| `payments` | Pagamentos e dados do PIX/boleto | unique em `idempotency_key` e em `gateway_payment_id`; índice em `(status, created_at)` |
| `webhook_events` | Todo evento recebido do Asaas, com o payload | unique em `event_id` (dedupe) |

Valores em dinheiro são sempre inteiros em centavos (`4990` = R$ 49,90). A conversão para
reais acontece só no client do Asaas, com `Decimal`.

## Fluxo de pagamento e estados

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente da API
    participant A as Esta API
    participant DB as PostgreSQL
    participant AS as Asaas

    C->>A: POST /payments (Idempotency-Key)
    A->>DB: grava pagamento PENDING
    A->>AS: cria cliente (só na primeira vez)
    A->>AS: cria cobrança (externalReference = id do pagamento)
    A->>AS: busca QR Code (PIX)
    A->>DB: salva id da cobrança e dados do PIX
    A-->>C: 201 com QR Code / link do boleto

    Note over C,AS: o comprador paga o PIX ou o boleto

    AS->>A: POST /webhooks/asaas (asaas-access-token)
    A->>DB: grava evento (ignora se repetido)
    A->>DB: PENDING -> PAID
    A-->>AS: 200
    C->>A: GET /payments/{id}
    A-->>C: status PAID
```

### Estados

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> PAID
    PENDING --> FAILED
    PENDING --> CANCELED
    PENDING --> EXPIRED
    EXPIRED --> PAID
    EXPIRED --> CANCELED
    PAID --> REFUNDED
    FAILED --> [*]
    CANCELED --> [*]
    REFUNDED --> [*]
```

`EXPIRED` ainda pode virar `PAID` porque boleto e PIX podem ser pagos depois do vencimento.
Qualquer outra transição é recusada: pela API, com `409 INVALID_STATUS_TRANSITION`; pelo
webhook, o evento é registrado como ignorado (veja [Decisões técnicas](#decisões-técnicas)).

| Asaas | Estado nesta API |
|---|---|
| `PAYMENT_CONFIRMED`, `PAYMENT_RECEIVED` | `PAID` |
| `PAYMENT_OVERDUE` | `EXPIRED` |
| `PAYMENT_DELETED` | `CANCELED` |
| `PAYMENT_REFUNDED` | `REFUNDED` |
| Cobrança recusada pelo Asaas na criação | `FAILED` |
| Outros eventos | Registrados, sem mudar o status |

## Como rodar

### Pré-requisitos

- Docker e Docker Compose.
- Para rodar sem Docker: [uv](https://docs.astral.sh/uv/) e um PostgreSQL 16.
- Uma conta no [sandbox do Asaas](https://sandbox.asaas.com) com:
  - uma chave de API (menu Integrações > Chaves de API);
  - uma **chave Pix cadastrada**. Sem ela, o Asaas cria a cobrança, mas recusa o QR Code.
    Pode ser uma chave aleatória, criada no painel ou com `POST /v3/pix/addressKeys`
    `{"type": "EVP"}`.

### Com Docker

```bash
cp .env.example .env      # preencha os valores (veja a próxima seção)
docker compose up --build -d
```

As migrations rodam automaticamente antes da API subir. A API fica em
http://127.0.0.1:8000 e o Swagger em http://127.0.0.1:8000/docs.

```bash
docker compose logs -f api                          # logs em JSON
docker compose up --build --force-recreate -d api   # recria a API após mudar o código
docker compose down                                 # para tudo (os dados ficam no volume)
```

O Postgres fica na porta **5433** do host, para não conflitar com outro Postgres na 5432.
As portas do banco e da API ficam publicadas só em `127.0.0.1`, e não na rede local.

### Sem Docker

```bash
uv sync                                   # cria o .venv com as dependências
docker compose up -d db                   # ou use um Postgres próprio e ajuste DATABASE_URL
uv run alembic upgrade head               # aplica as migrations
uv run uvicorn app.main:app --reload
```

Para criar uma migration depois de alterar um model:

```bash
uv run alembic revision --autogenerate -m "descricao da mudanca"
uv run alembic upgrade head
```

## Variáveis de ambiente

Todas são lidas do ambiente ou do arquivo `.env`, que está no `.gitignore`. O
`.env.example` traz a lista sem nenhum segredo. A API não sobe se faltar uma obrigatória.

| Variável | Obrigatória | Descrição |
|---|---|---|
| `DATABASE_URL` | sim | Conexão com o Postgres, com o driver `postgresql+asyncpg://` |
| `API_KEY` | sim | Chave que os clientes enviam no header `X-API-Key`. Mínimo de 32 caracteres |
| `ASAAS_API_KEY` | sim | Chave do sandbox (começa com `$aact_hmlg_`). **Use aspas simples**: sem elas o Docker Compose interpreta o `$` como variável |
| `ASAAS_WEBHOOK_TOKEN` | sim | Mesmo valor do "Auth Token" do webhook no painel do Asaas. De 32 a 255 caracteres |
| `ASAAS_BASE_URL` | não | Padrão: `https://api-sandbox.asaas.com/v3` |
| `ASAAS_TIMEOUT_SECONDS` | não | Tempo máximo de espera pelo Asaas. Padrão: 10 |
| `ASAAS_USER_AGENT` | não | Nome enviado ao Asaas, obrigatório para contas novas. Padrão: `integracao-pagamento` |
| `PAYMENT_DUE_DAYS` | não | Dias até o vencimento da cobrança. Padrão: 1 |
| `LOG_LEVEL` | não | `DEBUG`, `INFO`, `WARNING` ou `ERROR`. Padrão: `INFO` |

Para gerar a `API_KEY` e o `ASAAS_WEBHOOK_TOKEN`:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Testando pelo Swagger

1. Abra http://127.0.0.1:8000/docs, clique em **Authorize** e informe o valor de `API_KEY`.
2. `POST /products`: crie um produto. O preço mínimo é 500 centavos, porque o Asaas recusa
   cobranças abaixo de R$ 5,00.
3. `POST /orders`: crie um pedido com o `id` do produto e os dados do cliente. Use um CPF
   válido de teste e um e-mail seu ou `@example.com`.
4. `POST /payments`: informe o `id` do pedido, `"method": "PIX"` e um valor qualquer no
   header `Idempotency-Key` (por exemplo, um UUID). A resposta traz `pix.copy_paste`,
   `pix.qr_code_image` e o `gateway_payment_id`.
5. Repita o mesmo `POST /payments` com a mesma chave: a resposta é `200` com o header
   `Idempotent-Replayed: true`, e nenhuma cobrança nova é criada.
6. `GET /payments/{id}`: consulte o status. Ele muda quando o Asaas avisa pelo webhook.

Todos os endpoints, parâmetros, schemas, exemplos e códigos de erro estão documentados no
próprio Swagger.

## Simulando o pagamento no sandbox

Para o status mudar sozinho, o Asaas precisa conseguir chamar o webhook. Localmente, isso
exige um túnel público, como o [ngrok](https://ngrok.com).

**1. Expor a API**

```bash
ngrok http 8000
```

**2. Configurar o webhook no painel do sandbox** (Menu do usuário > Integrações > Webhooks)

- URL: `https://SEU-ENDERECO.ngrok-free.app/webhooks/asaas`
- Auth Token: o mesmo valor de `ASAAS_WEBHOOK_TOKEN`
- Eventos: os de cobrança (`PAYMENT_*`)
- Tipo de envio: sequencial (os eventos chegam na ordem em que aconteceram)

**3. Confirmar o pagamento** de uma cobrança criada pela API, de um destes jeitos:

- no painel do sandbox, abrindo a cobrança e confirmando o pagamento;
- pela API de sandbox do Asaas, com o `gateway_payment_id`:

  ```bash
  curl -X POST "https://api-sandbox.asaas.com/v3/sandbox/payment/GATEWAY_PAYMENT_ID/confirm" \
    -H "access_token: $ASAAS_API_KEY" \
    -H "User-Agent: integracao-pagamento"
  ```

**4. Conferir**: em poucos segundos o Asaas envia o evento, e `GET /payments/{id}` passa a
mostrar `PAID`. Nos logs aparece a linha `"message": "webhook processado"`. O painel do
ngrok (http://127.0.0.1:4040) mostra cada requisição recebida.

Resultado de um teste real com PIX no sandbox:

| Evento recebido | Resultado |
|---|---|
| `PAYMENT_CREATED` | ignorado (não muda o status) |
| `PAYMENT_RECEIVED` | `PENDING` -> `PAID`, cerca de 4 s depois da confirmação |

No PIX o Asaas envia direto `PAYMENT_RECEIVED`. `PAYMENT_CONFIRMED` (pago, mas com saldo
ainda não liberado) aparece em outros meios, como cartão; os dois viram `PAID`.

Para testar o webhook sem o Asaas, dá para chamar `POST /webhooks/asaas` pelo Swagger
informando o token no header `asaas-access-token`.

## Testes automatizados

```bash
docker compose up -d db     # os testes usam o banco payments_test, criado automaticamente
uv run pytest               # 272 testes
uv run pytest --cov         # com relatório de cobertura (mínimo exigido: 90%)
uv run ruff check . && uv run ruff format --check .
```

- **Unitários**: máquina de estados (todos os 36 pares de estados), mapeamento de status e
  eventos do Asaas, client do Asaas com `respx`, validação de CPF e formatter de logs.
- **Integração**: a API inteira com um Postgres real e as migrations do Alembic. O Asaas é
  sempre mockado, e qualquer chamada externa sem mock faz o teste falhar.
- Cenários de erro cobertos, entre outros: Asaas fora do ar (502), timeout (504) e retomada
  sem cobrança duplicada, recusa do Asaas (422), payload inválido, JSON malformado, webhook
  duplicado (inclusive 5 entregas simultâneas), token inválido, transição de estado
  inválida, requisições simultâneas com a mesma `Idempotency-Key` e ausência de CPF, e-mail
  ou chaves nos logs.

O CI (GitHub Actions) roda lint, testes com cobertura e o build da imagem Docker a cada push
e pull request, sem usar nenhum segredo.

## Endpoints e erros

| Método | Rota | Auth | Sucesso |
|---|---|---|---|
| `GET` | `/health` | não | 200 (503 se o banco estiver fora) |
| `POST` | `/products` | `X-API-Key` | 201 |
| `GET` | `/products?page=&page_size=`, `/products/{id}` | `X-API-Key` | 200 |
| `POST` | `/orders` | `X-API-Key` | 201 |
| `GET` | `/orders/{id}` | `X-API-Key` | 200 |
| `POST` | `/payments` | `X-API-Key` + `Idempotency-Key` | 201 (200 em repetição) |
| `GET` | `/payments?status=&created_from=&created_to=&page=&page_size=` | `X-API-Key` | 200 |
| `GET` | `/payments/{id}` | `X-API-Key` | 200 |
| `POST` | `/payments/{id}/cancel` | `X-API-Key` | 200 |
| `POST` | `/webhooks/asaas` | `asaas-access-token` | 200 |

As listagens são paginadas (`page` começa em 1, `page_size` vai até 100) e devolvem
`{ "items", "page", "page_size", "total", "total_pages" }`. Pagamentos vêm do mais novo ao
mais antigo e aceitam `status` repetido (`?status=PAID&status=PENDING`) e período de criação
com fuso explícito (`created_from=2026-12-01T00:00:00-03:00`, `created_to` exclusivo).

Todos os erros seguem o mesmo formato:

```json
{
  "error": {
    "code": "INVALID_STATUS_TRANSITION",
    "message": "Não é possível mudar o pagamento de PAID para CANCELED.",
    "details": { "current_status": "PAID", "target_status": "CANCELED" }
  }
}
```

| Status | Quando |
|---|---|
| 400 | JSON malformado ou header `Idempotency-Key` ausente/inválido |
| 401 | `X-API-Key` ou token do webhook ausente/inválido |
| 404 | Recurso não encontrado |
| 409 | Transição de status inválida, pedido com pagamento ativo, produto inativo ou pagamento sendo processado por outra requisição |
| 413 | Body maior que 1 MB |
| 422 | Dados inválidos, `Idempotency-Key` reutilizada com outro corpo ou cobrança recusada pelo Asaas |
| 502 | Asaas fora do ar, erro 5xx ou resposta inesperada |
| 504 | Asaas não respondeu dentro do tempo limite |

## Decisões técnicas

- **Idempotência na criação.** O pagamento é gravado antes de chamar o Asaas, com a
  `Idempotency-Key` em uma coluna unique. Se a chamada der timeout, a cobrança pode ter sido
  criada mesmo assim; a repetição com a mesma chave procura a cobrança no Asaas pelo
  `externalReference` antes de criar outra. Requisições simultâneas são controladas com
  `SELECT ... FOR UPDATE` (no pedido) e `FOR UPDATE NOWAIT` (no pagamento).
- **Sem retry automático no client do Asaas.** Repetir um `POST` pode duplicar a cobrança,
  e repetir um `DELETE` esconderia o erro. Quem decide repetir é o cliente da API, usando a
  mesma `Idempotency-Key`.
- **Dedupe de webhooks no banco.** O evento é inserido com `ON CONFLICT (event_id) DO
  NOTHING`. Duas entregas simultâneas do mesmo evento esperam uma pela outra no índice
  unique, e só uma muda o status. O evento e a mudança de status entram no mesmo commit.
- **Webhook sempre responde 200 para eventos válidos**, mesmo quando não muda nada
  (transição inválida, cobrança desconhecida). Um erro faria o Asaas reenviar o evento e,
  depois de 15 falhas seguidas, pausar a fila. A máquina de estados também protege contra
  eventos fora de ordem, como um `PAYMENT_OVERDUE` que chega depois do pagamento.
- **Comparação de tokens com `hmac.compare_digest`**, que leva o mesmo tempo acertando ou
  errando e impede descobrir o token medindo o tempo de resposta.
- **API key em vez de JWT.** A API é chamada por outro sistema (o back-end da loja), não por
  usuários finais com login.
- **Dados pessoais protegidos.** O CPF sai mascarado nas respostas, os erros de validação não
  repetem o valor enviado e os logs mascaram CPF, e-mail, chaves e tokens.
- **Logs em JSON com `request_id`.** Cada requisição recebe um id, devolvido no header
  `X-Request-ID` e presente em todos os logs dela, inclusive nas chamadas ao Asaas.
- **Migrations no início do container.** Simples e suficiente para uma réplica. Com várias
  réplicas, o certo seria um passo de migration separado no deploy.

## Limitações conhecidas

- `paid_at` registra quando o webhook foi recebido. O Asaas informa o pagamento só como data
  (`paymentDate: "2026-12-03"`), sem hora, então esse é o horário mais preciso disponível.
- Um evento que chegue enquanto o `POST /payments` ainda está em andamento (antes de o id da
  cobrança ser gravado) é registrado como ignorado. No teste real, o `PAYMENT_CREATED`
  chegou nessa janela de cerca de 1 s. Para um pagamento isso não acontece na prática, porque
  quem paga precisa do QR Code ou do boleto, que só saem na resposta.
- Não há estorno pela API; o status `REFUNDED` só chega pelo webhook.
- Cartão de crédito não é suportado, para não lidar com dados de cartão.
- Um pagamento que ficou `PENDING` por timeout só é retomado quando o cliente repete a
  requisição; não há um processo em segundo plano que reconcilie com o Asaas.

## Uso de IA

**Ferramenta:** Kiro (IDE com modelo Claude).
