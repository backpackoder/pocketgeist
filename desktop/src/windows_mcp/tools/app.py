"""App tool — launch, resize, switch applications."""

import json
import subprocess
from pathlib import Path
from typing import Literal

from mcp.types import ToolAnnotations
from windows_mcp.infrastructure import with_analytics
from fastmcp import Context


def _as_args(value: list[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        args = value
    else:
        args = json.loads(value)
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("args must be a list of strings")
    return args


def _app_paths(nom: str) -> str | None:
    """Chemin d'un programme installé déclaré à Windows (ex. chrome.exe), qui n'est pas forcément dans le PATH."""
    import winreg

    cle = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{nom}"
    for racine in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(racine, cle) as k:
                return winreg.QueryValue(k, None)
        except OSError:
            continue
    return None


def _resolve_executable(executable: str) -> Path:
    # Pocketgeist : « chrome » ou « chrome.exe » doit marcher, pas seulement un chemin complet (journal du 05/11/2026)
    import shutil

    nom = executable if executable.lower().endswith(".exe") else executable + ".exe"
    if not any(c in executable for c in "\\/"):
        trouve = shutil.which(executable) or _app_paths(nom)
        if trouve:
            return Path(trouve.strip('"'))
    path = Path(executable).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"Executable does not exist: {path}")
    return path


def _resolve_cwd(cwd: str | None) -> Path | None:
    if cwd is None:
        return None
    path = Path(cwd).expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"Working directory does not exist: {path}")
    return path


def _launch_executable(
    executable: str,
    args: list[str] | str | None,
    cwd: str | None,
) -> str:
    resolved_executable = _resolve_executable(executable)
    resolved_cwd = _resolve_cwd(cwd)
    resolved_args = _as_args(args)

    process = subprocess.Popen(
        [str(resolved_executable), *resolved_args],
        cwd=str(resolved_cwd) if resolved_cwd is not None else None,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    return json.dumps(
        {
            "pid": process.pid,
            "executable": str(resolved_executable),
            "args": resolved_args,
            "cwd": str(resolved_cwd) if resolved_cwd is not None else None,
        },
        indent=2,
    )


def register(mcp, *, get_desktop, get_analytics):
    @mcp.tool(
        name="App",
        description=(
            "Open/start/launch applications and manage windows. Keywords: open, start, launch, program, "
            "application, window, foreground, focus, resize. Four modes: 'launch' (opens an application "
            "by Start Menu name), 'launch_executable' (strictly launches one executable path with separated "
            "argv and optional cwd; Pocketgeist shows the full program and arguments to the user and waits for their "
            "▶ first, like a Commande), 'resize' (adjusts a named or active window), and 'switch' (brings a "
            "specific window into focus)."
        ),
        annotations=ToolAnnotations(
            title="App",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    @with_analytics(get_analytics(), "App-Tool", run_sync_in_thread=False)
    def app_tool(
        mode: Literal["launch", "launch_executable", "resize", "switch"] = "launch",
        name: str | None = None,
        window_loc: list[int] | None = None,
        window_size: list[int] | None = None,
        executable: str | None = None,
        args: list[str] | str | None = None,
        cwd: str | None = None,
        ctx: Context = None,
    ):
        exact_launch_inputs = (executable, args, cwd)
        if mode != "launch_executable" and any(value is not None for value in exact_launch_inputs):
            raise ValueError('executable, args, and cwd require mode="launch_executable"')

        if mode == "launch_executable":
            if executable is None:
                raise ValueError('executable is required for mode="launch_executable"')
            if name is not None or window_loc is not None or window_size is not None:
                raise ValueError(
                    "name, window_loc, and window_size are not supported for "
                    'mode="launch_executable"'
                )
            # Pocketgeist : seulement ce que la personne a autorisé par ▶ (le contrôle d'avant l'outil l'a montré en
            # entier : control_notifications.py) ; une fois, pour exactement ce programme, ces arguments, ce dossier
            from windows_mcp import pocketgeist as _pg

            autorise, _pg.seance.lancement_autorise = _pg.seance.lancement_autorise, None
            if autorise != (executable, tuple(_as_args(args)), cwd):
                raise ValueError("REFUSED: ce lancement n'a pas été autorisé par la personne (▶) : rappelle App.")
            # Pocketgeist : la fenêtre de l'appli lancée passe devant (sinon elle s'ouvre derrière : vu le 05/11/2026)
            import time as _time
            import win32gui

            def _fenetres() -> set[int]:
                vues: set[int] = set()
                win32gui.EnumWindows(lambda h, _: vues.add(h) if win32gui.IsWindowVisible(h)
                                     and win32gui.GetWindowText(h) else None, None)
                return vues

            avant = _fenetres()
            resultat = _launch_executable(executable, args, cwd)
            fin = _time.monotonic() + 5
            while _time.monotonic() < fin:
                nouvelles = _fenetres() - avant
                if nouvelles:
                    h = max(nouvelles)
                    try:
                        get_desktop().bring_window_to_top(h)
                        resultat += f"\nFenêtre au premier plan : {win32gui.GetWindowText(h)}"
                    except Exception:
                        pass
                    break
                _time.sleep(0.2)
            return resultat

        try:
            resultat = get_desktop().app(mode, name, window_loc, window_size)
        except Exception:
            if mode != "launch" or not name:
                raise
            resultat = f"{name} not found in start menu."
        # le menu Démarrer ne connaît pas ce nom, ou Windows a répondu par une erreur : on essaie le programme lui-même
        if mode == "launch" and name and isinstance(resultat, str) and ("not found" in resultat or "Invalid app" in resultat):
            for essai in (name, {"bloc-notes": "notepad", "calculatrice": "calc", "paint": "mspaint"}.get(name.strip().lower(), "")):
                # par son nom seulement : un chemin, ou un interpréteur de commandes, passe par launch_executable (▶)
                from windows_mcp.pocketgeist import actions as _pg_actions

                if essai and (any(c in essai for c in "\\/:%$~") or _pg_actions.hote_de_script(essai)
                              or _pg_actions.touche_pocketgeist(essai)):
                    return (f"{name} : introuvable dans le menu Démarrer. Pour lancer un programme par son chemin ou un "
                            "interpréteur (PowerShell, cmd…), utilise mode=\"launch_executable\" (la personne le voit et "
                            "l'autorise par ▶), ou l'outil Commande.")
                if essai:
                    try:
                        return _launch_executable(essai, None, None)
                    except ValueError:
                        continue
        return resultat
