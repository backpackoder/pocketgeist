"""Read-only MCP control ownership status tool."""

from mcp.types import ToolAnnotations

from windows_mcp.desktop.control import get_controller


def register(mcp, *, get_desktop, get_analytics):
    @mcp.tool(
        name="ControlStatus",
        description="Get desktop control owner and remaining user idle wait in seconds.",
        annotations=ToolAnnotations(
            title="ControlStatus",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    def control_status_tool() -> dict:
        return get_controller().status()


    @mcp.tool(
        name="EndSession",
        description=(
            "Pocketgeist Desktop: call this when you have finished acting on this PC (task done, or you hand back to the "
            "user). The green end glow and « done » text tell the user you are finished; the next tool will ask for "
            "their permission again."
        ),
        annotations=ToolAnnotations(
            title="EndSession",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    def end_session_tool() -> str:
        from windows_mcp.pocketgeist import seance

        return "Session ended." if seance.terminer() else "No session was open."


    @mcp.tool(
        name="AToi",
        description=(
            "Pocketgeist Desktop: when the user must do a gesture you cannot or may not do yourself (type a password, "
            "answer an administrator window, act in a protected app or setting…). geste = what they must do, short "
            "and imperative, in their language (e.g. « tape ton mot de passe »); element = what to click, always give it "
            "when you can: its exact name (several allowed, separated by « | »), or its position « x,y » for an icon "
            "without a name (circled in orange). The control pauses and this tool waits until they "
            "press ▶ (up to 4 minutes, then it answers PAUSE: call it again to keep waiting). Then check on screen that it is done; if not, ask again saying what is "
            "missing."
        ),
        annotations=ToolAnnotations(
            title="AToi",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    def a_toi_tool(geste: str, element: str = "") -> str:
        from windows_mcp.pocketgeist import Refus, seance

        try:
            return seance.a_toi(geste, element)
        except Refus as exc:
            return str(exc)


    @mcp.tool(
        name="Question",
        description=(
            "Pocketgeist Desktop: you need a decision or an information from the user during the task (an unexpected case, "
            "a choice, something you do not know)? Ask it here instead of ending the session: the session waits, the "
            "bubble says it, they answer in the Pocketgeist window and this tool returns their answer, then go on. "
            "question = one clear sentence in their language, understandable on its own; choix = ready-made answers when "
            "possible (up to 6, separated by « | » or as a list; they can also write). Never for a password, a code or a "
            "secret (for a gesture, use AToi). It waits up to 4 minutes, then answers PAUSE: call it again with the same "
            "question to keep waiting (it is not asked twice); if they answered you in the conversation, call it with "
            "retirer=true."
        ),
        annotations=ToolAnnotations(
            title="Question",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    def question_tool(question: str, choix: list[str] | str | None = None, retirer: bool = False) -> str:
        from windows_mcp.pocketgeist import Refus, seance

        try:
            return seance.question(question, choix, retirer)
        except Refus as exc:
            return str(exc)


    @mcp.tool(
        name="Autoriser",
        description=(
            "Pocketgeist Desktop: the best way to do the task is switched off by the user (a *_PROTEGEE or MOT_DE_PASSE "
            "answer)? Propose to switch it on instead of staying stuck. reglage = mdp_ia, connexion_ia, reglages_ia, "
            "install_ia, console_ia, envoi_ia (Send, Pay, Delete, Publish buttons: ENVOI_PROTEGE), fichiers_lire (read file "
            "contents without ▶), or appli:<program.exe> for a forbidden app; raison = in the user's language, one sentence: what you want to do and why. The "
            "bubble asks them: ✓ for this session, ✓✓ always, ✕ no. Only they can answer. Then try again, or do it "
            "another way if they refuse. Ask only when it really helps; never insist after a no."
        ),
        annotations=ToolAnnotations(
            title="Autoriser",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    def autoriser_tool(reglage: str, raison: str = "") -> str:
        from windows_mcp.pocketgeist import Refus, seance

        try:
            return seance.demander_droit(reglage, raison)
        except Refus as exc:
            return str(exc)

    @mcp.tool(
        name="Commande",
        description=(
            "Pocketgeist Desktop: run a PowerShell command on this PC (as the user, never as administrator) and get its "
            "output. Often the fastest and most reliable way (files, folders, settings readout, programs, network…): "
            "prefer it to clicking when it solves the problem. The command is shown to the user under the bubble. "
            "Plain read commands (Get-*, Test-*, dir…, one simple pipeline) run at once; anything else waits for the user's "
            "▶ first, so keep reads simple. Reading a file's content (Get-Content, type, Select-String…) also waits for ▶ "
            "unless the user allowed it (Autoriser, reglage=fichiers_lire). Pocketgeist's own files and local server are refused. delai = timeout in seconds (default 60, at most 230). Never use it to read passwords or secrets."
        ),
        annotations=ToolAnnotations(
            title="Commande",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=True,
        ),
    )
    def commande_tool(commande: str, delai: int = 60) -> str:
        from windows_mcp.pocketgeist import Refus, seance, texte
        from windows_mcp.pocketgeist import actions
        from windows_mcp.pocketgeist import autorise as _pg_autorise

        c = (commande or "").strip()
        if not c:
            return "Commande vide."
        if actions.touche_pocketgeist(c):
            return ("REGLAGES_PROTEGES: Commande ne touche pas à Pocketgeist lui-même (réglages, jeton, programme, serveur "
                    "local). Pour un réglage, utilise l'outil Autoriser, ou demande à la personne.")
        seance.annoncer(texte(f"Commande : {c[:150]}", f"Command: {c[:150]}", f"Comando: {c[:150]}"))
        if not actions.lecture(c) or (actions.lit_fichier(c) and not _pg_autorise("fichiers_lire")):
            # la commande s'affiche en entier dans la fenêtre Pocketgeist (lisible, défilante) ; ▶ n'est accepté qu'une fois vue
            import threading as _th

            from windows_mcp.pocketgeist import fenetre as _fen

            seance.commande_a_autoriser, seance.commande_vue_a = c[:8000], 0.0
            _th.Thread(target=_fen.ouvrir, args=("commande",), daemon=True).start()
            v = c if len(c) <= 120 else c[:120] + "…"
            try:
                r = seance.a_toi(texte(f"autorise la commande affichée dans la fenêtre Pocketgeist : « {v} » "
                                       "(▶ pour l'exécuter, ■ pour arrêter)",
                                       f"allow the command shown in the Pocketgeist window: “{v}” "
                                       "(▶ to run it, ■ to stop)",
                                       f"autoriza el comando que muestra la ventana de Pocketgeist: «{v}» "
                                       "(▶ para ejecutarlo, ■ para detener)"), limite=400)
            except Refus as exc:
                seance.commande_a_autoriser = ""
                return str(exc)
            if not r.startswith("PAUSE"):
                seance.commande_a_autoriser = ""
            if r.startswith("PAUSE"):
                return "PAUSE: la personne n'a pas encore autorisé la commande : rappelle le même outil pour attendre encore."
        return actions.executer_commande(c, delai)
