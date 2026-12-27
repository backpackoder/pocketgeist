"""Pocketgeist Desktop : l'installateur (« Installer Pocketgeist Desktop.exe », fabriqué par PyInstaller avec
outils/construire-installateur.ps1). Double-clic, « Installer », c'est tout : pas de PowerShell à lancer soi-même,
pas de droits d'administrateur.

Tout va dans %LOCALAPPDATA%\\Pocketgeist (Python, le programme) : rien d'autre sur le PC n'est touché. Les réglages
de la personne restent dans %USERPROFILE%\\.windows-mcp. Crée la tâche « Pocketgeist Desktop » (lancée à chaque
ouverture de session, sans fenêtre), le raccourci du menu Démarrer, et l'entrée « Pocketgeist Desktop » des
applications installées (désinstallation : cet installateur avec --desinstaller, copié dans le dossier).
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import winreg
from pathlib import Path

NOM = "Pocketgeist Desktop"
BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Pocketgeist"
REGLAGES = Path.home() / ".windows-mcp"
SANS_FENETRE = 0x08000000
CLE_DESINSTALLER = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PocketgeistDesktop"


def langue() -> str:
    try:
        p = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except Exception:
        return "en"
    return {0x0C: "fr", 0x0A: "es"}.get(p, "en")


L = langue()


def t(fr: str, en: str, es: str) -> str:
    return {"fr": fr, "es": es}.get(L, en)


def ressource(nom: str) -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / nom


def env_uv() -> dict:
    # sans les réglages UV_* du PC (autre index de paquets, autres contraintes…) : l'installation suit seulement les nôtres
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith("UV_")}
    e.update(UV_PYTHON_INSTALL_DIR=str(BASE / "python"), UV_TOOL_DIR=str(BASE / "outils"),
             UV_TOOL_BIN_DIR=str(BASE / "bin"), UV_CACHE_DIR=str(BASE / "cache"), UV_NO_MODIFY_PATH="1")
    return e


def lancer(cmd: list[str], **kw) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=SANS_FENETRE, env=kw.pop("env", None),
                       encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        raise RuntimeError(((r.stderr or "") + (r.stdout or "")).strip()[-600:] or f"code {r.returncode}")
    return r.stdout


def ps(valeur) -> str:
    """Un texte à mettre entre apostrophes dans PowerShell : chaque apostrophe doublée (profil « C:\\Users\\D'Arc »)."""
    return str(valeur).replace("'", "''")


def powershell(script: str) -> str:
    return lancer(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script])


def arreter_ancien() -> None:
    """Arrête seulement notre propre programme (tâche « Pocketgeist Desktop », programmes installés dans notre dossier),
    jamais un autre logiciel qui porterait le même nom d'exécutable."""
    subprocess.run(["schtasks", "/end", "/tn", NOM], capture_output=True, creationflags=SANS_FENETRE)
    try:
        powershell(f"Get-Process | Where-Object {{ $_.Path -and $_.Path.StartsWith('{ps(BASE)}', 'OrdinalIgnoreCase') -and $_.Path -ne '{ps(sys.executable)}' }} | "
                   "Stop-Process -Force -ErrorAction SilentlyContinue")
    except Exception:
        pass
    time.sleep(1.5)


# uv (installe Python et le programme) : téléchargé à l'installation depuis ses publications officielles, version fixée
# et empreinte vérifiée, pour que l'installateur reste petit (page de téléchargement : 25 Mo au plus par fichier).
UV_VERSION = "0.12.18"
UV_ADRESSE = f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/uv-x86_64-pc-windows-msvc.zip"
UV_SHA256 = "cae6a3bc25239f83dffb467a4b180508d9da23986c04639ebfa44e43e6a84bff"


def preparer_uv(uv: Path) -> None:
    """uv.exe dans notre dossier : celui livré dans l'installateur s'il y en a un, celui déjà installé s'il est à la
    bonne version, sinon le zip officiel, vérifié par son empreinte avant d'en sortir uv.exe."""
    livre = ressource("uv.exe")
    if livre.exists():
        shutil.copy2(livre, uv)
        return
    if uv.exists():
        try:
            if UV_VERSION in lancer([str(uv), "--version"]):
                return
        except Exception:
            pass
    import hashlib
    import io
    import urllib.request
    import zipfile

    # d'abord le curl de Windows (connexions chiffrées de Windows) : sur un Windows neuf, il va chercher les certificats
    # racines manquants, ce que le Python embarqué ne sait pas faire (CERTIFICATE_VERIFY_FAILED, essai du 28/11/2026)
    donnees = b""
    zip_tmp = uv.with_suffix(".zip")
    curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    if curl.exists():
        try:
            lancer([str(curl), "-fsSL", "--retry", "2", "-o", str(zip_tmp), UV_ADRESSE])
            donnees = zip_tmp.read_bytes()
        except Exception:
            donnees = b""
        zip_tmp.unlink(missing_ok=True)
    if not donnees:
        with urllib.request.urlopen(UV_ADRESSE, timeout=60) as r:
            donnees = r.read(80 * 1024 * 1024)
    if hashlib.sha256(donnees).hexdigest() != UV_SHA256:
        raise RuntimeError(t("téléchargement de uv abîmé, réessaie.", "the uv download is damaged, try again.",
                             "la descarga de uv está dañada, vuelve a intentarlo."))
    with zipfile.ZipFile(io.BytesIO(donnees)) as z:
        provisoire = uv.with_suffix(".nouveau")
        provisoire.write_bytes(z.read("uv.exe"))
    provisoire.replace(uv)


def installer(etape) -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    uv = BASE / "uv.exe"
    etape(t("Préparation…", "Preparing…", "Preparando…"), 5)
    arreter_ancien()
    etape(t("Téléchargement…", "Downloading…", "Descargando…"), 8)
    preparer_uv(uv)
    paquet = next(ressource(".").glob("windows_mcp-*.whl"))
    # versions exactes des dépendances (uv.lock, exporté par construire-installateur.ps1) : jamais « la dernière » de PyPI
    contraintes = ressource("contraintes.txt")
    if not contraintes.exists():
        raise RuntimeError(t("installateur incomplet (contraintes.txt manquant).", "incomplete installer (contraintes.txt missing).",
                             "instalador incompleto (falta contraintes.txt)."))
    etape(t("Installation…", "Installing…", "Instalando…"), 15)
    lancer([str(uv), "python", "install", "3.14"], env=env_uv())
    etape(t("Installation…", "Installing…", "Instalando…"), 45)
    # --no-config : ni uv.toml ni pyproject.toml trouvés sur le PC ne changent l'installation (index, contraintes)
    lancer([str(uv), "tool", "install", "--no-config", "--force", "--python", "3.14", "--constraints", str(contraintes),
            str(paquet)], env=env_uv())
    bin_ = BASE / "bin"
    serveur, lanceur = bin_ / "windows-mcp.exe", bin_ / "pocketgeist-pc.exe"
    etape(t("Configuration…", "Configuring…", "Configurando…"), 70)
    REGLAGES.mkdir(parents=True, exist_ok=True)
    config = REGLAGES / "config.toml"
    if not config.exists():  # seulement ce PC (127.0.0.1) ; pas d'outils bruts (Pocketgeist a son outil Commande)
        config.write_text('[security]\nip_allowlist = ["127.0.0.1/32"]\n\n[tools]\nexclude = ["PowerShell", "Registry", '
                          '"FileSystem", "Clipboard", "Process"]\n', encoding="utf-8")
    etape(t("Configuration…", "Configuring…", "Configurando…"), 80)
    arguments = f'--headless "{serveur}" serve --transport streamable-http --host 127.0.0.1 --port 8000'
    powershell(
        f"$a = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument '{ps(arguments)}';"
        f"$d = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME;"
        "$r = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 3 "
        "-RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;"
        f"Register-ScheduledTask -TaskName '{ps(NOM)}' -Action $a -Trigger $d -Settings $r -Force | Out-Null")
    etape(t("Configuration…", "Configuring…", "Configurando…"), 88)
    icone = REGLAGES / "pocketgeist-pc.ico"
    lancer([str(lanceur), "--icone", str(icone)])
    for _ in range(20):
        if icone.exists():
            break
        time.sleep(0.25)
    menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    powershell(
        "$w = New-Object -ComObject WScript.Shell;"
        f"$l = $w.CreateShortcut('{ps(menu / (NOM + '.lnk'))}');"
        f"$l.TargetPath = '{ps(lanceur)}'; $l.WorkingDirectory = '{ps(Path.home())}';"
        f"$l.Description = '{ps(t('Une IA voit et pilote ce PC, avec ton accord', 'An AI sees and controls this PC, with your consent', 'Una IA ve y controla este PC, con tu permiso'))}';"
        f"$l.IconLocation = '{ps(icone)},0'; $l.Save()")
    # liens pocketgeist:// (page de connexion de l'appli Claude : « Ouvrir Pocketgeist pour autoriser »)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\pocketgeist") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Pocketgeist")
        winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\pocketgeist\DefaultIcon") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(icone))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\pocketgeist\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{lanceur}" "%1"')
    # « Applications installées » : désinstallation possible comme pour toute appli
    desinstalleur = BASE / "Desinstaller Pocketgeist Desktop.exe"
    if getattr(sys, "frozen", False):
        shutil.copy2(sys.executable, desinstalleur)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE_DESINSTALLER) as k:
        for nom, valeur in (("DisplayName", NOM), ("Publisher", "Pocketgeist"), ("DisplayIcon", str(icone)),
                            ("UninstallString", f'"{desinstalleur}" --desinstaller'),
                            ("InstallLocation", str(BASE)), ("DisplayVersion", version_paquet(paquet))):
            winreg.SetValueEx(k, nom, 0, winreg.REG_SZ, valeur)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    etape(t("Finalisation…", "Finishing…", "Finalizando…"), 95)
    subprocess.run(["schtasks", "/run", "/tn", NOM], capture_output=True, creationflags=SANS_FENETRE)
    time.sleep(5)


def version_paquet(paquet: Path) -> str:
    try:
        return paquet.name.split("-")[1].replace("+pocketgeist.", ".")
    except Exception:
        return ""


def desinstaller(etape) -> None:
    etape(t("Arrêt de Pocketgeist…", "Stopping Pocketgeist…", "Deteniendo Pocketgeist…"), 20)
    arreter_ancien()
    subprocess.run(["schtasks", "/delete", "/tn", NOM, "/f"], capture_output=True, creationflags=SANS_FENETRE)
    etape(t("Suppression du programme…", "Removing the program…", "Eliminando el programa…"), 60)
    menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / (NOM + ".lnk")
    menu.unlink(missing_ok=True)
    for d in ("outils", "bin", "python", "cache", "extension-chrome"):
        shutil.rmtree(BASE / d, ignore_errors=True)
    (BASE / "uv.exe").unlink(missing_ok=True)
    for cle in (CLE_DESINSTALLER, r"Software\Classes\pocketgeist\shell\open\command", r"Software\Classes\pocketgeist\shell\open",
                r"Software\Classes\pocketgeist\shell", r"Software\Classes\pocketgeist\DefaultIcon", r"Software\Classes\pocketgeist"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, cle)
        except OSError:
            pass
    etape(t("Pocketgeist Desktop est désinstallé (tes réglages restent dans .windows-mcp).",
            "Pocketgeist Desktop is uninstalled (your settings stay in .windows-mcp).",
            "Pocketgeist Desktop está desinstalado (tus ajustes quedan en .windows-mcp)."), 100)
    # ce programme est lui-même dans le dossier : il s'efface après sa fermeture (et le dossier, s'il est vide)
    if getattr(sys, "frozen", False) and Path(sys.executable).parent == BASE:
        subprocess.Popen(f'cmd /c for /l %i in (1,1,600) do @(if exist "{sys.executable}" (del /q "{sys.executable}" 2>nul & ping -n 2 127.0.0.1 >nul) else (rmdir "{BASE}" 2>nul & exit))',
                         creationflags=SANS_FENETRE)


def fenetre(mode: str) -> None:
    """Une fenêtre d'installation sobre : le logo, le nom, une ligne d'état, une barre fine, un bouton."""
    FOND, TEXTE, DOUX, VIOLET, PISTE = "#16131F", "#F4F1FF", "#9C95B8", "#7C5CFA", "#2A2540"
    r = tk.Tk()
    r.title(NOM)
    r.configure(bg=FOND)
    r.resizable(False, False)
    try:
        import base64

        r.iconphoto(True, tk.PhotoImage(data=base64.b64encode(ressource("icone.png").read_bytes())))
        logo = tk.PhotoImage(data=base64.b64encode(ressource("icone-96.png").read_bytes())).subsample(1)
    except Exception:
        logo = None
    c = tk.Frame(r, bg=FOND, padx=48, pady=36)
    c.pack()
    if logo:
        tk.Label(c, image=logo, bg=FOND).pack()
    tk.Label(c, text=NOM, bg=FOND, fg=TEXTE, font=("Segoe UI Variable Display Semibold", 17)).pack(pady=(14, 0))
    etat = tk.Label(c, text=t("Prêt à installer.", "Ready to install.", "Listo para instalar.") if mode == "installer"
                    else t("Désinstaller Pocketgeist Desktop ?", "Uninstall Pocketgeist Desktop?", "¿Desinstalar Pocketgeist Desktop?"),
                    bg=FOND, fg=DOUX, font=("Segoe UI Variable Text", 10), width=40, wraplength=320, justify="center")
    etat.pack(pady=(6, 18))
    barre = tk.Canvas(c, width=300, height=4, bg=PISTE, highlightthickness=0)
    rempli = barre.create_rectangle(0, 0, 0, 4, fill=VIOLET, width=0)
    bouton = tk.Button(c, text=t("Installer", "Install", "Instalar") if mode == "installer" else
                       t("Désinstaller", "Uninstall", "Desinstalar"), bg=VIOLET, fg="#ffffff",
                       activebackground="#8F74FB", activeforeground="#ffffff", relief="flat", bd=0,
                       font=("Segoe UI Variable Text Semibold", 10), padx=28, pady=8, cursor="hand2")
    bouton.pack()

    def etape(texte_e: str, pc: int):
        r.after(0, lambda: (etat.config(text=texte_e), barre.coords(rempli, 0, 0, 300 * pc / 100, 4)))

    def fini(erreur: str | None):
        if erreur:
            etat.config(text=t("L'installation n'a pas abouti : ", "Installation failed: ", "La instalación falló: ") + erreur,
                        fg="#FF7A85", wraplength=300)
            bouton.config(text=t("Réessayer", "Try again", "Reintentar"), state="normal", command=demarrer)
            return
        barre.pack_forget()
        if mode == "installer":
            etat.config(text=t("Pocketgeist Desktop est installé. Il démarre avec Windows ; son icône est près de l'horloge.",
                               "Pocketgeist Desktop is installed. It starts with Windows; its icon is near the clock.",
                               "Pocketgeist Desktop está instalado. Se inicia con Windows; su icono está junto al reloj."), fg=TEXTE)
            bouton.config(text=t("Ouvrir", "Open", "Abrir"), state="normal",
                          command=lambda: (subprocess.Popen([str(BASE / "bin" / "pocketgeist-pc.exe")]), r.destroy()))
        else:
            etat.config(text=t("Pocketgeist Desktop est désinstallé.", "Pocketgeist Desktop is uninstalled.",
                               "Pocketgeist Desktop está desinstalado."), fg=TEXTE)
            bouton.config(text=t("Fermer", "Close", "Cerrar"), state="normal", command=r.destroy)

    def demarrer():
        barre.pack(before=bouton, pady=(0, 18))
        bouton.config(state="disabled")
        etat.config(fg=DOUX)

        def travail():
            try:
                (installer if mode == "installer" else desinstaller)(etape)
                r.after(0, lambda: fini(None))
            except Exception as exc:
                msg = str(exc)[:200]
                r.after(0, lambda: fini(msg))

        threading.Thread(target=travail, daemon=True).start()

    bouton.config(command=demarrer)
    r.update_idletasks()
    r.geometry(f"+{(r.winfo_screenwidth() - r.winfo_width()) // 2}+{(r.winfo_screenheight() - r.winfo_height()) // 3}")
    r.mainloop()


if __name__ == "__main__":
    if "--silencieux" in sys.argv:  # mise à jour sans fenêtre (outil de développement, mises à jour)
        # pas de console (appli fenêtrée) : la progression et l'erreur éventuelle vont dans installation.log, et le
        # code de sortie dit si ça a marché (sinon une mise à jour ratée passait pour réussie : leçon du 05/11/2026)
        BASE.mkdir(parents=True, exist_ok=True)
        log = open(BASE / "installation.log", "w", encoding="utf-8")
        try:
            installer(lambda texte_e, pc: (log.write(f"{pc:3d} % {texte_e}\n"), log.flush()))
            log.write("OK\n")
        except Exception:
            import traceback

            log.write(traceback.format_exc())
            log.close()
            # ce qui était installé repart (sinon le PC resterait sans Pocketgeist jusqu'à la prochaine session)
            subprocess.run(["schtasks", "/run", "/tn", NOM], capture_output=True, creationflags=SANS_FENETRE)
            sys.exit(1)
        log.close()
    else:
        fenetre("desinstaller" if "--desinstaller" in sys.argv else "installer")
