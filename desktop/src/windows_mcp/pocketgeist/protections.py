"""Pocketgeist Desktop : protections (Réglages → Protections), chacune protégée par défaut, comme sur le téléphone.

- Mots de passe : l'IA n'écrit pas dans un champ mot de passe (elle demande à la personne avec AToi).
- Réglages de Windows : l'IA peut lire ces fenêtres mais pas y agir (Paramètres, Panneau de configuration,
  Gestionnaire des tâches, Sécurité Windows, Éditeur du Registre, consoles d'administration…).
- Installations : l'IA n'agit pas dans un programme d'installation (msiexec, « …setup.exe », « …install….exe ») ;
  les fenêtres « Contrôle de compte d'utilisateur » sont de toute façon hors de sa portée (bureau sécurisé).
- Se connecter (05/11/2026, comme sur le téléphone) : sur une page avec un champ mot de passe, l'IA n'appuie pas sur
  « Se connecter », « Log in », « Suivant »… ; elle demande à la personne de le faire (AToi).
- Applis : toutes sauf une liste, ou seulement une liste (comme les applis de Tailscale). Dans une appli interdite,
  l'IA ne lit ni n'agit ; elle peut seulement en sortir (outil App, raccourcis).
- Terminaux (01/12/2026, relecture de sécurité) : invite de commandes, PowerShell, Terminal Windows, consoles, et la
  fenêtre « Exécuter » (Win+R) : l'IA peut les lire mais n'y écrit, n'y clique ni n'y tape jamais (CONSOLE_PROTEGEE) ;
  une commande passe par l'outil Commande, qui l'affiche en entier et attend ▶. Win+R et Win+X (menu « Windows + X »)
  demandent le droit reglages_ia.
- Envois (droit envoi_ia, 01/12/2026) : les boutons Envoyer, Payer, Supprimer, Publier (clic, ou Entrée / Espace sur le
  bouton qui a le focus) ; Entrée dans un navigateur ou une messagerie : voir _envoi_clavier ; glisser sur la Corbeille.
"""

from __future__ import annotations

import ctypes
import re as _re
from ctypes import wintypes

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist import politique as _politique
from windows_mcp.pocketgeist.erreurs import ignoree

# tirées de la table des outils (politique.py) : un outil nouveau y est classé, ou il est refusé (INCONNU)
ACTIONS = _politique.ACTIONS_PROTEGEES  # gestes vérifiés ici (App a ses propres règles plus bas)
LECTURES = _politique.LECTURES_DE_CONTENU  # lisent l'écran : refusées dans une appli interdite
SORTIES = _politique.SORTIES  # permis même dans une appli interdite (Shortcut : seulement pour en sortir)
# dans une appli interdite, les seuls raccourcis permis servent à en sortir (sinon on pouvait y taper : audit du 14/11/2026)
TOUCHES_SORTIE = {"alt+tab", "alt+shift+tab", "win", "win+d", "win+m", "win+tab", "alt+f4", "ctrl+w", "esc", "escape",
                  "ctrl+alt+tab", "win+home"}
# touches qui ne tapent rien : permises même quand le champ actif est un mot de passe
TOUCHES_NEUTRES = TOUCHES_SORTIE | {"tab", "shift+tab", "up", "down", "left", "right", "home", "end", "pageup", "pagedown"}

PROGRAMMES_REGLAGES = {
    "systemsettings.exe", "systemsettingsadminflows.exe", "control.exe", "mmc.exe", "regedit.exe", "taskmgr.exe",
    "sechealthui.exe", "msconfig.exe", "useraccountcontrolsettings.exe", "gpedit.exe", "services.exe",
    "windowsdefender.exe", "securityhealthsystray.exe", "rundll32.exe", "systempropertiesadvanced.exe",
    "systempropertiesprotection.exe", "netplwiz.exe", "lusrmgr.exe",
}
CONSOLE = {"ctrl+shift+j", "ctrl+shift+i", "ctrl+shift+k", "ctrl+shift+c", "f12", "ctrl+alt+i", "cmd+alt+j"}  # outils de développement
TITRES_REGLAGES = ("panneau de configuration", "control panel", "panel de control")
# terminaux : l'IA peut les lire, jamais y écrire (une ligne tapée puis Entrée = une commande sans ▶ ; relecture du 01/12/2026)
PROGRAMMES_CONSOLE = {"cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe", "windowsterminal.exe", "wt.exe",
                      "conhost.exe", "openconsole.exe", "bash.exe", "wsl.exe", "wslhost.exe", "mintty.exe"}
TITRES_EXECUTER = ("exécuter", "run", "ejecutar")  # la fenêtre Win+R appartient à explorer.exe
ALIAS_WIN = {"win", "windows", "super", "meta", "cmd", "lwin", "rwin"}
# où Entrée envoie : navigateurs (dans la page web) et messageries (partout) ; ailleurs (éditeurs, tableurs…) Entrée
# reste permise (retour à la ligne, validation d'une cellule)
NAVIGATEURS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
MESSAGERIES = {"telegram.exe", "discord.exe", "slack.exe", "teams.exe", "ms-teams.exe", "outlook.exe", "olk.exe",
               "thunderbird.exe", "signal.exe", "messenger.exe"}
TITRES_MESSAGERIES = ("whatsapp", "messenger", "telegram", "teams", "signal")  # applis du Store (applicationframehost.exe)
TOUCHES_VALIDER = {"enter", "return", "numpadenter"}
TOUCHES_SUPPRIMER = {"delete", "del", "suppr", "supr"}


def premier_plan() -> tuple[str, str]:
    """(programme, titre) de la fenêtre au premier plan, en minuscules ; ("", "") si inconnu."""
    try:
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        if not h:
            return "", ""
        n = u.GetWindowTextLengthW(h)
        tampon = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, tampon, n + 1)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        import psutil

        return psutil.Process(pid.value).name().lower(), tampon.value.lower()
    except Exception:
        return "", ""


def _nom(p: str) -> str:
    p = (p or "").strip().lower()
    return p if p.endswith(".exe") else p + ".exe"


def _fenetre_pocketgeist(titre: str) -> bool:
    """La fenêtre de l'appli Pocketgeist Desktop (réglages, assistant, navigateur de l'IA…)."""
    return (titre or "").strip().lower() == "pocketgeist desktop"


def appli_interdite(programme: str) -> bool:
    if not programme:
        return False
    liste = {_nom(x) for x in _pg.R.get("applis_liste", []) if str(x).strip()}
    nom = _nom(programme)
    if nom in ("explorer.exe", "windows-mcp.exe", "python.exe", "pythonw.exe", "pocketgeist-pc.exe"):
        return False  # le bureau et Pocketgeist lui-même restent toujours permis
    if "appli:" + nom in _pg.seance.permis:
        return False  # la personne l'a autorisée pour cette séance
    if _pg.R.get("applis_mode", "sauf") == "seulement":
        return nom not in liste
    return nom in liste


TITRES_UWP = ("paramètres", "settings", "configuración", "sécurité windows", "windows security", "seguridad de windows")


def _ecran_reglages(programme: str, titre: str) -> bool:
    # Paramètres et Sécurité Windows sont des applis modernes : leur fenêtre appartient à applicationframehost.exe
    return programme in PROGRAMMES_REGLAGES or (programme == "explorer.exe" and any(t in titre for t in TITRES_REGLAGES)) or (
        programme == "applicationframehost.exe" and any(titre == t or titre.startswith(t) for t in TITRES_UWP))


def _console(programme: str, titre: str) -> bool:
    return programme in PROGRAMMES_CONSOLE or (programme == "explorer.exe" and (titre or "").strip() in TITRES_EXECUTER)


def _sorte_envoi(programme: str, titre: str) -> str:
    """« messagerie », « navigateur » ou "" : là où Entrée peut envoyer un message ou valider un formulaire."""
    if programme in MESSAGERIES or programme.startswith("whatsapp") or (
            programme == "applicationframehost.exe" and any(t in (titre or "") for t in TITRES_MESSAGERIES)):
        return "messagerie"
    return "navigateur" if programme in NAVIGATEURS else ""


def _touches(touches: str) -> set[str]:
    return {"win" if k in ALIAS_WIN else k for k in touches.split("+") if k}


# ce que la personne a copié ne se lit pas : le coller à l'écran revenait à le lire (29/12/2026)
COLLER_REFUSE = (
    "PRESSE_PAPIERS: le presse-papiers contient ce que la personne a copié (peut-être un mot de passe ou un code) : tu ne le "
    "colles pas et tu n'ouvres pas son historique. Pour écrire un texte, utilise l'outil Type ; pour copier puis coller, "
    "copie d'abord toi-même (ctrl+c) ; si c'est bien ce qu'elle a copié qu'il faut coller, demande-lui de le faire (outil AToi).")


def _colle(cles: set[str]) -> bool:
    return "v" in cles and bool(cles & {"ctrl", "control", "win"}) or bool(cles & {"insert", "ins"}) and "shift" in cles


_presse_ia: int | None = None  # le numéro du presse-papiers quand c'est l'IA qui l'a rempli


MOTS_COLLER = _re.compile(r"^(coller|paste|pegar)(\s[\s\S]*)?$", _re.IGNORECASE)


def _bouton_coller(x: int, y: int) -> bool:
    c = _controle(x, y)
    try:
        for _ in range(3):  # le texte dans le bouton, ou le bouton lui-même
            if c is None or c.ControlTypeName in CHAMPS:
                return False
            if MOTS_COLLER.match((c.Name or "").strip()):
                return True
            c = c.GetParentControl()
    except Exception as e:
        ignoree("protections._bouton_coller", e)
    return False


def numero_presse_papiers() -> int | None:
    """Windows change ce numéro chaque fois que le presse-papiers change."""
    try:
        return int(ctypes.windll.user32.GetClipboardSequenceNumber()) or None
    except Exception:
        return None


def presse_papiers_de_l_ia() -> bool:
    n = numero_presse_papiers()
    return n is not None and n == _presse_ia


def suivre_presse_papiers(nom: str, avant: int | None, humain: bool) -> None:
    """Après un geste de l'IA : le presse-papiers est à elle si c'est ce geste qui l'a changé. Type et MultiEdit collent un
    long texte puis remettent ce qu'il y avait : il reste à celui à qui il était."""
    global _presse_ia
    apres = numero_presse_papiers()
    if apres == avant:
        return
    a_elle = avant is not None and avant == _presse_ia if nom in ("Type", "MultiEdit") else not humain
    _presse_ia = apres if a_elle else None


def _vrai(v) -> bool:
    return v is True or str(v).strip().lower() == "true"


TITRES_INSTALLATION = ("setup", "install", "assistant d'installation", "désinstall", "instalación", "uninstall")


def _installation(programme: str, titre: str = "") -> bool:
    return (programme == "msiexec.exe" or "setup" in programme or "install" in programme or programme.startswith("unins")
            or programme.endswith(".tmp") or any(t in titre for t in TITRES_INSTALLATION))


def _est_mot_de_passe(c) -> bool:
    """Champ de mot de passe, même affiché en clair par un site (il ne se dit plus mot de passe : son nom reste)."""
    from windows_mcp.tree.views import nom_secret

    return bool(c and (c.IsPassword or c.ControlType == 50004 and (nom_secret(c.Name) or nom_secret(getattr(c, "AutomationId", "")))))


def _champ_mot_de_passe(x: int, y: int) -> bool:
    try:
        from windows_mcp.uia.controls import ControlFromPoint

        c = ControlFromPoint(int(x), int(y))
        return _est_mot_de_passe(c)
    except Exception:
        return False


def _focus_mot_de_passe() -> bool:
    try:
        from windows_mcp.uia.controls import GetFocusedControl

        c = GetFocusedControl()
        return _est_mot_de_passe(c)
    except Exception:
        return False


MOTS_CONNEXION = _re.compile(r"^(se connecter|connexion|s'identifier|me connecter|valider|continuer|suivant|log ?in|"
                             r"sign ?in|login|continue|next|submit|iniciar sesi[oó]n|entrar|acceder|continuar|siguiente)$",
                             _re.IGNORECASE)


# Envoyer, payer, supprimer, publier (01/12/2026, relecture de sécurité) : une page ou un message lu par l'IA peut
# contenir des consignes qui la détournent ; ces boutons-là demandent l'accord de la personne (droit envoi_ia). Mêmes
# mots que sur le téléphone et dans le navigateur cloud ; l'extension du navigateur reçoit ce motif (donc : syntaxe
# commune à Python et JavaScript, sans drapeau ni groupe nommé). Règle : le libellé COMMENCE par un de ces mots entiers
# (« Pay $12.00 », « Envoyer le message », « Supprimer le compte ») ; « envoi » et « order » seuls n'y sont plus
# (« Envoi gratuit », « Order history » : des noms, pas des actions).
MOTS_SENSIBLES = _re.compile(
    r"^(?:envoyer|send|enviar|répondre et envoyer|payer|pay|pagar|paiement|payment|pago|"
    r"payer maintenant|pay now|pagar ahora|acheter|buy|buy now|comprar|acheter maintenant|commander|order now|place order|"
    r"place your order|passer (?:la )?commande|(?:confirmer|valider) (?:la )?commande|confirmer (?:le )?paiement|confirmer et payer|"
    r"valider (?:le )?paiement|(?:confirmer|valider) (?:le )?virement|confirm (?:order|payment|purchase|and pay|transfer)|"
    r"confirmar (?:pedido|pago|compra|y pagar|transferencia)|réaliser la commande|virement|faire un virement|transf[eé]rer|transfer|transferir|envoyer l'argent|"
    r"send money|enviar dinero|supprimer|delete|eliminar|borrar|effacer|supprimer définitivement|delete forever|delete permanently|"
    r"eliminar (?:definitivamente|para siempre)|vider la corbeille|empty trash|vaciar papelera|publier|publish|post|publicar|tweet|"
    r"poster|partager maintenant|share now|compartir ahora|s'abonner|subscribe|suscribirse|souscrire)(?:\s[\s\S]*)?$", _re.IGNORECASE)
FIN_DE_LIBELLE = ".…!?: "  # retirée à la fin du libellé, ici et dans l'extension (fond.js)


def libelle_sensible(nom: str | None) -> bool:
    if not nom:
        return False
    return bool(MOTS_SENSIBLES.match(" ".join(str(nom).split()).rstrip(FIN_DE_LIBELLE).strip()))


def _bouton_sensible(x: int, y: int) -> str | None:
    try:
        from windows_mcp.uia.controls import ControlFromPoint

        c = ControlFromPoint(int(x), int(y))
        for _ in range(3):  # le texte dans le bouton, ou le bouton lui-même
            if c is None or c.ControlTypeName in CHAMPS:   # un champ « Envoyer un message » n'est pas un bouton
                return None
            nom = (c.Name or "").strip()
            if libelle_sensible(nom):
                return " ".join(nom.split()).rstrip(FIN_DE_LIBELLE)[:60]
            c = c.GetParentControl()
    except Exception:
        return None
    return None


def _page_de_connexion() -> bool:
    """La fenêtre au premier plan contient un champ mot de passe."""
    try:
        from windows_mcp.uia.controls import GetForegroundControl
        from windows_mcp.uia.core import CreatePropertyCondition

        f = GetForegroundControl()
        if not f:
            return False
        if f.FindFirst(4, CreatePropertyCondition(30019, True)):  # descendants, IsPassword
            return True
        # mot de passe affiché en clair par le site : le champ ne se dit plus mot de passe (29/12/2026)
        return any(_est_mot_de_passe(c) for c in f.FindAll(4, CreatePropertyCondition(30003, 50004)))  # champs de saisie
    except Exception:
        return False


def _bouton_de_connexion(x: int, y: int) -> str | None:
    try:
        from windows_mcp.uia.controls import ControlFromPoint

        c = ControlFromPoint(int(x), int(y))
        for _ in range(3):  # le texte dans le bouton, ou le bouton lui-même
            if c is None or c.ControlTypeName in CHAMPS:   # un champ « Envoyer un message » n'est pas un bouton
                return None
            nom = (c.Name or "").strip().rstrip(".… ")
            if nom and MOTS_CONNEXION.match(nom):
                return nom
            c = c.GetParentControl()
    except Exception:
        return None
    return None


def _fenetre_sous(x: int, y: int) -> tuple[str, str]:
    """(programme, titre) de la fenêtre principale sous le point."""
    try:
        import psutil

        u = ctypes.windll.user32
        h = u.GetAncestor(u.WindowFromPoint(wintypes.POINT(int(x), int(y))), 2)  # GA_ROOT
        if not h:
            return "", ""
        n = u.GetWindowTextLengthW(h)
        tampon = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, tampon, n + 1)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        return psutil.Process(pid.value).name().lower(), tampon.value.lower()
    except Exception:
        return "", ""


def _lire(v):
    if isinstance(v, str):
        try:
            import json

            return json.loads(v)
        except ValueError:
            return None
    return v


def _depuis_etiquette(etiquette) -> tuple[int, int] | None:
    """Coordonnées d'une étiquette (label) de la dernière lecture de l'écran ; None si inconnue."""
    try:
        import sys

        d = getattr(sys.modules.get("windows_mcp.__main__"), "desktop", None)
        return tuple(d.get_coordinates_from_label(int(etiquette))) if d else None
    except Exception:
        return None


def _points(nom: str, args: dict) -> list[tuple[int, int]]:
    """Tous les endroits que l'outil va toucher : coordonnées ET étiquettes (sinon une étiquette contournait les
    protections : audit du 05/11/2026)."""
    pts = []
    loc = _lire(args.get("loc"))
    if isinstance(loc, (list, tuple)) and len(loc) >= 2:
        pts.append((int(loc[0]), int(loc[1])))
    if args.get("label") is not None:
        pts.append(_depuis_etiquette(args["label"]))
    for e in _lire(args.get("locs")) or []:
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            pts.append((int(e[0]), int(e[1])))
    for e in _lire(args.get("labels")) or []:
        pts.append(_depuis_etiquette(e[0] if isinstance(e, (list, tuple)) else e))
    if nom == "Move" and _vrai(args.get("drag")):
        # le point de départ d'un glisser compte aussi (sinon on glissait depuis une fenêtre protégée) ; sans from_loc,
        # le glisser part de la position actuelle de la souris
        depart = _lire(args.get("from_loc"))
        if isinstance(depart, (list, tuple)) and len(depart) >= 2:
            pts.append((int(depart[0]), int(depart[1])))
        else:
            pts.append(_position_souris())
    return [p for p in pts if p]


def _position_souris() -> tuple[int, int] | None:
    try:
        p = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        return int(p.x), int(p.y)
    except Exception:
        return None


def _controle(x: int | None = None, y: int | None = None):
    """L'élément sous le point, ou celui qui a le focus (sans point) ; None si inconnu."""
    try:
        from windows_mcp.uia.controls import ControlFromPoint, GetFocusedControl

        return ControlFromPoint(int(x), int(y)) if x is not None else GetFocusedControl()
    except Exception:
        return None


def _dans_page_web(point: tuple[int, int] | None) -> bool:
    """L'élément (sous le point, sinon celui qui a le focus) est dans le contenu d'une page web (un DocumentControl
    parmi ses parents) ; vrai aussi quand on ne sait pas : dans le doute, protégé. La barre d'adresse du navigateur
    est hors de la page : Entrée y reste permise."""
    c = _controle(*point) if point else _controle()
    if c is None:
        return True
    try:
        for _ in range(40):
            if c is None:
                return False  # remonté jusqu'au bureau sans rencontrer de page web
            if c.ControlTypeName == "DocumentControl":
                return True
            c = c.GetParentControl()
    except Exception:
        return True
    return True


def _focus_bouton() -> tuple[str, str] | None:
    """(type, nom) de l'élément qui a le focus ; None si inconnu."""
    c = _controle()
    try:
        return (c.ControlTypeName or "", " ".join((c.Name or "").split())) if c is not None else None
    except Exception:
        return None


CHAMPS = {"EditControl", "DocumentControl", "ComboBoxControl"}
MOTS_CORBEILLE = _re.compile(r"^(corbeille|recycle bin|papelera(?: de reciclaje)?)$", _re.IGNORECASE)


def _noms_sous(x: int, y: int) -> list[str]:
    """Les noms de l'élément sous le point et de ses deux parents."""
    noms = []
    c = _controle(x, y)
    try:
        for _ in range(3):
            if c is None:
                break
            noms.append((c.Name or "").strip())
            c = c.GetParentControl()
    except Exception as e:
        ignoree("protections._noms_sous", e)
    return noms


def _envoi_clavier(nom: str, args: dict, touches: str, fenetres: list[tuple[str, str]], points: list) -> str | None:
    """Ce que le clavier enverrait sans le droit envoi_ia, ou None. Règle (01/12/2026, relecture de sécurité) :
    - Entrée (Type press_enter, un retour à la ligne dans le texte de Type ou MultiEdit, raccourci enter / return /
      numpadenter, seul ou avec ctrl, alt… ; shift+enter = retour à la ligne, permis) : refusée dans une messagerie
      (WhatsApp, Telegram, Discord, Slack, Teams, Outlook, Thunderbird, Signal, Messenger), et dans un navigateur
      quand le champ est dans la page web (un formulaire, une conversation) ; permise dans la barre d'adresse et dans
      les autres programmes (éditeurs, tableurs, où Entrée ne fait qu'un retour à la ligne).
    - Espace seule : refusée dans un navigateur ou une messagerie sauf dans un champ de texte (elle y tape une espace ;
      ailleurs elle actionne le bouton qui a le focus).
    - Entrée ou Espace sur un bouton au nom sensible (Envoyer, Payer…) qui a le focus : refusées partout, comme le clic.
    Approximation assumée : un vrai éditeur de documents dans une page web (Google Docs…) demande aussi le droit."""
    cles = _touches(touches)
    entree = (nom == "Type" and (_vrai(args.get("press_enter")) or any(ch in str(args.get("text") or "") for ch in "\n\r"))) or (
        nom == "MultiEdit" and any("\n" in t or "\r" in t for t in _textes_multiedit(args))) or (
        nom == "Shortcut" and bool(cles & TOUCHES_VALIDER) and cles - TOUCHES_VALIDER != {"shift"})
    espace = nom == "Shortcut" and cles == {"space"}
    # Suppr, Maj+Suppr (et Ctrl+D dans l'Explorateur) sur des fichiers ou des messages choisis : ça supprime, comme le bouton
    # (27/12/2026) ; dans un champ de texte, ça n'efface que du texte
    efface = nom == "Shortcut" and (cles & TOUCHES_SUPPRIMER and cles <= TOUCHES_SUPPRIMER | {"shift", "ctrl"} or cles == {"ctrl", "d"})
    if efface:
        for programme, titre in fenetres:
            if programme == "explorer.exe" or (cles & TOUCHES_SUPPRIMER and _sorte_envoi(programme, titre) == "messagerie"):
                focus = _focus_bouton()
                if focus is None or focus[0] not in CHAMPS:
                    return texte_touche(touches)
        return None
    if not (entree or espace):
        return None
    if nom == "Shortcut":
        focus = _focus_bouton()
        if focus and focus[0] not in CHAMPS and libelle_sensible(focus[1]):
            return focus[1].rstrip(FIN_DE_LIBELLE)[:60]
    for programme, titre in fenetres:
        sorte = _sorte_envoi(programme, titre)
        if not sorte:
            continue
        if espace:
            focus = _focus_bouton()
            if focus is None or focus[0] not in CHAMPS:
                return texte_touche(touches)
            continue
        if sorte == "messagerie" or _dans_page_web(points[0] if points else None):
            return texte_touche(touches) if nom == "Shortcut" else "Entrée"
    return None


def _textes_multiedit(args: dict) -> list[str]:
    textes = []
    for cle in ("locs", "labels"):
        for e in _lire(args.get(cle)) or []:
            if isinstance(e, (list, tuple)) and e:
                textes.append(str(e[-1]))
    return textes


def texte_touche(touches: str) -> str:
    return "+".join(k.capitalize() for k in touches.split("+") if k) or "Entrée"


def verifier(nom: str, args: dict) -> None:
    """Lève Refus si l'outil tomberait sur une zone protégée."""
    _politique.categorie(nom)  # refus par défaut : un outil absent de la table n'est jamais « sans protection »
    if nom not in ACTIONS | LECTURES | _politique.ACTIONS_A_PART:
        return
    programme, titre = premier_plan()
    # la personne a cliqué, tapé ou repris (▶) depuis le dernier outil de l'IA, et la fenêtre au premier plan a changé :
    # l'IA relit l'écran avant d'y agir (22/11/2026 : un lien prévu pour Chrome a été tapé dans la conversation Claude)
    vu = getattr(_pg.seance, "premier_plan_vu", None)
    if nom in ACTIONS and getattr(_pg.seance, "humain_depuis", False) and vu and vu[0] and (programme, titre) != tuple(vu):
        raise _pg.Refus(
            f"PREMIER_PLAN: la fenêtre au premier plan a changé depuis ta dernière lecture ({vu[0]} « {vu[1][:40]} » → "
            f"{programme} « {titre[:40]} ») : la personne a repris la main entre-temps. Relis l'écran (Snapshot), "
            "remets la bonne fenêtre devant (outil App) si besoin, puis recommence.")
    if nom in ACTIONS and getattr(_pg.seance, "relire", False):
        raise _pg.Refus(
            "RELIS: la séance reprend après une pause pendant laquelle la personne a pu tout changer. Relis l'écran "
            "(Snapshot, ou l'outil Page pour une page web) et repars de ce que tu vois, pas de ton étape d'avant.")
    touches = str(args.get("shortcut") or "").lower().replace(" ", "")
    cles = _touches(touches)
    if nom == "Shortcut" and "win" in cles and cles & {"r", "x"} and not _pg.autorise("reglages_ia"):
        # Win+R (Exécuter) lance n'importe quelle commande sans ▶ ; Win+X ouvre le menu des outils d'administration
        raise _pg.Refus(
            "REGLAGES_PROTEGES: Win+R (Exécuter) et Win+X (outils d'administration) lancent des commandes sans que la "
            "personne les voie. Pour une commande, utilise l'outil Commande (elle s'affiche en entier et attend ▶) ; pour "
            "un programme, l'outil App. Sinon, propose de l'activer (outil Autoriser, reglage=reglages_ia), ou AToi.")
    if appli_interdite(programme) and (nom not in SORTIES or (nom == "Shortcut" and touches not in TOUCHES_SORTIE)):
        raise _pg.Refus(
            f"APPLI_PROTEGEE: {programme} est interdite à l'IA (réglage de la personne) : tu ne peux ni la lire ni y "
            f"agir ; ouvre une autre appli (outil App), demande-lui de le faire (outil AToi), ou si tu en as vraiment "
            f"besoin propose de l'autoriser (outil Autoriser, reglage=appli:{programme}).")
    if nom == "Navigateur":  # une séance du navigateur de ce PC : refusée si ce navigateur est une appli interdite
        from windows_mcp.pocketgeist import navigateur

        exe = navigateur.NAVIGATEURS[navigateur.choisi()][0]
        if appli_interdite(exe) and _pg.R.get("applis_mode") == "sauf":
            raise _pg.Refus(f"APPLI_PROTEGEE: {exe} est interdite à l'IA (réglage de la personne). Si tu en as vraiment "
                            f"besoin, propose de l'autoriser (outil Autoriser, reglage=appli:{exe}).")
        return
    if nom == "App":
        cible = str(args.get("name") or args.get("executable") or "").strip().lower()
        if cible and (appli_interdite(cible) or appli_interdite(cible.replace("\\", "/").rsplit("/", 1)[-1])) and (
                _pg.R.get("applis_mode") == "sauf"):
            raise _pg.Refus(f"APPLI_PROTEGEE: {cible} est interdite à l'IA (réglage de la personne). Si tu en as "
                            f"vraiment besoin, propose de l'autoriser (outil Autoriser, reglage=appli:{_nom(cible)}).")
        return
    if nom not in ACTIONS:
        return
    if _fenetre_pocketgeist(titre) and nom != "Shortcut" or (_fenetre_pocketgeist(titre) and touches not in TOUCHES_SORTIE):
        # l'IA n'agit jamais dans la fenêtre de Pocketgeist (elle s'y autoriserait elle-même), comme sur le téléphone
        raise _pg.Refus("REGLAGES_PROTEGES: c'est la fenêtre de Pocketgeist : l'IA n'y agit pas. Pour un réglage, utilise "
                        "l'outil Autoriser (la personne répond dans la bulle) ; sinon change de fenêtre (outil App).")
    if not _pg.autorise("reglages_ia") and _ecran_reglages(programme, titre):
        raise _pg.Refus(
            "REGLAGES_PROTEGES: les réglages de Windows sont protégés (tu peux les lire, pas y agir). Tu peux proposer de l'activer (outil Autoriser, reglage=reglages_ia). Demande à la "
            "personne de faire ce geste elle-même (outil AToi), ou de t'y autoriser dans Pocketgeist → Réglages.")
    if not _pg.autorise("install_ia") and _installation(programme, titre):
        raise _pg.Refus(
            "INSTALLATION_PROTEGEE: les installations sont protégées. Tu peux proposer de l'activer (outil Autoriser, reglage=install_ia). Demande à la personne de faire ce geste "
            "elle-même (outil AToi), par exemple « clique sur Installer ».")
    if not _pg.autorise("console_ia") and nom == "Shortcut" and touches in CONSOLE:
        raise _pg.Refus(
            "CONSOLE_PROTEGEE: tu peux proposer de l'activer (outil Autoriser, reglage=console_ia). Lancer du code dans une page web agit avec les comptes connectés : la personne ne l'a pas "
            "autorisé (Réglages → Protections). Explique-lui ce que ferait le script et demande-lui de l'autoriser, ou "
            "fais autrement.")
    points = _points(nom, args)
    sous = [_fenetre_sous(*p) for p in points]
    # les fenêtres que l'outil touche : sous chaque point (le premier plan si inconnu) ; le clavier : le premier plan
    fenetres = [(prog, tit) if prog else (programme, titre) for prog, tit in sous] if nom != "Shortcut" and sous else [
        (programme, titre)]
    ecrit = nom in ("Type", "MultiEdit", "Click", "MultiSelect") or (nom == "Move" and _vrai(args.get("drag"))) or (
        nom == "Shortcut" and touches not in TOUCHES_NEUTRES)
    if ecrit and any(_console(prog, tit) for prog, tit in fenetres):
        raise _pg.Refus(
            "CONSOLE_PROTEGEE: c'est un terminal (invite de commandes, PowerShell, Terminal) ou la fenêtre « Exécuter » : "
            "tu peux le lire, mais jamais y taper, y coller ni y cliquer (une ligne + Entrée = une commande que la personne "
            "n'a pas vue). Utilise l'outil Commande à la place : il montre la commande en entier et attend son ▶. "
            "Ou demande-lui de le faire (outil AToi).")
    # le geste tombe peut-être sur une autre fenêtre que celle du premier plan
    for prog, tit in sous:
        if prog and prog != programme:
            if appli_interdite(prog):
                raise _pg.Refus(f"APPLI_PROTEGEE: {prog} est interdite à l'IA (réglage de la personne). Si tu en as "
                                f"vraiment besoin, propose de l'autoriser (outil Autoriser, reglage=appli:{prog}).")
            if not _pg.autorise("reglages_ia") and _ecran_reglages(prog, tit):
                raise _pg.Refus("REGLAGES_PROTEGES: les réglages de Windows sont protégés. Demande à la personne de "
                                "faire ce geste elle-même (outil AToi).")
            if _fenetre_pocketgeist(tit):
                raise _pg.Refus("REGLAGES_PROTEGES: c'est la fenêtre de Pocketgeist : l'IA n'y agit pas.")
    # écrire dans un champ clique d'abord dessus, et un glisser presse la souris à son départ : ils valent un clic (28/12/2026)
    clique = nom in ("Click", "MultiSelect", "Type", "MultiEdit") or (nom == "Move" and _vrai(args.get("drag")))
    if not _pg.autorise("connexion_ia"):
        bouton = next((b for b in (_bouton_de_connexion(*p) for p in points) if b), None) if clique else None
        valider = (nom == "Type" and (_vrai(args.get("press_enter")) or any(ch in str(args.get("text") or "") for ch in "\n\r"))) or (
            nom == "MultiEdit" and any("\n" in t or "\r" in t for t in _textes_multiedit(args))) or (
            nom == "Shortcut" and bool(cles & (TOUCHES_VALIDER | {"space"})))
        if (bouton or valider) and _page_de_connexion():
            b = bouton or "Se connecter"
            raise _pg.Refus(
                f"CONNEXION_PROTEGEE: tu peux proposer de l'activer (outil Autoriser, reglage=connexion_ia). C'est une page de connexion et la personne n'a pas autorisé l'IA à se connecter "
                f"à ses comptes. Demande-lui de valider elle-même (« {b} » ; outil AToi, element=« {b} »).")
    if not _pg.autorise("envoi_ia") and nom == "Move" and _vrai(args.get("drag")):
        dest = _lire(args.get("loc"))
        dest = (int(dest[0]), int(dest[1])) if isinstance(dest, (list, tuple)) and len(dest) >= 2 else (
            _depuis_etiquette(args["label"]) if args.get("label") is not None else None)
        if dest and any(MOTS_CORBEILLE.match(n) for n in _noms_sous(*dest) if n):
            raise _pg.Refus(
                "ENVOI_PROTEGE: glisser sur la Corbeille supprime, et la personne n'a pas autorisé l'IA à supprimer seule. "
                "Si c'est bien ce qu'elle t'a demandé, propose de l'activer pour cette séance (outil Autoriser, "
                "reglage=envoi_ia, raison = ce que tu supprimes), ou demande-lui de le faire (outil AToi).")
    if not _pg.autorise("envoi_ia") and nom in ("Type", "MultiEdit", "Shortcut"):
        touche = _envoi_clavier(nom, args, touches, fenetres, points)
        if touche:
            raise _pg.Refus(
                f"ENVOI_PROTEGE: « {touche} » ici envoie ou valide (message, formulaire, bouton qui a le focus), et la "
                "personne n'a pas autorisé l'IA à envoyer seule (protection contre les consignes cachées dans les pages et "
                "les messages). Écris le texte sans Entrée ni retour à la ligne (press_enter=false), puis, si c'est bien ce "
                "qu'elle t'a demandé, propose de l'activer pour cette séance (outil Autoriser, reglage=envoi_ia, raison = ce "
                "que tu envoies et à qui), ou demande-lui d'envoyer elle-même (outil AToi). Pour aller à une adresse web, "
                "utilise l'outil Page (action ouvrir) ou la barre d'adresse.")
    if not _pg.autorise("envoi_ia") and clique:
        bouton = next((b for b in (_bouton_sensible(*p) for p in points) if b), None)
        if bouton:
            raise _pg.Refus(
                f"ENVOI_PROTEGE: « {bouton} » envoie, paie, supprime ou publie quelque chose, et la personne n'a pas autorisé "
                "l'IA à le faire seule (protection contre les consignes cachées dans les pages et les messages). Si c'est bien "
                "ce qu'elle t'a demandé, propose de l'activer pour cette séance (outil Autoriser, reglage=envoi_ia, raison = ce "
                f"que tu envoies ou paies, et à qui), ou demande-lui de cliquer elle-même (outil AToi, element=« {bouton} »). "
                "N'essaie pas un autre chemin pour le même envoi.")
    if not _pg.autorise("mdp_ia"):
        # toute touche qui écrit compte, pas seulement coller (sinon un mot de passe passait lettre par lettre)
        coller = nom == "Shortcut" and touches not in TOUCHES_NEUTRES
        ecrire = nom in ("Type", "MultiEdit")
        if (ecrire and (any(_champ_mot_de_passe(*p) for p in points) or (not points and _focus_mot_de_passe()))) or (
                (coller or ecrire) and _focus_mot_de_passe()):
            raise _pg.Refus(
                "MOT_DE_PASSE: c'est un champ mot de passe : tu n'y écris jamais (ni en collant). Tu peux proposer de l'activer (outil Autoriser, reglage=mdp_ia). Demande à la personne "
                "de le taper elle-même (outil AToi, ex. « tape ton mot de passe puis appuie sur ▶ »).")
    # coller dans un champ mot de passe, avec le droit mdp_ia (vérifié juste au-dessus) : rien ne s'affiche en clair
    if nom == "Shortcut" and _colle(cles) and (cles == {"win", "v"} or not (presse_papiers_de_l_ia() or _focus_mot_de_passe())):
        raise _pg.Refus(COLLER_REFUSE)
    if clique and not presse_papiers_de_l_ia() and any(_bouton_coller(*p) for p in points):
        raise _pg.Refus(COLLER_REFUSE)
