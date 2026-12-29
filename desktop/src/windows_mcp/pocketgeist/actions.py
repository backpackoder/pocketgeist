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
    r"\.windows-mcp|pocketgeist-reglages|local[\\/]pocketgeist|localappdata[^;|\n]*pocketgeist|mcp-jetons|fenetre-jeton|"
    r"pocketgeist-pc\.exe|windows-mcp\.exe|(127\.0\.0\.1|localhost|\[::1\]):8000", _re.IGNORECASE)

# Ce qui ne fait que lire part tout seul ; tout le reste attend ▶ (décidé le 06/11/2026 : on liste le permis, plus l'interdit).
_VERBES_LECTURE = {"get", "test", "select", "sort", "where", "measure", "format", "compare", "group", "convertto",
                   "convertfrom", "resolve", "join", "split"}
_NOMS_LECTURE = {"dir", "ls", "cat", "type", "echo", "gci", "gc", "gps", "gi", "gp", "gcm", "sls", "select", "sort", "where",
                 "where.exe", "measure", "ft", "fl", "whoami", "hostname", "ipconfig", "systeminfo", "tasklist",
                 "findstr", "pwd", "out-string", "write-output", "start-sleep"}
_PAS_LECTURE = {"get-clipboard", "get-credential"}
# Test-* et Resolve-* : seulement ceux qui restent sur le PC (Test-WSMan, Test-Connection, Resolve-DnsName… sortent sur
# le réseau : relecture du 01/12/2026)
_SEULS_PERMIS = {"test": {"test-path", "test-json"}, "resolve": {"resolve-path"}}

# ce que PowerShell lirait ailleurs que dans des fichiers : variables d'environnement, registre, certificats, WSMan…
_LECTEURS_PS = _re.compile(r"(?<![\w$])(env|variable|cert|hklm|hkcu|hkcr|hku|hkcc|wsman|function|alias|registry)\s*:", _re.I)
# caractères de contrôle et séparateurs de ligne Unicode : PowerShell peut y voir une fin d'instruction
_CONTROLE = _re.compile(r"[\x00-\x08\x0b-\x1f\x7f\x85\u2028\u2029]")

# fichiers et dossiers de Pocketgeist, pour voir à travers « .. » et les jokers (* ?) : « ~\.win* » les atteint aussi
_DOSSIERS_POCKETGEIST = ((("~",), ".windows-mcp"), (("~", "appdata", "local"), "pocketgeist"))


def _profil() -> str:
    import os

    return os.path.expanduser("~").lower().replace("/", "\\").rstrip("\\")


def _developper(c: str) -> str:
    """Remplace ~, $HOME, %USERPROFILE%, $env:LOCALAPPDATA… par le vrai chemin ; « / » devient « \\ »."""
    profil = _profil()
    c = (c or "").lower().replace("/", "\\")
    for v, chemin in (("$env:userprofile", profil), ("%userprofile%", profil), ("$home", profil),
                      ("$env:localappdata", profil + "\\appdata\\local"), ("%localappdata%", profil + "\\appdata\\local"),
                      ("$env:appdata", profil + "\\appdata\\roaming"), ("%appdata%", profil + "\\appdata\\roaming")):
        c = c.replace(v, chemin)
    return _re.sub(r"(?<![\w\\])~(?=\\|$|[\s'\";|,])", lambda m: profil, c)


def _joker(segment: str) -> bool:
    return any(ch in segment for ch in "*?[")


def _atteint_pocketgeist(chemin: str) -> bool:
    """Un chemin (développé, en minuscules) qui, une fois « .. » résolu et les jokers dépliés, peut tomber dans un
    dossier ou un fichier de Pocketgeist. Un joker seul en dernier (« ~\\* ») liste les noms : permis."""
    import fnmatch
    import ntpath

    profil = _profil()
    if not (_re.match(r"[a-z?*]:\\", chemin) or chemin.startswith("\\")):
        chemin = profil + "\\" + chemin  # chemin relatif : les commandes partent du dossier de la personne
    segments = [x for x in ntpath.normpath(chemin).split("\\") if x]
    base = [x for x in profil.split("\\") if x]
    for i, seg in enumerate(segments):
        dernier = i == len(segments) - 1
        if _joker(seg) and dernier and seg.strip("*.") == "":
            continue
        for parent, nom in _DOSSIERS_POCKETGEIST:
            attendu = base + list(parent[1:])
            if len(segments[:i]) == len(attendu) and all(fnmatch.fnmatchcase(attendu[k], segments[k]) or segments[k] == attendu[k]
                                                         for k in range(i)) and fnmatch.fnmatchcase(nom, seg):
                return True
    return bool(_POCKETGEIST.search(ntpath.normpath(chemin)))


def touche_pocketgeist(commande: str) -> bool:
    if _POCKETGEIST.search(commande or ""):
        return True
    c = _developper(commande)
    if _POCKETGEIST.search(c):
        return True
    # chaque mot qui ressemble à un chemin (avec \\, « .. » ou un joker) : vu à travers « .. » et les jokers
    for mot in _re.findall(r"[^\s'\";|,()<>=]+", c):
        if ("\\" in mot or ".." in mot or _joker(mot)) and _atteint_pocketgeist(mot.strip("`")):
            return True
    return False


def _lecture_mot(mot: str) -> bool:
    if mot in _PAS_LECTURE:
        return False
    if mot in _NOMS_LECTURE:
        return True
    verbe = mot.split("-", 1)[0]
    if "-" not in mot or verbe not in _VERBES_LECTURE:
        return False
    return mot in _SEULS_PERMIS[verbe] if verbe in _SEULS_PERMIS else True


# lectures sans ▶ : seulement dans ces dossiers de la personne ; jamais le réseau (audit du 14/11/2026 : Get-Content
# lisait partout, et un nom d'hôte, une adresse ou un partage réseau partait sans ▶)
_DOSSIERS_PERMIS = ("documents", "desktop", "bureau", "downloads", "téléchargements", "pictures", "images", "music",
                    "musique", "videos", "vidéos", "onedrive")
_RESEAU = _re.compile(r"\\\\|://|-computername|-cn\b|-cimsession|-session\b|\b(test-connection|test-netconnection|resolve-dnsname|"
                      r"test-wsman|[a-z]+-wsman\w*|[a-z]+-\w*pssession|invoke-command|send-mailmessage|start-bitstransfer|"
                      r"test-computersecurechannel|get-ad\w+|"
                      r"nslookup|ping|tracert|pathping|net\s+(view|use|share)|curl|wget|invoke-webrequest|invoke-restmethod|"
                      r"iwr|irm|ssh|scp|sftp|ftp|tftp|telnet)\b|\b[a-z0-9-]+\.(com|net|org|fr|io|dev|local|lan|ts\.net|internal)\b|\b\d{1,3}(\.\d{1,3}){3}\b")


def _chemins_permis(c: str) -> bool:
    """Chaque chemin cité est dans un dossier permis de la personne (sinon : ▶). « / » vaut « \\ » ; « .. » et un
    joker dans le lecteur ou le premier dossier ne passent jamais (relecture du 01/12/2026 : « ~\\Documents\\..\\AppData »,
    « C:/Users/autre »)."""
    profil = _profil()
    if "$env:" in c or "%" in c or "$(" in c:
        return False
    c = _developper(c)
    if ".." in c:
        return False
    if _re.search(r"(?<![\w\\])[?*\[][a-z?*\[]*:", c):
        return False  # « ?:\\… », « *:\\… » : un lecteur deviné
    chemins = set(_re.findall(r"[a-z]:\\[^\s'\";|,]*", c) + _re.findall(_re.escape(profil) + r"[^\s'\";|,]*", c))
    for ch in chemins:
        ch = ch.rstrip("\\")
        if not ch.startswith(profil + "\\"):
            return False
        premier = ch[len(profil) + 1:].split("\\", 1)[0]
        if premier not in _DOSSIERS_PERMIS:
            return False
    return True


# commandes qui prennent un fichier ou un dossier ; celles qui en listent
_LISTE = {"dir", "ls", "gci", "gi", "gp", "get-childitem", "get-item", "get-itemproperty", "get-itempropertyvalue", "get-acl"}
_NATIVES = {"ipconfig", "systeminfo", "tasklist", "findstr", "where.exe", "whoami", "hostname"}
_FILTRES = {"findstr", "sls", "select-string"}   # après un « | », leur premier mot est le texte cherché
_VALEURS = {"-filter", "-include", "-exclude", "-pattern", "-depth", "-first", "-last", "-tail", "-totalcount", "-head",
            "-encoding"}


def _relatifs_permis(c: str) -> bool:
    """Un chemin sans lecteur part du dossier de la personne : « .\\.ssh\\cle » ou « AppData\\x » sortaient des dossiers permis
    (audit du 29/12/2026). Et le contenu ne se lit que dans un dossier permis cité : « gci -r | gc » lirait tout."""
    d = _developper(c)
    liste_sans_dossier = False
    contenu = False
    for i, morceau in enumerate(_re.split(r"[;|&\n]+", d)):
        mots = [m.strip("'\"") for m in _re.findall(r"'[^']*'|\"[^\"]*\"|[^\s,]+", morceau)]
        if not mots:
            continue
        cmd, dossiers, saute, texte = mots[0], 0, False, False
        lit = bool(_LIT_FICHIER.search(cmd))
        contenu = contenu or (lit and cmd != "findstr")
        for m in mots[1:]:
            if saute:
                saute = False
                continue
            if m.startswith("-"):
                saute = m in _VALEURS
                if "\\" in m or ":." in m:
                    return False
                continue
            if cmd in _NATIVES and _re.fullmatch(r"\\[a-z?]{1,12}(:[^\\]*)?", m):
                if cmd == "findstr" and _re.match(r"\\[fgd]:", m):
                    return False   # une liste de fichiers lue dans un fichier
                continue
            if _re.match(r"[a-z]:\\", m):   # vérifié par _chemins_permis
                dossiers += 1
                continue
            if m in (".", ".\\"):
                continue
            if lit and "$" in m:
                return False
            relatif = m[2:] if m.startswith(".\\") else m
            if "\\" in m or (m.startswith(".") and len(m) > 1):
                if relatif.split("\\", 1)[0] not in _DOSSIERS_PERMIS:
                    return False
                dossiers += 1
            elif lit and cmd in _FILTRES and i and not texte:
                texte = True
            elif m in _DOSSIERS_PERMIS:
                dossiers += 1
            elif lit or (cmd in _LISTE and (m == "appdata" or _LIT_FICHIER.search(d))):
                return False
        if cmd in _LISTE and not dossiers:
            if any(m.startswith("-r") or m.startswith("-dep") for m in mots[1:]):
                return False
            liste_sans_dossier = True
        if lit and not dossiers and not i:
            return False
    return not (contenu and liste_sans_dossier)


# lire le CONTENU d'un fichier (01/12/2026) : l'IA pourrait le recopier ailleurs sur une consigne cachée ; sans le droit
# fichiers_lire, la commande attend le ▶ de la personne, qui la voit en entier
_LIT_FICHIER = _re.compile(r"(?<![\w-])(get-content|gc|cat|type|more|select-string|sls|import-csv|import-clixml|"
                           r"get-filehash|format-hex|fhx|findstr|certutil|select-xml|import-powershelldatafile|"
                           r"get-clipboard|gcb)(?![\w-])|\[(system\.)?io\.file\]|readall(text|bytes|lines)|"
                           r"\$\{[a-z]:\\", _re.I)


def lit_fichier(commande: str) -> bool:
    return bool(_LIT_FICHIER.search(commande or ""))


def lecture(commande: str) -> bool:
    """Vrai seulement si on est sûr que la commande ne fait que lire. Dans le doute, faux : la personne décide (▶)."""
    c = (commande or "").lower()
    if _CONTROLE.search(c) or _LECTEURS_PS.search(c) or touche_pocketgeist(c):
        return False
    if _RESEAU.search(c) or not _chemins_permis(c) or not _relatifs_permis(c):
        return False
    # parenthèses, « :: », accent grave, bloc qui ne commence pas par une variable : du code peut s'y cacher
    if dangereuse(c) or _re.search(r"[(`]|::|\{\s*[^$\s}]|ipconfig\s+/(release|renew|flushdns)", c):
        return False
    if not all(_lecture_mot(m) for m in _re.findall(r"(?<![\w\\/.:-])[a-z]+-[a-z]+", c)):
        return False
    morceaux = [m.split() for m in _re.split(r"[;|&\n]+", c) if m.strip()]
    return bool(morceaux) and all(_lecture_mot(m[0]) for m in morceaux)


# ---- App(mode="launch_executable") : un programme avec ses arguments, comme une commande (relecture du 01/12/2026) ----
# interpréteurs et hôtes de scripts : avec des arguments, ils lancent n'importe quel code
HOTES_DE_SCRIPT = {"powershell", "pwsh", "powershell_ise", "cmd", "wscript", "cscript", "mshta", "rundll32", "regsvr32",
                   "msiexec", "wmic", "bash", "wsl", "wslhost", "sh", "python", "pythonw", "py", "pyw", "node", "perl",
                   "ruby", "php", "java", "javaw", "wt", "windowsterminal", "conhost", "schtasks", "at", "forfiles",
                   "certutil", "bitsadmin", "msbuild", "installutil", "regasm", "regsvcs", "cmstp", "hh", "control",
                   "reg", "regedit", "sc", "netsh", "explorer", "runas"}
PROGRAMMES_POCKETGEIST = {"pocketgeist-pc", "windows-mcp"}


def _base(executable: str) -> str:
    nom = str(executable or "").strip().strip('"').replace("/", "\\").rsplit("\\", 1)[-1].lower()
    return nom[:-4] if nom.endswith((".exe", ".com", ".bat", ".cmd")) else nom


def hote_de_script(executable: str) -> bool:
    nom = str(executable or "").strip().lower()
    return _base(nom) in HOTES_DE_SCRIPT or nom.endswith((".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".hta",
                                                            ".py", ".msi", ".lnk", ".scr", ".cpl"))


def ligne_de_lancement(executable: str, args: list[str], cwd: str | None) -> str:
    """Ce que la personne voit avant ▶ : le programme (chemin complet) et chaque argument, comme Windows les reçoit."""
    import subprocess

    ligne = subprocess.list2cmdline([str(executable), *[str(a) for a in args]])
    return ligne + (f"\n(dossier : {cwd})" if cwd else "")


def autoriser_lancement(executable: str, args, cwd: str | None, resoudre=None) -> tuple[str | None, str]:
    """Avant App(mode="launch_executable") : refus net s'il touche à Pocketgeist ; sinon le programme et ses
    arguments s'affichent en entier et attendent ▶, comme une commande qui ne fait pas que lire. Rend (message, chemin) :
    message None = autorisé (chemin = le programme résolu, celui qui sera lancé), sinon le texte pour l'IA (PAUSE…)."""
    import json

    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            raise _pg.Refus("ARGS: args doit être une liste de textes, ex. [\"--version\"].") from None
    args = list(args or [])
    if not all(isinstance(a, str) for a in args):
        raise _pg.Refus("ARGS: args doit être une liste de textes.")
    chemin = str(executable or "").strip()
    if resoudre:
        try:
            chemin = str(resoudre(chemin))
        except ValueError as exc:
            raise _pg.Refus(f"INTROUVABLE: {exc}") from None
    ligne = ligne_de_lancement(chemin, args, cwd)
    if touche_pocketgeist(ligne + " " + str(executable)) or _base(chemin) in PROGRAMMES_POCKETGEIST or \
            _base(str(executable)) in PROGRAMMES_POCKETGEIST:
        raise _pg.Refus("REGLAGES_PROTEGES: ce lancement touche à Pocketgeist lui-même (réglages, jetons, programme, serveur "
                        "local) : refusé. Pour un réglage, utilise l'outil Autoriser, ou demande à la personne (AToi).")
    return _pg.seance.autoriser_commande(ligne, programme=True), chemin


def executer_commande(commande: str, delai: int = 60) -> str:
    """Lance la commande et rend la main dès que PowerShell a fini, même si elle a lancé un programme qui continue
    (Chrome…). Sortie dans des fichiers temporaires, pas des tubes : un programme lancé héritait du tube et l'attente
    ne finissait jamais, même après le délai (« rien ne se passe » jusqu'à ■ : journal du 05/11/2026). ■ tue la commande."""
    import subprocess
    import tempfile
    import time

    limite = time.monotonic() + max(5, min(int(delai), 230))
    with tempfile.TemporaryFile() as sortie, tempfile.TemporaryFile() as erreurs:
        import os

        # toujours depuis le dossier de la personne : un chemin relatif ne part pas du dossier du programme Pocketgeist
        p = subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", commande],
                             cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL, stdout=sortie, stderr=erreurs, creationflags=0x08000000)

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
    if not coupe and _pg.seance.pause is not None:   # ⏸ pendant qu'elle tournait : elle a pu lire l'écran ou un fichier de la personne
        return (f"Code de sortie {p.returncode}\nPAUSE: la commande est finie, ne la relance pas pour rien. La personne a mis en pause "
                "pendant qu'elle tournait : ce qu'elle a affiché ne t'est pas montré.")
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
