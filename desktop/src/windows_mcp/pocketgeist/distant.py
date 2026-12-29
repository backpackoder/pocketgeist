"""L'IA travaille sur un appareil ailleurs (le navigateur du NAS) : la bulle du PC suit sa séance, comme celle du téléphone.
La demande arrive sur les deux appareils ; c'est là où je réponds qui compte, l'autre se ferme tout seul.
C'est le PC qui appelle l'appareil (attente longue). Réglages : distant_adresse, distant_jeton (vides : rien ne se passe)."""
from __future__ import annotations

import json
import threading
import time
import urllib.request

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist.erreurs import ignoree

_fil: threading.Thread | None = None
_vu = {"version": 0, "annonces": [], "a_toi": "", "en_seance": False}
# Le Distant que la bulle suit : le navigateur principal (""), ou un navigateur en plus du cloud tant que l'IA s'en sert
# (16/12/2026) ; ses demandes d'accord, annonces et questions passent alors par lui.
# « cloud » : à quel cloud (distant_adresse) appartient cette adresse ; elle ne vaut plus rien après un changement.
_cible = {"base": "", "vu": 0.0, "coupe": False, "reponse": None, "cloud": ""}
# plusieurs IA (29/12/2026) : le dernier état du navigateur suivi, s'il est affiché à côté (une IA se sert de ce PC), et les
# autres navigateurs du cloud où une IA travaille en même temps
_cote = {"dernier": None, "actif": False}
_autres: dict[str, dict] = {}
_applique = threading.RLock()
_reveil = threading.Event()   # un cloud vient d'être relié : la boucle n'attend pas la fin de sa pause


def _principal() -> str:
    return str(_pg.R.get("distant_adresse") or "").rstrip("/")


def _base() -> str:
    b = _cible["base"]
    return b if b and _cible["cloud"] == _principal() else _principal()


def cloud_change() -> None:
    """Un autre cloud, ou plus aucun : rien de l'ancien ne reste. Sinon la clé du nouveau partait chez l'ancien, et la bulle
    continuait de le suivre (audit du 28/12/2026). Appelé juste avant d'enregistrer, puis juste après."""
    global voir, nom
    voir = nom = ""
    _suivre_cible("")
    _autres.clear()
    _cote.update(dernier=None, actif=False)
    _couper_attente()
    _vu["version"] = 0
    if _vu["en_seance"]:
        _appliquer({})   # la séance de l'ancien cloud se ferme dans la bulle
    _reveil.set()


def _en_cours(r: dict | None) -> bool:
    return bool(r) and r.get("etat") in ("demande", "accepte")


def _viser(base: str) -> None:
    """L'IA vise un navigateur : la bulle le suit, sauf si une IA travaille déjà dans celui qu'elle suit (l'autre s'ajoute à côté)."""
    voulue = base or _principal()
    if voulue != _base() and _en_cours(_cote["dernier"]):
        _suivre_a_cote(voulue)
        return
    _suivre_cible(base)
    _autres.pop(voulue, None)


def _suivre_a_cote(base: str, etat: dict | None = None) -> None:
    v = _autres.get(base)
    if v:
        v["vu"] = time.time()
        return
    v = _autres[base] = {"etat": etat, "vu": time.time()}
    cloud = _principal()

    def suivre():
        version = pannes = 0
        while _autres.get(base) is v and cloud == _principal():
            try:
                r = _appel("/suivre", {"depuis": version}, 35, base=base)
                version, pannes, v["etat"] = int(r.get("version") or 0), 0, r
                if not _en_cours(r) and time.time() - v["vu"] > 60:
                    break
            except Exception as e:
                pannes += 1
                if pannes > 5:
                    ignoree("distant._suivre_a_cote", e)
                    break
                time.sleep(5)
        if _autres.get(base) is v:
            del _autres[base]

    threading.Thread(target=suivre, name="pocketgeist-distant-a-cote", daemon=True).start()


def mettre_a_cote() -> None:
    """Une IA vient demander ce PC pendant qu'une autre travaille dans le cloud : celle du cloud continue, à côté."""
    _vu.update(en_seance=False, annonces=[], a_toi="", question=None)
    _cote["actif"] = _en_cours(_cote["dernier"])


def reprendre_la_bulle() -> None:
    """Le PC est libre : la séance du cloud reprend la bulle."""
    if _cote["actif"] and _cote["dernier"] is not None:
        _appliquer(_cote["dernier"])


def travaux() -> list[dict]:
    """Les séances du cloud qui ne tiennent pas la bulle."""
    from windows_mcp.pocketgeist import travaux as t

    l = [t.du_cloud("cloud", _cote["dernier"])] if _cote["actif"] else []
    return [x for x in l + [t.du_cloud("cloud:" + b, v["etat"]) for b, v in sorted(_autres.items())] if x]


def base_de(cle: str) -> str:
    return _base() if cle == "cloud" else cle.removeprefix("cloud:")


def question(cle: str) -> dict | None:
    r = _cote["dernier"] if cle == "cloud" else (_autres.get(cle.removeprefix("cloud:")) or {}).get("etat")
    return (r or {}).get("question") if (r or {}).get("pause") == "question" else None


def montrer(cle: str) -> None:
    """« Voir » un navigateur suivi à côté : il devient celui que la vue montre ; l'ancien reste suivi s'il travaille."""
    global voir
    if cle == "cloud":
        return
    base = cle.removeprefix("cloud:")
    v = _autres.pop(base, None)
    if not v:
        return
    ancien, etat = _base(), _cote["dernier"]
    _suivre_cible("" if base == _principal() else base)
    if _en_cours(etat):
        _suivre_a_cote(ancien, etat)
    _cote.update(dernier=v["etat"], actif=True)
    voir = (v["etat"] or {}).get("voir") or voir


def _suivre_cible(base: str) -> None:
    """L'IA vise un autre navigateur : la bulle le suit tout de suite (la longue attente en cours est coupée)."""
    if base:
        _cible["vu"] = time.time()
    if base == _cible["base"]:
        return
    _cible.update(base=base, cloud=_principal())
    _cote["dernier"] = None
    _vu["version"] = 0
    _couper_attente()


def _couper_attente() -> None:
    _cible["coupe"] = True
    c = _cible.get("reponse")
    try:
        if c is not None and c.sock is not None:
            import socket

            c.sock.shutdown(socket.SHUT_RDWR)   # l'attente de /suivre coupée : la boucle repart vers le nouveau
    except Exception as e:
        ignoree("distant._suivre_cible", e)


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


def _appel(chemin: str, corps: dict | None, delai: float, base: str = "") -> dict:
    r = urllib.request.Request((base or _base()) + chemin,
                               data=None if corps is None else json.dumps(corps).encode(), method="GET" if corps is None else "POST",
                               headers={"Authorization": "Bearer " + _pg.R.get("distant_jeton", ""),
                                        "Content-Type": "application/json", "User-Agent": "Pocketgeist-Desktop/1.0"})
    from windows_mcp.pocketgeist import moncloud

    with moncloud._ouvreur.open(r, timeout=delai) as x:  # sans suivre une redirection : elle emporterait le jeton ailleurs
        return json.loads(x.read())


def appel_ia(action: str, donnees: dict, navigateur: str = "") -> dict:
    """Une action de l'IA pour le navigateur cloud, reçue par le connecteur de l'appli Claude (27/11/2026) : ce PC relaie
    vers le navigateur de la personne, qu'il joint déjà pour la bulle. L'accord et les réglages s'appliquent là-bas.
    navigateur : un navigateur en plus du cloud (navigateur-2…), joint par la page Mon cloud (16/12/2026)."""
    import re
    import urllib.error

    from windows_mcp.pocketgeist import moncloud

    if action == "navigateurs":
        return _navigateurs_cloud()
    copie = bool(navigateur) and navigateur != "navigateur"
    if copie and not re.fullmatch(r"navigateur-[0-9]{1,2}", navigateur):
        return {"erreur": f"Navigateur inconnu : {navigateur} (action « navigateurs » pour la liste)"}
    if copie and not moncloud.relie():
        return {"erreur": "Ce PC n'est pas relié à Mon cloud : seul le navigateur principal est joignable."}
    if not copie and not relie():
        return {"erreur": "Aucun navigateur cloud réglé sur ce PC."}
    if action == "repondre":  # ancien nom : « repondre » est celui des boutons de la bulle
        action = "dire"
    if not re.fullmatch(r"[a-z_/]{1,40}", action or "") or action in ("suivre", "repondre", "main", "vue/defiler"):
        return {"erreur": f"Action refusée : {action}"}
    try:
        if copie:
            e = _allumer_copie(navigateur)
            if e:
                return e
            base = moncloud.adresse().rstrip("/") + "/distant-" + navigateur
            _viser(base)
            return _appel("/" + action, donnees, 260, base=base)
        _viser("")
        return _appel("/" + action, donnees, 260, base=_pg.R["distant_adresse"].rstrip("/"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"erreur": f"Réponse illisible du navigateur (HTTP {e.code})"}
    except Exception as e:
        return {"erreur": f"Navigateur cloud injoignable : {e}"[:200]}


def _mon_cloud(chemin: str, corps: dict | None, delai: float = 20) -> dict:
    """Une requête à la page Mon cloud, avec le jeton du cloud (une erreur HTTP rend son corps JSON) ; sans corps : GET."""
    import urllib.error

    from windows_mcp.pocketgeist import moncloud

    try:
        return _appel(chemin, corps, delai, base=moncloud.adresse().rstrip("/"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"erreur": f"HTTP {e.code}"}


def _navigateurs_cloud() -> dict:
    """Les navigateurs du cloud que l'IA peut viser (le principal, puis ceux en plus), avec leur nom et leur état."""
    from windows_mcp.pocketgeist import moncloud

    if not moncloud.relie():
        return {"navigateurs": [{"navigateur": "navigateur", "nom": nom}] if relie() else []}
    try:
        e = _mon_cloud("/api/etat", None)
    except Exception as ex:
        return {"erreur": f"Mon cloud injoignable : {ex}"[:200]}
    if e.get("erreur"):
        return {"erreur": f"Mon cloud : {e['erreur']}"}
    vus = [e.get("navigateur") or {}] + [x for x in e.get("extras") or [] if x.get("genre") == "navigateur"]
    return {"navigateurs": [{"navigateur": v.get("id", ""), "nom": v.get("nom", ""), "etat": v.get("etat", "")} for v in vus if v.get("id")]}


def _allumer_copie(id_: str) -> dict | None:
    """Un navigateur en plus éteint : Mon cloud l'allume (sans garder la main), puis on attend qu'il réponde (1 min 30)."""
    def etat():
        for x in _mon_cloud("/api/etat", None).get("extras") or []:
            if x.get("id") == id_:
                return x.get("etat")
        return None

    e = etat()
    if e is None:
        return {"erreur": f"Navigateur inconnu dans Mon cloud : {id_} (action « navigateurs » pour la liste)"}
    if e == "allume":
        return None
    if e == "eteint":
        r = _mon_cloud("/api/allumer", {"appareil": id_, "qui": "IA"}, 120)
        try:
            _mon_cloud("/api/main/lacher", {"appareil": id_, "qui": "IA"})
        except Exception as e:
            ignoree("distant.etat", e)
        if r.get("erreur"):
            return {"erreur": f"Mon cloud n'a pas pu allumer {id_} : {r['erreur']}"}
    fin = time.time() + 90
    while time.time() < fin:
        if etat() == "allume":
            time.sleep(3)   # le temps que son Distant reparte
            return None
        time.sleep(2)
    return {"erreur": f"{id_} ne démarre pas (1 min 30) : réessaie dans un moment."}


def repondre(quoi: str, texte_reponse: str | None = None, base: str = "") -> None:
    vers = base or _base()   # celui qu'on voit au moment du geste, même si la bulle en suit un autre juste après

    def envoyer():
        try:
            _appel("/repondre", {"quoi": quoi, "par": "pc", **({"texte": texte_reponse} if texte_reponse is not None else {})}, 10, base=vers)
        except Exception as e:
            from windows_mcp.pocketgeist import journal as _j

            _j.note("distant_erreur", erreur=str(e)[:120])
    threading.Thread(target=envoyer, daemon=True).start()


def _appliquer(r: dict) -> None:
    with _applique:
        _appliquer_etat(r)


def _appliquer_etat(r: dict) -> None:
    global voir
    s = _pg.seance
    global nom
    _cote["dernier"] = r
    if not s.distant and (s.active() or s.demande_en_cours()):  # une IA se sert de ce PC : celle du cloud se suit à côté
        voir = r.get("voir") or ""
        nouvelle = r.get("etat") == "demande" and not _cote["actif"]
        _vu.update(en_seance=False, annonces=[], a_toi="", question=None)
        _cote["actif"] = _en_cours(r)
        if nouvelle:
            from windows_mcp.pocketgeist import sons

            sons.demande()
        return
    _cote["actif"] = False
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
            if _pg.R.get("accord") == "rien" and not s.redemander and not r.get("redemander"):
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
        # un « À toi » redemandé avec le même texte compte comme un nouveau (numéro donné par le serveur, 27/12/2026)
        cle = f"{r.get('a_toi_num', '')}|{r.get('a_toi') or ''}" if r.get("pause") == "a_toi" else ""
        if not cle:
            _vu["a_toi"] = ""
        if cle and cle != _vu["a_toi"]:
            _vu["a_toi"] = cle
            from windows_mcp.pocketgeist import sons

            sons.a_toi()
            s.a_toi_texte = (r.get("a_toi") or "").strip().rstrip(".")[:300]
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
        elif r.get("pause") == "manuelle" and s.pause is None:
            s.pause = "manuelle"
    elif _vu["en_seance"]:  # fini, refusé ou arrêté, ici ou ailleurs
        _vu.update(en_seance=False, annonces=[], a_toi="")
        if s.distant:
            s.demande = False
            if s._accord:
                s.arreter("fini_distant")
            s.distant = False


def _suivre_long(depuis: int) -> dict:
    """/suivre (attente longue) : la connexion est gardée pour pouvoir la couper quand l'IA change de navigateur."""
    import http.client
    import ssl
    from urllib.parse import urlparse

    base, jeton = _base(), str(_pg.R.get("distant_jeton") or "")   # ensemble : la clé d'un cloud ne part pas chez un autre
    u = urlparse(base + "/suivre")
    c = (http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=35, context=ssl.create_default_context())
         if u.scheme == "https" else http.client.HTTPConnection(u.hostname, u.port or 80, timeout=35))
    try:
        c.connect()
        _cible["reponse"] = c
        c.request("POST", u.path, body=json.dumps({"depuis": depuis}).encode(),
                  headers={"Authorization": "Bearer " + jeton,
                           "Content-Type": "application/json", "User-Agent": "Pocketgeist-Desktop/1.0"})
        r = c.getresponse()
        corps = r.read()
        if r.status != 200:
            raise OSError(f"HTTP {r.status}")
        return json.loads(corps)
    finally:
        _cible["reponse"] = None
        c.close()


def _boucle() -> None:
    from windows_mcp.pocketgeist import journal as _j

    _j.note("distant_demarre", relie=relie())
    derniere_erreur = ""
    while True:
        _reveil.clear()
        if not relie():
            _reveil.wait(30)
            continue
        try:
            suivie, cloud = _cible["base"], _principal()
            _cible["coupe"] = False
            r = _suivre_long(_vu["version"])
            if suivie != _cible["base"] or cloud != _principal():
                continue   # l'IA a changé de navigateur, ou la personne de cloud, pendant l'attente : on suit le nouveau
            _vu["version"] = int(r.get("version") or 0)
            # un navigateur en plus, plus utilisé depuis 2 min et sans séance : la bulle revient au principal
            if _cible["base"] and r.get("etat") == "libre" and time.time() - _cible["vu"] > 120:
                _suivre_cible("")
            if r.get("etat") == "demande" and not _pg.seance.demande:
                _j.note("distant_demande", active=_pg.seance.active(), ia=r.get("ia") or "")
            if not _en_cours(r):   # le navigateur suivi a fini, un autre travaille : à lui la bulle
                b = next((b for b, v in list(_autres.items()) if _en_cours(v["etat"])), None)
                if b:
                    _appliquer(r)
                    _autres.pop(b, None)
                    _suivre_cible("" if b == _principal() else b)
                    continue
            _appliquer(r)
            derniere_erreur = ""
        except Exception as e:  # noté une fois (pas à chaque essai), pour savoir pourquoi une demande n'arrive pas
            if _cible["coupe"]:
                _cible["coupe"] = False
                continue   # coupée exprès (changement de navigateur)
            if str(e)[:200] != derniere_erreur:
                derniere_erreur = str(e)[:200]
                _j.note("distant_erreur", erreur=derniere_erreur)
            _reveil.wait(15)


def demarrer() -> None:
    global _fil
    if _fil and _fil.is_alive():
        return
    _fil = threading.Thread(target=_boucle, name="pocketgeist-distant", daemon=True)
    _fil.start()
