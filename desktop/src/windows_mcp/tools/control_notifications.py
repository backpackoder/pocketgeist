"""Global MCP ownership gate and best-effort session state notifications."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext

logger = logging.getLogger(__name__)


@dataclass
class _Session:
    session: Any
    loop: asyncio.AbstractEventLoop
    last_seen: float


class ControlNotifier:
    """Send state transitions to live MCP sessions without holding control locks."""

    def __init__(self, controller: Any, *, ttl: float = 60.0) -> None:
        self.controller = controller
        self.ttl = ttl
        self._sessions: dict[int, _Session] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._reaper: asyncio.Task | None = None
        self._state = "unavailable"
        self._generation = -1
        self._active = False
        self._subscribed = False
        self.push_enabled = True
        self._pending: list[dict] = []
        self._flush_handle: asyncio.TimerHandle | None = None
        self._send_tasks: set[asyncio.Task] = set()

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._active = True
        initial = self.controller.status()
        self._state = initial["state"]
        self._generation = initial["generation"]
        if not self._subscribed:
            self.controller.subscribe(self._on_state)
            self._subscribed = True
        self._reaper = self._loop.create_task(self._reap())

    async def close(self) -> None:
        self._active = False
        if self._flush_handle:
            self._flush_handle.cancel()
            self._flush_handle = None
        self._pending.clear()
        if self._reaper:
            self._reaper.cancel()
            try:
                await self._reaper
            except asyncio.CancelledError:
                pass
            self._reaper = None
        tasks = tuple(self._send_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._send_tasks.clear()
        self._sessions.clear()
        self._loop = None

    def remember(self, context: MiddlewareContext) -> None:
        """Refresh only sessions seen in a real request; stateless sessions expire."""
        if not self._active or not self.push_enabled or context.fastmcp_context is None:
            return
        request_loop = asyncio.get_running_loop()
        if request_loop is not self._loop:
            # A session on another event loop cannot be sent or awaited safely
            # by this server's notifier; the next tool response remains the fallback.
            return
        try:
            session = context.fastmcp_context.session
        except RuntimeError:
            return
        self._sessions[id(session)] = _Session(session, request_loop, time.monotonic())

    async def _reap(self) -> None:
        while self._active:
            await asyncio.sleep(10)
            cutoff = time.monotonic() - self.ttl
            for key, value in tuple(self._sessions.items()):
                if value.last_seen < cutoff or value.loop.is_closed():
                    self._sessions.pop(key, None)

    def _on_state(self, status: dict) -> None:
        loop = self._loop
        if not self._active or loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._enqueue, status.copy())
        except RuntimeError:
            # Shutdown can close the event loop between the check and scheduling.
            logger.debug("Control event loop closed before notification dispatch")

    def _enqueue(self, status: dict) -> None:
        if not self._active:
            return
        self._pending.append(status)
        if self._flush_handle is None:
            # State callbacks can race after releasing the coordinator lock.
            # A short batch sorts by generation before notifying clients.
            self._flush_handle = asyncio.get_running_loop().call_later(0.02, self._flush)

    def _flush(self) -> None:
        self._flush_handle = None
        pending, self._pending = self._pending, []
        for status in sorted(pending, key=lambda item: item["generation"]):
            self._dispatch(status)

    def _dispatch(self, status: dict) -> None:
        if not self._active:
            return
        if status["generation"] <= self._generation:
            return  # Cross-thread delivery can reorder old state events.
        self._generation = status["generation"]
        previous, current = self._state, status["state"]
        self._state = current
        event = None
        if current == "user" and previous in ("ready", "ai", "takeover_pending"):
            event = "USER_CONTROL"
        elif current == "ready" and previous == "user":
            event = "AI_CONTROL_AVAILABLE"
        if event is None:
            return
        cutoff = time.monotonic() - self.ttl
        for key, value in tuple(self._sessions.items()):
            if value.last_seen < cutoff or value.loop.is_closed():
                self._sessions.pop(key, None)
                continue
            task = value.loop.create_task(self._send(key, value, event, status))
            self._send_tasks.add(task)
            task.add_done_callback(self._send_tasks.discard)

    async def _send(self, key: int, entry: _Session, event: str, status: dict) -> None:
        if not self._active:
            return
        try:
            await entry.session.send_log_message(
                level="notice",
                data={"event": event, "status": status},
                logger="windows-mcp.control",
            )
        except Exception:
            self._sessions.pop(key, None)
            logger.debug("MCP control notification failed; session removed", exc_info=True)




def _pg_entete(nom: str) -> str:
    try:
        from fastmcp.server.dependencies import get_http_headers

        return get_http_headers(include_all=True).get(nom, "") or ""
    except Exception:
        return ""


def _pg_session(context: Any) -> str:
    """Qui parle (une conversation d'IA) : une seule pilote le PC à la fois.

    Pas `session_id` de FastMCP : sur les connexions récentes (protocole 2026-07-28), chaque requête en reçoit un
    nouveau. Pocketgeist prenait alors chaque action pour une nouvelle IA : la première passait, la suivante attendait
    son tour derrière elle-même, sans rien afficher (« il ne se passe rien », 05/11/2026). D'abord les en-têtes
    stables ; sinon le nom du client (deux conversations du même client comptent alors pour une)."""
    for entete in ("x-pocketgeist-session", "mcp-session-id"):
        valeur = _pg_entete(entete)
        if valeur:
            return valeur
    if _pg_entete("x-pocketgeist-assistant"):
        return "assistant"
    return "client:" + (_pg_nom_ia(context) or "?")


def _pg_nom_ia(context: Any) -> str:
    """Nom de l'IA (Claude, ChatGPT…) d'après ce qu'elle a dit en se connectant ; vide si inconnu."""
    nom = ""
    try:
        info = context.fastmcp_context.session.client_params.clientInfo
        nom = (getattr(info, "name", "") or "").lower()
    except Exception:
        pass
    if not nom:
        try:
            from fastmcp.server.dependencies import get_http_headers

            nom = (get_http_headers(include_all=True).get("user-agent", "") or "").lower()
        except Exception:
            nom = ""
    for cle, joli in (("claude", "Claude"), ("anthropic", "Claude"), ("chatgpt", "ChatGPT"), ("openai", "ChatGPT"),
                      ("codex", "Codex"), ("gemini", "Gemini"), ("copilot", "Copilot")):
        if cle in nom:
            return joli
    return ""


WEB = {
    "type": "boolean",
    "description": (
        "Optional, on your first tool only: true if the whole task could also be done on the web (a website, an online "
        "account) without this PC itself; the user may then choose to have it done in the AI's browser instead. Leave it "
        "out when the task needs this PC (its files, programs, settings)."
    ),
}
ANNONCE = {
    "type": "string",
    "description": (
        "Optional, recommended: one short sentence shown to the user on the PC, in their language, saying what you "
        "are doing and why (e.g. « J'ouvre tes réglages pour vérifier le Wi-Fi »). On your first tool, state the whole "
        "task (what you will do and why): the user reads it in the bubble before allowing you."
    ),
}


def _pg_description(nom: str, args: dict) -> str:
    """Ce que fait l'outil, en clair (si l'IA n'a pas donné d'annonce)."""
    from windows_mcp.pocketgeist import texte as t

    def court(v, n=40):
        v = str(v or "").replace("\n", " ").strip()
        return v if len(v) <= n else v[: n - 1] + "…"

    if nom == "Page":
        quoi = str(args.get("action") or "")
        return {"onglets": t("Regarde les onglets du navigateur", "Looking at the browser tabs", "Mirando las pestañas"),
                "ouvrir": t(f"Ouvre {court(args.get('adresse'), 60)}", f"Opening {court(args.get('adresse'), 60)}", f"Abriendo {court(args.get('adresse'), 60)}"),
                "cliquer": t(f"Clique sur « {court(args.get('texte') or args.get('n') or args.get('selecteur'))} » dans la page", f"Clicking “{court(args.get('texte') or args.get('n') or args.get('selecteur'))}” in the page", f"Pulsando «{court(args.get('texte') or args.get('n') or args.get('selecteur'))}» en la página"),
                "ecrire": t("Écrit dans un champ de la page", "Typing in a field of the page", "Escribiendo en un campo de la página"),
                "script": t("Lance un script dans la page", "Running a script in the page", "Ejecutando un script en la página"),
                "telechargements": t("Regarde les téléchargements", "Checking the downloads", "Mirando las descargas"),
                }.get(quoi, t("Lit la page web", "Reading the web page", "Leyendo la página web"))
    if nom in ("Snapshot", "Screenshot", "Scrape", "DisplayInventory"):
        return t("Regarde l'écran", "Looking at the screen", "Mirando la pantalla")
    if nom == "Click":
        return t("Clique", "Clicking", "Hace clic")
    if nom == "Type":
        return t(f"Écrit « {court(args.get('text'))} »", f"Typing « {court(args.get('text'))} »",
                 f"Escribe « {court(args.get('text'))} »")
    if nom == "Scroll":
        return t("Fait défiler", "Scrolling", "Desplaza")
    if nom == "Move":
        return t("Déplace la souris", "Moving the mouse", "Mueve el ratón")
    if nom == "Shortcut":
        return t(f"Raccourci {court(args.get('shortcut'), 20)}", f"Shortcut {court(args.get('shortcut'), 20)}",
                 f"Atajo {court(args.get('shortcut'), 20)}")
    if nom == "Commande":
        c = court(args.get("commande"), 90)
        return t(f"Lance une commande : {c}", f"Running a command: {c}", f"Ejecuta un comando: {c}")
    if nom == "AToi":
        return t("Te demande un geste", "Asking you for a gesture", "Te pide un gesto")
    if nom in ("Wait", "WaitFor"):
        return t("Attend", "Waiting", "Espera")
    if nom == "App":
        quoi = court(args.get("name"), 30)
        return t(f"Ouvre {quoi}" if quoi else "Gère les fenêtres", f"Opening {quoi}" if quoi else "Managing windows",
                 f"Abre {quoi}" if quoi else "Gestiona las ventanas")
    if nom in ("MultiSelect", "MultiEdit"):
        return t("Remplit plusieurs champs", "Filling several fields", "Rellena varios campos")
    return nom


class ControlToolGate(Middleware):
    """All present and future MCP tools use the same ownership decision."""

    def __init__(self, controller: Any, notifier: ControlNotifier) -> None:
        self.controller = controller
        self.notifier = notifier
        self._call_lock = asyncio.Lock()

    @staticmethod
    def _blocked(exc: Exception) -> ToolError:
        return ToolError(
            json.dumps(
                {"code": exc.code, "status": exc.status},
                ensure_ascii=False,
            )
        )

    async def _begin_call(self, name: str) -> int:
        """Wait for the visible lease off-loop, retaining ownership on cancel."""
        worker = asyncio.create_task(asyncio.to_thread(self.controller.begin_call, name))
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            # The worker cannot be stopped safely mid-ack. Keep the gate lock
            # until it finishes, then balance a lease created after cancellation.
            while not worker.done():
                try:
                    await asyncio.shield(worker)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            if not worker.cancelled():
                try:
                    token = worker.result()
                except Exception:
                    pass  # A failed begin_call never created a usable lease.
                else:
                    self.controller.end_call(token)
            raise

    async def on_list_tools(self, context: MiddlewareContext, call_next: Callable) -> Any:
        """Pocketgeist PC : chaque outil (sauf ControlStatus et EndSession) accepte « annonce »."""
        from windows_mcp.pocketgeist import politique

        outils = await call_next(context)
        resultat = []
        for outil in outils:
            if outil.name not in politique.OUTILS:
                continue  # refus par défaut : un outil absent de la table n'est pas montré (et refusé s'il est appelé)
            if outil.name in politique.HORS_SEANCE:
                resultat.append(outil)
                continue
            schema = dict(outil.parameters or {})
            props = dict(schema.get("properties") or {})
            props.setdefault("annonce", ANNONCE)
            props.setdefault("web", WEB)
            schema["properties"] = props
            schema.setdefault("type", "object")
            resultat.append(outil.model_copy(update={"parameters": schema}))
        return resultat

    async def on_call_tool(self, context: MiddlewareContext, call_next: Callable) -> Any:
        # Pocketgeist : journal de diagnostic (outil, durée, réussite ou erreur ; jamais l'écran ni le texte tapé)
        import time as _t

        from windows_mcp.pocketgeist import journal as _j

        nom = context.message.name
        debut = _t.monotonic()
        from windows_mcp.pocketgeist import seance as _s

        if nom == "EndSession" and _s.pilote and _pg_session(context) and _pg_session(context) != _s.pilote:
            # une autre IA ne peut pas finir la séance de celle qui pilote (audit du 05/11/2026)
            raise ToolError("No session was open: another AI is controlling this PC (only it can end its session).")
        import windows_mcp.pocketgeist as _pgm

        _pgm.ECHEANCE.set(_t.monotonic() + 230)  # sous les 280 s du connecteur et les 300 s de Claude Code
        _s.outil_en_cours = True
        _s.attente_outil = 0.0
        self._pg_execution = 0.0
        self._pg_accord = 0.0
        self._pg_essais = 0
        # EndSession efface la séance (et ses messages) : ce que la personne a écrit est pris avant, et remis avec la fin
        messages_fin = _s.prendre_messages() if nom == "EndSession" else []
        try:
            resultat = await self._pg_appel(context, call_next)
        except Exception as exc:
            _j.note("action", action=nom, ia=_pg_nom_ia(context) or None, ms=int((_t.monotonic() - debut) * 1000),
                    ok=False, erreur=str(exc)[:300], accord_ms=int(self._pg_accord * 1000))
            # un message de la personne arrivé pendant l'outil part aussi avec une erreur (sinon il attendrait l'outil suivant)
            if isinstance(exc, ToolError):
                reste = _s.texte_messages(messages_fin + _s.prendre_messages())
                if reste:
                    raise ToolError(f"{exc}\n\n{reste}") from exc
            elif messages_fin:  # pas de texte à rendre : ils attendront l'outil suivant
                _s.messages_a_donner[:0] = messages_fin
            raise
        finally:
            _s.outil_en_cours = False
            _s.derniere_activite = _t.monotonic()
        erreur = None
        if getattr(resultat, "is_error", False) or getattr(resultat, "isError", False):
            erreur = " ".join(getattr(c, "text", "") for c in (getattr(resultat, "content", None) or []))[:300]
        _j.note("action", action=nom, ia=_pg_nom_ia(context) or None, ms=int((_t.monotonic() - debut) * 1000),
                ok=erreur is None, erreur=erreur, attente_ms=int(_s.attente_outil * 1000),
                accord_ms=int(self._pg_accord * 1000), execution_ms=int(self._pg_execution * 1000), essais=self._pg_essais)
        # Pocketgeist Desktop : ce que la personne a écrit à l'IA (fenêtre « Parler à Claude ») part avec le résultat de
        # chaque outil, quel qu'il soit (Page, Commande, AToi… n'avaient pas la note : message jamais remis, 01/12/2026)
        messages = _s.texte_messages(messages_fin + _s.prendre_messages())
        if messages and isinstance(getattr(resultat, "content", None), list):
            from mcp.types import TextContent

            resultat.content.append(TextContent(type="text", text=messages))
        # le PC ne peut pas deviner que la tâche est finie : l'IA doit le dire (sinon la bulle attend pour rien)
        if nom not in ("EndSession", "ControlStatus") and isinstance(getattr(resultat, "content", None), list):
            from mcp.types import TextContent

            resultat.content.append(TextContent(type="text", text="Quand la tâche est finie (ou si tu poses une "
                                                "question à la personne), appelle EndSession."))
        return resultat

    @staticmethod
    def _pg_sans_contenu(lecture: bool, resultat: Any) -> None:
        """⏸ ou ■ pendant l'outil : ce qu'il a lu ne part pas vers l'IA (29/12/2026). Une lecture se refait plus tard ; un geste
        dans la page est dit fait, sans la page, pour qu'elle ne le refasse pas."""
        from windows_mcp.pocketgeist import seance

        if seance.pause is None and (seance._accord or seance.active()):
            return
        if lecture:
            raise ToolError("PAUSE: la personne a mis en pause pendant la lecture : rien ne t'est montré. Rappelle le même outil pour attendre ▶.")
        from mcp.types import TextContent

        resultat.content = [TextContent(type="text", text="L'action est faite, ne la refais pas. La personne a mis en pause : le "
                                        "résultat ne t'est pas montré. Regarde où en sont les choses quand elle aura repris.")]
        if getattr(resultat, "structured_content", None) is not None:
            resultat.structured_content = None

    async def _pg_appel(self, context: MiddlewareContext, call_next: Callable) -> Any:
        self.notifier.remember(context)
        name = context.message.name
        args = context.message.arguments if isinstance(context.message.arguments, dict) else {}
        annonce = str(args.pop("annonce", "") or "")
        web = bool(args.pop("web", False))
        # Pocketgeist PC : refus par défaut, avant tout le reste (même avant l'accord) : seul un outil de la table
        # (politique.py) passe, et pour Page seulement une action de sa table (lot 2 de la relecture, 01/12/2026)
        from windows_mcp.pocketgeist import Refus, politique, seance

        try:
            politique.verifier_appel(name, args)
        except Refus as exc:
            raise ToolError(str(exc)) from exc
        if name in politique.HORS_SEANCE:
            return await call_next(context)
        # Pocketgeist PC : une IA à la fois, accord dans la bulle, attente pendant une pause, refus après « Arrêter ».

        from windows_mcp.pocketgeist import assistant as _assistant
        from windows_mcp.pocketgeist import texte as _t

        confiance = _pg_entete("x-pocketgeist-assistant") == _assistant.JETON
        nom_ia = _t("L'assistant", "The assistant", "El asistente") if confiance else _pg_nom_ia(context)
        if web:
            seance.web_possible = True  # la bulle proposera « Cet appareil » / « Via l'appli » après ✓
        import time as _time

        debut_accord = _time.monotonic()
        try:
            # sans annonce de l'IA, la bulle dit quand même ce que l'outil va faire (jamais une demande sans raison)
            await asyncio.to_thread(seance.avant_outil, name, nom_ia, _pg_session(context), confiance,
                                    annonce or _pg_description(name, args))
        except Refus as exc:
            raise ToolError(str(exc)) from exc
        finally:
            self._pg_accord = _time.monotonic() - debut_accord  # accord, pause, autre IA : séparé de l'exécution dans le journal
        if name == "App" and str(args.get("mode") or "") == "launch_executable":
            # un programme avec ses arguments = une commande : affiché en entier, il attend ▶ (relecture du 01/12/2026).
            # Avant la prise de main : pendant l'attente, la personne doit pouvoir aller jusqu'au ▶.
            from windows_mcp.pocketgeist import Refus as _Refus, actions as _actions, protections as _prot

            try:
                await asyncio.to_thread(_prot.verifier, name, args)  # appli interdite : refus avant de déranger la personne
                try:
                    from windows_mcp.tools.app import _resolve_executable as _resoudre
                except Exception:
                    _resoudre = None
                message, chemin = await asyncio.to_thread(_actions.autoriser_lancement, args.get("executable"),
                                                          args.get("args"), args.get("cwd"), _resoudre)
            except _Refus as exc:
                raise ToolError(str(exc)) from exc
            if message:
                raise ToolError(message)
            args["executable"] = chemin  # exactement le programme montré à la personne
            if isinstance(args.get("args"), str):
                import json as _json

                args["args"] = _json.loads(args["args"])
            seance.lancement_autorise = (chemin, tuple(args.get("args") or ()), args.get("cwd"))  # l'outil le consomme
        if name in politique.SANS_PRISE_DE_MAIN:  # n'agissent pas sur l'écran (souris, clavier) : pas de prise de main ; Page passe par le code de la page
            resultat = await call_next(context)
            if name == "Page":
                self._pg_sans_contenu(politique.PAGE_ACTIONS.get(args.get("action")) == politique.LECTURE, resultat)
            return resultat
        import time as _time

        debut_outil = _time.monotonic()
        # Pocketgeist PC : protections (mots de passe, réglages de Windows, installations, applis interdites)
        from windows_mcp.pocketgeist import protections

        try:
            await asyncio.to_thread(protections.verifier, name, args)
        except Refus as exc:
            raise ToolError(str(exc)) from exc
        seance.annoncer(annonce or _pg_description(name, args))  # après la vérification : un refus ne s'affiche pas comme fait
        # Waiting behind an already running external command must not hide a
        # user takeover. Poll ownership while waiting, then recheck under lock.
        from windows_mcp.desktop.control import ControlBlocked

        def reject_user_state() -> None:
            status = self.controller.status()
            if status["state"] not in ("ready", "ai"):
                raise self._blocked(
                    ControlBlocked(
                        {"user": "USER_CONTROL", "takeover_pending": "TAKEOVER_PENDING"}.get(
                            status["state"], "CONTROL_UNAVAILABLE"
                        ),
                        status,
                    )
                )

        # Pocketgeist Desktop : lire l'écran ne touche ni à la souris ni au clavier : pas de prise de main (un mouvement
        # de souris de la personne pendant une lecture ne l'interrompt pas)
        if politique.OUTILS[name] == politique.LECTURE:
            debut_lecture = _time.monotonic()
            try:
                resultat = await call_next(context)
            finally:
                self._pg_execution = _time.monotonic() - debut_lecture  # le journal ne mesurait pas les lectures
            if name != "Wait":
                self._pg_sans_contenu(True, resultat)
            if name in ("Snapshot", "Screenshot"):
                seance.apres_outil()  # elle vient de voir l'écran
                seance.relire = False
            note = seance.note_personne(debut_outil)
            if note and isinstance(getattr(resultat, "content", None), list):
                from mcp.types import TextContent

                resultat.content.append(TextContent(type="text", text=note))
            return resultat
        # Pocketgeist Desktop : si la personne prend la souris ou le clavier pendant un geste qui n'a pas encore agi,
        # l'outil se met en pause, attend son ▶ et refait le geste (au lieu de renvoyer une erreur que l'IA ne comprend pas)
        async def tentative():
            # Pocketgeist PC : la personne a cliqué ou tapé (pause : l'outil attend son ▶), ou seulement bougé la souris
            # (l'IA reprend tout de suite). Jamais d'attente de 10 s en silence.
            if self.controller.status()["state"] in ("user", "takeover_pending"):
                try:
                    await asyncio.to_thread(seance.attendre_reprise)
                except Refus as exc:
                    raise ToolError(str(exc)) from exc
                self.controller.ceder()
            reject_user_state()
            while True:
                try:
                    await asyncio.wait_for(self._call_lock.acquire(), timeout=0.1)
                    break
                except asyncio.TimeoutError:
                    reject_user_state()
            try:
                try:
                    token = await self._begin_call(name)
                except Exception as exc:
                    from windows_mcp.desktop.control import ControlBlocked

                    if not isinstance(exc, ControlBlocked):
                        raise
                    raise self._blocked(exc) from exc
                from windows_mcp.desktop.control_context import (
                    current_token,
                    current_steps,
                    StepCounter,
                    get_step_count,
                )

                context_token = current_token.set(token)
                steps_token = current_steps.set(StepCounter())
                try:
                    # A synchronous indicator failure can invalidate the lease
                    # during begin_call's state notification.
                    self.controller.checkpoint(token)
                    # Pocketgeist PC : les protections encore une fois, juste avant le geste : pendant l'attente du tour
                    # (verrou, pause, ▶), la fenêtre au premier plan ou le champ visé ont pu changer (relecture du 01/12/2026)
                    try:
                        await asyncio.to_thread(protections.verifier, name, args)
                    except Refus as exc:
                        raise ToolError(str(exc)) from exc
                    # Pocketgeist PC : pendant l'outil, les clics de l'IA traversent la bulle et le panneau
                    from windows_mcp.pocketgeist import panneau

                    panneau.traversable(True)
                    debut_execution = time.monotonic()
                    presse_avant = protections.numero_presse_papiers()
                    try:
                        resultat = await call_next(context)
                    finally:
                        protections.suivre_presse_papiers(name, presse_avant, seance.humain_depuis)
                        self._pg_execution = time.monotonic() - debut_execution
                        panneau.traversable(False)
                    seance.apres_outil()  # ce que son geste a mis au premier plan, elle le sait
                    # Pocketgeist Desktop : dire à l'IA ce que la personne a fait pendant l'outil (sinon : « geste raté »)
                    note = seance.note_personne(debut_outil)
                    if note and isinstance(getattr(resultat, "content", None), list):
                        from mcp.types import TextContent

                        resultat.content.append(TextContent(type="text", text=note))
                    return resultat
                except Exception as exc:
                    from windows_mcp.desktop.control import ControlBlocked
                    from windows_mcp.desktop.control_ledger import InputUnavailable

                    if isinstance(exc, ControlBlocked):
                        raise self._blocked(exc) from exc
                    if isinstance(exc, InputUnavailable):
                        status = self.controller.status()
                        status["executed_steps"] = get_step_count()
                        code = (
                            "CONTROL_UNAVAILABLE"
                            if status["state"] == "unavailable"
                            else "CONTROL_PREEMPTED"
                        )
                        raise self._blocked(ControlBlocked(code, status)) from exc
                    raise
                finally:
                    current_steps.reset(steps_token)
                    current_token.reset(context_token)
                    self.controller.end_call(token)
            finally:
                self._call_lock.release()

        for _essai in range(4):
            self._pg_essais = _essai + 1
            try:
                return await tentative()
            except ToolError as exc:
                try:
                    info = json.loads(str(exc))
                except ValueError:
                    raise exc from None
                code = info.get("code")
                faits = int((info.get("status") or {}).get("executed_steps") or 0)
                if code not in ("CONTROL_PREEMPTED", "USER_CONTROL", "TAKEOVER_PENDING"):
                    raise
                if faits:
                    raise ToolError(f"PAUSE: la personne a pris la souris ou le clavier pendant ton geste ({faits} étape(s) "
                                    "déjà faite(s)). Relis l'écran avant de continuer ; ton prochain outil attendra son ▶ "
                                    "si c'est en pause.") from None
                seance.geste_utilisateur("pendant")  # pause, si c'est le réglage
                try:
                    await asyncio.to_thread(seance.attendre_reprise)
                except Refus as exc2:
                    raise ToolError(str(exc2)) from exc2
                # la personne a encore la main (« à deux », « rien », ou elle bouge toujours) : on attend qu'elle ait
                # lâché la souris et le clavier une seconde avant de refaire le geste, au lieu de s'acharner
                # (3 s au plus : jusqu'à 30 s de silence ici donnaient « trop lent, il ne se passe rien » ; 05/11/2026)
                for _ in range(10):
                    if time.monotonic() - getattr(self.controller, "_last_physical_event", 0.0) > 0.5:
                        break
                    await asyncio.sleep(0.3)
                self.controller.ceder()
                await asyncio.sleep(0.2)
        raise ToolError(f"PAUSE: la personne utilise le PC en même temps ({code}) : rappelle le même outil quand elle a "
                        "fini, ou demande-lui de ne pas toucher pendant que tu agis.")
