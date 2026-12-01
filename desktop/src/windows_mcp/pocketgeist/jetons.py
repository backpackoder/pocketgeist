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

import json
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from windows_mcp import pocketgeist as _pg

FICHIER = _pg.DOSSIER / "mcp-jetons.json"


def tous() -> dict[str, str]:
    try:
        d = json.loads(FICHIER.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in d.items() if v}
    except Exception:
        return {}


def creer(nom: str) -> str:
    d = tous()
    d[nom] = secrets.token_urlsafe(32)
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    tmp = FICHIER.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    tmp.replace(FICHIER)
    return d[nom]


def local() -> str:
    """Le jeton de Pocketgeist lui-même (créé au besoin)."""
    return tous().get("pocketgeist") or creer("pocketgeist")


def entete() -> dict[str, str]:
    return {"Authorization": "Bearer " + local()}


class JetonsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/mcp"):
            # en octets : un en-tête non ASCII faisait une erreur 500 (compare_digest refuse les str non ASCII)
            donne = request.headers.get("Authorization", "").removeprefix("Bearer ").strip().encode("utf-8", "replace")
            if not donne or not any(secrets.compare_digest(donne, j.encode("utf-8")) for j in tous().values()):
                return JSONResponse({"error": "Pocketgeist : jeton manquant ou inconnu (Authorization: Bearer …)."},
                                    status_code=401, headers={"WWW-Authenticate": "Bearer"})
        return await call_next(request)
