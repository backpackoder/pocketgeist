"""Pocketgeist Desktop : le connecteur de l'appli Claude (comme sur le téléphone).

Quand il est activé (Réglages → Connecteur de l'appli Claude), Pocketgeist Desktop garde une connexion sortante
vers le connecteur commun (WebSocket ; rien à ouvrir sur le PC ni sur la box). L'appli Claude (claude.ai, appli du
téléphone ou du PC) se branche sur ce connecteur avec un code à 6 chiffres affiché ici ; ses demandes arrivent par
cette connexion et passent par les outils de Pocketgeist Desktop (serveur MCP local), avec toutes ses règles :
accord dans la bulle, pause au clic, protections. Rien de ce qui passe n'est gardé par le connecteur.
Identité de ce PC auprès du connecteur (appareil + secret) : chiffrée par Windows dans connecteur.bin.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
import urllib.error
import urllib.request

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist import jetons as _jetons
from windows_mcp.pocketgeist.erreurs import ignoree

ADRESSE_COMMUNE = "https://pocketgeist-connector.backpackoder.workers.dev"  # le connecteur commun (réglage vide)


def adresse() -> str:
    """Le connecteur choisi dans les réglages (le sien, hébergé ailleurs), sinon le connecteur commun."""
    v = str(_pg.R.get("connecteur_adresse") or "").strip().rstrip("/")
    return v if v.startswith("https://") else ADRESSE_COMMUNE
FICHIER = _pg.DOSSIER / "connecteur.bin"
MCP_LOCAL = "http://127.0.0.1:8000/mcp"
NAVIGATEUR = "Pocketgeist-Desktop/1.0"

etat = {"connecte": False, "erreur": "", "depuis": 0.0}
_fil: threading.Thread | None = None
_arret = threading.Event()


def actif() -> bool:
    return bool(_pg.R.get("connecteur_actif", False))


def _identite() -> dict:
    """Vide : ce PC n'est pas inscrit. Fichier tenu par un autre programme : OSError, jamais « pas inscrit » (le PC se
    réinscrivait comme un nouvel appareil et perdait son compte et ses liaisons ; audit du 28/12/2026)."""
    from windows_mcp.pocketgeist.assistant import _dpapi

    try:
        brut = fichiers.octets(FICHIER)
    except FileNotFoundError:
        return {}
    try:
        i = json.loads(_dpapi(brut, False).decode())
        # l'identifiant d'un connecteur ne vaut rien chez un autre : adresse changée, nouvelle inscription
        return i if i.get("adresse", ADRESSE_COMMUNE) == adresse() else {}
    except Exception:
        return {}


from windows_mcp.pocketgeist import fichiers  # noqa: E402
from windows_mcp.pocketgeist.reseau import ouvreur  # noqa: E402


def _appel(chemin: str, auth: bool, corps: dict | None = None) -> dict:
    # un vrai nom : Cloudflare refuse « Python-urllib » (HTTP 403 : pas de code, connecteur jamais branché ; 05/11/2026)
    entetes = {"Content-Type": "application/json", "User-Agent": NAVIGATEUR}
    if auth:
        i = _identite()
        entetes["Authorization"] = f"Bearer {i.get('id', '')}:{i.get('secret', '')}"
    req = urllib.request.Request(adresse() + chemin, data=json.dumps(corps or {}).encode(), headers=entetes, method="POST")
    with ouvreur.open(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


_verrou_inscription = threading.Lock()


def inscrire() -> None:
    """Une seule inscription à la fois (la liaison et la demande de code pouvaient s'inscrire en même temps avec deux
    identifiants différents à la première utilisation : 27/11/2026)."""
    with _verrou_inscription:
        _inscrire()


def nom_du_pc() -> str:
    """Le nom de ce PC : celui que la personne a choisi dans Windows ; un nom automatique (DESKTOP-7F3K2A1) ne dit rien,
    le modèle de l'ordinateur le remplace (27/12/2026)."""
    import os

    nom = os.environ.get("COMPUTERNAME", "").strip()
    if nom and not re.fullmatch(r"(DESKTOP|LAPTOP|WIN)-[A-Z0-9]+", nom, re.I):
        return nom[:40]
    return (_modele() or nom or "PC")[:40]


def _modele() -> str:
    """Le modèle écrit par le fabricant (« ThinkBook 14 »), ou "" : les PC assemblés ont des textes de remplissage."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
            for cle in ("SystemFamily", "SystemProductName"):
                try:
                    v = str(winreg.QueryValueEx(k, cle)[0]).strip()
                except OSError:
                    continue
                if len(v) > 4 and not re.search(r"o\.e\.m|default string|system product|not applicable|undefined", v, re.I):
                    return v
    except (ImportError, OSError) as e:
        ignoree("connecteur._modele", e)
    return ""


def nom_affiche() -> str:
    """Le nom de ce PC dans le compte (la personne peut l'avoir changé), sinon son nom de Windows."""
    return str(_pg.R.get("compte_nom") or "") or nom_du_pc()


def _inscrire() -> None:
    from windows_mcp.pocketgeist.assistant import _dpapi

    if _identite().get("id"):
        return
    ici = adresse()
    r = _appel("/appareil/inscription", False, {"genre": "pc", "nom": nom_du_pc()})
    fichiers.ecrire_octets(FICHIER, _dpapi(json.dumps({"id": r["appareil_id"], "secret": r["secret"], "adresse": ici}).encode(), True))


def code() -> str:
    """Un code à 6 chiffres (2 minutes) à taper sur la page de connexion ouverte par l'appli Claude."""
    inscrire()
    # confirmer : après ce code, le connecteur me redemande « Autoriser ? » (01/12/2026) : deviner le code ne suffit pas
    return str(_appel("/appareil/code", True, {"confirmer": True})["code"])


_comptes = {"n": None, "a": 0.0}


def _lire_comptes() -> None:
    try:
        rep = _appel("/appareil/comptes", True)
        _comptes["n"] = int(rep.get("comptes", 0))
        _comptes["ias"] = [str(x)[:20] for x in rep.get("ias") or []]
    except Exception as e:
        ignoree("connecteur.comptes", e)


def comptes() -> int | None:
    """Connexions d'applis d'IA reliées à ce PC (None : inconnu) ; demandé au connecteur au plus toutes les 60 s."""
    try:
        if not _identite().get("id"):
            return 0
    except OSError as e:
        ignoree("connecteur.comptes", e)
        return _comptes["n"]
    if time.time() - _comptes["a"] > 60:
        _comptes["a"] = time.time()
        # à part : l'état de la fenêtre l'appelle chaque seconde, et sans réseau tout Pocketgeist se figeait jusqu'à 20 s
        threading.Thread(target=_lire_comptes, name="pocketgeist-comptes", daemon=True).start()
    return _comptes["n"]


def ias() -> list[str]:
    """Les applis d'IA reliées à ce PC (Claude, ChatGPT, Gemini…), telles que le connecteur les connaît."""
    comptes()
    return list(_comptes.get("ias") or [])


# ---- Compte Pocketgeist (16/12/2026) : e-mail + code reçu par mail ; relie les appareils d'une même personne ----
def _appel_compte(chemin: str, corps: dict) -> dict:
    """Comme _appel, mais l'erreur du connecteur revient dans la réponse (« erreur » : adresse, code, trop, envoi…)."""
    try:
        inscrire()
        try:
            return _appel(chemin, True, corps)
        except urllib.error.HTTPError as e:
            if e.code != 410:
                raise
            FICHIER.unlink(missing_ok=True)   # fiche effacée du connecteur (jamais reliée pendant 30 jours) : inscription à neuf
            inscrire()
            return _appel(chemin, True, corps)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}") or {"erreur": f"http {e.code}"}
        except ValueError:
            return {"erreur": f"http {e.code}"}
    except Exception:
        return {"erreur": "reseau"}


def compte_code(email: str) -> dict:
    return _appel_compte("/compte/code", {"email": str(email).strip()[:254], "langue": _pg.langue()})


def compte_connexion(email: str, code_: str) -> dict:
    r = _appel_compte("/compte/connexion", {"email": str(email).strip()[:254], "code": str(code_).strip()[:12]})
    if r.get("ok"):
        _pg.regler(compte=str(r.get("compte", ""))[:120])
    return r


def compte_appareils() -> dict:
    r = _appel_compte("/compte/appareils", {})
    if "erreur" not in r and r.get("compte", "") != _pg.R.get("compte", ""):
        _pg.regler(compte=str(r.get("compte", ""))[:120])  # retiré du compte depuis un autre appareil
        if not r.get("compte"):
            _couper_partage()
    moi = next((a for a in r.get("appareils") or [] if a.get("moi")), None)
    if moi:
        if str(moi.get("nom") or "") in ("", "PC") and nom_du_pc() != "PC":  # inscrit sans vrai nom : il le prend
            if compte_renommer(str(moi["id"]), nom_du_pc()).get("ok"):
                moi["nom"] = nom_du_pc()
        if str(moi.get("nom") or "") != _pg.R.get("compte_nom", ""):
            _pg.regler(compte_nom=str(moi.get("nom") or "")[:40])
    return r


def compte_renommer(appareil: str, nom: str) -> dict:
    """Le nom d'un appareil du compte (ce PC ou un autre) ; il remplace l'ancien sur tous les appareils."""
    return _appel_compte("/compte/renommer", {"appareil": str(appareil)[:64], "nom": str(nom).strip()[:40]})


def compte_ouvrir(appareil: str, vue: str = "") -> dict:
    """Ouvre un appareil du compte (la page d'un cloud, l'écran d'un téléphone ou d'un PC), par le tunnel du connecteur
    (de n'importe où), dans une fenêtre d'appli comme Mon cloud : pas un onglet du navigateur de la personne (26/12/2026)."""
    r = _appel_compte("/compte/ouvrir", {"appareil": str(appareil)[:64]})
    if r.get("url", "").startswith(adresse() + "/c/"):
        if vue in ("navigateur", "telephone"):  # l'écran d'un cloud à montrer d'abord
            r["url"] += f"&vue={vue}&seul=1&theme=" + str(_pg.R.get("theme") or "systeme")
        import subprocess

        from windows_mcp.pocketgeist import fenetre as _f

        edge = _f._edge()
        if edge:
            _f.PROFIL.mkdir(parents=True, exist_ok=True)
            subprocess.Popen([edge, f"--app={r['url']}", f"--user-data-dir={_f.PROFIL}", "--no-first-run",
                              "--no-default-browser-check", "--disable-features=Translate", "--disable-extensions",
                              "--disable-sync", "--window-size=1280,860"], creationflags=0x08000000)
        else:
            import webbrowser

            webbrowser.open(r["url"])
        return {"ok": True}
    return r


def compte_retirer(appareil: str | None = None) -> dict:
    r = _appel_compte("/compte/retirer", {"appareil": appareil} if appareil else {})
    if not appareil and r.get("ok"):
        _pg.regler(compte="", compte_nom="")
    return r


def revoquer() -> None:
    """Déconnecte tous les comptes reliés à ce PC et efface sa fiche sur le connecteur ; le PC oublie son identifiant
    (nouvelle inscription, sans aucune connexion, si le connecteur reste allumé)."""
    _appel("/appareil/revoquer", True)
    FICHIER.unlink(missing_ok=True)
    _pg.regler(compte="")  # la fiche effacée quitte aussi le compte  # le connecteur ferme la liaison : la boucle se réinscrit à la reconnexion


_liaison: dict = {"ws": None, "boucle": None}  # la liaison ouverte, pour pouvoir la fermer d'ici


def _fermer_liaison() -> None:
    """Coupe la liaison tout de suite : sans ça, elle ne s'arrêtait qu'au message suivant (un réglage sans effet visible)."""
    ws, boucle = _liaison["ws"], _liaison["boucle"]
    if ws is not None and boucle is not None and boucle.is_running():
        asyncio.run_coroutine_threadsafe(ws.close(), boucle)


def _couper_partage() -> None:
    from windows_mcp.pocketgeist import partage

    partage.arreter()


def changer_adresse(v: str) -> None:
    """Un autre connecteur (vide : celui de Pocketgeist) : la liaison repart à la nouvelle adresse, avec son identifiant à lui."""
    if v == str(_pg.R.get("connecteur_adresse") or ""):
        return
    _pg.regler(connecteur_adresse=v, compte="", compte_nom="")  # le compte de l'ancien connecteur ne vaut rien ici
    _couper_partage()   # l'écran restait joignable par l'ancien (audit du 28/12/2026)
    _comptes.update(n=None, a=0.0)
    _fermer_liaison()


def regler(actif_: bool) -> None:
    _pg.regler(connecteur_actif=bool(actif_))
    if actif_:
        demarrer()
    else:
        _arret.set()
        _fermer_liaison()


def demarrer() -> None:
    global _fil
    if not actif():
        return
    _arret.clear()  # avant le test : éteindre puis rallumer vite laissait le fil s'arrêter tout seul
    if _fil and _fil.is_alive():
        return
    _fil = threading.Thread(target=lambda: asyncio.run(_boucle()), name="pocketgeist-connecteur", daemon=True)
    _fil.start()


# ---- la connexion ----------------------------------------------------------------------------------------------
async def _boucle() -> None:
    import websockets

    attente = 2
    while actif() and not _arret.is_set():
        try:
            inscrire()
            i, ici = _identite(), adresse()
            url = ici.replace("https://", "wss://") + "/appareil/ws"
            async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {i['id']}:{i['secret']}"},
                                          user_agent_header=NAVIGATEUR, ping_interval=None, max_size=20 * 1024 * 1024) as ws:
                _liaison.update(ws=ws, boucle=asyncio.get_running_loop())
                if _arret.is_set() or not actif() or adresse() != ici:   # changé pendant la connexion : pas de liaison
                    _liaison["ws"] = None
                    continue
                etat.update(connecte=True, erreur="", depuis=time.time())
                attente = 2
                vie = asyncio.create_task(_garder_en_vie(ws))
                dire = asyncio.create_task(_dire_travaux(ws))
                clients: dict = {}
                try:
                    async for message in ws:
                        if _arret.is_set() or not actif():
                            break
                        if message == "pong":
                            continue
                        asyncio.create_task(_traiter(ws, message, clients))
                finally:
                    _liaison["ws"] = None
                    vie.cancel()
                    dire.cancel()
                    from windows_mcp.pocketgeist import travaux

                    travaux.oublier_les_autres()
                    _verrous.pop(id(clients), None)
                    for c in clients.values():
                        try:
                            await c.__aexit__(None, None, None)
                        except Exception as e:
                            ignoree("connecteur._boucle", e)
        except Exception as exc:
            etat.update(erreur=str(exc)[:200])
            # fiche effacée sur le connecteur (410 à la connexion, 4401 en cours) : nouvelle inscription au tour suivant
            reponse = getattr(exc, "response", None)
            if getattr(reponse, "status_code", None) == 410 or getattr(getattr(exc, "rcvd", None), "code", None) == 4401:
                FICHIER.unlink(missing_ok=True)
        etat["connecte"] = False
        for _ in range(attente * 2):
            if _arret.is_set() or not actif():
                return
            await asyncio.sleep(0.5)
        attente = min(60, attente * 2)


def envoyer(message: dict) -> None:
    """Un message de ce PC au connecteur, sans réponse (depuis n'importe quel fil)."""
    ws, boucle = _liaison["ws"], _liaison["boucle"]
    if ws is not None and boucle is not None:
        asyncio.run_coroutine_threadsafe(ws.send(json.dumps(message)), boucle)


async def _dire_travaux(ws) -> None:
    """Ce que fait l'IA d'ici, pour les autres appareils du compte : dit en arrivant (même rien), puis quand cela change
    (toutes les 2 s au plus, 5 s pour une simple phrase), et rappelé toutes les 2 min."""
    from windows_mcp.pocketgeist import travaux

    dit, a = None, 0.0
    while True:
        try:
            l = travaux.pour_les_autres()
            age = time.monotonic() - a
            presse = dit is None or [(x["cle"], x["etat"]) for x in l] != [(x["cle"], x["etat"]) for x in dit]
            if _pg.R.get("compte") and (l != dit and (presse or age >= 5) or l and age > 120):
                await ws.send(json.dumps({"travaux": l}))
                dit, a = l, time.monotonic()
        except Exception as e:
            ignoree("connecteur._dire_travaux", e)
        await asyncio.sleep(2)


async def _garder_en_vie(ws) -> None:
    while True:
        await asyncio.sleep(30)
        await ws.send("ping")


async def _client(clients: dict, seance: str, ia: str):
    """Un client MCP local par conversation de l'appli Claude (une seule IA pilote à la fois, comme ailleurs)."""
    cle = seance or "?"
    # une conversation à la fois ici : deux demandes ensemble ouvraient deux clients, dont un jamais fermé
    async with _verrous.setdefault(id(clients), asyncio.Lock()):
        return await _client_de(clients, cle, ia)


_verrous: dict[int, asyncio.Lock] = {}
CLIENTS_MAX = 20   # conversations gardées ouvertes ; la plus ancienne se ferme


async def _client_de(clients: dict, cle: str, ia: str):
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport
    from mcp.types import Implementation

    if cle in clients:
        clients[cle] = clients.pop(cle)   # la plus récente à la fin
    else:
        while len(clients) >= CLIENTS_MAX:
            vieux = clients.pop(next(iter(clients)))
            try:
                await vieux.__aexit__(None, None, None)
            except Exception as e:
                ignoree("connecteur._client", e)
        try:
            c = Client(StreamableHttpTransport(MCP_LOCAL, headers={"x-pocketgeist-session": cle, **_jetons.entete()}),
                       client_info=Implementation(name=ia or "Claude", version="1.0"))
        except TypeError:
            c = Client(StreamableHttpTransport(MCP_LOCAL, headers={"x-pocketgeist-session": cle, **_jetons.entete()}))
        await c.__aenter__()
        clients[cle] = c
    return clients[cle]


def _contenu(res) -> list[dict]:
    sortie = []
    for c in getattr(res, "content", None) or []:
        genre = getattr(c, "type", "")
        if genre == "text":
            sortie.append({"type": "text", "text": c.text})
        elif genre == "image":
            sortie.append({"type": "image", "data": c.data, "mimeType": c.mimeType})
    return sortie or [{"type": "text", "text": "(rien)"}]


async def _traiter(ws, message: str, clients: dict) -> None:
    try:
        d = json.loads(message)
    except ValueError:
        return
    mid, methode, p = d.get("id"), d.get("method"), d.get("params") or {}
    if methode in ("autres/travaux", "autres/ordre"):  # les IA des autres appareils du compte : sans réponse attendue
        from windows_mcp.pocketgeist import travaux

        try:
            (travaux.recevoir if methode == "autres/travaux" else travaux.ordre_recu)(p)
        except Exception as e:
            ignoree("connecteur._traiter", e)
        return
    try:
        if methode == "mcp/outils":
            c = await _client(clients, "liste", "Claude")
            outils = [{"name": o.name, "description": o.description or "", "inputSchema": o.inputSchema}
                      for o in await c.list_tools() if o.name != "ControlStatus"]
            resultat = {"outils": outils}
        elif methode == "liaison/confirmer":  # un code de ce PC vient d'être tapé : la personne confirme ici (01/12/2026)
            import re as _re

            d = str(p.get("demande") or "")
            nom = (str(p.get("nom") or "") or "Claude")[:40].replace("|", " ")
            if _re.fullmatch(r"[A-Za-z0-9_-]{8,64}", d):
                from windows_mcp.pocketgeist import fenetre

                threading.Thread(target=fenetre.ouvrir, args=(f"approuver|{d}|{nom}",), daemon=True).start()
            resultat = {"ok": True}
        elif methode == "distant/etat":  # le navigateur cloud de la personne, que ce PC relaie
            from windows_mcp.pocketgeist import distant

            from windows_mcp.pocketgeist import moncloud

            resultat = {"relie": distant.relie(), "nom": "", "copies": moncloud.relie()}  # copies : joint les navigateurs en plus
        elif methode == "distant/appel":
            from windows_mcp.pocketgeist import distant

            resultat = await asyncio.to_thread(distant.appel_ia, str(p.get("action") or ""), p.get("donnees") or {},
                                              str(p.get("navigateur") or ""))
        elif methode == "mcp/appel":
            c = await _client(clients, str(p.get("seance") or ""), str(p.get("ia") or "Claude"))
            res = await c.call_tool(str(p.get("nom")), p.get("arguments") or {}, raise_on_error=False, timeout=280)
            resultat = {"content": _contenu(res), "isError": bool(getattr(res, "is_error", False))}
        else:
            resultat = {"status": "error", "error": f"inconnu : {methode}"}
    except Exception as exc:
        resultat = {"content": [{"type": "text", "text": f"Erreur : {exc}"}], "isError": True}
    try:
        await ws.send(json.dumps({"id": mid, "result": resultat}))
    except Exception as e:
        ignoree("connecteur._traiter", e)


def refuser(demande: str) -> None:
    """La personne a refusé la liaison : la page de connexion l'affiche et rien n'est relié."""
    try:
        _appel("/appareil/refuser", True, {"demande": demande})
    except Exception as e:
        ignoree("connecteur.refuser", e)


def approuver(demande: str) -> str:
    """Valide la demande ouverte dans la page de connexion (bouton « Ouvrir Pocketgeist pour autoriser ») : pas de
    code à taper. Active le connecteur s'il ne l'était pas."""
    inscrire()
    try:
        r = _appel("/appareil/approuver", True, {"demande": demande})
    except urllib.error.HTTPError as e:
        if e.code == 410:
            raise RuntimeError("demande expirée : rouvre la page de connexion dans l'appli Claude") from None
        raise
    regler(True)
    return str(r.get("nom") or "")
