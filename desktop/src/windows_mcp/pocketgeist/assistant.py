"""Pocketgeist Desktop : l'assistant intégré (comme sur le téléphone).

La personne écrit un ordre dans la fenêtre (page Assistant) ; l'assistant le fait sur ce PC avec les outils de
Pocketgeist Desktop (les mêmes que les IA branchées de l'extérieur : bulle, texte, pause, protections, AToi), en
cherchant le moyen le plus efficace (principe : résoudre le problème, pas imiter un humain).
- Moteur : clé d'API Claude de la personne (facturée à l'usage par Anthropic). La clé est chiffrée par Windows
  (DPAPI, liée au compte Windows) dans %USERPROFILE%\\.windows-mcp\\assistant-cle.bin ; elle ne quitte le PC que vers
  l'API d'Anthropic. Ou **« Mon serveur »** : le relais Pocketgeist (pocketgeist_relais.py, sur son ordinateur ou
  serveur) fait la tâche avec son IA en ligne de commande (Claude Code et son abonnement, sans clé d'API) ; adresse
  dans les réglages, jeton facultatif chiffré par Windows (assistant-serveur-jeton.bin).
- Sessions : chaque session garde son contexte (les ordres et réponses d'avant) ; « Nouvelle session » repart de
  zéro ; historique dans %USERPROFILE%\\.windows-mcp\\assistant-sessions.json.
- C'est la personne qui donne l'ordre : pas de demande d'accord dans la bulle (comme sur le téléphone).
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import secrets
import threading
import time
import uuid
from ctypes import wintypes

from windows_mcp import pocketgeist as _pg

FICHIER_CLE = _pg.DOSSIER / "assistant-cle.bin"
FICHIER_SESSIONS = _pg.DOSSIER / "assistant-sessions.json"
FICHIER_JETON_SERVEUR = _pg.DOSSIER / "assistant-serveur-jeton.bin"
JETON = secrets.token_urlsafe(24)  # en-tête X-Pocketgeist-Assistant : ces outils viennent de l'assistant
MODELES = {"claude-opus-5-5": "Claude Opus 5.5", "claude-sonnet-5-5": "Claude Sonnet 5.5",
           "claude-haiku-5-5": "Claude Haiku 5.5"}
MODELE_DEFAUT = "claude-sonnet-5-5"  # bon et peu coûteux pour piloter le PC ; Opus au choix dans les réglages
ETAPES_MAX = 40

_verrou = threading.Lock()
_en_cours = False
_arret = threading.Event()
_statut = ""
_courante: str | None = None


# ---- la clé (DPAPI) ----------------------------------------------------------------------------------------------
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(donnees: bytes, chiffrer: bool) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    tampon = ctypes.create_string_buffer(donnees, len(donnees))
    entree = _BLOB(len(donnees), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
    sortie = _BLOB()
    f = crypt32.CryptProtectData if chiffrer else crypt32.CryptUnprotectData
    if not f(ctypes.byref(entree), None, None, None, None, 0x1, ctypes.byref(sortie)):  # UI_FORBIDDEN
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData)
    finally:
        kernel32.LocalFree(sortie.pbData)


def enregistrer_cle(cle: str) -> None:
    cle = (cle or "").strip()
    if not cle:
        return
    _pg.DOSSIER.mkdir(exist_ok=True)
    FICHIER_CLE.write_bytes(_dpapi(cle.encode(), True))


def _cle() -> str:
    try:
        return _dpapi(FICHIER_CLE.read_bytes(), False).decode()
    except Exception:
        return ""


def moteur() -> str:
    return "serveur" if _pg.R.get("assistant_moteur") == "serveur" else "cle"


def configure() -> bool:
    if moteur() == "serveur":
        return bool(str(_pg.R.get("assistant_serveur") or "").startswith(("http://", "https://")))
    return FICHIER_CLE.exists()


def _jeton_serveur() -> str:
    try:
        return _dpapi(FICHIER_JETON_SERVEUR.read_bytes(), False).decode()
    except Exception:
        return ""


def nom_ia() -> str:
    """Le nom de l'IA connectée, donné par la connexion (jamais un choix de la personne) : une clé de Claude, ou ce que
    dit le relais (GET /etat, « ia » ; un relais plus ancien ne le dit pas)."""
    return "Claude" if moteur() == "cle" else str(_pg.R.get("assistant_nom") or "")


def _serveur(chemin: str, donnees: dict | None, delai: float, methode: str = "POST") -> dict:
    import urllib.request

    url = str(_pg.R.get("assistant_serveur") or "").rstrip("/") + chemin
    entetes = {"Content-Type": "application/json"}
    j = _jeton_serveur()
    if j:
        entetes["Authorization"] = "Bearer " + j
    req = urllib.request.Request(url, data=json.dumps(donnees or {}).encode() if methode == "POST" else None,
                                 headers=entetes, method=methode)
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read() or b"{}")


# ---- sessions ----------------------------------------------------------------------------------------------------
def _sessions() -> list[dict]:
    try:
        return json.loads(FICHIER_SESSIONS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _ecrire(sessions: list[dict]) -> None:
    try:
        FICHIER_SESSIONS.write_text(json.dumps(sessions[-100:], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _session(sessions: list[dict], sid: str | None) -> dict | None:
    return next((x for x in sessions if x["id"] == sid), None)


def etat() -> dict:
    sessions = _sessions()
    cour = _session(sessions, _courante)
    return {
        "configure": configure(), "nom": nom_ia(), "moteur": moteur(), "serveur": _pg.R.get("assistant_serveur") or "", "modele": _pg.R.get("assistant_modele") or MODELE_DEFAUT,
        "modeles": MODELES, "en_cours": _en_cours, "statut": _statut,
        "session": cour, "sessions": [{"id": x["id"], "titre": x.get("titre", ""), "cree": x.get("cree", 0),
                                        "n": len(x.get("messages", []))} for x in reversed(sessions)],
    }


def commande(d: dict) -> dict:
    global _courante
    quoi = d.get("quoi")
    if quoi == "cle":
        cle = str(d.get("cle", "")).strip()
        if not cle.startswith("sk-ant-"):  # le début d'une clé dit de quel service elle vient ; ici, seulement Claude
            return {"erreur": "cle_inconnue"}
        enregistrer_cle(cle)
        _pg.regler(assistant_moteur="cle")
    elif quoi == "oublier_cle":
        FICHIER_CLE.unlink(missing_ok=True)
    elif quoi == "serveur":
        url = str(d.get("url", "")).strip()
        if url and not url.startswith(("http://", "https://")):
            url = "http://" + url
        if not url:
            return {"erreur": "serveur"}
        avant = {k: _pg.R.get(k) or "" for k in ("assistant_moteur", "assistant_serveur", "assistant_nom")}
        _pg.regler(assistant_moteur="serveur", assistant_serveur=url)
        if str(d.get("jeton", "")).strip():
            FICHIER_JETON_SERVEUR.write_bytes(_dpapi(str(d["jeton"]).strip().encode(), True))
        try:  # le relais répond et dit quelle IA il fait tourner ; sinon rien ne change
            _pg.regler(assistant_nom=str(_serveur("/etat", None, 10, "GET").get("ia") or "")[:30])
        except Exception:
            _pg.regler(**avant)
            return {"erreur": "serveur"}
    elif quoi == "deconnecter":
        if not _en_cours:
            FICHIER_CLE.unlink(missing_ok=True)
            FICHIER_JETON_SERVEUR.unlink(missing_ok=True)
            _pg.regler(assistant_moteur="cle", assistant_serveur="", assistant_nom="")
    elif quoi == "moteur":
        _pg.regler(assistant_moteur="serveur" if d.get("moteur") == "serveur" else "cle")
    elif quoi == "nouvelle":
        if not _en_cours:
            _courante = None
    elif quoi == "ouvrir":
        if not _en_cours:
            _courante = str(d.get("id"))
    elif quoi == "supprimer":
        sessions = [x for x in _sessions() if x["id"] != d.get("id")]
        _ecrire(sessions)
        if _courante == d.get("id"):
            _courante = None
    elif quoi == "tout_effacer":
        _ecrire([])
        _courante = None
    elif quoi == "arreter":
        _arret.set()
        if moteur() == "serveur" and _en_cours:
            threading.Thread(target=lambda: _serveur("/arreter", {}, 10), daemon=True).start()
    elif quoi == "envoyer":
        return envoyer(str(d.get("texte", "")))
    return {"ok": True}


def envoyer(texte: str) -> dict:
    global _en_cours, _courante, _statut
    texte = texte.strip()
    if not texte:
        return {"erreur": "vide"}
    if not configure():
        return {"erreur": "cle"}
    with _verrou:
        if _en_cours:
            return {"erreur": "occupe"}
        _en_cours = True
    sessions = _sessions()
    cour = _session(sessions, _courante)
    if cour is None:
        cour = {"id": uuid.uuid4().hex[:12], "titre": texte[:60], "cree": time.time(), "messages": []}
        sessions.append(cour)
        _courante = cour["id"]
    cour["messages"].append({"role": "moi", "texte": texte, "quand": time.time()})
    _ecrire(sessions)
    _arret.clear()
    _statut = _pg.texte("Je regarde l'écran…", "Looking at the screen…", "Miro la pantalla…")
    threading.Thread(target=_executer, args=(cour["id"],), name="pocketgeist-assistant", daemon=True).start()
    return {"ok": True}


def _repondre(sid: str, texte: str) -> None:
    sessions = _sessions()
    cour = _session(sessions, sid)
    if cour is not None:
        cour["messages"].append({"role": "ia", "texte": texte, "quand": time.time()})
        _ecrire(sessions)


def _executer(sid: str) -> None:
    global _en_cours, _statut
    try:
        reponse = _par_serveur(sid) if moteur() == "serveur" else asyncio.run(_boucle(sid))
    except Exception as exc:
        reponse = _pg.texte(f"Je n'ai pas pu finir : {exc}", f"I could not finish: {exc}", f"No pude terminar: {exc}")
    _repondre(sid, reponse)
    _statut = ""
    _en_cours = False


def _par_serveur(sid: str) -> str:
    """« Mon serveur » : le relais fait la tâche (Claude Code et l'abonnement) ; la session continue la conversation."""
    global _statut
    sessions = _sessions()
    cour = _session(sessions, sid) or {"messages": []}
    but = cour["messages"][-1]["texte"] if cour["messages"] else ""
    _statut = _pg.texte("Mon serveur s'en occupe…", "My server is on it…", "Mi servidor se encarga…")
    try:
        r = _serveur("/tache", {"but": but, "session": cour.get("serveur_session", ""), "limite_minutes": 10}, 900)
    except Exception as exc:
        return _pg.texte(f"Mon serveur ne répond pas : {exc}", f"My server does not answer: {exc}",
                         f"Mi servidor no responde: {exc}")
    if r.get("session"):
        sessions = _sessions()
        c2 = _session(sessions, sid)
        if c2 is not None:
            c2["serveur_session"] = r["session"]
            _ecrire(sessions)
    return str(r.get("resultat") or r.get("erreur") or "✓")


SYSTEME = """Tu es l'assistant de Pocketgeist Desktop, sur le PC Windows de la personne. Elle te donne un ordre :
fais-le sur ce PC avec tes outils, puis réponds-lui en une ou deux phrases, dans sa langue.
- Pour chaque tâche, prends le moyen le plus efficace (le plus rapide et le plus sûr pour cette tâche, sans ordre
  imposé) : Commande, adresse directe, outil Page pour une page web, fonction groupée de l'appli, actions directes, ou la
  souris quand c'est le seul moyen (case « Je ne suis pas un robot », glisser-déposer).
- Lis l'écran en texte (Snapshot, use_vision=false) ; une capture seulement si le texte ne suffit pas.
- Remplis « annonce » à chaque outil : une phrase courte qui dit ce que tu fais (affichée sous la bulle).
- Un geste à la fois, et vérifie l'écran après un geste incertain.
- Ce que tu ne peux ou ne dois pas faire (mot de passe, fenêtre administrateur, appli ou réglage protégés) : outil
  AToi (geste + element), puis vérifie que c'est fait.
- PAUSE = la personne a la main : rappelle le même outil (3 fois au plus), sinon arrête-toi et dis-le.
- STOPPED ou REFUSED : arrête-toi tout de suite.
- N'achète rien, n'envoie aucun message ni paiement, ne supprime rien et ne change aucun réglage de sécurité sauf si
  l'ordre le demande clairement ; demande d'abord si c'est irréversible.
- À la fin, appelle EndSession."""


def _contexte(sid: str) -> list[dict]:
    """Les ordres et réponses d'avant dans cette session (le contexte), puis l'ordre actuel."""
    cour = _session(_sessions(), sid) or {"messages": []}
    msgs: list[dict] = []
    for m in cour["messages"][-20:]:
        role = "user" if m["role"] == "moi" else "assistant"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + m["texte"]
        else:
            msgs.append({"role": role, "content": m["texte"]})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def _resultat(res) -> tuple[list[dict], bool]:
    contenu: list[dict] = []
    for c in getattr(res, "content", None) or []:
        genre = getattr(c, "type", "")
        if genre == "text":
            contenu.append({"type": "text", "text": c.text[:30000]})
        elif genre == "image":
            contenu.append({"type": "image", "source": {"type": "base64", "media_type": c.mimeType, "data": c.data}})
    return contenu or [{"type": "text", "text": "(rien)"}], bool(getattr(res, "is_error", False))


async def _boucle(sid: str) -> str:
    global _statut
    import anthropic
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    client = anthropic.Anthropic(api_key=_cle())
    modele = _pg.R.get("assistant_modele") or MODELE_DEFAUT
    from windows_mcp.pocketgeist import jetons as _jetons

    transport = StreamableHttpTransport("http://127.0.0.1:8000/mcp", headers={"X-Pocketgeist-Assistant": JETON, **_jetons.entete()})
    async with Client(transport) as mcp:
        outils = [{"name": o.name, "description": (o.description or "")[:1500], "input_schema": o.inputSchema}
                  for o in await mcp.list_tools()]
        msgs = _contexte(sid)
        for _ in range(ETAPES_MAX):
            if _arret.is_set():
                await _fin(mcp)
                return _pg.texte("Arrêté.", "Stopped.", "Detenido.")
            rep = await asyncio.to_thread(client.messages.create, model=modele, max_tokens=4096, system=SYSTEME,
                                          tools=outils, messages=msgs, thinking={"type": "adaptive"})
            msgs.append({"role": "assistant", "content": rep.content})
            appels = [b for b in rep.content if b.type == "tool_use"]
            if rep.stop_reason != "tool_use" or not appels:
                await _fin(mcp)
                return "\n".join(b.text for b in rep.content if b.type == "text").strip() or "✓"
            resultats = []
            for b in appels:
                if _arret.is_set():
                    break
                _statut = (b.input or {}).get("annonce") or b.name
                try:
                    res = await mcp.call_tool(b.name, b.input or {}, raise_on_error=False, timeout=300)
                    contenu, erreur = _resultat(res)
                except Exception as exc:
                    contenu, erreur = [{"type": "text", "text": str(exc)[:2000]}], True
                resultats.append({"type": "tool_result", "tool_use_id": b.id, "content": contenu, "is_error": erreur})
            if len(resultats) < len(appels):  # arrêté au milieu : chaque appel doit avoir sa réponse
                faits = {r["tool_use_id"] for r in resultats}
                resultats += [{"type": "tool_result", "tool_use_id": b.id, "content": "STOPPED", "is_error": True}
                              for b in appels if b.id not in faits]
            msgs.append({"role": "user", "content": resultats})
        await _fin(mcp)
        return _pg.texte("Je me suis arrêté : trop d'étapes. Dis-moi si je continue.",
                         "I stopped: too many steps. Tell me if I should go on.",
                         "Me detuve: demasiados pasos. Dime si sigo.")


async def _fin(mcp) -> None:
    try:
        await mcp.call_tool("EndSession", {}, raise_on_error=False)
    except Exception:
        pass
