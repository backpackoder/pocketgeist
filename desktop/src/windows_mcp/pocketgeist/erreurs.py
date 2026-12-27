"""Pocketgeist Desktop : les erreurs que le programme surmonte sont notées au journal au lieu d'être ignorées.

L'endroit et le type de l'erreur, jamais son message (il peut citer l'écran ou un texte) ; une ligne par heure et par
endroit, avec le nombre d'erreurs. Sans dépendance vers le reste du paquet : tous les modules peuvent s'en servir.
"""

from __future__ import annotations

import threading
import time

UNE_HEURE = 3600.0
_vues: dict[str, list] = {}  # endroit et type → [dernière note, nombre depuis]
_verrou = threading.Lock()


def a_noter(cle: str, maintenant: float) -> int:
    """Nombre d'erreurs à noter maintenant (0 : déjà notée il y a moins d'une heure)."""
    with _verrou:
        v = _vues.setdefault(cle, [None, 0])
        v[1] += 1
        if v[0] is not None and maintenant - v[0] < UNE_HEURE:
            return 0
        nombre, v[0], v[1] = v[1], maintenant, 0
        return nombre


def ignoree(ou: str, e: BaseException) -> None:
    try:
        quoi = type(e).__name__
        nombre = a_noter(f"{ou} {quoi}", time.monotonic())
        if nombre:
            from windows_mcp.pocketgeist import journal
            journal.note("ignoree", ou=ou, quoi=quoi, nombre=nombre)
    except Exception:  # noqa: S110 : le journal ne doit jamais faire échouer ce qui l'appelle
        pass
