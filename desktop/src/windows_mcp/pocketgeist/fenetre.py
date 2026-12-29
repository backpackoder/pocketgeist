"""Pocketgeist Desktop : la fenêtre de l'appli (comme l'appli du téléphone) : accueil, assistant, réglages, applis.

C'est une page web (page.py) servie par Pocketgeist lui-même (http://127.0.0.1:8000/pocketgeist/app), affichée dans
notre propre fenêtre (lanceur.py --fenetre) par le moteur web de Windows, WebView2, présent sur Windows 10 et 11.
Sécurité : les échanges de la page (/pocketgeist/api/…) exigent un jeton secret, tiré au hasard au premier démarrage
puis gardé en clair dans %USERPROFILE%\\.windows-mcp\\fenetre-jeton (le même d'un démarrage à l'autre : une fenêtre
restée ouverte se reconnecte), et donné seulement à la fenêtre que Pocketgeist ouvre lui-même (dans l'adresse, après #) :
un site web ouvert dans le navigateur ne peut ni lire ni changer les réglages (en-tête obligatoire, donc refus du
navigateur avant même d'arriver). Un programme qui tourne sous le compte de la personne peut, lui, lire ce fichier :
c'est la limite de cette protection (comme pour mcp-jetons.json).
"""

from __future__ import annotations

import ctypes
import json
import os
import secrets
import subprocess
import threading
import time

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist import fichiers
from windows_mcp.pocketgeist.erreurs import ignoree


def _jeton() -> str:
    """Le même d'un démarrage à l'autre (une fenêtre restée ouverte se reconnecte) ; tiré au hasard la première fois,
    gardé dans %USERPROFILE%\\.windows-mcp\\fenetre-jeton (un site web ne peut pas le lire)."""
    f = _pg.DOSSIER / "fenetre-jeton"
    try:
        j = fichiers.octets(f).decode("utf-8", "replace").strip()
        if len(j) >= 20:
            return j
    except OSError as e:
        ignoree("fenetre._jeton", e)
    j = secrets.token_urlsafe(24)
    try:
        _pg.DOSSIER.mkdir(exist_ok=True)
        f.write_text(j, encoding="utf-8")
    except OSError as e:
        ignoree("fenetre._jeton", e)
    return j


JETON = _jeton()
PORT = 8000
PROFIL = _pg.DOSSIER / "fenetre"
TITRE = "Pocketgeist Desktop"

page = ""                 # page ouverte (« accueil », « reglages »…), dite par la fenêtre ; "" = fermée
_vue_a = 0.0              # dernière nouvelle de la fenêtre
_cibles: dict = {}        # cadres à l'écran de quelques éléments (surbrillance du tutoriel)
_aller_a: str | None = None  # page demandée par Pocketgeist (tutoriel, menu)
_processus: subprocess.Popen | None = None
_lance_a = 0.0            # dernier lancement de la fenêtre : pendant qu'elle démarre, un autre clic n'en ouvre pas une deuxième


def version() -> str:
    try:
        from importlib.metadata import version as v

        return v("windows-mcp")
    except Exception:
        return "?"


def ouverte() -> bool:
    return bool(page) and time.monotonic() - _vue_a < 4


def fenetre_appli(visible_seulement: bool = False) -> int:
    """La vraie fenêtre de l'appli : visible et la plus grande de celles qui s'appellent « Pocketgeist Desktop ». FindWindowW
    pouvait rendre une fenêtre cachée du même nom : la page « Navigateur de l'IA » ne s'agrandissait pas (17/11/2026)."""
    try:
        from ctypes import wintypes

        u = ctypes.windll.user32
        trouvees: list = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def chaque(h, _):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n == len(TITRE):
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if b.value == TITRE:
                        r = wintypes.RECT()
                        u.GetWindowRect(h, ctypes.byref(r))
                        trouvees.append(((r.right - r.left) * (r.bottom - r.top), h))
            return True

        u.EnumWindows(chaque, 0)
        if trouvees:
            return max(trouvees)[1]
        return 0 if visible_seulement else (u.FindWindowW(None, TITRE) or 0)
    except Exception:
        return 0


def etat_fenetre() -> dict:
    """Pour le diagnostic : où est la fenêtre, agrandie ou non, et l'écran autour."""
    try:
        from ctypes import wintypes

        u = ctypes.windll.user32
        h = fenetre_appli()
        if not h:
            return {"ouverte": False}
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        return {"ouverte": True, "rect": [r.left, r.top, r.right, r.bottom], "agrandie": bool(u.IsZoomed(h)),
                "reduite": bool(u.IsIconic(h)), "zone": list(_zone(h)), "page": page}
    except Exception as e:
        return {"erreur": str(e)[:100]}


def _zone(h) -> tuple[int, int, int, int]:
    """La zone de travail (sans la barre des tâches) de l'écran où est la fenêtre."""
    from ctypes import wintypes

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    u = ctypes.windll.user32
    m = u.MonitorFromWindow(h, 2)  # le plus proche
    i = INFO()
    i.cbSize = ctypes.sizeof(INFO)
    u.GetMonitorInfoW(m, ctypes.byref(i))
    w = i.rcWork
    return w.left, w.top, w.right, w.bottom


def _origine() -> tuple[int, int]:
    """Coin haut gauche de la zone affichée de la fenêtre, à l'écran."""
    try:
        from ctypes import wintypes

        u = ctypes.windll.user32
        h = fenetre_appli()
        p = wintypes.POINT(0, 0)
        if h and u.ClientToScreen(h, ctypes.byref(p)):
            return p.x, p.y
    except Exception as e:
        ignoree("fenetre._origine", e)
    return 0, 0


def cible(nom: str):
    c = _cibles.get(nom)
    if not (c and ouverte()):
        return None
    ox, oy = _origine()
    return int(c[0]) + ox, int(c[1]) + oy, int(c[2]) + ox, int(c[3]) + oy


def _edge() -> str | None:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


def _devant() -> None:
    """Met la fenêtre de Pocketgeist au premier plan (elle existe déjà)."""
    try:
        u = ctypes.windll.user32
        h = fenetre_appli()
        if h:
            # réduite : on la rouvre ; agrandie (page « Navigateur de l'IA ») : elle le reste (SW_RESTORE la rapetissait)
            u.ShowWindow(h, 9 if u.IsIconic(h) else 5)  # SW_RESTORE / SW_SHOW
            u.keybd_event(0x12, 0, 0, 0)  # Windows ne laisse passer devant qu'après une touche : Alt bref
            u.keybd_event(0x12, 0, 2, 0)
            u.SetForegroundWindow(h)
    except Exception as e:
        ignoree("fenetre._devant", e)


def ouvrir(page_voulue: str = "accueil") -> None:
    """Ouvre la fenêtre (ou la met devant, sur la page voulue ; « approuver|… » et « code » : une fenêtre par-dessus)."""
    global _processus, _aller_a, _lance_a
    if page_voulue == "ecran":
        from windows_mcp.pocketgeist import moncloud

        if moncloud.relie():  # Mon cloud refuse d'être affiché dans un cadre : il a sa propre fenêtre (01/12/2026)
            # à côté : demander le lien de connexion peut prendre quelques secondes (la bulle ne doit pas attendre)
            threading.Thread(target=moncloud.ouvrir_fenetre, daemon=True).start()
            return
    _aller_a = page_voulue
    if ouverte() or fenetre_appli(visible_seulement=True):
        _devant()
        return
    if time.monotonic() - _lance_a < 12:  # elle démarre encore : elle ira sur la page voulue en arrivant (17/11/2026)
        return
    _lance_a = time.monotonic()
    edge = _edge()
    adresse = f"http://127.0.0.1:{PORT}/pocketgeist/app#t={JETON}&p=accueil"
    if not edge:
        os.startfile(adresse)
        return
    PROFIL.mkdir(parents=True, exist_ok=True)
    _oublier_taille()
    l, h = LARGEUR, HAUTEUR
    try:  # centrée sur l'écran (pixels logiques d'Edge)
        u = ctypes.windll.user32
        k = max(1.0, u.GetDpiForSystem() / 96) if hasattr(u, "GetDpiForSystem") else 1.0
        x, y = int((u.GetSystemMetrics(0) / k - l) / 2), int((u.GetSystemMetrics(1) / k - h) / 2.4)
    except Exception:
        x, y = 200, 80
    _processus = subprocess.Popen([edge, f"--app={adresse}", f"--user-data-dir={PROFIL}", "--no-first-run",
                                   "--no-default-browser-check", f"--window-size={l},{h}",
                                   f"--window-position={max(0, x)},{max(0, y)}",
                                   "--disable-features=Translate", "--disable-extensions", "--disable-sync",
                                   "--disable-background-networking", "--disable-component-update", "--no-pings"],
                                  creationflags=0x08000000)  # un démarrage plus court : rien d'utile ici

    def devant_quand_prete():
        # lancée par un autre programme (l'installateur, le serveur), Windows la laissait derrière la fenêtre active
        # (essai sur un Windows neuf, 28/11/2026) : on la met devant dès qu'elle existe
        for _ in range(40):
            time.sleep(0.25)
            if fenetre_appli(visible_seulement=True):
                _devant()
                return

    threading.Thread(target=devant_quand_prete, daemon=True).start()


LARGEUR, HAUTEUR = 1080, 720  # une fenêtre d'ordinateur (menu à gauche, page.py), pas toute la hauteur de l'écran


def _oublier_taille() -> None:
    """Edge retient la taille de la fenêtre d'une fois sur l'autre : on l'oublie, la taille voulue s'applique."""
    f = PROFIL / "Default" / "Preferences"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        nav = d.get("browser", {})
        if any(k in nav for k in ("app_window_placement", "window_placement")):
            nav.pop("app_window_placement", None)
            nav.pop("window_placement", None)
            f.write_text(json.dumps(d), encoding="utf-8")
    except (OSError, ValueError, AttributeError) as e:
        ignoree("fenetre._oublier_taille", e)


# ---- échanges avec la page -----------------------------------------------------------------------------------
REGLAGES_PERMIS = {"quand_je_touche", "accord", "sons", "notif_demandes", "mdp_ia", "reglages_ia", "install_ia", "connexion_ia", "console_ia", "envoi_ia", "fichiers_lire", "applis_mode", "applis_calmes",
                   "applis_liste", "langue", "texte_visible", "cacher_des_captures", "tuto_propose",
                   "assistant_modele", "duree_seance_minutes", "actions_directes", "assistant_moteur", "maj_auto", "theme", "navigateur",
                   "partage_actif", "partage_sans_demander", "ordre_appareils"}
# (moncloud_* et distant_* ne s'écrivent que par moncloud.py, avec le code d'appairage : jamais par « regler »)


def _ecran() -> dict:
    """La page « Navigateur de l'IA » : l'adresse à afficher, et si l'IA s'en sert en ce moment."""
    from windows_mcp.pocketgeist import distant

    # plus de lecture seule (décidé le 08/11/2026) : j'y vais et je clique quand je veux, pendant une séance ou entre deux
    occupe = _pg.seance.active() and _pg.seance.distant
    return {"adresse": distant.adresse_vue(True) if distant.voir else "", "mains": True, "occupe": occupe, "nom": distant.nom}


def _reduire_bientot() -> None:
    """Après ma réponse à l'IA (ou « Reprendre ») : la fenêtre se réduit, pour ne plus être devant l'écran où l'IA
    travaille (23/12/2026). Un instant d'attente : la page reçoit d'abord sa réponse."""
    def faire():
        time.sleep(0.4)
        try:
            h = fenetre_appli()
            if h:
                ctypes.windll.user32.ShowWindow(h, 6)  # SW_MINIMIZE
        except Exception as e:
            ignoree("fenetre.faire", e)
    threading.Thread(target=faire, daemon=True).start()


def _taille_fenetre(grande: bool) -> None:
    """La page « Écran du NAS » prend tout l'écran ; en revenant aux autres pages, la fenêtre reprend sa taille."""
    try:
        u = ctypes.windll.user32
        h = fenetre_appli()
        if not h:
            return
        if grande:
            u.ShowWindow(h, 3)  # SW_MAXIMIZE
            if not u.IsZoomed(h):  # refusée : on la pose sur toute la zone de travail de son écran
                z = _zone(h)
                u.SetWindowPos(h, 0, z[0], z[1], z[2] - z[0], z[3] - z[1], 0x0004 | 0x0010)  # SWP_NOZORDER | SWP_NOACTIVATE
        else:
            u.ShowWindow(h, 9)  # SW_RESTORE
    except Exception as e:
        ignoree("fenetre._taille_fenetre", e)


def _ext_etat() -> dict:
    try:
        from windows_mcp.pocketgeist import extension

        return extension.etat
    except Exception:
        return {}


def _ouvrir_extensions_chrome() -> None:
    """Ouvre la page des extensions de Chrome (chrome://… ne s'ouvre pas par un lien : on lance Chrome avec)."""
    import shutil as _sh
    import winreg

    chemin = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
            chemin = winreg.QueryValue(k, None)
    except OSError:
        chemin = _sh.which("chrome") or ""
    if chemin:
        subprocess.Popen([chemin, "chrome://extensions"])


def _question_a_cote() -> dict | None:
    """La question d'une IA du cloud qui n'est pas celle de la bulle, ouverte depuis la liste de la bulle."""
    from windows_mcp.pocketgeist import distant, travaux

    q = distant.question(travaux.question_ouverte) if travaux.question_ouverte else None
    if not q:
        travaux.question_ouverte = ""
        return None
    return {"texte": q.get("texte") or "", "choix": q.get("choix") or [], "num": f"c{q.get('num')}", "attend": True, "echanges": [],
            "en_seance": True, "en_pause": True, "pause": "question", "a_toi": "", "ia_attend": True, "outil_en_cours": False}


def etat() -> dict:
    from windows_mcp.pocketgeist import assistant, connecteur, moncloud, partage, tutoriel

    global _aller_a
    s = _pg.seance
    aller, _aller_a = _aller_a, None
    return {
        "langue": _pg.langue(), "version": version(), "aller_a": aller, "tutoriel": tutoriel.en_cours,
        "seance": {"active": s.active(), "demande": s.demande_en_cours(), "pause": s.pause, "qui": s.qui(), "distant": s.distant,
                   "pilote": s.pilote, "annonces": s.annonces[-30:], "premier": s.total - len(s.annonces) + 1},
        "reglages": {k: v for k, v in _pg.R.items() if k in REGLAGES_PERMIS and k != "distant_jeton"},
        "moncloud": moncloud.resume(),
        "assistant": assistant.etat(),
        "ecran": _ecran(),
        "commande": {"texte": s.commande_a_autoriser, "id": s.commande_id,
                     "attend": s.pause == "a_toi" and bool(s.commande_a_autoriser)},
        "question": _question_a_cote() or {"texte": s.question_texte, "choix": s.question_choix, "num": s.question_num,
                     "attend": s.question_etat == "attente",
                     # [question de l'IA, texte de la personne, état du message : "attente", "remis" ou "" (réponse)]
                     "echanges": [[x[0], x[1], x[2] if len(x) > 2 else ""] for x in s.echanges],
                     "en_seance": s.active() or s.demande_en_cours(), "en_pause": s.pause is not None,
                     "pause": s.pause or "", "a_toi": s.a_toi_texte if s.pause == "a_toi" else "",
                     # un outil de l'IA attend la personne : un message lui arrive tout de suite ; sinon à sa prochaine action
                     "ia_attend": s.attentes > 0, "outil_en_cours": bool(s.outil_en_cours)},
        "extension": {"reliee": _ext_etat().get("reliee", False), "version": _ext_etat().get("version", ""),
                      "navigateur": _ext_etat().get("navigateur", "")},
        "compte": str(_pg.R.get("compte") or ""), "nom_pc": connecteur.nom_affiche(),
        "partage": {"noms": partage.etat["noms"], "tunnel": partage.etat["tunnel"], "demande": partage._attente["de"] or ""},
        "connecteur": {"actif": connecteur.actif(), "connecte": connecteur.etat["connecte"], "comptes": connecteur.comptes(), "ias": connecteur.ias(),
                       "erreur": connecteur.etat["erreur"], "adresse": connecteur.adresse(),
                       "adresse_reglee": str(_pg.R.get("connecteur_adresse") or "")},
    }


def commande_navigateur(d: dict) -> dict:
    """Les séances du navigateur de ce PC (16/12/2026) : liste, nouvelle séance vierge, ouvrir, renommer, supprimer."""
    from windows_mcp.pocketgeist import navigateur

    quoi, id_ = d.get("quoi"), str(d.get("id", ""))
    try:
        if quoi == "creer":
            s = navigateur.creer(_pg.texte("Session", "Session", "Sesión"))
            return {**navigateur.ouvrir(s["id"]), **navigateur.etat()}
        if quoi == "ouvrir":
            return {**navigateur.ouvrir(id_), **navigateur.etat()}
        if quoi == "renommer":
            navigateur.renommer(id_, str(d.get("nom", "")))
        elif quoi == "supprimer":
            navigateur.supprimer(id_)
        elif quoi == "telecharger":  # la page officielle du navigateur choisi (adresses fixes de navigateur.py, jamais venues de la page)
            nom = str(d.get("nom", ""))
            if nom in navigateur.NAVIGATEURS:
                import webbrowser

                webbrowser.open(navigateur.NAVIGATEURS[nom][2])
    except (ValueError, OSError) as exc:
        return {"erreur": str(exc)[:200], **navigateur.etat()}
    return navigateur.etat()


def commande_connecteur(d: dict) -> dict:
    from windows_mcp.pocketgeist import connecteur

    quoi = d.get("quoi")
    if quoi == "activer":
        connecteur.regler(True)
    elif quoi == "desactiver":
        connecteur.regler(False)
    elif quoi == "code":
        connecteur.regler(True)
        return {"code": connecteur.code(), "expire_s": 120}
    elif quoi == "revoquer":
        connecteur.revoquer()
        from windows_mcp.pocketgeist import partage

        partage.arreter()    # la fiche effacée quitte aussi le compte
    elif quoi == "compte_code":
        return connecteur.compte_code(str(d.get("email", "")))
    elif quoi == "compte_connexion":
        r = connecteur.compte_connexion(str(d.get("email", "")), str(d.get("code", "")))
        if r.get("ok"):
            from windows_mcp.pocketgeist import partage

            partage.demarrer()   # le partage d'écran, s'il est permis, attendait un compte
        return r
    elif quoi == "compte_appareils":
        return connecteur.compte_appareils()
    elif quoi == "compte_ouvrir":
        return connecteur.compte_ouvrir(str(d.get("appareil", "")), str(d.get("vue") or ""))
    elif quoi == "compte_renommer":
        return connecteur.compte_renommer(str(d.get("appareil") or ""), str(d.get("nom") or ""))
    elif quoi == "compte_retirer":
        r = connecteur.compte_retirer(str(d.get("appareil") or "") or None)
        if not d.get("appareil") and r.get("ok"):
            from windows_mcp.pocketgeist import partage

            partage.arreter()    # plus de compte : plus de partage
        return r
    elif quoi == "adresse":  # son propre connecteur (vide : le connecteur commun)
        v = str(d.get("adresse") or "").strip().rstrip("/")
        if v and (not v.startswith("https://") or len(v) > 200 or " " in v):
            return {"erreur": _pg.texte("L'adresse doit commencer par https://", "The address must start with https://", "La dirección debe empezar por https://")}
        s = _pg.seance
        if s.active() and not s.geste_recent():  # comme les autres réglages sensibles : pas pendant une séance sans geste
            return {"erreur": _pg.texte("Termine d'abord la session de l'IA.", "End the AI session first.", "Termina primero la sesión de la IA.")}
        connecteur.changer_adresse(v)
    elif quoi == "refuser":
        connecteur.refuser(str(d.get("demande", "")))
    elif quoi == "approuver":
        try:
            return {"ok": True, "nom": connecteur.approuver(str(d.get("demande", "")))}
        except Exception as exc:
            return {"erreur": str(exc)[:200]}
    return {"ok": True}


def licences() -> list[dict]:
    """Les composants libres de Pocketgeist Desktop et leurs licences (27/11/2026) : ceux inclus dans son code, puis
    chaque bibliothèque installée avec lui, lue dans ses métadonnées (nom, version, licence, texte de la licence)."""
    from importlib import metadata
    from pathlib import Path

    ici = Path(__file__).with_name("licences")

    def lire(nom: str) -> str:
        try:
            return (ici / nom).read_text(encoding="utf-8")
        except OSError:
            return ""

    sortie = [
        {"nom": "Windows-MCP", "version": "", "licence": "MIT", "texte": lire("windows-mcp-MIT.txt")},
        {"nom": "uiautomation (Python-UIAutomation-for-Windows)", "version": "", "licence": "Apache 2.0", "texte": lire("apache-2.0.txt")},
        {"nom": "Python", "version": __import__("platform").python_version(), "licence": "PSF", "texte": ""},
        {"nom": "uv", "version": "", "licence": "MIT ou Apache 2.0", "texte": lire("apache-2.0.txt")},
    ]
    vus = set()
    for dist in sorted(metadata.distributions(), key=lambda x: (x.metadata.get("Name") or "").lower()):
        nom = dist.metadata.get("Name") or ""
        if not nom or nom.lower() in vus or nom.lower() == "windows-mcp":
            continue
        vus.add(nom.lower())
        lic = (dist.metadata.get("License-Expression") or dist.metadata.get("License") or "").strip()
        if not lic or len(lic) > 60:  # parfois le texte entier : on garde le nom donné par les classifieurs
            lic = next((c.split("::")[-1].strip() for c in dist.metadata.get_all("Classifier") or [] if c.startswith("License ::")), lic[:60])
        texte = ""
        for f in dist.files or []:
            if any(m in f.name.upper() for m in ("LICENSE", "LICENCE", "COPYING", "NOTICE")):
                try:
                    texte = Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace")[:20000]
                    break
                except OSError as e:
                    ignoree("fenetre.lire", e)
        sortie.append({"nom": nom, "version": dist.version or "", "licence": lic, "texte": texte})
    return sortie


def lien(url: str) -> None:
    """Un lien pocketgeist:// ouvert par le navigateur (page de connexion de l'appli Claude) : approuver ou code."""
    from urllib.parse import parse_qs, urlparse

    u = urlparse(url)
    q = parse_qs(u.query)
    if u.netloc == "approuver" and q.get("d"):
        d = q["d"][0]
        if d.replace("-", "").replace("_", "").isalnum() and 8 <= len(d) <= 64:
            # le nom dans le lien vient de n'importe quelle page web : jamais affiché (« une IA ») ; seul le connecteur
            # donne un vrai nom (liaison/confirmer, connecteur.py)
            ouvrir(f"approuver|{d}|")
            return
    if u.netloc == "code":
        ouvrir("code")
        return
    if u.netloc == "demande":  # clic sur une notification d'une demande de l'IA (notifications.py)
        from windows_mcp.pocketgeist import notifications

        notifications.ouvrir_cible(u.path.strip("/"))
        return
    ouvrir("accueil")


# ce qui ouvre une porte à l'IA : pendant une séance, seulement juste après un geste de la personne (une IA qui cliquerait
# dans la fenêtre de Pocketgeist ne peut pas s'autoriser elle-même ; audit du 14/11/2026)
SENSIBLES = {"mdp_ia", "connexion_ia", "reglages_ia", "install_ia", "console_ia", "envoi_ia", "fichiers_lire", "applis_liste", "applis_mode", "applis_calmes",
             "accord", "connecteur", "partage_actif", "partage_sans_demander"}


def _maj(d: dict) -> dict:
    """État des mises à jour ; {"quoi": "verifier"} cherche, {"quoi": "installer"} installe tout de suite (clic)."""
    from windows_mcp.pocketgeist import mise_a_jour

    quoi = d.get("quoi")
    if quoi in ("verifier", "installer"):
        threading.Thread(target=mise_a_jour.verifier, kwargs={"installer": quoi == "installer", "demande": True},
                         daemon=True).start()
        time.sleep(0.2)
    return {**mise_a_jour.etat, "auto": mise_a_jour.automatique()}


def regler(d: dict) -> dict:
    valeurs = {k: v for k, v in d.items() if k in REGLAGES_PERMIS}
    s = _pg.seance
    if any(k in SENSIBLES for k in valeurs) and s.active() and not s.geste_recent():
        from windows_mcp.pocketgeist import journal as _j

        _j.note("reglage_refuse", cles=sorted(k for k in valeurs if k in SENSIBLES))
        return {"erreur": _pg.texte("Pendant une session, ce réglage ne change qu'après un clic de ta part.",
                                    "During a session, this setting only changes after a click from you.",
                                    "Durante una sesión, este ajuste solo cambia tras un clic tuyo.")}
    for cle in ("applis_liste", "applis_calmes"):
        if cle in valeurs:
            valeurs[cle] = sorted({str(x).strip().lower() for x in valeurs[cle] if str(x).strip()})
    if "ordre_appareils" in valeurs:
        o = valeurs["ordre_appareils"]
        valeurs["ordre_appareils"] = [str(x)[:64] for x in o if str(x).strip()][:100] if isinstance(o, list) else []
    _pg.regler(**valeurs)
    if "partage_actif" in valeurs:
        from windows_mcp.pocketgeist import partage

        partage.demarrer() if partage.actif() else partage.arreter()
    return {"ok": True}


def commande_partage(d: dict) -> dict:
    """La demande d'un autre appareil (accepter, refuser) et « Arrêter » le partage en cours (16/12/2026)."""
    from windows_mcp.pocketgeist import partage

    quoi = d.get("quoi")
    if quoi == "repondre":
        partage.repondre(bool(d.get("oui")))
    elif quoi == "arreter":
        partage.arreter_spectateurs()
    return {"ok": True}


# le site de chaque appli d'IA qui peut se relier, et la page qui dit où y ajouter un connecteur (leurs menus changent)
SITES_IA = {
    "Claude": ("https://claude.ai", "https://support.claude.com/en/articles/11175166"),
    "ChatGPT": ("https://chatgpt.com", "https://developers.openai.com/apps-sdk/deploy/connect-chatgpt"),
    "Gemini": ("https://gemini.google.com/app", "https://support.google.com/gemini/answer/17209137"),
    "Le Chat": ("https://chat.mistral.ai", "https://docs.mistral.ai/le-chat/knowledge-integrations/connectors/mcp-connectors"),
}


def action(d: dict) -> dict:
    from windows_mcp.pocketgeist import tutoriel

    s = _pg.seance
    quoi = d.get("quoi")
    if quoi == "pause":
        s.basculer_pause()
    elif quoi == "executer":  # « ▶ Exécuter » de la page de la commande : seulement pour la commande affichée
        if s.pause == "a_toi" and s.commande_a_autoriser and str(d.get("id") or "") == s.commande_id:
            s.reprendre()
    elif quoi == "ecrire_ia":  # la page des échanges : un message à l'IA, sans question de sa part
        if not s.ecrire_a_l_ia(str(d.get("texte") or "")):
            return {"erreur": _pg.texte("Aucune IA ne travaille en ce moment.", "No AI is working right now.", "Ninguna IA está trabajando ahora.")}
        _reduire_bientot()
    elif quoi == "repondre_question":  # « ✓ Répondre et reprendre » de la page de la question
        from windows_mcp.pocketgeist import distant, travaux

        if travaux.question_ouverte and str(d.get("texte") or "").strip():
            distant.repondre("reponse_question", str(d["texte"]).strip(), base=distant.base_de(travaux.question_ouverte))
            travaux.question_ouverte = ""
        elif not s.repondre_question(str(d.get("texte") or "")):
            return {"erreur": "plus de question"}
        _reduire_bientot()
    elif quoi == "fini":  # mon tour sur l'écran du NAS est fini : l'IA reprend
        if s.pause == "a_toi":
            s.reprendre()
    elif quoi == "reprendre":  # « Reprendre sans écrire » / « Reprendre » de la page « Parler à Claude »
        s.pause_pour_ecrire = False
        if s.pause in ("manuelle", "utilisateur", "ecran"):  # jamais un « À toi » ni une question : ils ont leur bouton
            s.reprendre()
            _reduire_bientot()
    elif quoi == "arreter":
        from windows_mcp.pocketgeist import panneau

        panneau.arreter_tout()
    elif quoi == "tutoriel":
        tutoriel.demarrer()
    elif quoi == "journal":
        os.startfile(str(_pg.DOSSIER / "pocketgeist.log"))
    elif quoi == "extension_dossier":  # le dossier à choisir dans « Charger l'extension non empaquetée »
        from windows_mcp.pocketgeist import extension

        extension.deployer_dossier()
        os.startfile(str(extension.dossier()))
    elif quoi == "extension_chrome":
        _ouvrir_extensions_chrome()
    elif quoi in ("ia_site", "ia_aide") and str(d.get("ia")) in SITES_IA:  # adresses fixes, jamais venues de la page
        os.startfile(SITES_IA[str(d["ia"])][0 if quoi == "ia_site" else 1])
    return {"ok": True}


def nouvelles(d: dict) -> dict:
    """La page dit où elle en est : page affichée, cadres de quelques éléments (écran, pixels)."""
    global page, _vue_a, _cibles
    avant, page = page, str(d.get("page") or "")
    if page == "commande":  # la fenêtre dit quelle commande elle montre (empreinte) : ▶ possible 1,5 s après, pour elle
        _pg.seance.commande_montree(str(d.get("commande") or ""))
    if page == "ecran" and avant != "ecran":
        _taille_fenetre(True)
    elif avant == "ecran" and page not in ("ecran", ""):
        _taille_fenetre(False)
    _vue_a = time.monotonic()
    _cibles = d.get("cibles") or {}
    return {"ok": True}


def programmes() -> list[str]:
    liste = {str(x).lower() for x in [*_pg.R.get("applis_liste", []), *_pg.R.get("applis_calmes", [])]}
    return sorted(liste | _programmes_ouverts())


def routes(mcp) -> None:
    """Branche la page et ses échanges sur le serveur (127.0.0.1 seulement)."""
    from starlette.responses import HTMLResponse, JSONResponse, Response

    from windows_mcp.pocketgeist import assistant, moncloud
    from windows_mcp.pocketgeist.page import PAGE

    def autorise(request) -> bool:
        # en octets : un en-tête non ASCII faisait une erreur 500 (compare_digest refuse les str non ASCII)
        return secrets.compare_digest(request.headers.get("x-pocketgeist-jeton", "").encode("utf-8", "replace"),
                                      JETON.encode("utf-8"))

    @mcp.custom_route("/pocketgeist/app", methods=["GET"])
    async def _page(request):
        return HTMLResponse(PAGE, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    @mcp.custom_route("/pocketgeist/icone.png", methods=["GET"])
    async def _icone(request):
        import base64

        from windows_mcp.pocketgeist.icone import APPLI_PNG

        return Response(base64.b64decode(APPLI_PNG), media_type="image/png")

    @mcp.custom_route("/pocketgeist/api/{nom}", methods=["GET", "POST"])
    async def _api(request):
        if not autorise(request):
            return JSONResponse({"erreur": "jeton"}, status_code=403)
        nom = request.path_params["nom"]
        d = {}
        if request.method == "POST":
            try:
                d = json.loads(await request.body() or b"{}")
            except ValueError:
                d = {}
        traitement = {
            "etat": lambda: etat(), "regler": lambda: regler(d), "action": lambda: action(d),
            "nouvelles": lambda: nouvelles(d), "programmes": lambda: {"programmes": programmes()},
            "assistant": lambda: assistant.commande(d), "connecteur": lambda: commande_connecteur(d),
            "licences": lambda: {"composants": licences()},
            "maj": lambda: _maj(d),
            "moncloud": lambda: moncloud.commande(d),
            "navigateur": lambda: commande_navigateur(d),
            "partage": lambda: commande_partage(d),
        }.get(nom)
        if not traitement:
            return JSONResponse({"erreur": "inconnu"}, status_code=404)
        try:
            if nom in ("moncloud", "connecteur", "assistant"):  # appels au réseau (jusqu'à 30 s) : hors de la boucle du serveur, qui ne doit pas attendre
                import asyncio

                return JSONResponse(await asyncio.to_thread(traitement))
            return JSONResponse(traitement())
        except Exception as exc:
            return JSONResponse({"erreur": str(exc)[:300]}, status_code=500)


def _programmes_ouverts() -> set[str]:
    """Programmes qui ont une fenêtre ouverte en ce moment (pour la liste des applis)."""
    noms: set[str] = set()
    try:
        from ctypes import wintypes

        import psutil

        u = ctypes.windll.user32
        pids: set[int] = set()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def chaque(h, _):
            if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
                pid = wintypes.DWORD()
                u.GetWindowThreadProcessId(h, ctypes.byref(pid))
                pids.add(pid.value)
            return True

        u.EnumWindows(chaque, 0)
        for pid in pids:
            try:
                noms.add(psutil.Process(pid).name().lower())
            except Exception as e:
                ignoree("fenetre.chaque", e)
    except Exception as e:
        ignoree("fenetre.chaque", e)
    noms -= {"explorer.exe", "python.exe", "pythonw.exe", "windows-mcp.exe", "textinputhost.exe", "msedge.exe",
             "applicationframehost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe"}
    return noms
