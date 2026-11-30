"""Pocketgeist Desktop : journal de diagnostic des séances (décidé le 05/11/2026), comme sur le téléphone.

Chaque outil d'une IA (nom, durée, réussite ou erreur), les pauses, reprises, accords, refus, « À toi ». Jamais le
contenu de l'écran ni le texte tapé. Gardé sur ce PC seulement (pocketgeist-journal.jsonl, 2 Mo au plus) ; lisible
par GET /pocketgeist/journal?depuis=<ms> (serveur local 127.0.0.1), pour que le serveur de la personne, si elle en a
un, repère les échecs.
"""

from __future__ import annotations

import json
import threading
import time

from windows_mcp import pocketgeist as _pg

FICHIER = _pg.DOSSIER / "pocketgeist-journal.jsonl"
MAX = 2_000_000
_verrou = threading.Lock()


def note(type_: str, **champs) -> None:
    try:
        o = {"t": int(time.time() * 1000), "type": type_}
        for k, v in champs.items():
            if v is not None:
                o[k] = v[:400] if isinstance(v, str) else v
        with _verrou:
            _pg.DOSSIER.mkdir(exist_ok=True)
            with open(FICHIER, "a", encoding="utf-8") as f:
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
            if FICHIER.stat().st_size > MAX:  # on garde la moitié la plus récente
                lignes = FICHIER.read_text(encoding="utf-8").splitlines()
                FICHIER.write_text("\n".join(lignes[len(lignes) // 2:]) + "\n", encoding="utf-8")
    except Exception:
        pass


def lire(depuis: int = 0) -> dict:
    sortie = []
    try:
        with _verrou:
            lignes = FICHIER.read_text(encoding="utf-8").splitlines() if FICHIER.exists() else []
        for l in lignes:
            try:
                o = json.loads(l)
            except ValueError:
                continue
            if o.get("t", 0) > depuis:
                sortie.append(o)
    except Exception:
        pass
    return {"entrees": sortie[-2000:], "tronque": len(sortie) > 2000}
