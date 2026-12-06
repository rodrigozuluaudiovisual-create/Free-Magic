# Identidade visual

Inspirada em softwares de pós-produção cinematográfica: a imagem é a protagonista, a interface recua.

## Princípios

- **Dark mode padrão**, sem modo claro na v1 (avaliação de cor exige fundo neutro escuro).
- **Grafite e preto** em camadas; o violeta aparece só em estados ativos, foco e ações primárias.
- **Densidade profissional**: fonte de 13 px, controles de 28–32 px, painéis fixos.
- **Animações curtas** (150–260 ms), desativadas com `prefers-reduced-motion`.
- **Honestidade**: estados “Planejado · Fase N” visíveis; nunca controles decorativos.

## Tokens (`frontend/src/index.css`)

| Token | Valor | Uso |
|---|---|---|
| `base` | `#09090b` | fundo da janela |
| `canvas` | `#0d0d10` | área de visualização |
| `panel` | `#121216` | barras e painéis |
| `elevated` | `#1a1a20` | cartões, campos |
| `hover` | `#222229` | hover |
| `line` / `line-strong` | `#26262e` / `#34343d` | bordas |
| `fg` / `muted` / `subtle` | `#ececf1` / `#9a9aa6` / `#6b6b77` | texto |
| `accent` | `#8b5cf6` | violeta principal |
| `accent-soft` | `#a78bfa` | ícones/textos ativos |
| `accent-glow` | violeta 18% | fundo de itens ativos |
| `magenta` | `#c026d3` | fim do gradiente da marca |

## Layout

```
┌──────────────────────────────────────────────────────────────┐
│ Marca │ Módulo ativo · descrição · fase           (TopBar)   │
├────┬────────────────────────────────────────┬────────────────┤
│ S  │ barra de ferramentas do módulo         │  Inspetor      │
│ i  ├────────────────────────────────────────┤  (arquivo,     │
│ d  │                                        │  parâmetros,   │
│ e  │        área de visualização            │  estado)       │
│ b  │                                        │                │
│ a  ├────────────────────────────────────────┤                │
│ r  │ zoom · coordenadas · tela cheia        │                │
├────┴────────────────────────────────────────┴────────────────┤
│ backend · plataforma                              versão     │
└──────────────────────────────────────────────────────────────┘
```

## Marca

Losango facetado (prisma/lente) em gradiente lilás → violeta → magenta, com faísca branca central.
Arquivo: `frontend/public/favicon.svg` e componente `LogoMark`. Ícones do app (`.ico`/`.icns`) serão gerados
a partir dele na Fase 2 com `tauri icon`.

Ícones de interface: **Lucide**, traço 1.75.
