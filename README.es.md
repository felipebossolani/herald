<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">Las noticias, antes de que se enfríe el café.</h3>

<p align="center">Herald lee cientos de fuentes para que tú leas una sola página.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Release"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Imagen Docker en GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="Licencia MIT"></a>
  <a href="https://herald.day/es/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Sitio web"></a>
  <a href="https://herald.day/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fdocs-1a1a1a" alt="Documentación"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <b>Español</b> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.de.md">Deutsch</a></p>

Herald es un resumen informativo diario de código abierto que se ejecuta en tu propia máquina.
Cada mañana lee sitios de noticias, newsletters y datos oficiales, se queda con lo que importa en
las categorías que sigues y te entrega una página breve, con la fuente de cada noticia, en
portugués de Brasil y en inglés por defecto, o en otros diez idiomas, del español y el alemán al japonés y el coreano
([output languages](docs/configuration.md#output-languages)).

**[Lee un briefing real](https://herald.day/sample/)** (en inglés) antes de instalar nada: un día
fijo, tal como lo escribió Herald.

## Cómo es una mañana

> **Herald — lunes, 30 de noviembre de 2026**<br>
> <sub>4 noticias seleccionadas de 4112 publicaciones en 262 fuentes.</sub>
>
> **ECONOMÍA DE BRASIL**
>
> **El desempleo baja al 5,1 % en el trimestre hasta octubre**<br>
> La encuesta PNAD del IBGE situó la tasa de desocupación en el 5,1 % en el trimestre cerrado en
> octubre, 0,2 puntos menos que en el trimestre hasta julio y 0,4 puntos menos que un año antes.
> La subutilización se ubicó en el 12,7 %.<br>
> ***Por qué importa:*** Un mercado laboral ajustado es una de las presiones que el Copom sopesa
> al decidir cuánto tiempo mantener altas las tasas.<br>
> <sub>Fuentes: [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **REGULACIÓN EN EE. UU.**
>
> **La SEC eleva los umbrales que definen a los fondos y asesores pequeños**<br>
> Una norma definitiva actualiza las definiciones de "entidad pequeña" que se usan bajo la
> Regulatory Flexibility Act: umbrales de activos más altos, con ajustes futuros por inflación, y
> sin criterio de activos totales para los asesores.<br>
> ***Por qué importa:*** Estas definiciones deciden qué empresas reciben un análisis de impacto
> propio cuando la SEC redacta nuevas normas.<br>
> <sub>Fuentes: [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **AGENDA**
>
> mié 2/12 · IBGE: PIB del tercer trimestre<br>
> mié 9/12 · Empieza la reunión del FOMC (decisión el 10/12)<br>
> vie 11/12 · IBGE: inflación IPCA de noviembre

<sub>Un fragmento de la edición de ejemplo del [sitio web](https://herald.day/es/),
compuesta a mano con los datos grabados en las pruebas de Herald. No es una ejecución real.</sub>

## Dónde te llega

Activa tantos de los 12 canales como quieras; cada uno elige sus propios idiomas.

- **Chat**: [Telegram](docs/channels.md#telegram-in-five-minutes) (y un [bot para suscriptores](docs/channels.md#telegram-bot-for-subscribers)) · [WhatsApp](docs/channels.md#whatsapp-official-cloud-api) (Cloud API oficial) · [Slack](docs/channels.md#slack-and-discord) · [Discord](docs/channels.md#slack-and-discord) · [Microsoft Teams](docs/channels.md#microsoft-teams-workflows-webhook) · [Google Chat](docs/channels.md#google-chat-space-webhook) · [Matrix](docs/channels.md#matrix)
- **Móvil**: [ntfy](docs/channels.md#phone-push-ntfy-and-pushover) · [Pushover](docs/channels.md#phone-push-ntfy-and-pushover)
- **Correo**: [Email](docs/channels.md#email-subscribers) a suscriptores confirmados, por SMTP o Resend
- **Web**: [Sitio estático con RSS, Atom y JSON Feed](docs/channels.md#static-site-and-feeds) · [webhook JSON firmado](docs/channels.md#webhook-for-agents)
- **Agentes**: El servidor [`herald-mcp`](docs/mcp.md) ofrece a agentes y bots de chat el resumen, la búsqueda en el historial y cada etapa del pipeline, con [recetas](docs/integrations/README.md) para Claude, OpenClaw, Hermes, OpenBot y n8n

## Por qué Herald

- **Brasil primero, y también el mundo.** 52 categorías entre Brasil, América Latina, EE. UU.,
  Europa, Asia-Pacífico, Oceanía, Oriente Medio y África, Canadá y el mundo, además de temas
  como ciencia, salud, clima, ciberseguridad, defensa, cultura, videojuegos y viajes. Hay unas 2.900 fuentes catalogadas, desde redacciones hasta el BCB, el IBGE,
  la CVM, la SEC y la Fed; unas 1.580 se consultan por defecto.
- **Cada noticia una vez, con sus fuentes.** La misma noticia contada por veinte medios se
  convierte en una sola entrada. Los enlaces los pone el código, nunca el modelo, así que no puede
  inventarse una fuente.
- **Tu máquina.** Una tarea, no un servidor: se ejecuta de madrugada, entrega y termina. Sin
  telemetría ni cuentas; los datos de los suscriptores quedan en una base de datos local que tú
  controlas.
- **Tu suscripción de IA o tu clave de API.** Usa tu suscripción de Claude o de ChatGPT a través
  del CLI original en el que ya iniciaste sesión, con todas las herramientas desactivadas; una
  clave de API (Anthropic, OpenAI, Gemini, OpenRouter, OpenCode); un modelo local de Ollama; o
  ningún modelo. Una ejecución completa con claves de API cuesta bastante menos de US$ 1.
- **Los medios primero.** Herald sigue el robots.txt en cada redirección y respeta los límites de
  acceso. Nunca se salta un muro de pago: una fuente con paywall aporta el titular y la entradilla,
  nada más.
- **Código abierto.** Licencia MIT, © Felipe Bossolani.

## Inicio rápido

**Con un agente de IA.** Pega esta línea en Claude Code, Codex, Gemini CLI o cualquier otro
agente de código que pueda ejecutar comandos. Te hace unas pocas preguntas, lo configura
todo y te deja las claves a ti ([cómo funciona](docs/install-with-an-agent.md)):

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**A mano.** Solo necesitas Docker. Prepara una carpeta para tu configuración, una sola vez:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Después, tres comandos:

```bash
herald init        # elige el proveedor de IA y tus categorías; pon la clave del proveedor en .env
herald --dry-run   # genera el resumen de hoy en data/briefings/ y no envía nada
herald             # la ejecución real: entrega en los canales que activaste
```

¿Aún no tienes clave? Elige `none` en `herald init`: recibes un resumen hecho con el texto de los
feeds, sin ningún modelo. Las noticias quedan en el idioma de su fuente, sin traducir: solo los
títulos de las secciones siguen el idioma del resumen. Para usar una suscripción de Claude o de ChatGPT, instala desde el
código fuente con uv (consulta [Getting started](docs/getting-started.md#install-from-source)).

## Próximos pasos

La documentación de referencia está publicada en **[herald.day/docs](https://herald.day/docs/)** y en `docs/`, en inglés, y en portugués de Brasil en [herald.day/pt/docs](https://herald.day/pt/docs/) y `docs/pt-BR/`.

| Guía | Qué contiene |
|---|---|
| [Getting started](docs/getting-started.md) | Cómo funciona una ejecución, instalación con Docker y desde el código fuente, todos los comandos |
| [Install with an agent](docs/install-with-an-agent.md) | El prompt de una línea, qué pregunta y qué hace el agente, qué no hace nunca |
| [Configuration](docs/configuration.md) | Categorías, tamaño del resumen, watchlists, la agenda, la referencia de `config.json` |
| [AI providers](docs/providers.md) | Claves de API, modelos locales, suscripciones de Claude y ChatGPT, `claude setup-token` |
| [Channels](docs/channels.md) | Cómo configurar cada canal, probar uno sin cuenta, alertas de fallo |
| [Scheduling](docs/scheduling.md) | cron, Docker, GitHub Actions |
| [Sources](docs/sources.md) | El catálogo, cómo añadir una fuente, tipos de plugin, credenciales de API, salud de las fuentes |
| [MCP server](docs/mcp.md) e [integraciones](docs/integrations/README.md) | Herald dentro de agentes y bots de chat |
| [Development](docs/development.md) | Pruebas en Docker, la prueba de extremo a extremo local, versiones |

Ver también: [arquitectura](docs/architecture.md) · [privacidad y LGPD](docs/privacy.md) ·
[informe de fuentes](docs/sources-report.md) · [marca](docs/brand/README.md) ·
[changelog](CHANGELOG.md)

## Cómo contribuir

Las issues y los pull requests son bienvenidos. Abre una issue antes de cualquier cambio que vaya
más allá de una corrección pequeña, para acordar el enfoque. [`CONTRIBUTING.md`](CONTRIBUTING.md)
explica cómo ejecutar las pruebas en Docker y las reglas que sigue todo cambio.

## Licencia

MIT © Felipe Bossolani
