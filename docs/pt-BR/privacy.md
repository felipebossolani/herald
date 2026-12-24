# Privacidade e LGPD

Esta página descreve como uma instalação do Herald trata dados pessoais quando o notificador de
email ou o bot do Telegram (`herald bot telegram` com `"subscribers": true`) está ligado. O
responsável por uma instância do Herald é o *controlador* dos dados, nos termos da LGPD (Lei nº
13.709/2018); adapte este texto à sua instalação e publique-o no `privacy_url` configurado para o
notificador de email e o notificador do Telegram (o bot aponta para ele no `/privacy`).

## O que é coletado

Assinantes por email:

| Campo | Finalidade |
|---|---|
| Endereço de email | Entregar o briefing |
| Idioma (`pt-BR` / `en`) | Escolher a edição do briefing |
| `created_at`, `consent_at`, `consent_source` | Registrar quando e onde o consentimento foi dado |
| Token | Links de confirmação e de cancelamento sem expor o endereço |
| `unsubscribed_at` | Respeitar e comprovar o cancelamento |
| `bounced_at` | Parar de enviar para um endereço que o servidor de destino recusou de forma definitiva |

Assinantes do bot do Telegram, um registro por chat:

| Campo | Finalidade |
|---|---|
| `channel`, `chat_id` | Entregar o briefing naquele chat |
| Status (`pending` / `active` / `unsubscribed`) | Exigir a confirmação e respeitar cancelamentos |
| Idioma (`pt-BR` / `en`) | Escolher a edição do briefing e o idioma das respostas do bot |
| Categorias seguidas | Limitar o briefing às seções que o assinante escolheu (vazio = todas) |
| `created_at`, `consent_at`, `consent_source` | Registrar quando e onde o consentimento foi dado |
| `unsubscribed_at` | Respeitar e comprovar o cancelamento |

O bot não guarda nomes, nomes de usuário, números de telefone nem mensagens. Ele só lê as mensagens
que são comandos enviados a ele num chat privado; qualquer outra mensagem, e tudo o que chega de
grupos, é ignorado sem ser lido. O `language_code` do Telegram é usado uma vez, para escolher o
idioma da resposta, e não é guardado. O offset de atualizações guardado no `herald.db` é um
contador, não um dado pessoal.

O Herald não usa pixels de rastreamento, rastreamento de cliques nem analytics de terceiros. As
entregas por Slack, Discord, Matrix, Teams, Google Chat, webhook e pelo `chat_id` do Telegram vão
para canais que o responsável controla e não guardam dados de assinantes.
As notificações push (ntfy, Pushover) levam só a data, o número de notícias e três manchetes; elas
passam pelo servidor do ntfy (ntfy.sh, a menos que seja auto-hospedado) ou pelo Pushover, sob os
termos de cada um.

Os destinatários do WhatsApp são números de telefone que o responsável lista no `config.json`; o
Herald não os guarda em nenhum outro lugar e os mascara nos logs e nos relatórios de execução. As
mensagens passam pela WhatsApp Business Cloud API da Meta, então a Meta trata o número e a mensagem
sob os próprios termos. Só adicione um número depois que o titular dele concordar explicitamente em
receber o briefing pelo WhatsApp, e guarde um registro desse consentimento. Respostas com `STOP` /
`PARAR` ainda não são processadas automaticamente: o responsável tira o número de `recipients`
quando alguém cancela.

## Base legal e confirmação

Consentimento (LGPD, art. 7º, I). A inscrição usa confirmação dupla (double opt-in):

1. `herald subscribers add someone@example.com --lang pt-BR --source "site form"` guarda o
   endereço como `pending` e envia uma mensagem de confirmação.
2. O assinante confirma pelo link (um endpoint do responsável que chama
   `herald subscribers confirm <token>`) ou respondendo à mensagem; nesse caso, o responsável roda o
   mesmo comando.
3. Só assinantes `active` recebem briefings.

Quando o consentimento já foi coletado e confirmado em outro lugar (por exemplo, numa lista com
confirmação dupla que já existe), importe com `--confirmed --source "<where>"` para que o registro
mostre a origem.

O bot do Telegram também usa confirmação dupla:

1. `/start` explica o que o bot envia e guarda e oferece um botão de confirmação. Ele mantém um
   registro `pending` (só o id do chat e o idioma) por até 24 horas.
2. O botão (ou `/start confirm`) vindo daquele chat dentro dessas 24 horas registra o consentimento
   com `consent_source` `telegram /start`. Um `/start confirm` sem o registro pendente (por
   exemplo, vindo de um link `t.me/<bot>?start=confirm`) só mostra a explicação de novo.
3. Só chats confirmados (`active`) recebem briefings.

## Cancelamento da inscrição

Todo email tem um link de cancelamento e cabeçalhos `List-Unsubscribe` (cancelamento com um clique
quando há um endpoint HTTP configurado em `unsubscribe_base_url`; senão, `mailto:`). O cancelamento
vale antes da próxima entrega: `herald subscribers unsubscribe <email-or-token>`.

Assinantes do bot enviam `/stop`. Quando alguém bloqueia o bot, o Telegram recusa a próxima entrega
e o Herald marca aquele chat como cancelado.

## Devoluções

Quando o servidor de destino recusa um endereço de forma definitiva (uma recusa SMTP `5xx` do
destinatário, ou o Resend rejeitando o endereço `to`), o Herald marca o assinante como `bounced` e
registra `bounced_at`; endereços devolvidos não recebem mais email. Recusas temporárias (`4xx`) e
recusas do lado do remetente (`5.7.x`, `530`, `535`) não mudam nada. Os relatórios de entrega
guardam só os códigos de status SMTP; o texto da resposta e os endereços ficam de fora.
Adicionar o endereço de novo com `--confirmed` o deixa ativo (com um token novo).

## Direitos do titular (LGPD, art. 18)

| Direito | Email | Bot do Telegram (no chat) | Bot do Telegram (responsável) |
|---|---|---|---|
| Acesso / portabilidade | `herald subscribers export <email>` (JSON) | `/export` | `herald subscribers export telegram:<chat_id>` |
| Correção | rode `add` de novo com o novo idioma | `/lang`, `/follow`, `/unfollow` | |
| Eliminação | `herald subscribers delete <email>` | `/delete` | `herald subscribers delete telegram:<chat_id>` |
| Revogação do consentimento | `herald subscribers unsubscribe <email>` | `/stop` | `herald subscribers unsubscribe telegram:<chat_id>` |

No bot, `/privacy` resume esta página. A eliminação apaga o registro inteiro de uma vez.

## Retenção

| Registro | Mantido por |
|---|---|
| Inscrições por email pendentes (não confirmadas) | 7 dias; depois, apagadas |
| `/start` pendente no bot (só o id do chat e o idioma) | 24 horas; depois, apagado |
| Registros cancelados (email e bot) | 30 dias (prova do cancelamento); depois, apagados |
| Registros de email devolvidos | 30 dias; depois, apagados |
| Assinantes ativos (email e bot) | enquanto durar a inscrição |
| Notícias publicadas (sem dados pessoais) | `history.retention_days` (padrão 365) |
| Cache de embeddings (um hash e um vetor por notícia, sem o texto) | até ficar `window_hours` sem uso (padrão 24) |

A limpeza roda automaticamente no fim de cada execução do pipeline, ou manualmente com
`herald subscribers prune` (só os registros de assinantes). O cache de embeddings é limpo quando
uma execução acrescenta algo a ele, inclusive em dry runs.

## Armazenamento e compartilhamento

Os dados dos assinantes (email e bot) ficam num arquivo SQLite próprio, `<data_dir>/subscribers.db`,
separado do histórico de notícias (`herald.db`), para que possam ficar fora de caches e de backups
compartilhados. O workflow do GitHub Actions que vem com o Herald não guarda esse arquivo em cache;
rode o notificador de email e o bot numa máquina que você controla. Os dados só são compartilhados
com o provedor de email configurado pelo responsável (o servidor SMTP, ou o Resend com
`transport: "resend"`; endereços de email) e com o Telegram (ids de chat, para entregar as
mensagens), para fazer a entrega; cada um trata os dados sob os próprios termos. Mantenha o arquivo
privado e faça backup criptografado dele.

## Arquivos fora da pasta de dados

O modelo de embeddings local (`embeddings.provider: "fastembed"`) roda no ONNX Runtime, que traz a
telemetria da Microsoft: ao ser importado, ele grava um id de dispositivo persistente e um pequeno
banco de eventos em `~/.cache/Microsoft/DeveloperTools/.onnxruntime/` (`deviceid`,
`onnxruntime.db`). O Herald define `ORT_DISABLE_TELEMETRY=1` antes de carregá-lo, o que desliga
isso: nenhum id de dispositivo é gravado. Um valor que você mesmo definiu é mantido. Versões
anteriores do Herald podem ter deixado a pasta; apague-a.

O modelo em si fica em `data/models/`, mas a biblioteca do Hugging Face Hub que o baixa também
grava logs em `~/.cache/huggingface/`. Nenhuma das duas pastas guarda dados pessoais; os
[passos de desinstalação](https://herald.day/install.md) removem as duas.
