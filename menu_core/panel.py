"""Tema "panel": banner grande sombreado e um painel com logo e informações.

Layout da tela inicial::

    ██╗    ██╗███████╗ ...            <- banner (cheio em "art", sombra em "muted")

    ╭── WS.System v1.0 (2026-11-28) · @autor · descrição ─────────╮
    │ ⠀⢀⣴⣾⣿⣿⣿⣷⣄     OS: Windows 11 Pro 25H2 AMD64                │
    │ ⢀⢾⣿⣿⣿⠿⣿⣿⡏     Host: ...                                    │
    │ ...          ...  (estilo neofetch, veja sysinfo.py)       │
    │                                                            │
    │              /ex Exemplo · /sub Submenu ► · /exit sair     │
    ╰────────────────────────────────────────────────────────────╯

Os submenus usam o mesmo painel, sem banner e sem logo. O prompt de duas
linhas é o mesmo do Chan-vy. Como no renderer base, nada aqui escreve na
tela: tudo devolve listas de linhas já coloridas.
"""

from __future__ import annotations

from itertools import groupby
from typing import Callable

from . import sysinfo
from .config import Item
from .helpers import display_width
from .renderer import Renderer

BOX_UNICODE = {"tl": "╭", "tr": "╮", "bl": "╰", "br": "╯", "h": "─", "v": "│", "dot": " · "}
BOX_ASCII = {"tl": "+", "tr": "+", "bl": "+", "br": "+", "h": "-", "v": "|", "dot": " - "}

MAX_BOX = 100        # largura máxima do painel
MIN_RIGHT = 34       # coluna da direita mínima para o logo continuar visível
LOGO_GAP = 3         # espaço entre logo e coluna da direita

Seg = tuple  # (papel | None, texto)
Rows = list  # list[list[Seg]]


class PanelRenderer(Renderer):
    def __init__(self, config, palette, unicode: bool = True):
        super().__init__(config, palette, unicode)
        self.box = BOX_UNICODE if unicode else BOX_ASCII
        system = config.system
        # Substituível nos testes por uma função com dados fixos.
        self.sysinfo: Callable[[], list[tuple[str, str]]] = (
            lambda: sysinfo.collect(system.fields, host=system.host))

    # ------------------------------------------------------------ segmentos

    def _paint(self, role, text: str) -> str:
        return self.c(role, text) if role else text

    def _fit_segs(self, segs: list[Seg], width: int) -> tuple[str, int]:
        """Junta segmentos coloridos cortando em ``width`` colunas.

        Devolve o texto colorido e a largura visível usada.
        """
        if width <= 0:
            return "", 0
        total = sum(display_width(t) for _, t in segs)
        if total <= width:
            return "".join(self._paint(r, t) for r, t in segs), total
        ell = self.sym["ellipsis"]
        room = width - display_width(ell)
        if room <= 0:
            return self.c("muted", ell[:width]), min(width, len(ell))
        out, used = [], 0
        for role, text in segs:
            piece = ""
            for ch in text:
                w = display_width(ch)
                if used + w > room:
                    break
                piece += ch
                used += w
            out.append(self._paint(role, piece))
            if len(piece) < len(text):
                break
        out.append(self.c("muted", ell))
        return "".join(out), used + display_width(ell)

    def _wrap(self, groups: list[list[Seg]], width: int) -> Rows:
        """Junta grupos com " · ", quebrando linha entre grupos quando não cabe."""
        dot = [("muted", self.box["dot"])]
        dot_w = display_width(self.box["dot"])
        rows: Rows = []
        current: list[Seg] = []
        used = 0
        for group in groups:
            w = sum(display_width(t) for _, t in group)
            if current and used + dot_w + w > width:
                rows.append(current)
                current, used = [], 0
            if current:
                current, used = current + dot, used + dot_w
            current, used = current + group, used + w
        if current:
            rows.append(current)
        return rows

    # ------------------------------------------------------------ painel

    def _layout(self, left: list[str], width: int) -> tuple[int, int, bool, int]:
        """(largura da caixa, largura do logo, mostra logo?, largura da coluna direita)."""
        box_w = min(width - 1, MAX_BOX)
        inner = box_w - 4  # "│ " + conteúdo + " │"
        logo_w = max((display_width(line) for line in left), default=0)
        with_logo = bool(left) and inner - logo_w - LOGO_GAP >= MIN_RIGHT
        right_w = inner - (logo_w + LOGO_GAP if with_logo else 0)
        return box_w, logo_w, with_logo, right_w

    def _panel(self, title: list[Seg], left: list[str], rows: Rows | Callable[[int], Rows],
               width: int) -> list[str]:
        """Caixa com título na borda, ``left`` (logo) à esquerda e ``rows`` à direita.

        ``rows`` pode ser uma função da largura da coluna direita, para quem
        precisa quebrar linhas (o menu da tela inicial).
        """
        b = self.box
        box_w, logo_w, with_logo, right_w = self._layout(left, width)
        if callable(rows):
            rows = rows(right_w if box_w >= 8 else width - 1)
        if box_w < 8:  # sem espaço para moldura: só o conteúdo
            return [self._fit_segs(r, width - 1)[0] for r in rows]
        height = max(len(rows), len(left) if with_logo else 0)

        # Borda de cima: "╭── título ───…╮"
        lead = b["h"] * 2 + " "
        title_txt, title_w = self._fit_segs(title, box_w - 2 - len(lead) - 2)
        fill = box_w - 2 - len(lead) - title_w - (1 if title_w else 0)
        top = (self.c("muted", b["tl"] + lead) + title_txt
               + self.c("muted", (" " if title_w else "") + b["h"] * fill + b["tr"]))
        lines = [top]

        for i in range(height):
            cell = ""
            if with_logo:
                art = left[i] if i < len(left) else ""
                cell = self.c("art", art) + " " * (logo_w - display_width(art) + LOGO_GAP)
            text, used = self._fit_segs(rows[i], right_w) if i < len(rows) else ("", 0)
            cell += text + " " * (right_w - used)
            lines.append(self.c("muted", b["v"]) + " " + cell + " " + self.c("muted", b["v"]))

        lines.append(self.c("muted", b["bl"] + b["h"] * (box_w - 2) + b["br"]))
        return lines

    def _heading(self, text: str, extra: str = "") -> list[Seg]:
        segs: list[Seg] = [("text", text)]
        if extra:
            segs.append(("muted", f" ({extra})"))
        return segs

    # ------------------------------------------------------------ banner e logo

    def _shade(self, line: str) -> str:
        """Cheios na cor ``art``; traços de caixa (a sombra do ANSI Shadow) em ``muted``."""
        def role(ch: str):
            if ch == " ":
                return None
            return "muted" if "─" <= ch <= "╿" else "art"
        return "".join(self._paint(r, "".join(g)) for r, g in groupby(line, key=role))

    def banner(self, width: int) -> list[str]:
        ap = self.cfg.appearance
        if not ap.show_banner:
            return []
        art = [line.rstrip() for line in ap.banner.splitlines()]
        art_w = max((display_width(line) for line in art), default=0)
        if art and art_w < width and (self.unicode or all(line.isascii() for line in art)):
            lines = [self._shade(line) for line in art]
        else:
            lines = self.boxed_title(self.cfg.app.name, width)
        return lines + [""]

    def _logo(self) -> list[str]:
        ap = self.cfg.appearance
        if not ap.show_logo or not ap.logo:
            return []
        art = [line.rstrip() for line in ap.logo.splitlines()]
        if not self.unicode and not all(line.isascii() for line in art):
            return []  # braille/blocos sem Unicode viram "?": melhor esconder
        return art

    # ------------------------------------------------------------ tela inicial

    def _home_title(self) -> list[Seg]:
        app, ap = self.cfg.app, self.cfg.appearance
        segs: list[Seg] = [("text", app.name)]
        if ap.show_version and app.version:
            segs.append(("text", f" v{app.version}"))
        if ap.show_last_update and app.last_update:
            segs.append(("muted", f" ({app.last_update})"))
        for value, role in ((app.author, "secondary"), (app.description, "muted")):
            if value:
                segs += [("muted", self.box["dot"]), (role, value)]
        return segs

    def _info_rows(self) -> Rows:
        """``Rótulo: valor`` no estilo neofetch."""
        if not self.cfg.system.enabled:
            return []
        rows = [[("primary", label), ("text", ": "), ("text", value)] for label, value in self.sysinfo()]
        return rows + [[]] if rows else []

    def _menu_groups(self, menu: Item, depth: int) -> list[list[Seg]]:
        """Cada opção como ``/slug Título`` e os comandos de navegação."""
        groups = []
        for it in menu.items:
            group: list[Seg] = [("primary", f"/{it.slug}"), ("text", f" {it.title}")]
            if it.kind == "submenu":
                group.append(("secondary", self.sym["submenu"]))
            groups.append(group)
        return groups + self._command_groups(depth)

    def _command_groups(self, depth: int) -> list[list[Seg]]:
        t = self.texts
        pairs = []
        if depth > 1:
            pairs.append(("/back", t["back"].lower()))
        if depth > 0:
            pairs.append(("/menu", t["home"].lower()))
        pairs += [("/help", t["help"]), ("/exit", t["exit"].lower())]
        return [[("primary", cmd), ("muted", f" {label}")] for cmd, label in pairs]

    def _home_rows(self, right_w: int) -> Rows:
        return self._info_rows() + self._wrap(self._menu_groups(self.cfg.root, 0), right_w)

    # ------------------------------------------------------------ submenus

    def _sub_title(self, stack: list[Item]) -> list[Seg]:
        segs: list[Seg] = [("muted", " / ".join(m.title for m in stack[:-1]) + " / ")]
        return segs + [("text", stack[-1].title)]

    def _sub_rows(self, menu: Item, depth: int, right_w: int) -> Rows:
        rows: Rows = []
        if menu.description:
            rows += [[("muted", menu.description)], []]
        count = f"{self.sym['atom']} {menu.leaf_count()}" if self.cfg.appearance.show_count else ""
        rows.append(self._heading(self.texts["tools_title"], count))
        # "[01] · Zalgo Generator — descrição": números com 2 dígitos (ou mais,
        # se houver 100+ itens); "1", "01" e "/slug" escolhem a opção.
        digits = max(2, len(str(len(menu.items))))
        title_w = max(len(it.title) + (len(self.sym["submenu"]) if it.kind == "submenu" else 0)
                      for it in menu.items)
        dash = " — " if self.unicode else " - "
        for n, it in enumerate(menu.items, start=1):
            title = it.title + (self.sym["submenu"] if it.kind == "submenu" else "")
            row: list[Seg] = [
                ("primary", f"[{n:0{digits}d}]"), ("muted", self.box["dot"]),
                ("text", title.ljust(title_w) if it.description else title),
            ]
            if it.description:
                row.append(("muted", dash + it.description))
            rows.append(row)
        return rows + [[]] + self._wrap(self._command_groups(depth), right_w)

    # ------------------------------------------------------------ prompt e tela

    location_role = "primary"  # caminho em vermelho, como o nome e o "~"

    def _prompt_name(self) -> str:
        return self.prompt_label()  # "┌─[WS㉿System]──" sem o espaço do Chan-vy

    def screen(self, stack: list[Item], width: int) -> list[str]:
        menu, depth = stack[-1], len(stack) - 1
        if depth == 0:
            return self.banner(width) + self._panel(self._home_title(), self._logo(), self._home_rows, width)
        rows = lambda right_w: self._sub_rows(menu, depth, right_w)  # noqa: E731
        return [""] + self._panel(self._sub_title(stack), [], rows, width)
