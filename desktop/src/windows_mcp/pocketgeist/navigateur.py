"""Pocketgeist Desktop : le navigateur de ce PC, en séances (16/12/2026).

Comme sur le téléphone : chaque séance a son propre profil (cookies, connexions aux sites, historique), séparé des
autres séances et du navigateur habituel de la personne. Pocketgeist ne contient pas de navigateur : il lance celui qui
est installé (Brave par défaut, sinon Edge, toujours là sur Windows, ou Chrome) avec un dossier de profil à lui ; si le
navigateur choisi manque, Pocketgeist propose sa page de téléchargement officielle (rien n'est installé sans la personne).
L'IA le pilote comme le reste du PC (mêmes protections). Profils : %LOCALAPPDATA%\\Pocketgeist\\navigateur\\<séance>.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from windows_mcp import pocketgeist as _pg

NAVIGATEURS = {
    # nom : (exécutable, sous-dossiers d'installation, page de téléchargement officielle)
    "brave": ("brave.exe", [("BraveSoftware", "Brave-Browser", "Application")], "https://brave.com/download/"),
    "edge": ("msedge.exe", [("Microsoft", "Edge", "Application")], "https://www.microsoft.com/edge/download"),
    "chrome": ("chrome.exe", [("Google", "Chrome", "Application")], "https://www.google.com/chrome/"),
}
ORDRE = ["brave", "edge", "chrome"]
_verrou = threading.RLock()   # lire puis écrire la liste d'un seul tenant


def dossier() -> Path:
    return _pg.DOSSIER / "navigateur"


def _fichier() -> Path:
    return dossier() / "seances.json"


def chemin(nom: str) -> str | None:
    """L'exécutable du navigateur s'il est installé (Program Files, Program Files (x86), ou pour l'utilisateur seul)."""
    exe, sous, _ = NAVIGATEURS[nom]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        for s in sous:
            if base:
                p = os.path.join(base, *s, exe)
                if os.path.exists(p):
                    return p
    return shutil.which(exe)


def installes() -> list[str]:
    return [n for n in ORDRE if chemin(n)]


def choisi() -> str:
    """Le navigateur réglé par la personne, sinon le premier installé dans l'ordre Brave, Edge, Chrome."""
    v = str(_pg.R.get("navigateur") or "")
    if v in NAVIGATEURS:
        return v
    return (installes() or ["edge"])[0]


def toutes() -> list[dict]:
    with _verrou:
        try:
            l = json.loads(_fichier().read_text(encoding="utf-8"))
            return sorted(l if isinstance(l, list) else [], key=lambda s: -float(s.get("vue", 0)))
        except (OSError, ValueError):
            return []


def _ecrire(l: list[dict]) -> None:
    dossier().mkdir(parents=True, exist_ok=True)
    tmp = _fichier().with_suffix(".tmp")
    tmp.write_text(json.dumps(l, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_fichier())


def creer(nom_de_base: str) -> dict:
    """Une séance vierge : « Séance 1 », « Séance 2 »… (premier numéro libre)."""
    with _verrou:
        l = toutes()
        pris = {s.get("nom") for s in l}
        n = 1
        while f"{nom_de_base} {n}" in pris:
            n += 1
        s = {"id": uuid.uuid4().hex[:12], "nom": f"{nom_de_base} {n}", "vue": time.time()}
        _ecrire(l + [s])
    return s


def _trouver(id_: str) -> dict | None:
    return next((s for s in toutes() if s.get("id") == id_), None)


def renommer(id_: str, nom: str) -> bool:
    nom = str(nom).strip()[:40]
    with _verrou:
        l = toutes()
        for s in l:
            if s.get("id") == id_ and nom:
                s["nom"] = nom
                _ecrire(l)
                return True
    return False


def profil(id_: str) -> Path:
    # l'identifiant est le nôtre (hexadécimal) : jamais un chemin venu de dehors
    if not id_ or not all(c in "0123456789abcdef" for c in id_):
        raise ValueError("séance inconnue")
    return dossier() / id_


def supprimer(id_: str) -> bool:
    """La séance et son profil (connexions, historique, cookies) ; ses téléchargements restent où ils sont."""
    if not _trouver(id_):
        return False
    # le dossier change d'abord de nom : Windows le refuse tant que le navigateur s'en sert, et rien n'est effacé à moitié
    chemin = profil(id_)
    if chemin.exists():
        a_effacer = chemin.with_name(id_ + ".efface")
        try:
            chemin.rename(a_effacer)
        except OSError as exc:
            raise ValueError("ouverte") from exc
        shutil.rmtree(a_effacer, ignore_errors=True)
    for vieux in dossier().glob("*.efface"):   # un reste d'une suppression précédente
        shutil.rmtree(vieux, ignore_errors=True)
    with _verrou:
        _ecrire([s for s in toutes() if s.get("id") != id_])
    return True


def commande(nom: str, id_: str, adresse: str = "") -> list[str]:
    """La ligne de commande qui ouvre la séance dans son propre profil (séparée des autres et du navigateur habituel)."""
    exe = chemin(nom)
    if not exe:
        raise FileNotFoundError(nom)
    c = [exe, f"--user-data-dir={profil(id_)}", "--no-first-run", "--no-default-browser-check"]
    if adresse:
        c.append(adresse)
    return c


def ouvrir(id_: str, adresse: str = "") -> dict:
    s = _trouver(id_)
    if not s:
        return {"erreur": "seance"}
    nom = choisi()
    if not chemin(nom):
        return {"erreur": "absent", "navigateur": nom, "telecharger": NAVIGATEURS[nom][2]}
    profil(id_).mkdir(parents=True, exist_ok=True)
    subprocess.Popen(commande(nom, id_, adresse), close_fds=True)
    l = toutes()
    for x in l:
        if x.get("id") == id_:
            x["vue"] = time.time()
    with _verrou:
        _ecrire(l)
    return {"ok": True, "navigateur": nom}


def etat() -> dict:
    return {"seances": toutes(), "installes": installes(), "choisi": choisi(),
            "telecharger": {n: NAVIGATEURS[n][2] for n in ORDRE}}
