"""L'IA travaille sur un appareil ailleurs (le navigateur du NAS) : la bulle du PC suit sa séance, comme celle du téléphone.
La demande arrive sur les deux appareils ; c'est là où je réponds qui compte, l'autre se ferme tout seul.
C'est le PC qui appelle l'appareil (attente longue). Réglages : distant_adresse, distant_jeton (vides : rien ne se passe)."""
from __future__ import annotations

import json
import threading
import time
import urllib.request

from windows_mcp import pocketgeist as _pg

_fil: threading.Thread | None = None
_vu = {"version": 0, "annonces": [], "a_toi": "", "en_seance": False}
voir = ""
pre_accord = 0.0  # j'ai choisi « Via l'appli » ici : la demande du navigateur qui suit est acceptée d'office (jusqu'à cette heure)
nom = ""  # le nom que la personne donne à son appareil distant (« NAS », « VPS »…), donné par l'appareil lui-même


def _titre(h) -> str:
    import ctypes

    u = ctypes.windll.user32
    n = u.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(h, b, n + 1)
    return b.value


def bureau_devant() -> bool:
    """Je regarde l'écran du NAS en ce moment (la fenêtre Pocketgeist est devant, sur la page « Écran du NAS ») :
    l'œil devient barré."""
    try:
        import ctypes

        from windows_mcp.pocketgeist import fenetre, moncloud

        if moncloud.devant():  # la fenêtre de Mon cloud (01/12/2026)
            return True
        return fenetre.page == "ecran" and _titre(ctypes.windll.user32.GetForegroundWindow()) == fenetre.TITRE
    except Exception:
        return False


def adresse_vue(mains: bool) -> str:
    """D'habitude je regarde seulement (#shared : bureau. en lecture seule, mes clics ne passent pas) ; quand c'est à moi, j'ai la main."""
    base = voir.split("#")[0].rstrip("/")
    return base + ("/?v=main" if mains else "/?v=lecture#shared")


def ouvrir_vue() -> None:
    """L'œil : Mon cloud dans sa fenêtre (s'il est relié), sinon la page « Navigateur de l'IA » de la fenêtre de
    Pocketgeist Desktop (kit plus ancien) ; l'œil barré me ramène là où j'étais."""
    import ctypes

    from windows_mcp.pocketgeist import fenetre, moncloud

    if bureau_devant():
        if moncloud.devant():  # la fenêtre de Mon cloud se range, celle de Pocketgeist ne bouge pas
            moncloud.ranger()
            return
        fenetre.ouvrir("accueil")  # la fenêtre reprend sa taille et sa page d'accueil, puis se range
        h = fenetre.fenetre_appli()
        if h:
            threading.Timer(0.8, lambda: ctypes.windll.user32.ShowWindow(h, 6)).start()  # SW_MINIMIZE
        return
    if voir or moncloud.relie():
        fenetre.ouvrir("ecran")  # Mon cloud relié : sa propre fenêtre (fenetre.ouvrir)


def relie() -> bool:
    return bool(_pg.R.get("distant_adresse"))


def _appel(chemin: str, corps: dict, delai: float) -> dict:
    r = urllib.request.Request(_pg.R["distant_adresse"].rstrip("/") + chemin, data=json.dumps(corps).encode(), method="POST",
                               headers={"Authorization": "Bearer " + _pg.R.get("distant_jeton", ""),
                                        "Content-Type": "application/json", "User-Agent": "Pocketgeist-Desktop/1.0"})
    with urllib.request.urlopen(r, timeout=delai) as x:
        return json.loads(x.read())


def appel_ia(action: str, donnees: dict) -> dict:
    """Une action de l'IA pour le navigateur cloud, reçue par le connecteur de l'appli Claude (27/11/2026) : ce PC relaie
    vers le navigateur de la personne, qu'il joint déjà pour la bulle. L'accord et les réglages s'appliquent là-bas."""
    import re
    import urllib.error

    if not relie():
        return {"erreur": "Aucun navigateur cloud réglé sur ce PC."}
    if not re.fullmatch(r"[a-z_/]{1,40}", action or "") or action in ("suivre", "repondre", "vue/defiler"):
        return {"erreur": f"Action refusée : {action}"}
    try:
        return _appel("/" + action, donnees, 260)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"erreur": f"Réponse illisible du navigateur (HTTP {e.code})"}
    except Exception as e:
        return {"erreur": f"Navigateur cloud injoignable : {e}"[:200]}


def repondre(quoi: str, texte_reponse: str | None = None) -> None:
    def envoyer():
        try:
            _appel("/repondre", {"quoi": quoi, "par": "pc", **({"texte": texte_reponse} if texte_reponse is not None else {})}, 10)
        except Exception as e:
            from windows_mcp.pocketgeist import journal as _j

            _j.note("distant_erreur", erreur=str(e)[:120])
    threading.Thread(target=envoyer, daemon=True).start()


def _appliquer(r: dict) -> None:
    global voir
    s = _pg.seance
    global nom
    voir = r.get("voir") or ""
    nom = (r.get("nom") or "").strip()[:40]
    etat = r.get("etat")
    if etat == "demande":
        _vu["en_seance"] = True
        if not s.demande and not s.active():
            s.distant = True
            brut = str(r.get("ia") or "")  # le nom technique (« claude-ai ») devient le nom de l'IA (« Claude »)
            b = brut.lower()
            s.nom_ia = next((n for cles, n in ((("claude", "anthropic"), "Claude"), (("chatgpt", "openai"), "ChatGPT"),
                                                (("codex",), "Codex"), (("gemini",), "Gemini"), (("mistral", "le chat"), "Le Chat"),
                                                (("copilot",), "Copilot")) if any(c in b for c in cles)), brut)
            s.raison_demande = (r.get("raison") or "")[:220]
            s._reponse = None
            s.demande = True
            if not _pg.R.get("texte_visible", True):
                _pg.regler(texte_visible=True)
            from windows_mcp.pocketgeist import sons

            sons.demande()
            global pre_accord
            # « Avant que l'IA commence : commencer tout de suite » vaut aussi pour le cloud (26/11/2026) : l'IA n'y
            # touche pas à ce PC, rien ne justifie d'attendre (avant, ce réglage était ignoré pour le cloud)
            if _pg.R.get("accord") == "rien":
                s.accepter()
                return
            if time.monotonic() < pre_accord:  # déjà choisi « Dans le cloud » ici
                pre_accord = 0.0
                s.accepter()
                from windows_mcp.pocketgeist import fenetre

                threading.Thread(target=fenetre.ouvrir, args=("ecran",), daemon=True).start()
                return
        if s.distant:
            s.derniere_demande = time.monotonic()  # tant que le NAS attend, la demande reste
    elif etat == "accepte" and r.get("par") not in ("", None, "pc"):
        # acceptée sur un autre appareil (le téléphone) : la séance est à lui ; ici, la demande disparaît et rien ne s'ouvre
        if s.distant:
            s.demande = False
            if s._accord:
                s.arreter("fini_distant")
            s.distant = False
        _vu.update(en_seance=False, annonces=[], a_toi="")
    elif etat == "accepte":
        _vu["en_seance"] = True
        if not s._accord:  # accepté ici ou sur le téléphone
            s.distant = True
            s.demande = False
            s._ouvrir()
        if not s.distant:
            return
        with s._verrou:
            s._derniere = s.derniere_activite = time.monotonic()
        nouvelles = [t for t in r.get("annonces") or [] if t not in _vu["annonces"]]
        for t in nouvelles:
            s.annoncer(t)
        _vu["annonces"] = list(r.get("annonces") or [])
        if r.get("pause") == "a_toi" and r.get("a_toi") != _vu["a_toi"]:
            _vu["a_toi"] = r.get("a_toi") or ""
            from windows_mcp.pocketgeist import sons

            sons.a_toi()
            s.a_toi_texte = _vu["a_toi"].strip().rstrip(".")[:300]
            s.consigner(_pg.texte(f"À toi : {s.a_toi_texte}", f"Your turn: {s.a_toi_texte}", f"Te toca: {s.a_toi_texte}"))
            s.a_toi_ouvert = False  # ▶ de la bulle : « j'y vais » (ouvre l'écran du NAS), puis « J'ai fini »
            s.pause = "a_toi"
        elif r.get("pause") == "question" and r.get("question"):
            q = r["question"]
            if q.get("num") != _vu.get("question"):  # la question de l'IA : la même page que pour une séance sur ce PC
                _vu["question"] = q.get("num")
                s.poser_question(q.get("texte") or "", q.get("choix") or [])
        elif r.get("pause") is None and s.pause == "question":  # répondue ailleurs (le téléphone) ou retirée
            _vu["question"] = None
            s.retirer_question()
        elif r.get("pause") is None and s.pause in ("a_toi", "manuelle"):
            s.pause = None
            _vu["a_toi"] = ""
        elif r.get("pause") == "manuelle" and s.pause is None:
            s.pause = "manuelle"
    elif _vu["en_seance"]:  # fini, refusé ou arrêté, ici ou ailleurs
        _vu.update(en_seance=False, annonces=[], a_toi="")
        if s.distant:
            s.demande = False
            if s._accord:
                s.arreter("fini_distant")
            s.distant = False


def _boucle() -> None:
    from windows_mcp.pocketgeist import journal as _j

    _j.note("distant_demarre", relie=relie())
    derniere_erreur = ""
    while True:
        if not relie():
            time.sleep(30)
            continue
        try:
            r = _appel("/suivre", {"depuis": _vu["version"]}, 35)
            _vu["version"] = int(r.get("version") or 0)
            if r.get("etat") == "demande" and not _pg.seance.demande:
                _j.note("distant_demande", active=_pg.seance.active(), ia=r.get("ia") or "")
            _appliquer(r)
            derniere_erreur = ""
        except Exception as e:  # noté une fois (pas à chaque essai), pour savoir pourquoi une demande n'arrive pas
            if str(e)[:200] != derniere_erreur:
                derniere_erreur = str(e)[:200]
                _j.note("distant_erreur", erreur=derniere_erreur)
            time.sleep(15)


def demarrer() -> None:
    global _fil
    if _fil and _fil.is_alive():
        return
    _fil = threading.Thread(target=_boucle, name="pocketgeist-distant", daemon=True)
    _fil.start()
