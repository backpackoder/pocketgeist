"""Mises à jour de Pocketgeist Desktop depuis le site de Pocketgeist (27/11/2026).

Le site publie `versions.json` ; sa partie « pc » donne la version, le fichier de l'installateur, son empreinte SHA-256
et sa taille. Toutes les 6 heures (et quand on le demande dans Réglages → À propos), Pocketgeist lit ce fichier ; si une
version plus récente existe et que les mises à jour automatiques sont permises (réglage « maj_auto », oui par défaut),
il télécharge l'installateur, vérifie taille et empreinte, puis le lance en `--silencieux` : l'installateur arrête
Pocketgeist, installe la nouvelle version et le relance. Jamais pendant une séance, une demande d'accord, ni quand la
fenêtre de Pocketgeist est affichée (sauf clic sur « Installer » dans cette fenêtre).

Signature (01/12/2026) : versions.json est signé (Ed25519) par la clé de publication de Pocketgeist, gardée hors du site
et de GitHub ; sa signature est dans versions.json.sig. Sans signature valide, rien n'est installé : quelqu'un qui
prendrait la main sur le site ou sur GitHub ne pourrait pas faire installer son propre programme (l'empreinte SHA-256
est dans la liste signée).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

SITE = "https://pocketgeist.pages.dev"
# clé publique de publication (Ed25519, 32 octets) ; la clé privée n'existe que sur la machine qui publie
CLE_PUBLIQUE = "DpraM9r/vu1+Pu7YEYXrNAnRuBnN79Itq8XrOYXJ/mU="
INTERVALLE = 6 * 3600
PREMIERE = 180
TAILLE_MAX = 200 * 1024 * 1024
SANS_FENETRE = 0x08000000
DETACHE = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

etat = {"etat": "inconnu", "disponible": None, "erreur": "", "verifie_a": 0.0}
_verrou = threading.Lock()
_fil: threading.Thread | None = None


def numero(version: str) -> int:
    """« 0.8.8+pocketgeist.136 » → 136 ; 0 si illisible."""
    m = re.search(r"pocketgeist\.(\d+)$", version or "")
    return int(m.group(1)) if m else 0


def lire_versions(texte: str, base: str = SITE) -> dict | None:
    """La partie « pc » de versions.json, avec une adresse https complète ; None si illisible ou incomplète."""
    try:
        p = json.loads(texte)["pc"]
        sha = str(p["sha256"]).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            return None
        fichier = str(p["adresse"])
        if fichier.startswith("https://"):
            adresse = fichier
        elif ":" in fichier or ".." in fichier:
            return None
        else:
            adresse = base.rstrip("/") + "/" + fichier.lstrip("/")
        taille = int(p["taille"])
        if not 0 < taille <= TAILLE_MAX:
            return None
        return {"version": str(p["version"]), "numero": numero(str(p["version"])), "adresse": adresse,
                "sha256": sha, "taille": taille}
    except (ValueError, KeyError, TypeError):
        return None


def signature_valide(texte: bytes, signature: str, cle: str = CLE_PUBLIQUE) -> bool:
    """True seulement si `signature` (base64) est la signature Ed25519 de `texte` par la clé de publication."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(base64.b64decode(cle)).verify(base64.b64decode(signature.strip(), validate=True), texte)
        return True
    except Exception:
        return False


def automatique() -> bool:
    from windows_mcp import pocketgeist as _pg

    return bool(_pg.R.get("maj_auto", True))


def _occupe() -> bool:
    from windows_mcp import pocketgeist as _pg

    s = _pg.seance
    return s.active() or s.demande_en_cours()


def _lire(adresse: str, limite: int) -> bytes:
    from windows_mcp.pocketgeist.fenetre import version

    req = urllib.request.Request(adresse, headers={"User-Agent": f"Pocketgeist-Desktop/{version()}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status}")
        donnees = r.read(limite + 1)
    if len(donnees) > limite:
        raise RuntimeError("fichier trop gros")
    return donnees


def verifier(installer: bool, demande: bool = False) -> dict:
    """Cherche une nouvelle version ; avec installer=True, la télécharge et l'installe si rien ne s'y oppose.
    demande=True : la personne a cliqué « Installer » dans la fenêtre (la fenêtre ouverte n'empêche pas)."""
    from windows_mcp.pocketgeist import fenetre, journal

    if not _verrou.acquire(blocking=False):
        return dict(etat)
    try:
        etat.update(etat="recherche", erreur="")
        brut = _lire(SITE + "/versions.json", 64 * 1024)
        if not signature_valide(brut, _lire(SITE + "/versions.json.sig", 1024).decode("ascii", "replace")):
            raise RuntimeError("liste des versions non signée : rien n'est installé")
        v = lire_versions(brut.decode("utf-8"))
        etat["verifie_a"] = time.time()
        if not v or v["numero"] <= numero(fenetre.version()):
            etat.update(etat="a_jour", disponible=None)
            return dict(etat)
        etat.update(etat="disponible", disponible={"version": v["version"], "numero": v["numero"]})
        if not installer or _occupe() or (fenetre.ouverte() and not demande):
            return dict(etat)
        etat["etat"] = "telechargement"
        donnees = _lire(v["adresse"], v["taille"])
        if len(donnees) != v["taille"] or hashlib.sha256(donnees).hexdigest() != v["sha256"]:
            raise RuntimeError("installateur abîmé (empreinte différente)")
        if _occupe():
            etat["etat"] = "disponible"
            return dict(etat)
        dossier = Path(tempfile.gettempdir()) / "pocketgeist-mise-a-jour"
        dossier.mkdir(exist_ok=True)
        for ancien in dossier.glob("*.exe"):
            try:
                ancien.unlink()
            except OSError:
                pass
        exe = dossier / f"Installer Pocketgeist Desktop {v['numero']}.exe"
        exe.write_bytes(donnees)
        etat["etat"] = "installation"
        journal.note("mise_a_jour", version=v["version"])
        # l'installateur arrête ce programme : il doit vivre sans lui (processus détaché)
        subprocess.Popen([str(exe), "--silencieux"], creationflags=DETACHE | SANS_FENETRE, close_fds=True,
                         cwd=str(dossier), env=dict(os.environ))
        return dict(etat)
    except Exception as exc:
        etat.update(etat="erreur", erreur=str(exc)[:200])
        return dict(etat)
    finally:
        _verrou.release()


def demarrer() -> None:
    """Vérification régulière en arrière-plan (au démarrage du serveur)."""
    global _fil
    if _fil and _fil.is_alive():
        return

    def boucle():
        time.sleep(PREMIERE)
        while True:
            if automatique():
                verifier(installer=True)
            time.sleep(INTERVALLE)

    _fil = threading.Thread(target=boucle, name="pocketgeist-mise-a-jour", daemon=True)
    _fil.start()
