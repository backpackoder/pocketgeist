"""Pocketgeist Desktop : lire et écrire ses petits fichiers JSON sans jamais rien perdre (audit du 28/12/2026).

Sous Windows, un fichier peut être tenu un instant (antivirus, sauvegarde, autre fil). Avant, une lecture ratée passait
pour un fichier vide, et l'écriture suivante effaçait tout : conversations, sessions du navigateur, accès des clients.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

ESSAIS, PAUSE = 10, 0.1


def _insister(quoi):
    for essai in range(ESSAIS):
        try:
            return quoi()
        except FileNotFoundError:
            raise
        except OSError:
            if essai == ESSAIS - 1:
                raise
            time.sleep(PAUSE)


def octets(fichier: Path) -> bytes:
    """Le contenu brut (identité, clé, jeton). Absent : FileNotFoundError ; toujours tenu : une autre OSError."""
    return _insister(fichier.read_bytes)


def lire(fichier: Path, defaut):
    """Le contenu, ou `defaut` si le fichier n'existe pas. Abîmé : gardé à côté (.abime). Toujours tenu : OSError."""
    try:
        brut = octets(fichier)
    except FileNotFoundError:
        return defaut
    try:
        d = json.loads(brut.decode("utf-8"))
        if isinstance(d, type(defaut)):
            return d
    except ValueError:
        pass
    _insister(lambda: fichier.replace(fichier.with_name(fichier.name + ".abime")))
    return defaut


def ecrire(fichier: Path, contenu, **options) -> None:
    ecrire_octets(fichier, json.dumps(contenu, **options).encode("utf-8"))


def ecrire_octets(fichier: Path, brut: bytes) -> None:
    """D'un seul coup : fichier temporaire (un par fil) puis remplacement."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_name(f"{fichier.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(brut)
        _insister(lambda: tmp.replace(fichier))
    finally:
        tmp.unlink(missing_ok=True)
