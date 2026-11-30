"""Pocketgeist Desktop : transforme le paquet (.whl) en paquet sans code source lisible (27/11/2026).

Chaque module Python de `windows_mcp` est compilé en .pyc (à côté de son nom, sans __pycache__) avec le Python qui
fera tourner Pocketgeist (3.14), puis le .py est retiré. Les docstrings restent (les outils MCP s'en servent pour leur
description) ; les commentaires disparaissent. Les fichiers qui ne sont pas du Python (extension, licences) restent.

    python outils/sans_sources.py <paquet.whl>
"""

from __future__ import annotations

import base64
import hashlib
import io
import py_compile
import sys
import tempfile
import zipfile
from pathlib import Path


def empreinte(donnees: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(donnees).digest()).rstrip(b"=").decode()


def transformer(whl: Path) -> int:
    with zipfile.ZipFile(whl) as z:
        fichiers = {n: z.read(n) for n in z.namelist()}
    record = next(n for n in fichiers if n.endswith(".dist-info/RECORD"))
    sortie: dict[str, bytes] = {}
    compiles = 0
    with tempfile.TemporaryDirectory() as tmp:
        for nom, donnees in fichiers.items():
            if nom == record:
                continue
            if nom.startswith("windows_mcp/") and nom.endswith(".py"):
                src = Path(tmp) / nom
                src.parent.mkdir(parents=True, exist_ok=True)
                src.write_bytes(donnees)
                pyc = src.with_suffix(".pyc")
                # chemin affiché dans les erreurs : celui du paquet, pas celui du dossier temporaire
                py_compile.compile(str(src), cfile=str(pyc), dfile=nom, doraise=True,
                                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                sortie[nom[:-3] + ".pyc"] = pyc.read_bytes()
                compiles += 1
            else:
                sortie[nom] = donnees
    lignes = [f"{n},{empreinte(d)},{len(d)}" for n, d in sortie.items()] + [f"{record},,"]
    sortie[record] = ("\n".join(lignes) + "\n").encode()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in sortie.items():
            z.writestr(n, d)
    whl.write_bytes(tampon.getvalue())
    return compiles


if __name__ == "__main__":
    n = transformer(Path(sys.argv[1]))
    print(f"{n} modules compilés, sources retirées (Python {sys.version.split()[0]})")
