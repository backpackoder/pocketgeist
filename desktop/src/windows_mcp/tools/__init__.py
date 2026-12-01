"""tools subpackage — registers all MCP tool definitions on a FastMCP instance.

Pocketgeist PC : PowerShell, FileSystem, Registry, Process et Clipboard retirés (inutiles pour piloter l'écran,
et risqués : le presse-papiers peut contenir un mot de passe).
"""

from windows_mcp.tools import (
    app,
    control_status,
    display,
    input,
    multi,
    notification,
    page,
    scrape,
    snapshot,
)

_MODULES = [
    control_status,
    app,
    display,
    snapshot,
    input,
    scrape,
    page,
    multi,
    notification,
]


def register_all(mcp, *, get_desktop, get_analytics):
    """Register every tool module on *mcp*.

    *get_desktop* and *get_analytics* are zero-arg callables that return the
    current ``Desktop`` (and ``None``: no analytics in Pocketgeist) (resolved lazily so
    that tools can be registered before ``lifespan`` initializes the singletons).
    """
    for mod in _MODULES:
        mod.register(mcp, get_desktop=get_desktop, get_analytics=get_analytics)
