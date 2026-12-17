"""Carrega e valida a configuração (TOML ou JSON).

Todos os erros são acumulados e mostrados juntos, cada um com o caminho da
chave (ex.: ``menu.items[2].slug``), para que o usuário corrija tudo de uma vez.
"""

from __future__ import annotations

import json
import re
import string
from dataclasses import dataclass, field
from pathlib import Path

from .colors import DEFAULT_ROLES, NAMED
from .sysinfo import FIELDS as SYSINFO_FIELDS

THEMES = {"chanvy", "panel"}
CHARSETS = {"auto", "utf8", "ascii"}

# Palavras tratadas pela navegação; não podem ser slugs nem aliases.
RESERVED = {"menu", "back", "voltar", "exit", "sair", "quit", "help", "ajuda"}

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

DEFAULT_TEXTS = {
    "home": "Home",
    "choose": "Escolha uma Opção",
    "back": "Voltar",
    "menu": "Retornar ao Menu",
    "exit": "Sair",
    "invalid": "Opção inválida, tente novamente!",
    "count_label": "Tools",
    "by": "By",
    "goodbye": "Até mais!",
    "updated": "Atualizado em",
    "pause": "Pressione Enter para continuar...",
    # tema panel
    "tools_title": "Ferramentas",
    "help": "ajuda",
}


class ConfigError(Exception):
    def __init__(self, source: str, errors: list[str]):
        self.errors = errors
        lines = "\n".join(f"  - {e}" for e in errors)
        super().__init__(f"configuração inválida em {source}:\n{lines}")


@dataclass
class Item:
    title: str
    slug: str
    kind: str  # "action" | "command" | "submenu" | "back" | "exit"
    id: str = ""
    aliases: list[str] = field(default_factory=list)
    description: str = ""
    action: str = ""                    # "modulo:funcao" quando kind == "action"
    command: str | list[str] = ""       # quando kind == "command"
    prompts: dict[str, str] = field(default_factory=dict)
    items: list["Item"] = field(default_factory=list)
    pause: bool = True

    @property
    def is_leaf(self) -> bool:
        return self.kind in ("action", "command")

    def leaf_count(self) -> int:
        """Quantidade de opções executáveis abaixo deste item (o "Tools: ⚛ N")."""
        if self.kind == "submenu":
            return sum(child.leaf_count() for child in self.items)
        return 1 if self.is_leaf else 0


@dataclass
class AppInfo:
    name: str
    description: str = ""
    version: str = ""
    last_update: str = ""
    author: str = ""
    prompt_name: str = ""  # nome no prompt (ex.: "WS㉿System"); vazio = name


@dataclass
class Appearance:
    theme: str = "chanvy"
    colors: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ROLES))
    banner: str = ""
    show_banner: bool = True
    logo: str = ""          # tema panel: desenho à esquerda do painel
    show_logo: bool = True
    show_version: bool = True
    show_last_update: bool = True
    show_count: bool = True
    color: bool = True
    charset: str = "auto"
    clear_screen: bool = True


@dataclass
class SystemInfo:
    """Tema panel: informações do computador ao lado do logo (veja sysinfo.py)."""
    enabled: bool = True
    host: str = ""                      # vazio = nome do computador
    fields: tuple[str, ...] = SYSINFO_FIELDS


@dataclass
class Config:
    app: AppInfo
    appearance: Appearance
    root: Item
    texts: dict[str, str]
    modules_dir: Path
    source: Path
    system: SystemInfo = field(default_factory=SystemInfo)


# ---------------------------------------------------------------- leitura

def read_raw(path: Path) -> dict:
    """Escolhe o leitor pela extensão: .toml (tomllib) ou .json."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    elif suffix == ".toml":
        try:
            import tomllib  # Python 3.11+
        except ModuleNotFoundError as exc:  # pragma: no cover - depende da versão
            raise ConfigError(str(path), [
                "TOML exige Python 3.11+. Use um arquivo .json ou atualize o Python."
            ]) from exc
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    else:
        raise ConfigError(str(path), [f"extensão '{suffix}' não suportada (use .toml ou .json)"])
    if not isinstance(data, dict):
        raise ConfigError(str(path), ["a raiz da configuração deve ser um objeto/tabela"])
    return data


def load(path: str | Path) -> Config:
    path = Path(path).resolve()
    if not path.is_file():
        raise ConfigError(str(path), ["arquivo não encontrado"])
    try:
        raw = read_raw(path)
    except (ValueError, OSError) as exc:  # TOMLDecodeError e JSONDecodeError são ValueError
        raise ConfigError(str(path), [f"erro de sintaxe: {exc}"]) from exc
    return parse(raw, base_dir=path.parent, source=path)


# ---------------------------------------------------------------- validação

class _Checker:
    """Acumula erros enquanto percorre a configuração."""

    def __init__(self):
        self.errors: list[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def table(self, raw: dict, key: str, allowed: set[str]) -> dict:
        value = raw.get(key, {})
        if not isinstance(value, dict):
            self.err(key, "deve ser uma tabela")
            return {}
        self.unknown(value, allowed, key)
        return value

    def unknown(self, value: dict, allowed: set[str], where: str) -> None:
        for k in value:
            if k not in allowed:
                self.err(where, f"chave desconhecida '{k}' (permitidas: {', '.join(sorted(allowed))})")

    def typed(self, value: dict, key: str, typ, where: str, default=None):
        if key not in value:
            return default
        v = value[key]
        # bool é subclasse de int; aqui não aceitamos um no lugar do outro.
        if not isinstance(v, typ) or (typ is not bool and isinstance(v, bool)):
            names = typ.__name__ if isinstance(typ, type) else "/".join(t.__name__ for t in typ)
            self.err(f"{where}.{key}", f"esperado {names}, recebido {type(v).__name__}")
            return default
        return v


def parse(raw: dict, base_dir: Path, source: Path | None = None) -> Config:
    ck = _Checker()
    ck.unknown(raw, {"app", "appearance", "menu", "texts", "system"}, "<raiz>")

    # [app]
    app_raw = ck.table(raw, "app", {"name", "description", "version", "last_update", "author", "modules_dir", "prompt_name"})
    name = ck.typed(app_raw, "name", str, "app")
    if not name:
        ck.err("app.name", "obrigatório")
    app = AppInfo(
        name=name or "?",
        description=ck.typed(app_raw, "description", str, "app", ""),
        version=ck.typed(app_raw, "version", str, "app", ""),
        last_update=ck.typed(app_raw, "last_update", str, "app", ""),
        author=ck.typed(app_raw, "author", str, "app", ""),
        prompt_name=ck.typed(app_raw, "prompt_name", str, "app", ""),
    )
    modules_dir = (base_dir / ck.typed(app_raw, "modules_dir", str, "app", "modules")).resolve()

    # [appearance]
    ap_raw = ck.table(raw, "appearance", {
        "theme", *DEFAULT_ROLES, "banner", "logo",
        "show_banner", "show_logo", "show_version", "show_last_update", "show_count",
        "color", "charset", "clear_screen",
    })
    ap = Appearance()
    ap.theme = ck.typed(ap_raw, "theme", str, "appearance", "chanvy")
    if ap.theme not in THEMES:
        ck.err("appearance.theme", f"tema '{ap.theme}' não existe (disponíveis: {', '.join(sorted(THEMES))})")
    for role in DEFAULT_ROLES:
        color = ck.typed(ap_raw, role, str, "appearance", DEFAULT_ROLES[role])
        if color not in NAMED:
            ck.err(f"appearance.{role}", f"cor '{color}' inválida (use: {', '.join(NAMED)})")
        else:
            ap.colors[role] = color
    for flag in ("show_banner", "show_logo", "show_version", "show_last_update", "show_count", "color", "clear_screen"):
        setattr(ap, flag, ck.typed(ap_raw, flag, bool, "appearance", getattr(ap, flag)))
    ap.charset = ck.typed(ap_raw, "charset", str, "appearance", "auto")
    if ap.charset not in CHARSETS:
        ck.err("appearance.charset", f"use um de: {', '.join(sorted(CHARSETS))}")
    ap.banner = _load_art(ck, "banner", ck.typed(ap_raw, "banner", str, "appearance", ""), base_dir)
    ap.logo = _load_art(ck, "logo", ck.typed(ap_raw, "logo", str, "appearance", ""), base_dir)

    # [system]
    sys_raw = ck.table(raw, "system", {"enabled", "host", "fields"})
    system = SystemInfo(
        enabled=ck.typed(sys_raw, "enabled", bool, "system", True),
        host=ck.typed(sys_raw, "host", str, "system", ""),
    )
    fields = ck.typed(sys_raw, "fields", list, "system", None)
    if fields is not None:
        bad = [f for f in fields if f not in SYSINFO_FIELDS]
        if bad:
            ck.err("system.fields", f"campo(s) {bad} inválido(s) (use: {', '.join(SYSINFO_FIELDS)})")
        system.fields = tuple(f for f in fields if f in SYSINFO_FIELDS)

    # [texts]
    texts_raw = ck.table(raw, "texts", set(DEFAULT_TEXTS))
    texts = dict(DEFAULT_TEXTS)
    for k in DEFAULT_TEXTS:
        texts[k] = ck.typed(texts_raw, k, str, "texts", DEFAULT_TEXTS[k])

    # [menu]
    menu_raw = raw.get("menu")
    if not isinstance(menu_raw, dict):
        ck.err("menu", "obrigatório: defina [menu] com pelo menos um [[menu.items]]")
        root = Item(title=texts["home"], slug="home", kind="submenu")
    else:
        ck.unknown(menu_raw, {"title", "items"}, "menu")
        title = ck.typed(menu_raw, "title", str, "menu", texts["home"])
        root = Item(title=title, slug="home", id="home", kind="submenu")
        root.items = _parse_items(ck, menu_raw.get("items"), "menu.items")

    if ck.errors:
        raise ConfigError(str(source or "<config>"), ck.errors)
    return Config(app=app, appearance=ap, root=root, texts=texts,
                  modules_dir=modules_dir, source=source or base_dir, system=system)


def _load_art(ck: _Checker, key: str, value: str, base_dir: Path) -> str:
    """Texto com quebra de linha é o próprio desenho; sem quebra, é um caminho."""
    if not value or "\n" in value:
        return value.strip("\n")
    path = (base_dir / value)
    try:
        return path.read_text(encoding="utf-8").rstrip("\n")
    except OSError:
        ck.err(f"appearance.{key}", f"arquivo de {key} não encontrado: {path}")
        return ""


_ITEM_KEYS = {"id", "title", "slug", "aliases", "description", "action", "command", "prompts", "items", "pause"}


def _parse_items(ck: _Checker, raw_items, where: str) -> list[Item]:
    if not isinstance(raw_items, list) or not raw_items:
        ck.err(where, "deve ser uma lista não vazia de itens")
        return []
    items: list[Item] = []
    seen: dict[str, str] = {}  # slug/alias -> onde foi definido
    for i, raw in enumerate(raw_items):
        here = f"{where}[{i}]"
        if not isinstance(raw, dict):
            ck.err(here, "cada item deve ser uma tabela")
            continue
        item = _parse_item(ck, raw, here)
        if item is None:
            continue
        for key in [item.slug, *item.aliases]:
            if key in seen:
                ck.err(here, f"'{key}' já usado em {seen[key]}")
            else:
                seen[key] = here
        items.append(item)
    return items


def _parse_item(ck: _Checker, raw: dict, where: str) -> Item | None:
    ck.unknown(raw, _ITEM_KEYS, where)
    title = ck.typed(raw, "title", str, where)
    if not title:
        ck.err(f"{where}.title", "obrigatório")
        return None

    from .helpers import slugify  # import local evita ciclo na inicialização

    slug = ck.typed(raw, "slug", str, where)
    if not slug:
        # Slug derivado do título: se colidir com palavra reservada ou for só
        # número, ganha sufixo em vez de virar erro (o usuário não o escreveu).
        slug = slugify(title)
        if slug in RESERVED or slug.isdigit():
            slug += "-item"
    aliases = ck.typed(raw, "aliases", list, where, [])
    for key in [slug, *aliases]:
        if not isinstance(key, str) or not _SLUG_RE.match(key):
            ck.err(where, f"slug/alias {key!r} inválido (use minúsculas, dígitos, '-' ou '_')")
        elif key.isdigit():
            ck.err(where, f"slug/alias '{key}' não pode ser só número (conflita com o índice)")
        elif key in RESERVED:
            ck.err(where, f"'{key}' é reservado para a navegação")

    kinds = [k for k in ("action", "command", "items") if k in raw]
    if len(kinds) != 1:
        ck.err(where, "defina exatamente um entre 'action', 'command' ou 'items'")
        return None

    item = Item(
        title=title,
        slug=slug,
        kind="submenu",
        id=ck.typed(raw, "id", str, where) or slug,
        aliases=[a for a in aliases if isinstance(a, str)],
        description=ck.typed(raw, "description", str, where, ""),
        pause=ck.typed(raw, "pause", bool, where, True),
    )

    if kinds[0] == "items":
        item.items = _parse_items(ck, raw["items"], f"{where}.items")
    elif kinds[0] == "action":
        action = ck.typed(raw, "action", str, where, "")
        if action in ("back", "exit"):
            item.kind = action
        else:
            mod, sep, func = action.partition(":")
            if not sep or not _IDENT_RE.match(mod) or not _IDENT_RE.match(func):
                ck.err(f"{where}.action", f"'{action}' inválida: use 'modulo:funcao', 'back' ou 'exit'")
            item.kind, item.action = "action", action
    else:
        item.kind = "command"
        item.command = _check_command(ck, raw["command"], f"{where}.command")
        prompts = ck.typed(raw, "prompts", dict, where, {})
        item.prompts = {str(k): str(v) for k, v in prompts.items()}

    if "prompts" in raw and item.kind != "command":
        ck.err(f"{where}.prompts", "só faz sentido junto com 'command'")
    return item


def _check_command(ck: _Checker, value, where: str) -> str | list[str]:
    parts = value if isinstance(value, list) else [value]
    if not parts or not all(isinstance(p, str) and p.strip() for p in parts):
        ck.err(where, "deve ser uma string ou lista de strings não vazias")
        return ""
    for part in parts:
        try:
            for _, field_name, _, _ in string.Formatter().parse(part):
                if field_name is not None and not _IDENT_RE.match(field_name):
                    ck.err(where, f"placeholder '{{{field_name}}}' inválido (use {{nome}})")
        except ValueError as exc:
            ck.err(where, f"formato inválido: {exc} (use {{{{ e }}}} para chaves literais)")
    return value
