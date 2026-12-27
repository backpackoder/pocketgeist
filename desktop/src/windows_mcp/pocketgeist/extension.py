"""Pocketgeist Desktop : la liaison avec l'extension du navigateur (24/11/2026).

L'extension (dossier extension-chrome du dépôt, livrée dans %LOCALAPPDATA%\\Pocketgeist\\extension-chrome) se relie à
ws://127.0.0.1:8000/pocketgeist/extension. Seule elle est acceptée : l'en-tête Origin doit être celui de son identifiant
(une page web ne peut pas le falsifier). L'outil MCP « Page » passe ses demandes par ici.

Onglets de travail (01/12/2026) : l'extension reçoit l'état de la séance ({"seance": …}, à chaque changement) ; les
onglets où l'IA travaille par l'outil Page vont dans le groupe d'onglets « Pocketgeist » (dégroupés à la fin de la
séance, jamais fermés), et l'onglet où elle agit passe en mode spectateur (on regarde, on ne clique pas) tant que la
séance tourne sans pause. Son bouton « Reprendre la main » envoie {"evenement": "reprendre_main"} : pause, comme un geste
de la personne sur le PC (reprendre_la_main).
"""
from __future__ import annotations

import asyncio
import itertools
import json
import os
import shutil
import time
from pathlib import Path
from windows_mcp.pocketgeist.erreurs import ignoree

# identifiant fixe (clé publique dans manifest.json) ; la version publiée dans une boutique aura le sien, à ajouter ici
IDENTIFIANTS = {"gggjkhlfkgabieooifmbchckhngckdcc"}

_ws = None
_boucle: asyncio.AbstractEventLoop | None = None
_attente: dict[int, asyncio.Future] = {}
_numeros = itertools.count(1)
etat = {"reliee": False, "version": "", "navigateur": "", "depuis": 0.0}
dernier_onglet: int | None = None  # l'onglet de la dernière lecture (les numéros n valent pour lui)
page_de_travail: tuple[int, float] | None = None  # (onglet, heure) de la dernière action de l'IA sur une page web


def montrer_page_de_travail(depuis_s: float = 180) -> bool:
    """AToi juste après un travail sur une page web : la page passe devant la personne, onglet et fenêtre (30/11/2026 :
    « clique Authorize » sur une page restée cachée derrière une autre appli ; GitHub grise même ce bouton tant que la page
    n'est pas visible). Sans attendre la réponse : la demande de geste part tout de suite."""
    import time as _t

    p = page_de_travail
    if not p or _t.monotonic() - p[1] > depuis_s or _ws is None or _boucle is None:
        return False
    try:
        asyncio.run_coroutine_threadsafe(demander("onglet", _delai=10, onglet=p[0], montrer=True), _boucle)
        return True
    except Exception:
        return False


def dossier() -> Path:
    """Le dossier stable que la personne charge dans le navigateur (mode développeur) ; recopié à chaque démarrage."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Pocketgeist" / "extension-chrome"


def deployer_dossier() -> None:
    source = Path(__file__).with_name("extension_chrome")
    if not source.is_dir():
        return
    cible = dossier()
    try:
        cible.mkdir(parents=True, exist_ok=True)
        for f in source.iterdir():
            if f.is_file():
                shutil.copy2(f, cible / f.name)
    except OSError as e:
        ignoree("extension.deployer_dossier", e)


def _version_disque() -> str:
    try:
        return str(json.loads((dossier() / "manifest.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


def etat_seance() -> dict:
    """Ce que l'extension sait de la séance : groupe d'onglets et mode spectateur en dépendent. Une séance sur l'appareil
    distant ne concerne pas ce navigateur (inactive ici)."""
    import windows_mcp.pocketgeist as _pg

    s = _pg.seance
    return {"active": bool(s.active() and not s.distant), "pause": s.pause or "", "numero": s.numero,
            "langue": _pg.langue(), "qui": s.qui()}


def reprendre_la_main() -> bool:
    """« Reprendre la main » dans l'onglet spectateur : la même pause qu'un clic de la personne sur le PC (▶ pour que
    l'IA reprenne). Rien si aucune séance ne tourne ici ou si c'est déjà en pause."""
    import windows_mcp.pocketgeist as _pg
    from windows_mcp.pocketgeist import journal as _j

    s = _pg.seance
    if not s.active() or s.distant or s.pause is not None:
        return False
    s.gestes.append(("clic", time.monotonic()))
    s.humain_depuis = True  # l'IA relira la page avant d'y agir
    s.mettre_en_pause("utilisateur")
    _j.note("reprendre_main", ou="onglet")
    return True


async def _suivre_seance(websocket) -> None:
    """Envoie l'état de la séance à l'extension dès qu'il change (et une fois au début)."""
    avant = None
    while True:
        try:
            e = etat_seance()
            if e != avant:
                await websocket.send_text(json.dumps({"seance": e}))
                avant = e
        except Exception:
            return
        await asyncio.sleep(0.3)


def origine_permise(origine: str) -> bool:
    return any(origine == f"chrome-extension://{i}" for i in IDENTIFIANTS)


async def accueillir(websocket) -> None:
    """Route WebSocket : un seul navigateur relié à la fois. Un deuxième (autre profil, Edge) est refusé avec le code 4409
    tant que le premier répond : il ne lui vole pas la place (avant, ils se remplaçaient sans fin)."""
    global _ws, _boucle
    if not origine_permise(websocket.headers.get("origin", "")):
        await websocket.close(code=4403)
        return
    if _ws is not None:
        await websocket.accept()
        await websocket.close(code=4409)
        return
    await websocket.accept()
    _ws, _boucle = websocket, asyncio.get_running_loop()
    etat.update(reliee=True, depuis=time.time(), version="", navigateur="")
    garde = asyncio.create_task(_ping(websocket))
    suivi = asyncio.create_task(_suivre_seance(websocket))
    try:
        while True:
            message = await websocket.receive_text()
            try:
                d = json.loads(message)
                if not isinstance(d, dict):
                    continue
                if "bonjour" in d:
                    etat.update(version=str(d.get("bonjour"))[:20], navigateur=_navigateur(str(d.get("navigateur") or "")))
                    sur_disque = _version_disque()
                    if sur_disque and sur_disque != etat["version"] and time.time() - etat.get("recharge_a", 0) > 600:
                        etat["recharge_a"] = time.time()  # une fois par 10 min au plus (extension chargée d'ailleurs : pas de boucle)
                        # extension chargée depuis le dossier (mode développeur) : elle se recharge pour prendre la nouvelle
                        await websocket.send_text(json.dumps({"recharger": sur_disque}))
                    continue
                if d.get("evenement") == "reprendre_main":  # bouton de l'onglet spectateur (un vrai clic, vérifié là-bas)
                    await asyncio.to_thread(reprendre_la_main)
                    continue
                numero = int(d.get("id") or 0)
            except (ValueError, TypeError):
                continue
            f = _attente.pop(numero, None)
            if f is not None:
                f.get_loop().call_soon_threadsafe(lambda f=f, d=d: f.done() or f.set_result(d))
    except Exception as e:
        ignoree("extension.accueillir", e)
    finally:
        garde.cancel()
        suivi.cancel()
        if _ws is websocket:
            _ws = None
            etat.update(reliee=False)
            # les demandes en cours échouent tout de suite (avant : l'outil attendait tout son délai)
            for numero, f in list(_attente.items()):
                _attente.pop(numero, None)
                f.get_loop().call_soon_threadsafe(
                    lambda f=f: f.done() or f.set_exception(RuntimeError(
                        "EXTENSION_DECONNECTEE: le navigateur s'est fermé ou l'extension a été rechargée pendant la "
                        "demande ; vérifie l'état de la page avant de recommencer.")))


async def _ping(websocket) -> None:
    # garde le service de l'extension éveillé (Chrome l'endort après 30 s sans échange)
    while True:
        await asyncio.sleep(20)
        try:
            await websocket.send_text(json.dumps({"ping": int(time.time())}))
        except Exception:
            return


def _navigateur(ua: str) -> str:
    if "Edg/" in ua:
        return "Edge"
    if "Chrome/" in ua:
        return "Chrome"
    return ua[:40]


async def demander(action: str, _delai: float = 60, **params) -> dict | list:
    """Envoie une demande à l'extension et attend sa réponse ; lève RuntimeError avec un message pour l'IA."""
    ws, boucle = _ws, _boucle
    if ws is None or not etat.get("navigateur"):
        raise RuntimeError(
            "EXTENSION_ABSENTE: l'extension Pocketgeist Desktop n'est pas reliée (navigateur fermé, ou extension pas "
            "installée : chrome://extensions, dossier %LOCALAPPDATA%\\Pocketgeist\\extension-chrome). En attendant, "
            "utilise Snapshot use_dom=true.")
    numero = next(_numeros)
    f = asyncio.get_running_loop().create_future()
    _attente[numero] = f
    try:
        params.setdefault("etat_seance", etat_seance())  # groupe d'onglets et mode spectateur dès la première action
    except Exception as e:
        ignoree("extension.demander", e)
    envoi = json.dumps({"id": numero, "action": action, **params})
    try:
        if boucle is asyncio.get_running_loop():
            await ws.send_text(envoi)
        else:
            await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(ws.send_text(envoi), boucle))
        r = await asyncio.wait_for(f, timeout=_delai)
    except asyncio.TimeoutError:
        raise RuntimeError(f"L'extension n'a pas répondu en {int(_delai)} s ({action}).") from None
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"EXTENSION_DECONNECTEE: envoi impossible ({exc.__class__.__name__}).") from None
    finally:
        _attente.pop(numero, None)
    if not r.get("ok"):
        raise RuntimeError(str(r.get("erreur") or "erreur de l'extension"))
    return r.get("resultat")
