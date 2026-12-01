# Guia de marca do Herald (v1)

O nome Herald vem do arauto da cidade, que lia as notícias em voz alta na praça ao amanhecer. A
identidade se inspira nisso e na página impressa: tipo serifado de jornal, tinta sobre papel,
bastante espaço em branco e uma única cor de destaque quente, o sol nascendo.

Os arquivos `-dark` são desenhados na cor paper para fundos escuros, então nesta página só
aparecem no tema escuro.

## Símbolo

<img src="../../brand/mark.svg" alt="Símbolo do Herald" width="128"> <img src="../../brand/mark-dark.svg" alt="Símbolo do Herald, escuro" width="128">

Um **H** serifado, com serifas de transição curva. A barra horizontal é o horizonte, e o sol nasce
dentro dela. A ideia é só essa, então não há raios, brilhos nem linhas extras.

| Arquivo | Uso |
|---|---|
| [`mark.svg`](../../brand/mark.svg) | Símbolo em fundos claros (ink + sunrise) |
| [`mark-dark.svg`](../../brand/mark-dark.svg) | Símbolo em fundos escuros (paper + sunrise) |
| [`favicon.svg`](../../brand/favicon.svg) | 16 a 32 px: aba do navegador, avatares de app e de bot. Um quadrado ink com um H simplificado, desenhado na grade de pixels de 16 px. |

<img src="../../brand/favicon.svg" alt="Favicon" width="32"> <img src="../../brand/favicon.svg" alt="Favicon em 16 px" width="16">

## Logotipo e assinatura visual

<img src="../../brand/wordmark.svg" alt="Logotipo do Herald" width="240">

<img src="../../brand/lockup.svg" alt="Assinatura visual do Herald" width="320">

<img src="../../brand/lockup-dark.svg" alt="Assinatura visual do Herald, escura" width="320">

| Arquivo | Uso |
|---|---|
| [`wordmark.svg`](../../brand/wordmark.svg) | Só o nome, quando o símbolo já está por perto |
| [`lockup.svg`](../../brand/lockup.svg) | Símbolo + logotipo, a assinatura padrão (README, cabeçalho do site, email) |
| [`lockup-dark.svg`](../../brand/lockup-dark.svg) | O mesmo em fundos escuros |

O logotipo é composto em Source Serif 4 Display Semibold e convertido em curvas, então nunca
depende de uma fonte instalada. Na assinatura visual, a altura das maiúsculas do logotipo é 80% do
H do símbolo, e as maiúsculas ficam centralizadas nele.

## Card social

<img src="../../brand/social-card.svg" alt="Card social do Herald" width="640">

[`social-card.svg`](../../brand/social-card.svg) tem 1280 × 640, o tamanho do social preview do
GitHub. O chapéu, o slogan e o rodapé usam Source Serif 4 Semibold (maiúsculas de 18 px com
espaçamento de 2,2 px, e 20 px) e Source Serif 4 Display Regular (34 px); a manchete é Display
Semibold em 92 px. Todo o texto é convertido em curvas. Não ponha no texto nada que envelheça,
como uma lista de idiomas ou o número de fontes de notícias, e aponte para `herald.day`, não para o
repositório.

Exporte para [`site/social-card.png`](../../../site/social-card.png) (por exemplo
`rsvg-convert -w 1280 social-card.svg -o ../../site/social-card.png`, depois `pngquant` e
`optipng`; mantenha abaixo de 300 KB). O GitHub só aceita upload de PNG/JPG, então suba o mesmo
arquivo nas configurações do repositório como social preview. As páginas do site não usam esse
arquivo: cada uma tem o próprio card Open Graph.

## Cards Open Graph

<img src="../../../site/og/en/home.png" alt="Card Open Graph da página inicial em inglês" width="600">

Cada página do herald.day, em cada idioma, tem o próprio card de 1200 × 630 (o tamanho Open Graph
de 1,91:1 que Facebook, LinkedIn e WhatsApp esperam) em `site/og/<lang>/<page>.png`, por exemplo
`site/og/pt/story.png`. Ele segue o card social: a assinatura visual; o chapéu da página em
maiúsculas de Source Serif 4 Semibold (18 px, espaçamento de 2,2 px); o `h1` da página em Display
Semibold, no maior tamanho que caiba em duas linhas (de 92 px a 64 px; três linhas só abaixo
disso); uma linha curta em Display Regular (34 px, no máximo duas linhas, sem encostar no sol); e
o rodapé com `herald.day`. Todo o texto é convertido em curvas.

[`scripts/og-cards.sh`](../../../scripts/og-cards.sh) gera todos. Ele monta uma imagem descartável
(librsvg, pngquant, optipng, fontTools, uharfbuzz e Source Serif 4 4.005 fixados por checksum) e
depois roda [`scripts/og_cards.py`](../../../scripts/og_cards.py), que lê o chapéu e o `h1` de cada
página, compõe o card, exporta abaixo de 150 KB e aponta para ele as tags `og:image`,
`twitter:image`, de tamanho e de alt da página (e o `image` do JSON-LD das páginas iniciais). O alt
é traduzido para cada idioma e lê a manchete e a linha do card. A linha curta, o rodapé e o modelo
do alt ficam numa tabela no topo de `og_cards.py`, sem nada que envelheça.

Rode de novo sempre que o chapéu ou o `h1` de uma página mudar. Uma página nova precisa da sua
linha em `LINES`; um idioma novo também precisa de `FOOTER` e `ALT`. O script para antes de gravar
qualquer coisa se faltar um texto ou se ele não couber. `tests/test_pages_site.py` confere se cada
página aponta para o próprio card, com 1200 × 630 e abaixo do limite de tamanho.

A documentação de referência tem um card por idioma, `site/og/en/docs.png` para `/docs/` e
`site/og/pt/docs.png` para `/pt/docs/`, cada um feito a partir da sua página índice;
`scripts/build_docs.py` aponta todos os guias para o card do idioma deles, com o mesmo alt.

## Área de proteção e tamanho mínimo

- **Área de proteção:** deixe pelo menos **X** livre em todos os lados do símbolo ou da assinatura
  visual, sendo X a altura do sol (9 unidades na grade de 64 unidades do símbolo, cerca de 14% da
  altura do H). Os arquivos SVG já incluem parte dela como margem. Não ponha nenhum outro texto,
  logo ou fio dentro dela.
- **Tamanho mínimo:**
  - símbolo: 24 px de altura. Abaixo disso, use `favicon.svg`, que é desenhado para 16 e 32 px.
  - assinatura visual: 120 px de largura.
  - logotipo: 64 px de largura.

## Usos incorretos

Não:

- mude a cor do sol nem use qualquer cor que não esteja na paleta;
- acrescente degradês, sombras, brilhos, contornos, faíscas ou raios;
- estique, incline, gire ou mude o espaçamento do símbolo ou das letras;
- ponha o símbolo de fundo claro sobre um fundo escuro ou carregado (use o arquivo `-dark`), nem o
  símbolo sobre uma foto;
- refaça o logotipo em outra fonte nem o redigite como texto editável;
- tire o sol de dentro do H nem separe o H do seu sol;
- acrescente "com IA" ou qualquer outro selo ao logo.

## Paleta

Referência oficial: [`palette.json`](../../brand/palette.json).

| Nome | Hex | Papel |
|---|---|---|
| ink | `#1a1a1a` | Texto e símbolo sobre fundo claro; fundo escuro |
| paper | `#f6f1e7` | Fundo padrão; texto e símbolo sobre fundo escuro |
| sunrise | `#e2572b` | O único destaque: o sol, fios, realces, texto grande |
| ember | `#b8431c` | Destaque para texto pequeno e links sobre paper |
| press | `#5c574f` | Texto secundário sobre paper |
| fog | `#a39e94` | Texto secundário sobre ink |

Contraste (WCAG 2.1). O nível AA exige 4,5:1 para texto corrido e 3:1 para texto grande (24 px ou
mais, ou 18,66 px ou mais em negrito) e para elementos gráficos.

| Primeiro plano | sobre paper | sobre ink |
|---|---|---|
| ink | 15,46 (AAA) | n/a |
| paper | n/a | 15,46 (AAA) |
| sunrise | 3,31 (só texto grande e gráficos) | 4,67 (AA) |
| ember | 4,84 (AA) | 3,20 (só texto grande) |
| press | 6,36 (AA) | 2,43 (reprova) |
| fog | 2,37 (reprova) | 6,53 (AA) |

Então use sunrise no símbolo, nos fios e nas manchetes grandes sobre paper, e ember em textos
pequenos de destaque e links sobre paper. Sobre ink, sunrise é seguro em qualquer tamanho.

## Tipografia

As duas famílias são de código aberto, sob a SIL Open Font License. Referencie as fontes; não copie
os arquivos para o repositório.

- **Source Serif 4** (títulos e texto): manchetes, o próprio briefing, o logotipo.
  <https://github.com/adobe-fonts/source-serif> ·
  <https://fonts.google.com/specimen/Source+Serif+4>. Use o tamanho óptico Display a partir de
  32 px e Semibold nas manchetes.
- **IBM Plex Sans** (interface): rótulos, botões, tabelas, metadados, chapéus em versalete.
  <https://github.com/IBM/plex> · <https://fonts.google.com/specimen/IBM+Plex+Sans>

Pilhas de fallback:

```css
--font-serif: "Source Serif 4", Georgia, "Times New Roman", serif;
--font-sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
```

## Manchete e slogan

Cada idioma foi escrito por conta própria, não traduzido de outro. ★ marca a recomendação.

**English**

| | Manchete | Slogan |
|---|---|---|
| ★ | The news, before the coffee cools. | Herald reads hundreds of sources so you can read one page. |
| | Your morning, read aloud. | Every story that matters, once, with its sources. |
| | What happened while you slept. | A daily briefing that keeps the facts and drops the noise. |

**Português (Brasil)**

| | Manchete | Slogan |
|---|---|---|
| ★ | O que importa, antes do primeiro café. | O Herald lê centenas de fontes para você ler uma página só. |
| | Bom dia. Eis as notícias. | Cada notícia uma vez, com a fonte do lado. |
| | Sua manhã, anunciada. | Fato primeiro, opinião nenhuma. |

**Español**

| | Manchete | Slogan |
|---|---|---|
| ★ | Lo esencial, antes del primer café. | Herald lee cientos de fuentes para que tú leas una sola página. |
| | Las noticias, antes de que se enfríe el café. | Cada noticia una vez, con sus fuentes al lado. |
| | Lo que importa, antes del café. | Una sola página cada mañana, con las fuentes a la vista. |

**Français**

| | Manchete | Slogan |
|---|---|---|
| ★ | L’essentiel, avant que le café refroidisse. | Herald lit des centaines de sources pour que vous n’ayez qu’une page à lire. |
| | L’actualité, le temps d’un café. | Chaque information une fois, sa source à côté. |
| | Ce qui s’est passé pendant votre sommeil. | Les faits du jour, sans le bruit. |

**Italiano**

| | Manchete | Slogan |
|---|---|---|
| ★ | Le notizie, il tempo di un caffè. | Herald legge centinaia di fonti, a te basta una pagina. |
| | Quello che conta, prima del caffè. | Ogni notizia una volta sola, con la sua fonte accanto. |
| | Buongiorno. Ecco le notizie. | Prima i fatti, il rumore resta fuori. |

**Deutsch**

| | Manchete | Slogan |
|---|---|---|
| ★ | Das Wichtigste, bevor der Kaffee kalt wird. | Herald liest Hunderte Quellen, damit Sie nur eine Seite lesen. |
| | Die Welt am Morgen, auf einer Seite. | Jede Meldung einmal, mit ihren Quellen. |
| | Was geschah, während Sie schliefen. | Ein tägliches Briefing: die Fakten, ohne das Rauschen. |

## Voz e tom

O Herald fala como um bom editor da manhã: breve, factual, calmo, um pouco caloroso.

| Faça | Não faça |
|---|---|
| Comece pelo fato: quem, o quê, quanto. | Abrir com alarde ("enorme", "divisor de águas", "você não vai acreditar"). |
| Use frases curtas e palavras simples. | Dizer "com IA", "revolucionário" ou "desbloqueie". |
| Cite a fonte e ponha o link para ela. | Afirmar o que as fontes não dizem ou especular sobre motivações. |
| Escreva cada idioma como um nativo, com as próprias expressões. | Traduzir palavra por palavra ou misturar idiomas na mesma frase. |
| Diga "nada de importante aconteceu" quando for o caso. | Encher linguiça num dia fraco, pôr emoji ou usar ponto de exclamação. |

## Aplicação neste repositório

- Cabeçalho do README (`README.md` e todos os `README.*.md`): a assinatura visual, nas variantes
  clara e escura.
- Social preview do GitHub: `social-card.svg`, exportado para `site/social-card.png` e enviado
  pelo mantenedor.
- Avatar do bot do Telegram: use `favicon.svg` exportado em 512 px.
- Site do projeto (`site/`): `favicon.svg` é o ícone da aba. `favicon.ico` (16, 32 e 48 px),
  `favicon-32.png`, `icon-192.png` e `icon-512.png` são o `favicon.svg` exportado nesses tamanhos;
  `apple-touch-icon.png` (180 px) é o mesmo desenho num quadrado, em 80%, já que o próprio iOS
  arredonda os cantos. `og/<lang>/<page>.png` são os cards Open Graph (veja acima).
