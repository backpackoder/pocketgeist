"""Pocketgeist Desktop : agir par le moyen le plus efficace, avant la souris (principe décidé le 04/11/2026 :
« le but, c'est résoudre des problèmes, pas recopier un humain »).

Un clic gauche simple sur un élément qui sait être actionné directement (bouton, lien, case, onglet, élément de
liste, menu) passe par l'accessibilité de Windows (UI Automation : Invoke, Toggle, Select, Expand) : pas de
déplacement de la souris, plus fiable, et ça marche même si une fenêtre passe devant. Sinon (élément inconnu, zone
de dessin, clic droit, double clic…), c'est la souris, comme avant. Réglage « Agir sans bouger la souris quand
c'est possible » (activé par défaut).
"""

from __future__ import annotations

from windows_mcp import pocketgeist as _pg

INVOKE, SELECTION_ITEM, TOGGLE, EXPAND = 10000, 10010, 10015, 10005
ATTENTE = 0.05  # après une action directe (l'officiel attend 0,5 s : un clic sans souris coûtait autant qu'avec)
TYPES = {"ButtonControl", "HyperlinkControl", "MenuItemControl", "CheckBoxControl", "RadioButtonControl",
         "TabItemControl", "ListItemControl", "TreeItemControl", "SplitButtonControl"}


def cliquer(x: int, y: int) -> str | None:
    """Actionne l'élément sous (x, y) sans la souris ; renvoie ce qui a été fait, ou None (alors : la souris)."""
    if not _pg.R.get("actions_directes", True):
        return None
    try:
        from windows_mcp.uia.controls import ControlFromPoint

        c = ControlFromPoint(int(x), int(y))
        for _ in range(3):  # l'élément sous le point, ou son parent proche (texte dans un bouton…)
            if c is None:
                return None
            if c.ControlTypeName in TYPES and c.IsEnabled:
                r = c.BoundingRectangle
                if not (r.left <= x <= r.right and r.top <= y <= r.bottom):
                    return None
                nom = (c.Name or c.ControlTypeName).strip()[:60]
                if c.ControlTypeName in ("CheckBoxControl",):
                    p = c.GetPattern(TOGGLE)
                    if p and p.Toggle(waitTime=ATTENTE):
                        return f"« {nom} » coché ou décoché directement (sans souris)"
                p = c.GetPattern(INVOKE)
                if p and p.Invoke(waitTime=ATTENTE):
                    return f"« {nom} » actionné directement (sans souris)"
                p = c.GetPattern(SELECTION_ITEM)
                if p and p.Select(waitTime=ATTENTE):
                    return f"« {nom} » sélectionné directement (sans souris)"
                p = c.GetPattern(TOGGLE)
                if p and p.Toggle(waitTime=ATTENTE):
                    return f"« {nom} » basculé directement (sans souris)"
                p = c.GetPattern(EXPAND)
                if p:
                    ouvert = p.ExpandCollapseState in (1, 2)
                    if (p.Collapse(waitTime=ATTENTE) if ouvert else p.Expand(waitTime=ATTENTE)):
                        return f"« {nom} » {'replié' if ouvert else 'déplié'} directement (sans souris)"
                return None
            c = c.GetParentControl()
    except Exception:
        return None
    return None


# ---- Commandes (PowerShell) : souvent le moyen le plus rapide (fichiers, réglages, programmes) ----------------------
import re as _re

# Ce qui efface, casse ou change la sécurité : la personne confirme d'abord (▶ dans la bulle), sinon ça part tout seul.
_DANGER = _re.compile(
    r"remove-item|\brm\b|\bdel\b|\berase\b|\brmdir\b|\brd\b|\bformat-volume\b|(?<![-\w])format\s+[a-z]:|diskpart|clear-disk|initialize-disk|"
    r"stop-computer|restart-computer|shutdown|logoff|\breg(\.exe)?\s+(add|delete|import)|set-itemproperty|"
    r"remove-itemproperty|new-itemproperty|netsh|set-mppreference|add-mppreference|bcdedit|cipher\s+/w|takeown|icacls|"
    r"set-executionpolicy|uninstall|msiexec|winget\s+(install|uninstall|upgrade)|choco\s|invoke-expression|\biex\b|"
    r"start-process[^|;]*-verb\s+runas|move-item|\bmove\b|rename-item|\bren\b|stop-process|taskkill|schtasks|"
    r"new-service|\bsc(\.exe)?\s+(delete|config|stop|create)|disable-|set-service|set-acl|remove-|clear-|"
    r"out-file|set-content|add-content|>\s*[^\s&|]|new-localuser|net\s+user|set-localuser|enable-|copy-item[^|;]*-force",
    _re.IGNORECASE)


def dangereuse(commande: str) -> bool:
    return bool(_DANGER.search(commande or ""))


# Pocketgeist lui-même : réglages, jeton de la page, programme, serveur local. Une IA ne se donne pas de droits toute seule.
_POCKETGEIST = _re.compile(
    r"\.windows-mcp|pocketgeist-reglages|local[\\/]pocketgeist|localappdata[^;|\n]*pocketgeist|"
    r"(127\.0\.0\.1|localhost|\[::1\]):8000", _re.IGNORECASE)

# Ce qui ne fait que lire part tout seul ; tout le reste attend ▶ (décidé le 06/11/2026 : on liste le permis, plus l'interdit).
_VERBES_LECTURE = {"get", "test", "select", "sort", "where", "measure", "format", "compare", "group", "convertto",
                   "convertfrom", "resolve", "join", "split"}
_NOMS_LECTURE = {"dir", "ls", "cat", "type", "echo", "gci", "gc", "gps", "gi", "gp", "gcm", "sls", "select", "sort", "where",
                 "where.exe", "measure", "ft", "fl", "whoami", "hostname", "ipconfig", "systeminfo", "tasklist", "ping",
                 "nslookup", "findstr", "pwd", "out-string", "write-output", "start-sleep"}
_PAS_LECTURE = {"get-clipboard", "get-credential"}


def touche_pocketgeist(commande: str) -> bool:
    return bool(_POCKETGEIST.search(commande or ""))


def _lecture_mot(mot: str) -> bool:
    return mot not in _PAS_LECTURE and (mot in _NOMS_LECTURE or mot.split("-", 1)[0] in _VERBES_LECTURE and "-" in mot)


# lectures sans ▶ : seulement dans ces dossiers de la personne ; jamais le réseau (audit du 14/11/2026 : Get-Content
# lisait partout, et un nom d'hôte, une adresse ou un partage réseau partait sans ▶)
_DOSSIERS_PERMIS = ("documents", "desktop", "bureau", "downloads", "téléchargements", "pictures", "images", "music",
                    "musique", "videos", "vidéos", "onedrive")
_RESEAU = _re.compile(r"\\\\|://|-computername|-cimsession|-session\b|\b(test-connection|test-netconnection|resolve-dnsname|"
                      r"nslookup|ping|tracert|pathping|net\s+(view|use|share)|curl|wget|invoke-webrequest|invoke-restmethod|"
                      r"iwr|irm)\b|\b[a-z0-9-]+\.(com|net|org|fr|io|dev|local|lan|ts\.net|internal)\b|\b\d{1,3}(\.\d{1,3}){3}\b")


def _chemins_permis(c: str) -> bool:
    """Chaque chemin cité est dans un dossier permis de la personne (sinon : ▶)."""
    import os

    profil = os.path.expanduser("~").lower().replace("/", "\\")
    c = c.replace("$env:userprofile", profil).replace("$home", profil)
    if "$env:" in c or "$(" in c:
        return False
    chemins = _re.findall(r"[a-z]:\\[^\s'\";|,]*", c) + [profil + m[1:] for m in _re.findall(r"~[\\/][^\s'\";|,]*", c)]
    for ch in chemins:
        ch = ch.replace("/", "\\").rstrip("\\")
        if not ch.startswith(profil + "\\"):
            return False
        premier = ch[len(profil) + 1:].split("\\", 1)[0]
        if premier not in _DOSSIERS_PERMIS:
            return False
    return True


# lire le CONTENU d'un fichier (01/12/2026) : l'IA pourrait le recopier ailleurs sur une consigne cachée ; sans le droit
# fichiers_lire, la commande attend le ▶ de la personne, qui la voit en entier
_LIT_FICHIER = _re.compile(r"(?<![\w-])(get-content|gc|cat|type|more|select-string|sls|import-csv|import-clixml|"
                           r"get-filehash|format-hex|fhx|findstr|certutil)(?![\w-])|\[(system\.)?io\.file\]|readall(text|bytes|lines)|"
                           r"\$\{[a-z]:\\", _re.I)


def lit_fichier(commande: str) -> bool:
    return bool(_LIT_FICHIER.search(commande or ""))


def lecture(commande: str) -> bool:
    """Vrai seulement si on est sûr que la commande ne fait que lire. Dans le doute, faux : la personne décide (▶)."""
    c = (commande or "").lower()
    if _RESEAU.search(c) or not _chemins_permis(c):
        return False
    # parenthèses, « :: », accent grave, bloc qui ne commence pas par une variable : du code peut s'y cacher
    if dangereuse(c) or _re.search(r"[(`]|::|\{\s*[^$\s}]|ipconfig\s+/(release|renew|flushdns)", c):
        return False
    if not all(_lecture_mot(m) for m in _re.findall(r"(?<![\w\\/.:-])[a-z]+-[a-z]+", c)):
        return False
    morceaux = [m.split() for m in _re.split(r"[;|&\n]+", c) if m.strip()]
    return bool(morceaux) and all(_lecture_mot(m[0]) for m in morceaux)


def executer_commande(commande: str, delai: int = 60) -> str:
    """Lance la commande et rend la main dès que PowerShell a fini, même si elle a lancé un programme qui continue
    (Chrome…). Sortie dans des fichiers temporaires, pas des tubes : un programme lancé héritait du tube et l'attente
    ne finissait jamais, même après le délai (« rien ne se passe » jusqu'à ■ : journal du 05/11/2026). ■ tue la commande."""
    import subprocess
    import tempfile
    import time

    limite = time.monotonic() + max(5, min(int(delai), 230))
    with tempfile.TemporaryFile() as sortie, tempfile.TemporaryFile() as erreurs:
        p = subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", commande],
                             stdin=subprocess.DEVNULL, stdout=sortie, stderr=erreurs, creationflags=0x08000000)

        def tuer() -> None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=0x08000000)

        coupe = ""
        while p.poll() is None:
            if time.monotonic() > limite:
                tuer()
                coupe = f"Délai dépassé ({delai} s) : la commande a été arrêtée."
                break
            if not _pg.seance.active():
                tuer()
                coupe = "La personne a arrêté le pilotage : la commande a été arrêtée."
                break
            time.sleep(0.1)

        def lire(f) -> str:
            f.seek(0)
            return f.read().decode("utf-8", "replace")

        texte_sortie, texte_erreurs = lire(sortie), lire(erreurs)
    resultat = (texte_sortie + (("\n[erreurs]\n" + texte_erreurs) if texte_erreurs.strip() else "")).strip() or "(rien)"
    if len(resultat) > 20000:
        resultat = resultat[:20000] + "\n… (coupé)"
    return f"{coupe}\n{resultat}" if coupe else f"Code de sortie {p.returncode}\n{resultat}"


def ecrire(x: int, y: int, texte_a_ecrire: str) -> str | None:
    """Remplit le champ sous (x, y) par l'accessibilité de Windows (ValuePattern), sans le clavier : la personne peut
    taper ailleurs en même temps. Seulement pour remplacer tout le contenu ; vérifié en relisant le champ (sinon
    None : alors le clavier, comme avant). Jamais un champ mot de passe (protections.py s'en charge avant)."""
    if not _pg.R.get("actions_directes", True):
        return None
    try:
        from windows_mcp.uia.controls import ControlFromPoint

        c = ControlFromPoint(int(x), int(y))
        if c is None or c.IsPassword or not c.IsEnabled:
            return None
        p = c.GetPattern(10002)  # ValuePattern
        if not p or p.IsReadOnly:
            return None
        if not p.SetValue(texte_a_ecrire, waitTime=ATTENTE):
            return None
        if (p.Value or "") != texte_a_ecrire:
            return None
        nom = (c.Name or c.ControlTypeName).strip()[:40]
        return f"Texte écrit directement dans « {nom} » (sans clavier)"
    except Exception:
        return None
