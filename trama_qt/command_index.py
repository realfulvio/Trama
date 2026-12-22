"""Shared reading of command names, menu paths and shortcuts for Ctrl+K and F1.

The menus are walked by QAction identity. A submenu is not opened to fill it, and a cycle
on the current path is not followed. Spaces around a key separator are ignored, while
Ctrl++, Ctrl+- and a literal plus in a title stay as they are.
"""
import re
import unicodedata

_MODIFIER = r"(?:ctrl|control|alt|shift|meta|cmd|super)"
_KEY = rf"(?:{_MODIFIER}|\+|-|[^\s+]+)"
_SEQUENCE = re.compile(rf"\b{_MODIFIER}(?:\s*\+\s*{_KEY})+")


def fold(text):
    """Case and accents do not distinguish two searches."""
    return "".join(char for char in unicodedata.normalize("NFKD", str(text).casefold())
                   if not unicodedata.combining(char))


def caption(text):
    """Drop mnemonic ampersands and keep a literal &&."""
    return str(text).replace("&&", "\0").replace("&", "").replace("\0", "&")


def compact_shortcuts(text):
    """Fold text and close the spaces around + only inside a key sequence."""
    folded = fold(text)

    def close(match):
        return re.sub(r"\s*\+\s*", "+", match.group(0))

    return _SEQUENCE.sub(close, folded)


def query_terms(text):
    return [term for term in compact_shortcuts(text).split() if term]


def search_text(*parts):
    """Build the index from display strings. Mnemonics have already been removed."""
    return compact_shortcuts(" ".join(part for part in parts if part))


def matches(terms, text):
    return all(term in text for term in terms)


def index_paths(menus):
    """Every menu path of each action, in visit order. One action can have several paths."""
    found = {}

    def walk(menu, path, trail):
        marker = id(menu)
        if marker in trail:
            return
        trail = trail | {marker}
        for action in menu.actions():
            if action.isSeparator():
                continue
            submenu = action.menu()
            if submenu is None:
                paths = found.setdefault(action, [])
                if path not in paths:
                    paths.append(path)
                continue
            title = caption(action.text() or submenu.title())
            walk(submenu, f"{path} → {title}" if path else title, trail)

    for menu in menus:
        walk(menu, caption(menu.title()), frozenset())
    return found
