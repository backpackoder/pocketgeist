"""Pocketgeist Desktop : l'icône près de l'horloge (zone de notification), tant que Pocketgeist Desktop tourne.

Un clic ouvre la fenêtre de Pocketgeist ; le menu (clic droit) : Ouvrir, Pause / Reprendre, Arrêter l'IA, Découvrir
Pocketgeist, Réglages, Quitter. Son info-bulle dit qui pilote le PC.
"""

from __future__ import annotations

import os
import threading
import time

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist.erreurs import ignoree

_icone = None


def demarrer() -> None:
    threading.Thread(target=_lancer, name="pocketgeist-plateau", daemon=True).start()


def _image():
    import base64
    import io

    from PIL import Image

    from windows_mcp.pocketgeist.icone import APPLI_PNG

    return Image.open(io.BytesIO(base64.b64decode(APPLI_PNG))).convert("RGBA").resize((64, 64), Image.LANCZOS)


def _etat() -> str:
    s = _pg.seance
    t = _pg.texte
    if s.demande_en_cours():
        return t(f"Pocketgeist Desktop : {s.qui()} demande à piloter", f"Pocketgeist Desktop: {s.qui()} asks to control",
                 f"Pocketgeist Desktop: {s.qui()} pide controlar")
    if s.active():
        return t(f"Pocketgeist Desktop : {s.qui()} pilote" + (" (en pause)" if s.pause else ""),
                 f"Pocketgeist Desktop: {s.qui()} in control" + (" (paused)" if s.pause else ""),
                 f"Pocketgeist Desktop: {s.qui()} controla" + (" (en pausa)" if s.pause else ""))
    return t("Pocketgeist Desktop : en attente d'une IA", "Pocketgeist Desktop: waiting for an AI",
             "Pocketgeist Desktop: esperando una IA")


def _lancer() -> None:
    global _icone
    try:
        import pystray
    except Exception:
        from windows_mcp.pocketgeist import panneau

        panneau.noter("icône près de l'horloge indisponible (pystray absent)")
        return
    from windows_mcp.pocketgeist import panneau, tutoriel

    t = _pg.texte
    s = _pg.seance

    def quitter(icone, _):
        icone.stop()
        os._exit(0)  # la tâche planifiée le relancera à la prochaine ouverture de session

    menu = pystray.Menu(
        pystray.MenuItem(lambda _: t("Ouvrir Pocketgeist", "Open Pocketgeist", "Abrir Pocketgeist"),
                         lambda: panneau.ouvrir_fenetre("accueil"), default=True),
        pystray.MenuItem(lambda _: t("▶ Reprendre", "▶ Resume", "▶ Reanudar") if s.pause else
                         t("⏸ Pause", "⏸ Pause", "⏸ Pausa"), lambda: s.basculer_pause(),
                         enabled=lambda _: s.active()),
        pystray.MenuItem(lambda _: t("■ Arrêter l'IA", "■ Stop the AI", "■ Detener la IA"),
                         lambda: panneau.arreter_tout(), enabled=lambda _: s.active() or s.demande_en_cours()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda _: t("Découvrir Pocketgeist", "Discover Pocketgeist", "Descubrir Pocketgeist"),
                         lambda: tutoriel.demarrer()),
        pystray.MenuItem(lambda _: t("Réglages", "Settings", "Ajustes"), lambda: panneau.ouvrir_fenetre("reglages")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda _: t("Quitter Pocketgeist Desktop", "Quit Pocketgeist Desktop", "Salir de Pocketgeist Desktop"),
                         quitter),
    )
    _icone = pystray.Icon("pocketgeist-pc", _image(), _etat(), menu)

    def suivre():
        dernier = ""
        while True:
            time.sleep(1.0)
            try:
                e = _etat()
                if e != dernier:
                    dernier = e
                    _icone.title = e
                    _icone.update_menu()
            except Exception as e:
                ignoree("plateau.suivre", e)

    threading.Thread(target=suivre, name="pocketgeist-plateau-etat", daemon=True).start()
    try:
        _icone.run()
    except Exception:
        import traceback

        panneau.noter("icône près de l'horloge : " + traceback.format_exc())
