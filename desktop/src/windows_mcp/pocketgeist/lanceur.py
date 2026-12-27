"""Pocketgeist Desktop : le programme du menu Démarrer (pocketgeist-pc.exe, sans console).

Pocketgeist Desktop tourne déjà en arrière-plan (tâche planifiée « Pocketgeist Desktop », ou « windows-mcp-server » pour les anciennes installations, lancée à l'ouverture de session) :
le lanceur lui demande seulement d'ouvrir sa fenêtre (POST http://127.0.0.1:8000/pocketgeist/ouvrir). S'il ne tourne
pas, le lanceur démarre la tâche puis réessaie quelques secondes.
`pocketgeist-pc --icone <fichier.ico>` écrit l'icône (utilisée par le raccourci du menu Démarrer).
"""

from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from windows_mcp.pocketgeist.erreurs import ignoree

ADRESSE = "http://127.0.0.1:8000/pocketgeist/ouvrir"
TACHES = ("Pocketgeist Desktop", "windows-mcp-server")  # installateur public, ancienne installation


def _ouvrir(lien: str = "") -> bool:
    try:
        import json

        req = urllib.request.Request(ADRESSE, data=json.dumps({"lien": lien}).encode(), method="POST",
                                     headers={"X-Pocketgeist-Lanceur": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def ecrire_icone(chemin: str) -> None:
    import base64
    import io

    from PIL import Image

    from windows_mcp.pocketgeist.icone import APPLI_PNG

    im = Image.open(io.BytesIO(base64.b64decode(APPLI_PNG))).convert("RGBA")  # ronde, fond transparent
    im.save(chemin, format="ICO", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64),
                                         (96, 96), (128, 128), (256, 256)])


def fenetre(page: str = "accueil") -> None:
    """La fenêtre de l'appli : la nôtre (titre et icône Pocketgeist dès l'ouverture), avec le moteur web de Windows
    (WebView2) dedans, qui affiche la page servie par Pocketgeist (fenetre.py, page.py)."""
    import ctypes
    import os
    from pathlib import Path

    import webview

    try:  # dans la barre des tâches : Pocketgeist Desktop, pas l'interpréteur
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pocketgeist.Desktop")
    except Exception as e:
        ignoree("lanceur.fenetre", e)
    dossier = Path.home() / ".windows-mcp"
    jeton = (dossier / "fenetre-jeton").read_text(encoding="utf-8").strip()
    icone = dossier / "pocketgeist-pc.ico"
    if not icone.exists():
        ecrire_icone(str(icone))
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.create_window("Pocketgeist Desktop", f"http://127.0.0.1:8000/pocketgeist/app#t={jeton}&p={page}",
                          width=500, height=660, min_size=(420, 480), background_color="#13101E")
    stockage = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Pocketgeist" / "fenetre"
    webview.start(gui="edgechromium", icon=str(icone), private_mode=False, storage_path=str(stockage))


def main() -> None:
    if "--fenetre" in sys.argv:
        i = sys.argv.index("--fenetre")
        fenetre(sys.argv[i + 1] if len(sys.argv) > i + 1 else "accueil")
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--jeton":  # un jeton pour un client du serveur MCP local (écrit une fois)
        from windows_mcp.pocketgeist import jetons

        print(jetons.creer(sys.argv[2]))
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--icone":
        ecrire_icone(sys.argv[2])
        return
    lien = next((a for a in sys.argv[1:] if a.startswith("pocketgeist://")), "")  # lien de la page de connexion
    if _ouvrir(lien):
        return
    try:
        for tache in TACHES:
            r = subprocess.run(["schtasks", "/run", "/tn", tache], capture_output=True, timeout=15,
                               creationflags=0x08000000)  # CREATE_NO_WINDOW
            if r.returncode == 0:
                break
    except Exception as e:
        ignoree("lanceur.main", e)
    for _ in range(30):
        time.sleep(1)
        if _ouvrir(lien):
            return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, "Pocketgeist Desktop ne démarre pas. Regarde le journal :\n"
                                         "%USERPROFILE%\\.windows-mcp\\server.error.log", "Pocketgeist Desktop", 0x10)
    except Exception as e:
        ignoree("lanceur.main", e)


if __name__ == "__main__":
    main()
