# Entrega e entregabilidade do email

Como fazer o email do Herald chegar à caixa de entrada em vez da pasta de spam. O notifier em si
está descrito em [Canais: assinantes por email](channels.md#email-para-assinantes); as regras de
consentimento e retenção estão em [`privacy.md`](privacy.md).

## Escolha um domínio de envio

Envie de um domínio que você controla, nunca de uma caixa de email gratuita (`@gmail.com`,
`@outlook.com`): esses domínios publicam políticas DMARC rígidas, então um email "de" um deles
enviado pelos servidores de qualquer outra pessoa é rejeitado. Um subdomínio como
`news.example.com` mantém a reputação do briefing separada do seu email pessoal ou da empresa.

## SPF, DKIM e DMARC

O Gmail e o Yahoo exigem os três de quem envia em massa (desde fevereiro de 2024), e os outros
provedores dão muito peso a eles. O seu provedor (Resend, o seu serviço SMTP) mostra os valores
exatos a publicar depois que você adiciona o domínio; o formato é este:

| Registro | Nome | Tipo | Valor (exemplo) | O que ele prova |
|---|---|---|---|---|
| SPF | `news.example.com` (ou o subdomínio de bounce do provedor, por exemplo `send.news.example.com`) | TXT | `v=spf1 include:<provider's SPF domain> ~all` | O servidor tem permissão para enviar pelo domínio |
| DKIM | `<selector>._domainkey.news.example.com` | TXT ou CNAME | a chave pública do provedor | A mensagem foi assinada pelo domínio e não foi alterada |
| DMARC | `_dmarc.news.example.com` | TXT | `v=DMARC1; p=none; rua=mailto:dmarc@example.com; adkim=r; aspf=r` | O que os servidores de destino fazem quando SPF/DKIM falham, e para onde mandar os relatórios |

- **Um registro SPF por nome.** Se o domínio já tem um, acrescente o novo `include:` a ele;
  dois registros `v=spf1` invalidam os dois. O SPF permite no máximo 10 consultas de DNS.
- **Alinhamento do DMARC.** O DMARC passa quando o SPF ou o DKIM passa *para o domínio do `From`*.
  Com o Resend e a maioria dos provedores por API, o DKIM é assinado com o seu domínio, então o que
  conta é o alinhamento do DKIM.
- **Aperte o DMARC aos poucos.** Comece com `p=none` e leia os relatórios agregados (`rua`) por
  umas duas semanas; quando só os seus remetentes aparecerem, passe para `p=quarantine` e depois
  para `p=reject`.
- Confira os registros com `dig TXT _dmarc.news.example.com +short` (e o mesmo para os nomes do SPF
  e do DKIM), ou na página de verificação de domínio do provedor.

## Checklist de entregabilidade

- [ ] O `from` usa o seu próprio (sub)domínio, e SPF, DKIM e DMARC passam para ele.
- [ ] O DNS reverso (PTR) bate com o host de envio, se você roda o seu próprio servidor SMTP.
- [ ] `unsubscribe_base_url` é um endpoint `https://` que você mantém, que aceita tanto `GET` (o
      link do rodapé) quanto `POST` com `List-Unsubscribe=One-Click` (o botão que o Gmail e o
      Yahoo mostram, RFC 8058), e chama `herald subscribers unsubscribe <token>`. Sem ele, o Herald
      recorre a um cancelamento de inscrição por `mailto:`, que os grandes provedores aceitam, mas
      pontuam pior.
- [ ] `privacy_url` aponta para o seu aviso de privacidade publicado.
- [ ] Só endereços com confirmação dupla (o Herald exige isso): nunca importe uma lista comprada ou
      raspada da web.
- [ ] Endereços que deram bounce continuam inativos (o Herald os marca nas recusas permanentes);
      com o Resend, confira também no painel os bounces assíncronos e as reclamações, e remova
      esses endereços com `herald subscribers unsubscribe`.
- [ ] Taxa de reclamação de spam abaixo de 0,3% (o limite do Gmail; mire em menos de 0,1%).
      Acompanhe no [Google Postmaster Tools](https://postmaster.google.com/).
- [ ] Aqueça um domínio novo: algumas dezenas de destinatários nos primeiros dias, depois aumente.
- [ ] Envie num horário fixo todo dia; picos repentinos parecem spam.
- [ ] Teste antes de entrar no ar: envie para o [mail-tester.com](https://www.mail-tester.com/) e
      para as suas próprias contas do Gmail, do Outlook e do Apple Mail, no modo claro e no escuro.

## O que o template faz por você

- Layout em tabela com estilos inline, uma coluna de 600 px e um wrapper para o Outlook (MSO); sem
  scripts, sem web fonts, sem pixels de rastreamento, sem rastreamento de cliques.
- Paletas clara e escura da marca (`prefers-color-scheme` e o modo escuro do Outlook.com); os
  clientes que invertem as cores por conta própria ainda mantêm um contraste legível.
- Um preheader oculto com as primeiras manchetes, para que a prévia na caixa de entrada seja útil.
- Uma alternativa em texto puro (links como `label (url)`).
- O HTML fica abaixo do limite de corte de 102 KB do Gmail, a partir do qual o Gmail esconde o
  resto da mensagem e o link de cancelamento de inscrição. Um briefing longo demais para isso
  (cerca de 50 notícias) mostra tantas seções inteiras quanto couberem, depois um aviso e, com
  `site.enabled` e `site.base_url`, um link para a página do briefing completo. A parte em texto
  puro sempre traz o briefing inteiro.
- O logo é um PNG (o Gmail não mostra SVG): `logo_url`, ou `email-logo.png` /
  `email-logo-dark.png`, que o site estático grava junto aos briefings quando `site.enabled` e
  `site.base_url` estão definidos. Sem nenhum dos dois, o nome aparece em texto.

## Teste localmente com o Mailpit

O [Mailpit](https://mailpit.axllent.org/) é um servidor SMTP local com uma caixa de entrada na web,
útil para ver o email antes de mandá-lo para alguém. É uma verificação manual, fora da suíte de
testes e do CI; o `scripts/e2e-local.sh email` faz isso automaticamente (veja
[release-checklist.md](release-checklist.md)).

```bash
docker run --rm -d --name mailpit -p 8025:8025 -p 1025:1025 axllent/mailpit
```

Aponte o notifier de email para ele numa configuração descartável (não mexa na real):

```json
{ "type": "email", "enabled": true, "languages": ["pt-BR"], "transport": "smtp",
  "smtp_host": "127.0.0.1", "smtp_port": 1025, "starttls": false,
  "from": "Herald <herald@example.com>",
  "unsubscribe_base_url": "https://example.com/unsubscribe" }
```

Adicione-se com `herald subscribers add you@example.com --lang pt-BR --confirmed`, rode
`herald run` com um `data_dir` temporário e abra <http://localhost:8025>. O Mailpit mostra o HTML,
a parte em texto puro, os cabeçalhos (`List-Unsubscribe`, `List-Unsubscribe-Post`) e um relatório
de compatibilidade do HTML por cliente de email. Pare-o com `docker stop mailpit`.
