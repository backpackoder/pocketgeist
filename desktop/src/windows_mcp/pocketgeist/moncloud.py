"""Pocketgeist Desktop : « Mon cloud », la page du kit cloud (navigateur et téléphone virtuel sur le serveur de la
personne), reliée à ce PC (01/12/2026, étape 3).

- Relier : l'adresse de Mon cloud et le code à 6 chiffres affiché par le serveur (installer.sh). C'est ce programme
  (Python) qui appelle POST <adresse>/appairer, pas la page de la fenêtre : un appel d'une page d'une autre origine
  serait refusé par Mon cloud (en-tête Origin). Réponse : {adresse, distant, jeton, nom}. Le jeton et l'adresse de
  Pocketgeist Distant vont dans les réglages que distant.py utilise déjà (distant_adresse, distant_jeton) : le côté IA
  continue de marcher tel quel. L'adresse de Mon cloud et son nom vont dans moncloud_adresse, moncloud_nom.
- Autre façon : l'adresse du navigateur de l'IA et le jeton, à la main (comme avant). L'adresse de Mon cloud se
  déduit alors de VOIR, que Distant donne (« <Mon cloud>/ecran »).
- Ouvrir : Mon cloud refuse d'être affiché dans un cadre d'une autre page (frame-ancestors 'self'), donc il s'ouvre dans
  sa propre fenêtre (Edge en mode appli, même profil que la fenêtre de Pocketgeist, titre « Mon cloud »). La session de
  la page (cookie HttpOnly de Mon cloud) s'ouvre par un lien à usage unique demandé avec le jeton
  (POST /api/lien-connexion) ; un serveur qui ne le connaît pas encore montre sa page de connexion (une fois : la
  session dure 30 jours dans ce profil).
"""

from __future__ import annotations

import ipaddress
import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist.erreurs import ignoree

# le titre des fenêtres du cloud (FR, EN, ES), tel que l'écrit sa page : un écran seul, ou Mon cloud entier
_ECRANS = {"navigateur": ("Navigateur", "Browser", "Navegador"), "telephone": ("Téléphone", "Phone", "Teléfono"),
           "": ("Mon cloud", "My cloud", "Mi nube")}
TITRES = {vue: tuple(t + " · Pocketgeist" for t in noms) for vue, noms in _ECRANS.items()}
AGENT = "Pocketgeist-Desktop/1.0"
_lance_a = 0.0  # dernier lancement de la fenêtre : un deuxième clic pendant qu'elle s'ouvre n'en ouvre pas une autre


# ---- adresses ---------------------------------------------------------------------------------------------------
def _hote_prive(hote: str) -> bool:
    """Une adresse de réseau privé ou Tailscale (100.64.0.0/10), ou ce PC : le http simple y est permis."""
    if hote in ("localhost",):
        return True
    try:
        ip = ipaddress.ip_address(hote)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")


def normaliser(adresse: str) -> str:
    """« 100.64.0.1:8045 » → « http://100.64.0.1:8045 » ; « moncloud.exemple.fr » → « https://… » ; sans « / » final.
    Rend "" si l'adresse n'est pas permise : https partout, http seulement en réseau privé ou Tailscale (comme avant)."""
    a = str(adresse or "").strip().rstrip("/")
    if not a or len(a) > 200 or any(c.isspace() for c in a):
        return ""
    if "://" not in a:
        hote = a.split("/")[0].rsplit(":", 1)[0].strip("[]")
        a = ("http://" if _hote_prive(hote) else "https://") + a
    u = urlparse(a)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password or u.query or u.fragment:
        return ""
    try:
        u.port  # un port qui n'est pas un nombre (« javascript:alert(1) ») lève une erreur
    except ValueError:
        return ""
    if not re.fullmatch(r"[a-z0-9.-]+|[0-9a-f:]+", u.hostname):
        return ""
    if u.scheme == "http" and not _hote_prive(u.hostname):
        return ""
    return a


def adresse() -> str:
    """L'adresse de Mon cloud : celle reliée par code ; sinon tirée de VOIR, que Pocketgeist Distant donne
    (« <Mon cloud>/ecran » depuis l'étape 1 ; un kit plus ancien donne l'écran direct, port 3000 : pas de Mon cloud)."""
    a = str(_pg.R.get("moncloud_adresse") or "")
    if a:
        return a
    from windows_mcp.pocketgeist import distant

    v = (distant.voir or "").split("#")[0].split("?")[0].rstrip("/")
    if v.endswith("/ecran") and _pg.R.get("distant_adresse"):
        return normaliser(v[: -len("/ecran")])
    return ""


def relie() -> bool:
    return bool(adresse())


def resume() -> dict:
    """Pour la page de la fenêtre (jamais le jeton)."""
    from windows_mcp.pocketgeist import distant

    return {"relie": relie(), "adresse": adresse(), "nom": str(_pg.R.get("moncloud_nom") or distant.nom or ""),
            "distant": str(_pg.R.get("distant_adresse") or ""), "par_code": bool(_pg.R.get("moncloud_adresse"))}


# ---- appels au serveur ----------------------------------------------------------------------------------------
from windows_mcp.pocketgeist.reseau import ouvreur as _ouvreur  # noqa: E402


def _appel(url: str, corps: dict | None = None, jeton: str = "", delai: float = 10) -> tuple[int, dict]:
    """Un appel JSON ; rend (code HTTP, réponse). Jamais d'en-tête Origin (ce n'est pas une page web) ; une
    redirection rend son code (3xx) sans être suivie."""
    entetes = {"Content-Type": "application/json", "User-Agent": AGENT, "Accept": "application/json"}
    if jeton:
        entetes["Authorization"] = "Bearer " + jeton
    r = urllib.request.Request(url, data=json.dumps(corps).encode() if corps is not None else None,
                               method="POST" if corps is not None else "GET", headers=entetes)
    try:
        with _ouvreur.open(r, timeout=delai) as x:
            return x.status, _json(x.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, _json(e.read())
        finally:
            e.close()


def _json(b: bytes) -> dict:
    try:
        d = json.loads(b[:200000] or b"{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _t(fr: str, en: str, es: str) -> str:
    return _pg.texte(fr, en, es)


ERREURS = {  # codes de Mon cloud → texte pour la personne
    "code_faux": lambda: _t("Code faux ou expiré. Demande-en un autre sur ton serveur.",
                            "Wrong or expired code. Get a new one on your server.",
                            "Código incorrecto o caducado. Pide otro en tu servidor."),
    "pas_de_code": lambda: _t("Aucun code en cours sur ton serveur : demandes-en un nouveau.",
                              "No code in progress on your server: get a new one.",
                              "No hay código activo en tu servidor: pide uno nuevo."),
    "trop_d_essais": lambda: _t("Trop d'essais : attends 10 minutes, puis demande un nouveau code.",
                                "Too many tries: wait 10 minutes, then get a new code.",
                                "Demasiados intentos: espera 10 minutos y pide un código nuevo."),
}


def _session_sans_geste() -> dict | None:
    """Comme les autres réglages sensibles (fenetre.SENSIBLES) : pendant une séance, seulement juste après un geste."""
    s = _pg.seance
    if s.active() and not s.geste_recent():
        return {"erreur": _t("Pendant une session, ce réglage ne change qu'après un clic de ta part.",
                             "During a session, this setting only changes after a click from you.",
                             "Durante una sesión, este ajuste solo cambia tras un clic tuyo.")}
    return None


def _enregistrer(**valeurs) -> None:
    """Relie un autre cloud (ou aucun) : tout ce qu'on savait de l'ancien est oublié avant que sa clé change, et après."""
    from windows_mcp.pocketgeist import distant

    distant.cloud_change()
    _pg.regler(**valeurs)
    distant.cloud_change()


def appairer(adresse_saisie: str, code: str) -> dict:
    """Relie Mon cloud par son code à 6 chiffres ; enregistre adresse, Distant, jeton et nom."""
    refus = _session_sans_geste()
    if refus:
        return refus
    a = normaliser(adresse_saisie)
    if not a:
        return {"erreur": _t("Adresse refusée : https://…, ou http:// seulement sur ton réseau ou Tailscale.",
                             "Address refused: https://…, or http:// only on your network or Tailscale.",
                             "Dirección rechazada: https://…, o http:// solo en tu red o Tailscale.")}
    c = re.sub(r"\s", "", str(code or ""))
    if not re.fullmatch(r"\d{6}", c):
        return {"erreur": _t("Le code a 6 chiffres.", "The code has 6 digits.", "El código tiene 6 cifras.")}
    try:
        statut, r = _appel(a + "/appairer", {"code": c})
    except Exception:
        return {"erreur": _t("Mon cloud ne répond pas à cette adresse.", "Mon cloud does not answer at this address.",
                             "Mon cloud no responde en esta dirección.")}
    if statut != 200:
        e = ERREURS.get(str(r.get("erreur") or ""))
        return {"erreur": e() if e else _t(f"Refusé par le serveur ({statut}).", f"Refused by the server ({statut}).",
                                           f"Rechazado por el servidor ({statut}).")}
    jeton = str(r.get("jeton") or "")
    distant = normaliser(str(r.get("distant") or ""))
    if len(jeton) < 16 or any(c.isspace() for c in jeton) or len(jeton) > 200:
        return {"erreur": _t("Réponse illisible du serveur.", "Unreadable answer from the server.",
                             "Respuesta ilegible del servidor.")}
    valeurs = {"moncloud_adresse": a, "moncloud_nom": str(r.get("nom") or "").strip()[:40], "distant_jeton": jeton}
    if distant:
        valeurs["distant_adresse"] = distant
    elif _hote(str(_pg.R.get("distant_adresse") or "")) != _hote(a):
        valeurs["distant_adresse"] = ""   # celle d'un ancien cloud recevrait la clé du nouveau
    _enregistrer(**valeurs)
    from windows_mcp.pocketgeist import journal as _j

    _j.note("moncloud_relie", distant=bool(distant))
    if not distant:
        return {"ok": True, "avertissement": _t(
            "Mon cloud est relié, mais il ne donne pas l'adresse du navigateur de l'IA : l'IA ne pourra pas s'en servir.",
            "Mon cloud is linked, but it does not give the AI browser's address: the AI will not be able to use it.",
            "Mon cloud está vinculado, pero no da la dirección del navegador de la IA: la IA no podrá usarlo.")}
    return {"ok": True}


def _hote(a: str) -> str:
    return (urlparse(a).hostname or "").lower()


def regler_a_la_main(adresse_distant: str, jeton: str) -> dict:
    """« Autre façon » : l'adresse du navigateur de l'IA (Distant) et le jeton, comme avant l'appairage par code."""
    refus = _session_sans_geste()
    if refus:
        return refus
    a = normaliser(adresse_distant)
    if not a:
        return {"erreur": _t("Adresse refusée : https://…, ou http:// seulement sur ton réseau ou Tailscale.",
                             "Address refused: https://…, or http:// only on your network or Tailscale.",
                             "Dirección rechazada: https://…, o http:// solo en tu red o Tailscale.")}
    j = str(jeton or "").strip()
    if j and (len(j) < 16 or len(j) > 200 or any(c.isspace() for c in j)):
        return {"erreur": _t("Le jeton est trop court : copie-le en entier.", "The token is too short: copy it entirely.",
                             "El token es demasiado corto: cópialo entero.")}
    if not j and not _pg.R.get("distant_jeton"):
        return {"erreur": _t("Il manque le jeton.", "The token is missing.", "Falta el token.")}
    if not j and _hote(a) != _hote(str(_pg.R.get("distant_adresse") or "")):
        return {"erreur": _t("C'est un autre serveur : colle aussi son jeton.", "This is another server: paste its token too.",
                             "Es otro servidor: pega también su token.")}  # l'ancien jeton ne part jamais chez un autre
    # une autre adresse à la main : l'ancien Mon cloud relié par code ne vaut plus (il se redéduit de VOIR)
    valeurs = {"distant_adresse": a, "moncloud_adresse": "", "moncloud_nom": ""}
    if j:
        valeurs["distant_jeton"] = j
    _enregistrer(**valeurs)
    return {"ok": True}


def oublier() -> dict:
    refus = _session_sans_geste()
    if refus:
        return refus
    _enregistrer(moncloud_adresse="", moncloud_nom="", distant_adresse="", distant_jeton="")
    return {"ok": True}


def etat_serveur() -> dict:
    """Navigateur et téléphone du cloud (allumé, éteint…), lus avec le jeton : pour la page Mon cloud de la fenêtre."""
    a = adresse()
    if not a:
        return {"erreur": "non_relie"}
    try:
        statut, r = _appel(a + "/api/etat", jeton=str(_pg.R.get("distant_jeton") or ""), delai=6)
    except Exception:
        return {"erreur": "injoignable"}
    if statut == 401:
        return {"erreur": "jeton"}
    if statut != 200:
        return {"erreur": "injoignable"}

    def app(x) -> dict:
        x = x if isinstance(x, dict) else {}
        m = x.get("main") if isinstance(x.get("main"), dict) else None
        return {"etat": str(x.get("etat") or ""), "main": str(m.get("qui") or "")[:40] if m else "",
                "disponible": x.get("disponible", True) is not False}

    return {"nom": str(r.get("nom") or "")[:40], "navigateur": app(r.get("navigateur")), "telephone": app(r.get("telephone"))}


def lien_connexion(suite: str = "") -> str:
    # la page suit le thème choisi dans Pocketgeist Desktop (« systeme » : celui de Windows)
    suite = suite or "/?vue=navigateur&theme=" + str(_pg.R.get("theme") or "systeme")
    """L'adresse à ouvrir dans la fenêtre : un lien à usage unique qui ouvre la session de la page
    (POST /api/lien-connexion, avec le jeton) ; un serveur qui ne le connaît pas : la page elle-même."""
    a = adresse()
    try:
        statut, r = _appel(a + "/api/lien-connexion", {"suite": suite}, jeton=str(_pg.R.get("distant_jeton") or ""), delai=6)
        lien = str(r.get("lien") or "")
        if statut == 200 and lien.startswith("/connexion?") and len(lien) < 400 and "//" not in lien:
            return a + lien
    except Exception as e:
        ignoree("moncloud.lien_connexion", e)
    return a + suite


# ---- la fenêtre ------------------------------------------------------------------------------------------------
def fenetre(vue: str | None = None) -> int:
    """La fenêtre du cloud ouverte (titre de la page, dans les trois langues), sinon 0 ; [vue] : celle de cet écran-là."""
    titres = TITRES.get(vue) if vue is not None else tuple(t for x in TITRES.values() for t in x)
    try:
        import ctypes
        from ctypes import wintypes

        u = ctypes.windll.user32
        trouvee: list = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def chaque(h, _):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if 0 < n < 40:
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if b.value in (titres or ()):
                        trouvee.append(h)
                        return False
            return True

        u.EnumWindows(chaque, 0)
        return trouvee[0] if trouvee else 0
    except Exception:
        return 0


def devant() -> bool:
    """La fenêtre de Mon cloud est au premier plan (l'œil de la bulle devient barré)."""
    try:
        import ctypes

        h = fenetre()
        return bool(h) and ctypes.windll.user32.GetForegroundWindow() == h
    except Exception:
        return False


def ranger() -> None:
    try:
        import ctypes

        h = fenetre()
        if h:
            ctypes.windll.user32.ShowWindow(h, 6)  # SW_MINIMIZE
    except Exception as e:
        ignoree("moncloud.ranger", e)


def _mettre_devant(h: int, agrandir: bool) -> None:
    import ctypes

    u = ctypes.windll.user32
    u.ShowWindow(h, 3 if agrandir else (9 if u.IsIconic(h) else 5))  # SW_MAXIMIZE / SW_RESTORE / SW_SHOW
    u.keybd_event(0x12, 0, 0, 0)  # Windows ne laisse passer devant qu'après une touche : Alt bref
    u.keybd_event(0x12, 0, 2, 0)
    u.SetForegroundWindow(h)


def ouvrir_fenetre(vue: str = "") -> dict:
    """Ouvre Mon cloud dans sa fenêtre (toute la zone de l'écran), sur [vue] (« navigateur » ou « telephone ») ; déjà
    ouverte : elle passe devant, telle quelle (la page a ses propres boutons pour changer d'écran)."""
    global _lance_a
    import os
    import subprocess

    from windows_mcp.pocketgeist import fenetre as _f

    if not relie():
        return {"erreur": "non_relie"}
    vue = vue if vue in ("navigateur", "telephone") else ""
    h = fenetre(vue)
    if h:
        try:
            _mettre_devant(h, False)
        except Exception as e:
            ignoree("moncloud.ouvrir_fenetre", e)
        return {"ok": True}
    if time.monotonic() - _lance_a < 8:  # elle s'ouvre encore
        return {"ok": True}
    _lance_a = time.monotonic()
    url = lien_connexion(f"/?vue={vue}&seul=1&theme=" + str(_pg.R.get("theme") or "systeme") if vue else "")
    edge = _f._edge()
    if not edge:
        os.startfile(url)
        return {"ok": True}
    _f.PROFIL.mkdir(parents=True, exist_ok=True)
    # même profil que la fenêtre de Pocketgeist : la session de Mon cloud y reste (30 jours), rien d'autre ne s'y mêle
    subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={_f.PROFIL}", "--no-first-run", "--no-default-browser-check",
                      "--start-maximized", "--disable-features=Translate", "--disable-extensions", "--disable-sync"],
                     creationflags=0x08000000)

    def agrandir_quand_prete():
        for _ in range(60):
            time.sleep(0.25)
            h = fenetre(vue)
            if h:
                try:
                    _mettre_devant(h, True)
                except Exception as e:
                    ignoree("moncloud.agrandir_quand_prete", e)
                return

    threading.Thread(target=agrandir_quand_prete, daemon=True).start()
    return {"ok": True}


def commande(d: dict) -> dict:
    """Les échanges de la page « Mon cloud » de la fenêtre (fenetre.py, /pocketgeist/api/moncloud)."""
    quoi = d.get("quoi")
    if quoi == "appairer":
        return appairer(str(d.get("adresse") or ""), str(d.get("code") or ""))
    if quoi == "a_la_main":
        return regler_a_la_main(str(d.get("adresse") or ""), str(d.get("jeton") or ""))
    if quoi == "oublier":
        return oublier()
    if quoi == "etat":
        return etat_serveur()
    if quoi == "ouvrir":
        return ouvrir_fenetre(str(d.get("vue") or ""))
    return {"erreur": "inconnu"}
