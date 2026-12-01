# Matrix: teste ponta a ponta local

Os testes unitários rodam contra um homeserver falso (`tests/fakes/matrix.py`). Para ver mensagens
de verdade numa sala de verdade sem ter conta em lugar nenhum, rode no Docker um homeserver
[Conduit](https://conduit.rs/) descartável. É uma verificação manual; não faz parte da CI.
`scripts/e2e-local.sh matrix` roda os mesmos passos automaticamente e confere a sala (veja
[release-checklist.md](release-checklist.md)).

## 1. Suba o Conduit

```bash
docker network create herald-matrix
docker run -d --rm --name herald-conduit --network herald-matrix -p 127.0.0.1:6167:6167 \
  -e CONDUIT_CONFIG="" -e CONDUIT_SERVER_NAME=localhost \
  -e CONDUIT_DATABASE_BACKEND=rocksdb -e CONDUIT_DATABASE_PATH=/var/lib/matrix-conduit/ \
  -e CONDUIT_ADDRESS=0.0.0.0 -e CONDUIT_PORT=6167 \
  -e CONDUIT_ALLOW_REGISTRATION=true -e CONDUIT_ALLOW_FEDERATION=false \
  matrixconduit/matrix-conduit:latest
```

Deixar o cadastro aberto não tem problema aqui: o servidor só escuta em 127.0.0.1 e some quando o
container para (`--rm`, sem volume).

## 2. Crie o usuário do bot e uma sala

```bash
curl -s -X POST http://127.0.0.1:6167/_matrix/client/v3/register \
  -H "Content-Type: application/json" \
  -d '{"username":"herald","password":"local-only","auth":{"type":"m.login.dummy"}}'
# {"access_token":"...","user_id":"@herald:localhost","device_id":"..."}

curl -s -X POST http://127.0.0.1:6167/_matrix/client/v3/createRoom \
  -H "Authorization: Bearer <access_token>" -H "Content-Type: application/json" \
  -d '{"name":"Herald"}'
# {"room_id":"!w6cZJoMxsbWl3wcx5YR5gAb6Q1NPr6Q5PvcbbskQKQk"}
```

Nas versões de sala recentes (12 em diante), os IDs de sala não têm o sufixo `:server`, como
acima; o Herald aceita as duas formas.

## 3. Rode o Herald só com o Matrix ligado

Use uma cópia da sua configuração com todos os outros notificadores desligados e este bloco:

```json
{
  "type": "matrix", "enabled": true, "languages": ["pt-BR"],
  "homeserver": "http://herald-conduit:6167", "access_token": "${MATRIX_TOKEN}",
  "room_id": "!w6cZJoMxsbWl3wcx5YR5gAb6Q1NPr6Q5PvcbbskQKQk"
}
```

Depois rode a imagem de runtime na mesma rede, com um volume de dados temporário (nunca o
`data/` do host):

```bash
docker build --target runtime -t herald:local .
docker run --rm --network herald-matrix --env-file .env -e MATRIX_TOKEN=<access_token> \
  -v "$PWD/config.matrix.json:/app/config.json:ro" -v herald-matrix-data:/app/data \
  herald:local run
```

## 4. Leia a sala

```bash
curl -s "http://127.0.0.1:6167/_matrix/client/v3/rooms/<room_id, ! as %21>/messages?dir=b&limit=50" \
  -H "Authorization: Bearer <access_token>"
```

Cada evento `m.room.message` tem `msgtype: m.text`, um `body` em texto puro e um `formatted_body`
em HTML. Rode o Herald de novo no mesmo dia: o homeserver reconhece os ids de transação e a sala
não recebe duplicatas. Para ver num cliente, aponte o Element (ou qualquer cliente) para
`http://127.0.0.1:6167` e entre como `herald`.

## 5. Limpe tudo

```bash
docker stop herald-conduit
docker volume rm herald-matrix-data
docker network rm herald-matrix
```
