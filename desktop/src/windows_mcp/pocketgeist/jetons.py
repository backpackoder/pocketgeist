"""Pocketgeist Desktop : un jeton par client sur le serveur MCP local (/mcp), comme le téléphone (audit du 14/11/2026).

Sans lui, n'importe quel programme du PC pouvait appeler les outils (127.0.0.1:8000/mcp). Les jetons sont dans
%USERPROFILE%\\.windows-mcp\\mcp-jetons.json ({"nom du client": "jeton"}), lisible seulement par la personne :
- « pocketgeist » : Pocketgeist lui-même (l'assistant, le connecteur), créé au premier démarrage ;
- les autres (ex. le serveur de la personne qui pilote ce PC à travers un tunnel) : `pocketgeist-pc --jeton <nom>` en
  crée un et l'écrit dans la sortie (à copier une fois chez le client, qui l'envoie en « Authorization: Bearer … »).
Les routes /pocketgeist/… gardent leurs propres règles (la fenêtre a son jeton) ; /pocketgeist/journal et le
diagnostic complet (/pocketgeist/diag) demandent l'un de ces jetons (01/12/2026).
"""

from __future__ import annotations

import secrets
import threading

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist import fichiers
from windows_mcp.pocketgeist.erreurs import ignoree

FICHIER = _pg.DOSSIER / "mcp-jetons.json"
_verrou = threading.RLock()


def tous() -> dict[str, str]:
    """Fichier tenu par un autre programme : OSError, jamais « aucun accès » (creer() effacerait alors tous les autres)."""
    return {str(k): str(v) for k, v in fichiers.lire(FICHIER, {}).items() if v}


def creer(nom: str) -> str:
    with _verrou:
        d = tous()
        d[nom] = secrets.token_urlsafe(32)
        fichiers.ecrire(FICHIER, d, indent=1)
        return d[nom]


def local() -> str:
    """Le jeton de Pocketgeist lui-même (créé au besoin)."""
    with _verrou:   # deux fils au premier démarrage : un seul jeton
        return tous().get("pocketgeist") or creer("pocketgeist")


def entete() -> dict[str, str]:
    return {"Authorization": "Bearer " + local()}


class JetonsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/mcp"):
            # en octets : un en-tête non ASCII faisait une erreur 500 (compare_digest refuse les str non ASCII)
            donne = request.headers.get("Authorization", "").removeprefix("Bearer ").strip().encode("utf-8", "replace")
            try:
                connus = tous()
            except OSError as e:
                ignoree("jetons.dispatch", e)
                return JSONResponse({"error": "Pocketgeist : les accès sont illisibles pour l'instant, réessaie."}, status_code=503)
            if not donne or not any(secrets.compare_digest(donne, j.encode("utf-8")) for j in connus.values()):
                return JSONResponse({"error": "Pocketgeist : jeton manquant ou inconnu (Authorization: Bearer …)."},
                                    status_code=401, headers={"WWW-Authenticate": "Bearer"})
        return await call_next(request)
