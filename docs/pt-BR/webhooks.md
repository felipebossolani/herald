# Como receber webhooks do Herald

O notificador `webhook` do Herald faz POST de eventos `herald.event/v1`. O envelope e os dois
tipos de evento estão descritos em [`schemas/herald-event-v1.json`](../schemas/herald-event-v1.json)
(JSON Schema, draft 2020-12); a configuração está em
[Canais: webhook para agentes](../channels.md#webhook-for-agents).

## Cabeçalhos

| Cabeçalho | Quando | Valor |
|---|---|---|
| `Content-Type` | sempre | `application/json` |
| `X-Herald-Event` | sempre | `briefing.published` ou `run.failed` |
| `X-Herald-Event-Id` | sempre | o `id` do envelope, também nos corpos `markdown`, `text` e `template` |
| `X-Herald-Signature` | `auth.type: "hmac"` | `t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>." + raw body>` |
| `webhook-id` | `auth.type: "standard-webhooks"` | o `id` do envelope (o mesmo em toda nova tentativa) |
| `webhook-timestamp` | `auth.type: "standard-webhooks"` | segundos unix desta tentativa |
| `webhook-signature` | `auth.type: "standard-webhooks"` | `v1,<base64 HMAC-SHA256 of "<webhook-id>.<webhook-timestamp>." + raw body>`, com a parte do segredo `whsec_` decodificada de base64 como chave |
| `Authorization` | `auth.type: "bearer"` | `Bearer <token>` |

## Tamanho do corpo

Com `max_body_bytes` definido no notificador, um corpo acima do limite não é enviado como está.
No lugar dele, o Herald envia o formato `markdown` (`{id, type, title, markdown}`): o cabeçalho do
briefing e quantas seções `## ` inteiras couberem, depois uma nota ("7 de 12 seções") e um link
para o briefing completo quando `site.base_url` está definido. Se nem isso couber, nada é enviado
e o relatório da execução avisa.

## Checklist do receptor

1. Verifique a assinatura (ou o token) sobre os bytes **crus** do corpo, antes de fazer o parse
   do JSON.
2. Rejeite timestamps com mais de 5 minutos, para que uma requisição capturada não possa ser
   reenviada depois.
3. Descarte eventos cujo `id` você já processou. O Herald tenta de novo em 5xx, 429 e erros de
   rede, e o `id` continua o mesmo para o mesmo dia, tipo e idioma.
4. Responda 2xx rápido. Responda 4xx só a requisições que nunca vão dar certo: o Herald não tenta
   de novo.
5. Ignore os campos que você não conhece; novos campos opcionais podem aparecer dentro da `v1`.

## Como verificar a assinatura

Python:

```python
import hashlib
import hmac
import time


def verify(secret: str, header: str, body: bytes, tolerance_s: int = 300) -> bool:
    try:
        parts = dict(p.strip().split("=", 1) for p in header.split(","))
        ts, sig = int(parts["t"]), parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs(time.time() - ts) > tolerance_s:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
```

Node (18+):

```js
const crypto = require("node:crypto");

function verify(secret, header, rawBody, toleranceS = 300) {
  const parts = Object.fromEntries(
    (header || "").split(",").map((p) => p.trim().split(/=(.*)/s).slice(0, 2))
  );
  const ts = Number(parts.t);
  if (!Number.isInteger(ts) || !parts.v1) return false;
  if (Math.abs(Date.now() / 1000 - ts) > toleranceS) return false;
  const expected = crypto
    .createHmac("sha256", secret)
    .update(`${ts}.`)
    .update(rawBody) // a Buffer with the exact bytes received
    .digest("hex");
  const a = Buffer.from(expected);
  const b = Buffer.from(parts.v1);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}
```

Com Express, leia o corpo cru com `express.raw({ type: "application/json" })` e passe
`req.body` (um Buffer) para `verify`.

## Como verificar uma assinatura Standard Webhooks

`auth.type: "standard-webhooks"` segue a
[especificação Standard Webhooks](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md),
então qualquer uma das [bibliotecas oficiais](https://github.com/standard-webhooks/standard-webhooks/tree/main/libraries)
dela (ou uma plataforma que a aceite, como OpenBot e Hermes) verifica os eventos do Herald. Na
mão, em Python:

```python
import base64
import hashlib
import hmac
import time


def verify(secret: str, headers, body: bytes, tolerance_s: int = 300) -> bool:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    msg_id = headers.get("webhook-id", "")
    ts = headers.get("webhook-timestamp", "")
    if not msg_id or not ts.isdigit() or abs(time.time() - int(ts)) > tolerance_s:
        return False
    mac = hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()
    expected = "v1," + base64.b64encode(mac).decode()
    return any(
        hmac.compare_digest(expected, s) for s in headers.get("webhook-signature", "").split()
    )
```

Gere um segredo com `echo "whsec_$(openssl rand -base64 32)"`.

## Testando localmente

`herald dev sink` é um receptor pequeno que faz tudo isso: confere a assinatura HMAC
(`--secret`), a assinatura Standard Webhooks (`--standard-webhooks-secret`, em tempo constante,
±5 minutos) ou o bearer token (`--token`), valida os envelopes contra o schema, imprime uma linha
por evento e salva cada evento como `<id>.json` em `--out` (um `id` repetido sobrescreve o mesmo
arquivo).

```bash
uv run herald dev sink --port 8787 --secret "$HERALD_WEBHOOK_SECRET" --out herald-sink
```
