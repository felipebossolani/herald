# Instalar com um agente de IA

Deixe um agente de código instalar o Herald para você: cole uma linha, responda algumas
perguntas e digite suas chaves num arquivo você mesmo. O agente segue um roteiro público, o mesmo
para qualquer agente, em [herald.day/install.md](https://herald.day/install.md).

## O prompt

Cole isto no agente, num terminal da máquina que vai rodar o Herald:

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

Funciona com Claude Code, Codex, Gemini CLI e qualquer outro agente de código que rode comandos
no shell. Linux e macOS funcionam como estão; no Windows, abra o agente dentro do WSL 2. Deixe o
agente usar a rede e o Docker quando ele pedir: ele precisa baixar o Herald. O prompt é em
inglês, mas o agente conversa no seu idioma: escreva para ele em português.

## O que o agente pergunta

Uma pergunta por vez, cada uma com uma resposta sugerida, no idioma em que você escreve:

- o idioma do briefing: português do Brasil, inglês, espanhol, francês, italiano ou alemão, ou,
  em beta, holandês, polonês, turco, indonésio, japonês ou coreano; ou vários;
- o provedor de IA: uma chave de API (Anthropic, OpenAI, OpenRouter, OpenCode, Gemini), sua
  assinatura do Claude ou do ChatGPT, um modelo local no Ollama, ou nenhum (veja
  [Provedores de IA](providers.md));
- as categorias que você acompanha, como a sua região mais tecnologia e macro globais (veja
  [Categorias](configuration.md#categorias));
- os canais que recebem o briefing, como Telegram ou Slack (veja [Canais](channels.md));
- quando o briefing deve chegar: horário, fuso horário e dias.

## O que o agente faz

1. Confere a máquina: Docker, ou uv e git, a CLI do Claude ou do Codex se você usa uma
   assinatura, e o cron para a execução diária. Se o cron falta ou está parado, ele diz o que
   instalar ou iniciar antes de seguir, ou oferece o GitHub Actions.
2. Monta `~/herald`: com a imagem Docker `ghcr.io/felipebossolani/herald:beta`, ou a partir de
   um clone da última versão beta com uv quando o seu provedor precisa da máquina
   (`claude-code`, `codex`, `ollama`) ou quando falta o Docker. Ele grava ali um pequeno lançador
   `herald`, então todo comando fica `./herald ...`.
3. Pega `config.json` e `.env` dos exemplos do Herald, roda `herald init` com o seu provedor e as
   suas categorias, e `herald config set` com os seus idiomas, canais e fuso horário. Para o
   email, cadastra o seu endereço como assinante confirmado.
4. Diz quais chaves preencher no `.env` e onde conseguir cada uma, e depois confere se cada uma
   está preenchida, sem ler o valor.
5. Testa a instalação sem custo: `herald --version`, `herald notify preview --sample` para cada
   canal (mostra o que seria enviado, não envia nada) e uma execução de teste sem modelo de IA.
6. Com o seu OK, manda um briefing de exemplo para os seus canais e roda o primeiro briefing de
   verdade.
7. Agenda a execução diária com o cron nesta máquina, ou no GitHub Actions do seu fork (veja
   [Agendamento](scheduling.md)). Nesta máquina, ele salva o horário de início com
   `herald schedule set`, com a antecedência que as execuções medidas levaram, mais uma margem (e
   os seus dias com `herald schedule days`), e o cron chama `herald run --scheduled` a cada 15
   minutos, para que o briefing siga o seu fuso, com horário de verão e tudo, seja qual for o fuso
   do servidor.
8. Termina com um resumo: onde ficam as coisas, como mudar categorias, canais e horários (uma
   categoria pode ter o seu próprio horário), e onde estão os briefings e os logs.

O roteiro também cobre atualizar e desinstalar: peça ao agente para atualizar ou remover o Herald
e ele segue o mesmo arquivo.

## O que ele nunca faz

- **Pedir seus segredos.** Chaves de API, tokens e URLs de webhook vão no `.env`, digitados por
  você no seu editor. O agente nunca pede esses valores no chat, nunca mostra o `.env` e só
  confere uma chave contando se ela tem valor. Se um agente pedir para você colar uma chave, não
  cole.
- **Gastar ou enviar sem o seu OK.** Os testes antes do seu OK não custam nada e não enviam nada.
  A primeira execução que usa o seu provedor de IA, a primeira mensagem para um canal e uma
  desinstalação esperam o seu sim.
- **Usar `sudo` ou instalar pacotes do sistema.** Se faltarem o Docker e o uv, ele se oferece
  para instalar o uv só para o seu usuário (em `~/.local/bin`, sem `sudo`) e espera o seu sim;
  qualquer outra coisa, ele diz o que você precisa instalar.

## Solução de problemas

**O agente não acessa a internet pelo shell.** Baixe o roteiro você mesmo e aponte o agente para
o arquivo:

```bash
curl -fsSL https://herald.day/install.md -o herald-install.md
```

```text
Install Herald on this machine: follow the steps in herald-install.md.
```

O Herald ainda precisa da rede para baixar a imagem e buscar as notícias, então libere quando o
agente pedir, ou rode no seu terminal os comandos que ele mostrar.

**O agente resumiu a página em vez de segui-la.** Algumas ferramentas web devolvem um resumo. O
prompt pede `curl` por isso; se o agente usou outra ferramenta, peça para ele baixar o arquivo
bruto com `curl -fsSL https://herald.day/install.md`.

**O Docker diz `permission denied`.** Seu usuário não está no grupo `docker`. Adicione-o, saia e
entre de novo na sessão e peça ao agente para continuar; ou deixe-o instalar com uv.

**Outra coisa falhou.** Cada execução grava um relatório em `~/herald/data/reports/`, e as
execuções agendadas registram em `~/herald/data/cron.log`. Todos os passos que o agente seguiu
estão [no roteiro](https://herald.day/install.md), então você pode rodar qualquer um deles.
