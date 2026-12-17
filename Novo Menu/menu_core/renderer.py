"""Desenho das telas no tema Chan-vy.

Todas as funções devolvem listas de linhas (strings já coloridas) e recebem a
largura do terminal como parâmetro: nada aqui escreve na tela, o que permite
testar a renderização em 40/80/120 colunas sem um terminal de verdade.

Regra geral: medimos e alinhamos o texto *puro* e só depois aplicamos cor,
assim as sequências ANSI nunca atrapalham o padding.
"""

from __future__ import annotations

from .colors import Palette
from .config import Config, Item
from .helpers import center, display_width, truncate

UNICODE_SYMBOLS = {
    "atom": "⚛",
    "top_left": " ┌─[",
    "after_name": "]──[",
    "join": "]─[",
    "bottom": " └─────► ",
    "submenu": " ►",
    "ellipsis": "…",
}
ASCII_SYMBOLS = {
    "atom": "*",
    "top_left": " +-[",
    "after_name": "]--[",
    "join": "]-[",
    "bottom": " +-----> ",
    "submenu": " >",
    "ellipsis": "...",
}

GAP = 2        # espaço entre colunas de entradas
MAX_COLUMNS = 3


class Renderer:
    def __init__(self, config: Config, palette: Palette, unicode: bool = True):
        self.cfg = config
        self.unicode = unicode
        self.c = palette
        self.sym = UNICODE_SYMBOLS if unicode else ASCII_SYMBOLS
        self.texts = config.texts

    # ------------------------------------------------------------ utilidades

    @staticmethod
    def _indent(width: int) -> str:
        # O original usa \t (8 colunas). Em terminais estreitos, 1 espaço.
        return " " * 8 if width >= 80 else " "

    def _fit(self, text: str, width: int) -> str:
        return truncate(text, width, self.sym["ellipsis"])

    # ------------------------------------------------------------ cabeçalhos

    def banner(self, width: int) -> list[str]:
        """Banner completo, reduzido (nome em caixa) ou só o nome."""
        ap, app = self.cfg.appearance, self.cfg.app
        lines: list[str] = []
        if ap.show_banner:
            art = ap.banner.splitlines()
            art_width = max((len(line.rstrip()) for line in art), default=0)
            if art and art_width < width:
                lines += [self.c("primary", line.rstrip()) for line in art]
            else:
                # Reduzido: o nome do app no mesmo estilo +-+ dos submenus.
                lines += self.boxed_title(app.name, width)
            lines.append("")
        lines += self._info_line(self.cfg.root.leaf_count(), width, with_description=True)
        if ap.show_version or ap.show_last_update:
            lines += self._version_line(width)
        return lines

    def _info_line(self, count: int, width: int, with_description: bool) -> list[str]:
        """`` Tools: ⚛ N || By @autor || Descrição``; quebra em linhas se não couber."""
        app, ap = self.cfg.app, self.cfg.appearance
        parts: list[tuple[str, str, str]] = []  # (rótulo, valor, cor do valor)
        if ap.show_count:
            parts.append((f"{self.texts['count_label']}: ", f"{self.sym['atom']} {count}", "text"))
        if app.author:
            parts.append(("", f"{self.texts['by']} {app.author}", "primary"))
        if with_description and app.description:
            parts.append(("", app.description, "primary"))
        if not parts:
            return []

        sep = " || "
        plain = " " + sep.join(label + value for label, value, _ in parts)
        if len(plain) < width:
            colored = [self.c("primary", label) + self.c(role, value) for label, value, role in parts]
            return [" " + self.c("secondary", sep).join(colored)]
        # Não cabe numa linha: uma parte por linha, truncando se preciso.
        out = []
        for label, value, role in parts:
            text = self._fit(label + value, width - 2)
            out.append(" " + self.c("primary", text[: len(label)]) + self.c(role, text[len(label):]))
        return out

    def _version_line(self, width: int) -> list[str]:
        app, ap = self.cfg.app, self.cfg.appearance
        pieces = []
        if ap.show_version:
            pieces.append(f"{app.name} v{app.version}" if app.version else app.name)
        if ap.show_last_update and app.last_update:
            pieces.append(f"{self.texts['updated']} {app.last_update}")
        if not pieces:
            return []
        text = self._fit(" | ".join(pieces), width - 1)
        return [self.c("secondary", center(text, width - 1).rstrip()), ""]

    def boxed_title(self, title: str, width: int) -> list[str]:
        """Título em caixa ``+-+-+`` / ``|T|i|``, quebrando palavras em linhas.

        Se uma palavra sozinha não cabe, cai para o título simples.
        """
        words = title.split()
        rows: list[list[str]] = [[]]
        for word in words:
            needed = 2 * len(word) + 1
            if needed >= width:
                return [self.c("primary", " " + self._fit(title, width - 2))]
            current = rows[-1]
            row_width = sum(2 * len(w) + 1 for w in current) + len(current)
            if current and row_width + 1 + needed >= width:
                rows.append([word])
            else:
                current.append(word)
        out = []
        for row in rows:
            border = " ".join("+" + "-+" * len(w) for w in row)
            middle = " ".join("|" + "|".join(w) + "|" for w in row)
            out += [self.c("primary", border), self.c("primary", middle), self.c("primary", border)]
        return out

    def submenu_header(self, menu: Item, width: int) -> list[str]:
        lines = self.boxed_title(menu.title, width)
        lines.append("")
        lines += self._info_line(menu.leaf_count(), width, with_description=False)
        if menu.description:
            lines.append(" " + self.c("text", self._fit(menu.description, width - 2)))
        lines.append("")
        return lines

    # ------------------------------------------------------------ entradas

    def _slug_entries(self, entries: list[tuple[str, str]], width: int, center_labels: bool) -> list[str]:
        """Linhas ``[/slug][[ Rótulo ]] :`` alinhadas como no menu principal."""
        indent = self._indent(width)
        slug_w = max(len(s) for s, _ in entries)
        label_w = max(len(t) for _, t in entries)
        # "[/" + slug + "]" + "[[ " + label + " ]]" + " :"
        fixed = len(indent) + 3 + slug_w + 6 + 2
        label_w = max(3, min(label_w, width - 1 - fixed))
        lines = []
        for slug, title in entries:
            label = self._fit(title, label_w)
            label = center(label, label_w) if center_labels else label.ljust(label_w)
            lines.append(
                indent
                + self.c("primary", f"[/{slug.ljust(slug_w)}]")
                + self.c("secondary", "[[ ")
                + self.c("text", label)
                + self.c("secondary", " ]]")
                + self.c("text", " :")
            )
        return lines

    def _index_entries(self, items: list[Item], width: int) -> list[str]:
        """Linhas ``[N] [[ nome ]] :`` em 1 a 3 colunas (ordem por linha)."""
        indent = self._indent(width)
        labels = [it.title + (self.sym["submenu"] if it.kind == "submenu" else "") for it in items]
        idx_w = len(f"[{len(items)}]")
        label_w = max(len(t) for t in labels)
        fixed = idx_w + 3 + 3 + 2  # "[[ " + " ]]" + " :"
        avail = width - 1 - len(indent)

        columns = max(1, min(MAX_COLUMNS, (avail + GAP) // (fixed + label_w + GAP)))
        if columns == 1:
            label_w = max(3, min(label_w, avail - fixed))

        cells = []
        for n, (item, label) in enumerate(zip(items, labels), start=1):
            idx = f"[{n}]".ljust(idx_w)
            cells.append(
                self.c("primary", idx)
                + self.c("secondary", "[[ ")
                + self.c("text", self._fit(label, label_w).ljust(label_w))
                + self.c("secondary", " ]]")
                + self.c("text", " :")
            )
        lines = []
        for start in range(0, len(cells), columns):
            lines.append(indent + (" " * GAP).join(cells[start:start + columns]))
        return lines

    def entries(self, menu: Item, depth: int, width: int) -> list[str]:
        """Entradas do menu e rodapé de navegação (voltar/menu/sair)."""
        t = self.texts
        if depth == 0:
            rows = [(it.slug, it.title) for it in menu.items] + [("exit", t["exit"])]
            return self._slug_entries(rows, width, center_labels=True)

        lines = self._index_entries(menu.items, width)
        footer = []
        if depth > 1:
            footer.append(("back", t["back"]))
        footer.append(("menu", t["menu"]))
        return lines + self._slug_entries(footer, width, center_labels=False)

    def choose_line(self, width: int) -> list[str]:
        text = self._fit(f"{self.texts['choose']} [/*]?", width - 1 - len(self._indent(width)))
        if text.endswith("[/*]?"):
            head = text[:-5]
            colored = self.c("primary", head + "[/") + self.c("secondary", "*") + self.c("primary", "]?")
        else:
            colored = self.c("primary", text)
        return [self._indent(width) + colored]

    # ------------------------------------------------------------ prompt

    location_role = "secondary"  # cor do caminho no prompt (o panel usa "primary")

    def prompt_label(self) -> str:
        """Nome mostrado no prompt. Sem Unicode, ``㉿`` vira ``@``."""
        app = self.cfg.app
        label = app.prompt_name or app.name
        return label if self.unicode else label.replace("㉿", "@")

    def _prompt_name(self) -> str:
        return self.prompt_label() + " "  # o Chan-vy deixa um espaço antes do "]"

    def prompt(self, path: list[str], width: int) -> tuple[str, str]:
        """Prompt de duas linhas. ``path`` são os títulos do topo até o menu atual."""
        s = self.sym
        name = self._prompt_name()
        location = "/".join(path)
        # " ┌─[" name "]──[" "~" "]─[" location "]:"
        fixed = len(s["top_left"]) + display_width(name) + len(s["after_name"]) + 1 + len(s["join"]) + 2
        room = width - 1 - fixed
        if room < len(location):
            # Corta pela esquerda: o menu atual é o que mais importa.
            ell = s["ellipsis"]
            location = ell + location[-max(1, room - len(ell)):] if room > len(ell) else location[-max(1, room):]
        line1 = (
            self.c("accent", s["top_left"])
            + self.c("primary", name)
            + self.c("accent", s["after_name"])
            + self.c("primary", "~")
            + self.c("accent", s["join"])
            + self.c(self.location_role, location)
            + self.c("accent", "]:")
        )
        return line1, self.c("accent", s["bottom"])

    # ------------------------------------------------------------ tela

    def screen(self, stack: list[Item], width: int) -> list[str]:
        """Tela completa (sem o prompt) para o menu no topo da pilha."""
        menu, depth = stack[-1], len(stack) - 1
        lines = self.banner(width) if depth == 0 else self.submenu_header(menu, width)
        lines += self.entries(menu, depth, width)
        lines += self.choose_line(width)
        return lines


def create_renderer(config: Config, palette: Palette, unicode: bool = True) -> Renderer:
    """Escolhe o renderer pelo tema da configuração."""
    from .panel import PanelRenderer  # import local: panel.py herda deste módulo

    themes = {"chanvy": Renderer, "panel": PanelRenderer}
    try:
        cls = themes[config.appearance.theme]
    except KeyError:
        raise ValueError(f"tema não suportado: {config.appearance.theme}") from None
    return cls(config, palette, unicode=unicode)
