"""Fast physical-input hook callbacks; never wait for UI or MCP work."""

import ctypes
import time
from typing import Any

from windows_mcp import pocketgeist as _pg

from windows_mcp.desktop.control_win32 import (
    _CHORD,
    _KeyHookData,
    _MouseHookData,
    _key,
    _mouse_button,
    _read_raw_mouse,
    _user32,
)


def physical_mouse(owner: Any, code: int, wparam: int, lparam: int) -> int:
    """Handle a physical mouse hook callback without waiting on other threads."""
    if code < 0:
        return _user32.CallNextHookEx(owner._mouse_hook, code, wparam, lparam)
    valid = False
    button = None
    try:
        data = ctypes.cast(lparam, ctypes.POINTER(_MouseHookData)).contents
        if data.flags & 1:  # LL mouse injection flags.
            owner._ia_souris = time.monotonic()  # Pocketgeist : l'IA utilise vraiment la souris en ce moment
            return _user32.CallNextHookEx(owner._mouse_hook, code, wparam, lparam)
        valid = True
        if _pg.dans_panneau(data.pt.x, data.pt.y):
            # Pocketgeist PC : les clics sur le panneau (Pause, Arrêter) passent toujours et ne reprennent pas la main
            button = _mouse_button(wparam, data.mouseData)
            if button and button[1]:
                _pg.CLIC_PHYSIQUE = time.monotonic()  # un vrai clic de la personne (la barre ne l'ignore jamais)
            if button and not button[1]:
                owner._mouse_down.discard(button[0])
            # pendant un outil, la bulle laisse passer les clics de l'IA ; ceux de la personne ne doivent pas tomber sur la
            # page dessous (« je clique sur la bulle et rien ne se passe », 05/11/2026) : retenus, et ils mettent en pause
            if _pg.BULLE_TRAVERSABLE and button:
                if button[1]:
                    owner._queue(("bulle",))
                return 1
            return _user32.CallNextHookEx(owner._mouse_hook, code, wparam, lparam)
        owner._last_physical_event = time.monotonic()
        # Pocketgeist (comme un doigt sur le téléphone, décidé le 05/11/2026) : pendant une séance, bouger la souris
        # met en pause, tout de suite ; un geste de l'IA en cours s'arrête (sinon conflit : clic ailleurs)
        # (22/11/2026) bouger la souris ne met plus en pause : seuls un clic ou une touche reprennent la main
        button = _mouse_button(wparam, data.mouseData)
        if button:
            if button[1]:
                owner._mouse_down.add(button[0])
            else:
                owner._mouse_down.discard(button[0])
        owner._queue(("point", data.pt.x, data.pt.y, int(wparam)))
        # mode « rien » : bouger la souris passe toujours, sauf pendant un geste de l'IA (son clic se poserait ailleurs) ;
        # clics et molette restent retenus le temps qu'elle agit (17/11/2026)
        if wparam == 0x200 and not owner._active_calls:  # bouger passe toujours, sauf pendant le geste même de l'IA
            return _user32.CallNextHookEx(owner._mouse_hook, code, wparam, lparam)
        if owner._suppress and not owner._emergency and not _pg.A_DEUX:  # « à deux » : la souris reste libre
            if time.monotonic() <= owner._deadline:
                owner._retenue = time.monotonic()  # Pocketgeist : ma souris est retenue, la barre me le dit près du curseur
                return 1
            owner._fail_open()
    except Exception:
        owner._fail_open()
    if valid and button:
        if button[1]:
            owner._delivered_mouse.add(button[0])
        else:
            owner._delivered_mouse.discard(button[0])
    return _user32.CallNextHookEx(owner._mouse_hook, code, wparam, lparam)


def physical_key(owner: Any, code: int, wparam: int, lparam: int) -> int:
    """Track each physical key independently and honor the takeover chord."""
    if code < 0:
        return _user32.CallNextHookEx(owner._key_hook, code, wparam, lparam)
    vk = None
    down = False
    try:
        data = ctypes.cast(lparam, ctypes.POINTER(_KeyHookData)).contents
        if data.flags & 0x10:  # LLKHF_INJECTED: AI SendInput stays usable.
            owner._ia_clavier = time.monotonic()  # Pocketgeist : l'IA tape au clavier en ce moment
            return _user32.CallNextHookEx(owner._key_hook, code, wparam, lparam)
        owner._last_physical_event = time.monotonic()
        vk = int(data.vkCode)
        down = wparam in (0x100, 0x104)
        was_down = vk in owner._pressed
        if down:
            owner._pressed.add(vk)
        else:
            owner._pressed.discard(vk)
        if down and not was_down and (_pg.seance.active() or _pg.seance.demande_en_cours()):
            # Pocketgeist PC : Échap = je reprends la main (quand l'IA agit), Ctrl+Alt+P = pause, Ctrl+Alt+S = arrêter
            tenues = {_key(held) for held in owner._pressed}
            ctrl_alt = 0x11 in tenues and 0x12 in tenues
            reconnu, prendre = False, False
            if vk == 0x1B and owner._suppress:
                reconnu, prendre = True, True
            elif ctrl_alt and vk == 0x50:
                reconnu, prendre = True, _pg.seance.basculer_pause() and owner._suppress
            elif ctrl_alt and vk == 0x53:
                _pg.seance.arreter()
                reconnu, prendre = True, owner._suppress
            elif ctrl_alt and vk in (0x41, 0x42, 0x48, 0x59, 0x4E):
                # Ctrl+Alt+B = montrer / cacher les boutons, H = montrer / cacher l'aide, Y = autoriser, N = refuser :
                # tout au clavier, sans toucher la souris (les touches injectées par l'IA ne passent pas ici)
                from windows_mcp.pocketgeist import panneau as _panneau

                _panneau.commande({0x41: "toujours", 0x42: "boutons", 0x48: "aide", 0x59: "oui", 0x4E: "non"}[vk])
                reconnu = True
            elif ctrl_alt and vk == 0x44:  # Pocketgeist Desktop : Ctrl+Alt+D = changer de mode (pause / à deux)
                from windows_mcp.pocketgeist import panneau as _panneau

                _panneau.commande("mode")
                reconnu = True
            elif ctrl_alt and vk == 0x4D:  # Pocketgeist Desktop : Ctrl+Alt+M = montrer / cacher le texte de la bulle
                from windows_mcp.pocketgeist import panneau as _panneau

                _panneau.commande("texte")
                reconnu = True
            if reconnu:
                owner._quarantine.update(h for h in owner._pressed if _key(h) in (0x11, 0x12) or h == vk)
                if prendre and not owner._fast_takeover:
                    owner._fast_takeover = True
                    owner._suppress = False  # Rendre la main d'abord, puis prévenir le coordinateur.
                    owner.input_ledger.block_new()
                    owner._queue(("hotkey",))
                return 1
        if vk in owner._quarantine:
            if not down:
                owner._quarantine.discard(vk)
                owner._queue(("key", None))  # Idle starts after the last chord key is released (pas une pause).
            return 1
        if (
            down
            and vk == 0x08
            and not was_down
            and not owner._fast_takeover
            and owner._suppress
            and _CHORD.issubset({_key(held) for held in owner._pressed})
        ):
            owner._quarantine.update(held for held in owner._pressed if _key(held) in _CHORD)
            owner._fast_takeover = True
            owner._suppress = False  # Release first, then tell the coordinator.
            owner.input_ledger.block_new()
            owner._queue(("hotkey",))
            return 1
        owner._queue(("key", vk))
        ia_clavier = time.monotonic() - getattr(owner, "_ia_clavier", 0.0) < 2.0
        if owner._suppress and not owner._emergency and not _pg.A_DEUX and ia_clavier:  # « à deux » : le clavier reste libre
            if time.monotonic() <= owner._deadline:
                owner._retenue = time.monotonic()
                return 1
            owner._fail_open()
    except Exception:
        owner._fail_open()
    if vk is not None and down:
        owner._delivered_keys.add(vk)
    elif vk is not None:
        owner._delivered_keys.discard(vk)
    return _user32.CallNextHookEx(owner._key_hook, code, wparam, lparam)


def raw_input(owner: Any, lparam: int) -> None:
    """Queue relative mouse data from a device, independent of injected input."""
    raw = _read_raw_mouse(lparam)
    if raw is None:
        return  # Null devices can be touchpads; do not infer source.
    owner._last_physical_event = time.monotonic()
    # (22/11/2026) un mouvement ne reprend plus la main
    owner._queue(("raw", *raw))
