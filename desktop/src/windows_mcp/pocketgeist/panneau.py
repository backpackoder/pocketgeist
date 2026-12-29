"""Pocketgeist Desktop : la bulle, ses boutons, le texte sous la bulle, la surbrillance et la fenêtre de l'appli,
dans un seul fil Tk (comme sur le téléphone, adapté au PC).

- **Bulle** ronde au logo de Pocketgeist, déplaçable partout (place retenue). Un clic fait sortir ses boutons en
  éventail, vers le centre de l'écran : 💬 (montrer / cacher le texte), ■ (arrêter), ⏸ / ▶ (pause / reprendre).
  Demande d'accord : ✓ Autoriser / ✕ Refuser sortent tout seuls. En pause, les boutons restent sortis et ▶ pulse.
- **Pastilles** : rouge = textes non lus quand le texte est caché (au moins 1 ; sur 💬 si les boutons sont sortis,
  sinon sur la bulle).
- **Texte** sous la bulle (au-dessus si elle est en bas), placé là où les boutons ne sortent jamais : l'action en
  cours, ou ce que la personne doit faire. Un clic l'ouvre en **boîte** : tous les textes de la séance, numérotés,
  qui défilent à l'intérieur (la boîte ne redescend que si on était déjà en bas) ; le bouton en haut à droite revient
  au texte court.
- **Surbrillance** : cadre orange qui pulse autour de ce qu'il faut toucher (tutoriel, élément d'AToi).
Bulle, boutons et texte ne prennent jamais le focus, leurs clics ne comptent pas comme un geste de la personne, ils
sont absents des captures de l'IA (réglage) et, pendant chaque outil de l'IA, ses clics les traversent.
"""

from __future__ import annotations

import ctypes
import json
import math
import queue
import threading
import time
import traceback
from pathlib import Path
from typing import Callable

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist import fichiers
from windows_mcp.pocketgeist.erreurs import ignoree

FOND, CARTE, TEXTE, ACCENT, DOUX, LILAS, VERT, AMBRE = (
    "#14111f", "#1e1a2e", "#f2eeff", "#b39dff", "#a79fc9", "#c9b8ff", "#7ee2a8", "#ffc46b")
VIOLET, ROUGE, GRIS, ORANGE = "#7c5cfa", "#e5484d", "#3a3f55", "#ffa62b"
# le choix de l'appareil, après ✓ : le nom est écrit sous chaque bouton
LIBELLES_CHOIX = {"ici": lambda: _pg.texte("Ce PC", "This PC", "Este PC"),
                  "appli": lambda: _pg.texte("Dans le cloud", "In the cloud", "En la nube")}


def distant_relie() -> bool:
    from windows_mcp.pocketgeist import distant

    return distant.relie()
CLE = "#010101"  # couleur rendue transparente
BULLE = 72
BOUTON = 44
LARGEUR_TEXTE = 320
HAUTEUR_BOITE = 230
DUREE_FIN = 2.0   # « ✓ Claude a fini » se lit, puis le fantôme s'envole
SORTIE = 0.55     # le fantôme s'efface en montant (fin de séance)
ENTREE = 0.35     # le fantôme apparaît en montant
ETAT_FICHIER = _pg.DOSSIER / "pocketgeist-bulle.json"
JOURNAL = _pg.DOSSIER / "pocketgeist.log"

_hwnds: list[int] = []
_file: "queue.Queue[tuple]" = queue.Queue()
_fil: threading.Thread | None = None
_pret = threading.Event()
etat_barre: dict = {"visible": False}  # pour le diagnostic : la barre des raccourcis (affichée, où, quel texte)
sur_seance: Callable[[bool, str], None] | None = None  # (séance active, raison de fin) : halo
sur_arret: Callable[[], None] | None = None            # ■ : rendre la main tout de suite
sur_pause: Callable[[bool], None] | None = None        # pause : le halo s'efface

# Lus par le tutoriel (autre fil) : où sont nos éléments à l'écran, et la cible à entourer.
cibles: dict[str, tuple[int, int, int, int]] = {}
cible_tuto: Callable[[], tuple[int, int, int, int] | None] | None = None
deplacements = 0
page_fenetre = ""  # page ouverte dans la fenêtre Pocketgeist ("" = fermée)


def noter(texte: str) -> None:
    """Journal (%USERPROFILE%\\.windows-mcp\\pocketgeist.log)."""
    try:
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + texte + "\n")
    except OSError as e:
        ignoree("panneau.noter", e)


def demarrer() -> None:
    global _fil, _veilleur
    if _fil and _fil.is_alive():
        return
    _fil = threading.Thread(target=_boucle, name="pocketgeist-bulle", daemon=True)
    _fil.start()
    from windows_mcp.pocketgeist import distant

    distant.demarrer()
    _pret.wait(3.0)
    if _veilleur is None:
        _veilleur = threading.Thread(target=_veiller, name="pocketgeist-veilleur", daemon=True)
        _veilleur.start()


_veilleur: threading.Thread | None = None


def _veiller() -> None:
    """Chien de garde (lot 6 de l'évaluation, 16/11/2026) : si le fil de la bulle ou celui des calques est tombé, il est
    relancé et noté au journal, au lieu d'une bulle morte sans que personne le voie."""
    from windows_mcp.pocketgeist import calque, journal as _j

    while True:
        time.sleep(10)
        try:
            if not (calque._fil and calque._fil.is_alive()):
                _j.note("relance", fil="calques")
                calque._pret.clear()
                calque.demarrer()
            if not (_fil and _fil.is_alive()):
                _j.note("relance", fil="bulle")
                _pret.clear()
                demarrer()
        except Exception as e:
            _j.note("relance_ratee", erreur=str(e)[:200])


def commande(*ordre) -> None:
    """Ordre pour le fil Tk (depuis n'importe quel fil)."""
    _file.put(ordre)


def arreter_tout() -> None:
    """■, d'où qu'il vienne (bulle, fenêtre, icône) : fin de séance et main rendue tout de suite."""
    _pg.seance.arreter("arrete")
    if sur_arret:
        try:
            sur_arret()
        except Exception as e:
            ignoree("panneau.arreter_tout", e)


def ouvrir_fenetre(page: str = "accueil") -> None:
    commande("fenetre", page)


def traversable(oui: bool) -> None:
    """Pendant un outil de l'IA, ses clics traversent la bulle, ses boutons et le texte (n'importe quel fil)."""
    _pg.BULLE_TRAVERSABLE = oui
    try:
        u = ctypes.windll.user32
        for h in list(_hwnds):
            style = u.GetWindowLongW(h, -20)
            nouveau = (style | 0x20 | 0x80000) if oui else (style & ~0x20)  # WS_EX_TRANSPARENT (+ WS_EX_LAYERED)
            if nouveau != style:
                u.SetWindowLongW(h, -20, nouveau)
    except Exception as e:
        ignoree("panneau.traversable", e)


def _hwnd(fenetre) -> int:
    u = ctypes.windll.user32
    return u.GetParent(fenetre.winfo_id()) or fenetre.winfo_id()


def _sans_focus(fenetre, traversee: bool = False) -> None:
    """Ne prend jamais le focus, absente d'Alt+Tab et (réglage) des captures de l'IA."""
    try:
        u = ctypes.windll.user32
        h = _hwnd(fenetre)
        style = u.GetWindowLongW(h, -20) | 0x08000000 | 0x00000080  # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        if traversee:
            style |= 0x20 | 0x80000
        u.SetWindowLongW(h, -20, style)
        u.SetWindowDisplayAffinity(h, 0x11 if _pg.R.get("cacher_des_captures", True) else 0)
        if not traversee and h not in _hwnds:
            _hwnds.append(h)
    except Exception as e:
        ignoree("panneau._sans_focus", e)


def _zone_travail() -> tuple[int, int, int, int] | None:
    try:
        from ctypes import wintypes

        r = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right, r.bottom
    except Exception as e:
        ignoree("panneau._zone_travail", e)
    return None


def _lire_etat() -> dict:
    try:
        return json.loads(ETAT_FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ecrire_etat(d: dict) -> None:
    try:
        tout = fichiers.lire(ETAT_FICHIER, {})
        tout.update(d)  # la place de la bulle et celle de la barre des raccourcis, sans s'effacer l'une l'autre
        fichiers.ecrire(ETAT_FICHIER, tout)
    except OSError as e:
        ignoree("panneau._ecrire_etat", e)


# ---- dessins (Pillow, lissés) ------------------------------------------------------------------------------------
def _hexa(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _police_question(taille: int):
    from PIL import ImageFont

    try:
        return ImageFont.truetype("seguisb.ttf", taille)
    except OSError:
        return ImageFont.load_default(taille)


def _image_bouton(icone: str, fond: str, pastille: str = "", lisere: str = "#ffffff", taille: int = BOUTON,
                  derriere: str | None = None):
    """Bouton rond avec son icône, dessiné en grand puis réduit (bords lisses), fond transparent (ou « derriere »)."""
    from PIL import Image, ImageDraw

    k = 4
    t = BOUTON * k
    im = Image.new("RGBA", (t, t), _hexa(derriere) + (255,) if derriere else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((2 * k, 2 * k, t - 2 * k, t - 2 * k), fill=_hexa(fond), outline=_hexa(lisere), width=2 * k)
    c = t / 2
    b = (255, 255, 255)
    if icone == "nas":  # deux boîtiers empilés : le NAS
        for dy in (-7, 3):
            d.rounded_rectangle((c - 10 * k, c + (dy - 3) * k, c + 10 * k, c + (dy + 3) * k), radius=2 * k, outline=b, width=2 * k)
            d.ellipse((c - 7 * k, c + (dy - 1) * k, c - 5 * k, c + (dy + 1) * k), fill=b)
    if icone == "nuage":  # un nuage : la tâche se fait en ligne, dans le navigateur de l'IA (26/11/2026)
        d.ellipse((c - 11 * k, c - 1 * k, c - 1 * k, c + 9 * k), fill=b)
        d.ellipse((c - 6 * k, c - 8 * k, c + 6 * k, c + 4 * k), fill=b)
        d.ellipse((c + 1 * k, c - 3 * k, c + 11 * k, c + 7 * k), fill=b)
        d.rounded_rectangle((c - 6 * k, c + 2 * k, c + 6 * k, c + 9 * k), radius=1 * k, fill=b)
    if icone == "pc":  # un écran sur son pied : ce PC
        d.rounded_rectangle((c - 10 * k, c - 8 * k, c + 10 * k, c + 5 * k), radius=2 * k, outline=b, width=2 * k)
        d.line((c, c + 5 * k, c, c + 9 * k), fill=b, width=2 * k)
        d.line((c - 5 * k, c + 9 * k, c + 5 * k, c + 9 * k), fill=b, width=2 * k)
    if icone in ("voir", "voir_non"):  # un œil : voir l'écran de l'autre appareil ; barré : revenir sur le mien
        d.ellipse((c - 11 * k, c - 6 * k, c + 11 * k, c + 6 * k), outline=b, width=2 * k)
        d.ellipse((c - 3 * k, c - 3 * k, c + 3 * k, c + 3 * k), fill=b)
        if icone == "voir_non":
            d.line((c - 11 * k, c - 11 * k, c + 11 * k, c + 11 * k), fill=b, width=3 * k)
    if icone in ("son", "muet"):  # haut-parleur ; barré si le son est coupé
        d.polygon([(c - 10 * k, c - 4 * k), (c - 5 * k, c - 4 * k), (c + 1 * k, c - 10 * k), (c + 1 * k, c + 10 * k),
                   (c - 5 * k, c + 4 * k), (c - 10 * k, c + 4 * k)], fill=b)
        if icone == "son":
            d.arc((c - 3 * k, c - 7 * k, c + 8 * k, c + 7 * k), -60, 60, fill=b, width=2 * k)
            d.arc((c - 1 * k, c - 11 * k, c + 12 * k, c + 11 * k), -60, 60, fill=b, width=2 * k)
        else:
            d.line((c - 11 * k, c - 11 * k, c + 11 * k, c + 11 * k), fill=b, width=3 * k)
    if icone == "infos":  # bulle de discussion
        d.rounded_rectangle((c - 10 * k, c - 9 * k, c + 10 * k, c + 6 * k), radius=3 * k, fill=b)
        d.polygon([(c - 6 * k, c + 5 * k), (c - 1 * k, c + 5 * k), (c - 7 * k, c + 11 * k)], fill=b)
        for dy in (-4, 0):
            d.line((c - 6 * k, c + dy * k, c + 6 * k, c + dy * k), fill=_hexa(fond), width=2 * k)
    elif icone == "mode":  # deux ronds qui se croisent : on travaille à deux
        d.ellipse((c - 11 * k, c - 7 * k, c + 3 * k, c + 7 * k), outline=b, width=3 * k)
        d.ellipse((c - 3 * k, c - 7 * k, c + 11 * k, c + 7 * k), outline=b, width=3 * k)
    elif icone == "arret":
        d.rounded_rectangle((c - 7 * k, c - 7 * k, c + 7 * k, c + 7 * k), radius=2 * k, fill=b)
    elif icone == "pause":
        d.rounded_rectangle((c - 7 * k, c - 8 * k, c - 2 * k, c + 8 * k), radius=k, fill=b)
        d.rounded_rectangle((c + 2 * k, c - 8 * k, c + 7 * k, c + 8 * k), radius=k, fill=b)
    elif icone == "lecture":
        d.polygon([(c - 5 * k, c - 9 * k), (c - 5 * k, c + 9 * k), (c + 9 * k, c)], fill=b)
    elif icone in ("repondre", "questions"):  # bulle de discussion avec un « ? » : répondre à l'IA ou lui écrire
        d.rounded_rectangle((c - 11 * k, c - 10 * k, c + 11 * k, c + 6 * k), radius=4 * k, fill=b)
        d.polygon([(c - 6 * k, c + 5 * k), (c, c + 5 * k), (c - 8 * k, c + 12 * k)], fill=b)
        d.text((c, c - 2 * k), "?", fill=_hexa(fond), anchor="mm", font=_police_question(14 * k))
    elif icone == "valider":
        d.line([(c - 9 * k, c), (c - 3 * k, c + 7 * k), (c + 9 * k, c - 7 * k)], fill=b, width=4 * k, joint="curve")
    elif icone == "toujours":  # double coche : pour toujours
        d.line([(c - 11 * k, c), (c - 6 * k, c + 6 * k), (c + 3 * k, c - 6 * k)], fill=b, width=3 * k, joint="curve")
        d.line([(c - 3 * k, c + 1 * k), (c + 1 * k, c + 6 * k), (c + 11 * k, c - 6 * k)], fill=b, width=3 * k, joint="curve")
    elif icone == "refuser":
        d.line((c - 7 * k, c - 7 * k, c + 7 * k, c + 7 * k), fill=b, width=4 * k)
        d.line((c - 7 * k, c + 7 * k, c + 7 * k, c - 7 * k), fill=b, width=4 * k)
    elif icone == "replier":  # deux flèches qui rentrent vers le centre : réduire (un chevron vers le haut se lisait « agrandir »)
        for sx, sy in ((1, -1), (-1, 1)):
            d.line((c + sx * 8 * k, c + sy * 8 * k, c + sx * 2 * k, c + sy * 2 * k), fill=b, width=2 * k)
            d.line([(c + sx * 2 * k, c + sy * 7 * k), (c + sx * 2 * k, c + sy * 2 * k), (c + sx * 7 * k, c + sy * 2 * k)],
                   fill=b, width=2 * k, joint="curve")
    elif icone == "agrandir":  # l'inverse de « replier » : deux flèches qui partent du centre
        for sx, sy in ((1, -1), (-1, 1)):
            d.line((c + sx * 2 * k, c + sy * 2 * k, c + sx * 8 * k, c + sy * 8 * k), fill=b, width=2 * k)
            d.line([(c + sx * 3 * k, c + sy * 8 * k), (c + sx * 8 * k, c + sy * 8 * k), (c + sx * 8 * k, c + sy * 3 * k)],
                   fill=b, width=2 * k, joint="curve")
    if pastille:
        _dessiner_pastille(d, t - 9 * k, 9 * k, 8 * k, pastille, ROUGE, k)
    return im.resize((taille, taille), Image.LANCZOS)


def _dessiner_pastille(d, cx, cy, r, texte_p, couleur, k) -> None:
    from PIL import ImageFont

    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=_hexa(couleur), outline=(255, 255, 255), width=k)
    try:
        police = ImageFont.truetype("segoeuib.ttf", int(r * 1.2))
    except OSError:
        police = ImageFont.load_default()
    d.text((cx, cy), texte_p, fill=(255, 255, 255), font=police, anchor="mm")


def _image_bulle(rouge: str = "", orange: str = ""):
    """La bulle (logo) avec ses pastilles : rouge en haut à gauche (non lus), nombre d'IA en bas à gauche."""
    import base64
    import io

    from PIL import Image, ImageDraw

    from windows_mcp.pocketgeist.icone import BULLE_PNG

    logo = Image.open(io.BytesIO(base64.b64decode(BULLE_PNG))).convert("RGBA").resize((BULLE, BULLE), Image.LANCZOS)
    k = 4
    if not (rouge or orange):
        return logo
    grand = logo.resize((BULLE * k, BULLE * k), Image.LANCZOS)
    d = ImageDraw.Draw(grand)
    if rouge == "💬":  # texte affiché : le petit bouton pour le cacher (caché : la pastille rouge prend sa place)
        c, r = 12 * k, 11 * k
        d.ellipse((c - r, c - r, c + r, c + r), fill=VIOLET, outline=(255, 255, 255, 255), width=k)
        d.rounded_rectangle((c - 6 * k, c - 5 * k, c + 6 * k, c + 3 * k), radius=2 * k, fill=(255, 255, 255, 255))
        d.polygon([(c - 3 * k, c + 2 * k), (c + 1 * k, c + 2 * k), (c - 3 * k, c + 6 * k)], fill=(255, 255, 255, 255))
    elif rouge:
        _dessiner_pastille(d, 12 * k, 12 * k, 11 * k, rouge, ROUGE, k)
    if orange:
        _dessiner_pastille(d, 11 * k, (BULLE - 11) * k, 10 * k, orange, "#6a48e8", k)  # plusieurs IA : leur nombre
    return grand.resize((BULLE, BULLE), Image.LANCZOS)


# ---- élément à entourer pour AToi (UIA, dans son propre fil) -----------------------------------------------------
_rect_element: tuple[int, int, int, int] | None = None


def se_touchent(a, b, marge: int = 0) -> bool:
    """Deux cadres (gauche, haut, droite, bas) se touchent-ils, à [marge] pixels près ?"""
    return a[0] - marge < b[2] and a[2] + marge > b[0] and a[1] - marge < b[3] and a[3] + marge > b[1]


def place_la_plus_proche(actuelle, places, libre):
    """La place la plus proche de l'actuelle où rien ne gêne ; None : il n'y en a pas."""
    return next((p for p in sorted(places, key=lambda p: math.hypot(p[0] - actuelle[0], p[1] - actuelle[1])) if libre(p)), None)


def _chercheur() -> None:
    """Tant qu'une consigne AToi désigne un élément, cherche son cadre dans la fenêtre au premier plan."""
    global _rect_element
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0)
    except Exception as e:
        ignoree("panneau._chercheur", e)
    while True:
        nom = _pg.seance.a_toi_element if _pg.seance.pause == "a_toi" else ""
        trouve = None
        if nom:
            try:
                from windows_mcp.uia.controls import ControlFromPoint, GetForegroundControl, WalkControl

                # un élément sans nom (icône) se désigne par sa position « x,y » (comme sur le téléphone)
                import re as _re

                m = _re.match(r"^\s*(\d+)\s*[,;]\s*(\d+)\s*$", nom)
                if m:
                    x, y = int(m.group(1)), int(m.group(2))
                    c = ControlFromPoint(x, y)
                    r = c.BoundingRectangle if c else None
                    _rect_element = (r.left, r.top, r.right, r.bottom) if r and r.right > r.left else (x - 30, y - 30, x + 30, y + 30)
                    time.sleep(0.5)
                    continue
                # plusieurs noms possibles, séparés par « | » (selon la langue) : le premier trouvé
                elements: list = []
                for c, _ in WalkControl(GetForegroundControl(), True, 30):
                    n = (c.Name or "").strip().lower()
                    r = c.BoundingRectangle
                    if n and r.right > r.left and r.bottom > r.top:
                        elements.append((n, (r.left, r.top, r.right, r.bottom)))
                # d'abord un nom exact (dans l'ordre), sinon un nom qui le contient, mais jamais un bouton qui dit
                # non (leçon du téléphone : « Don't install app » entouré pour « Install »)
                noms = [x.strip().lower() for x in nom.split("|") if x.strip()]
                non = ("don't", "do not", "not now", "cancel", "ne pas", "annuler", "plus tard", "later", "refuser",
                       "deny", "decline", "no thanks", "non merci", "without scan", "sans analy", "don't scan",
                       "ne pas analyser", "skip")
                trouve = next((r for c0 in noms for n, r in elements if n == c0), None) or next(
                    (r for c0 in noms for n, r in elements if c0 in n and len(n) <= len(c0) * 2 + 4
                     and not any(m in n for m in non)), None)
            except Exception as e:
                ignoree("panneau._chercheur", e)
                trouve = None
        _rect_element = trouve
        time.sleep(0.5 if nom else 1.0)


def _boucle() -> None:
    try:
        _boucle_tk()
    except Exception:
        noter("bulle arrêtée : " + traceback.format_exc())


def _boucle_tk() -> None:
    global deplacements
    import tkinter as tk

    from PIL import ImageTk

    racine = tk.Tk()
    racine.withdraw()
    noter("bulle prête")
    _pret.set()
    threading.Thread(target=_chercheur, name="pocketgeist-element", daemon=True).start()
    t = _pg.texte
    s = _pg.seance
    memoire = _lire_etat()
    images: dict = {}

    def flottante(alpha: float = 1.0):
        w = tk.Toplevel(racine)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=CLE)
        w.attributes("-transparentcolor", CLE)
        w.attributes("-alpha", alpha)
        return w

    def ecran():
        z = _zone_travail()
        return z or (0, 0, racine.winfo_screenwidth(), racine.winfo_screenheight())

    etat = {"x": memoire.get("x"), "y": memoire.get("y"), "tirer": None, "deplacee": False, "ouvert": False,
            "boutons": (), "anim": None, "actif": False, "numero": -1, "fin_jusqua": 0.0, "texte_fin": "",
            "pause": None, "cle_texte": None, "cle_boite": None, "places": [], "detail": None, "pouls": 0,
            "img_bulle": None}

    # ================================================================ la bulle (calque Windows : bords lisses)
    from windows_mcp.pocketgeist import calque

    calque.demarrer()
    captures = _pg.R.get("cacher_des_captures", True)
    cb = calque.Calque("Pocketgeist bulle", deplacable=True)
    ce = calque.Calque("Pocketgeist boutons")
    cs = calque.Calque("Pocketgeist surbrillance", souris=False)
    cl = calque.Calque("Pocketgeist travaux")  # plusieurs IA : leur liste (29/12/2026)
    ci = calque.Calque("Pocketgeist info-bulle", souris=False)  # nom et raccourci du bouton survolé
    for c in (cb, ce, cs, cl, ci):
        c.captures(captures)

    def dans_tk(f):
        """Les calques rendent leurs événements dans leur fil : on les traite dans le fil Tk."""
        return lambda *a: commande("appeler", lambda: f(*a))

    def dessiner_bulle(rouge: str, orange: str = "", opacite: float = 1.0, decalage: int = 0):
        """La bulle ; opacite / decalage : le fantôme qui apparaît (monte en se montrant) ou disparaît (s'envole)."""
        cle = (rouge, orange, etat["x"], etat["y"], round(opacite, 2), decalage)
        if etat["img_bulle"] == cle and cb.visible:
            return
        etat["img_bulle"] = cle
        im = _image_bulle(rouge, orange)
        if opacite < 1:
            a = im.getchannel("A").point(lambda v: int(v * max(0.0, opacite)))
            im.putalpha(a)
        cb.montrer(im, etat["x"], etat["y"] + decalage)

    def placer_bulle():
        z = ecran()
        if etat["x"] is None:
            etat["x"], etat["y"] = z[2] - BULLE - 24, int(z[1] + (z[3] - z[1]) * 0.45)
        etat["x"] = max(z[0], min(int(etat["x"]), z[2] - BULLE))
        etat["y"] = max(z[1], min(int(etat["y"]), z[3] - BULLE))
        cb.deplacer(etat["x"], etat["y"])

    # ================================================================ les boutons (éventail, calque Windows)
    ev_origine = {"x": 0, "y": 0, "w": 1, "h": 1}
    survol = {"nom": None, "echelle": {}}

    def calculer_places(n: int) -> list[tuple[float, float]]:
        """Centres des boutons (écran), pour n boutons : un éventail vers le centre de l'écran, entier dans l'écran."""
        z = ecran()
        cx, cy = etat["x"] + BULLE / 2, etat["y"] + BULLE / 2
        mx, my = (z[0] + z[2]) / 2, (z[1] + z[3]) / 2
        marge, demi = 8, BOUTON / 2

        # jamais sur le texte, et toujours aux mêmes places : la place de la boîte est gardée, qu'il y ait du texte ou non
        w, h = LARGEUR_TEXTE + 10, HAUTEUR_BOITE + 16
        x = etat["x"] + BULLE - w if cx > mx else etat["x"]
        x = max(z[0] + 8, min(x, z[2] - w - 8))
        dessous, dessus = etat["y"] + BULLE + 6, etat["y"] - h - 6
        y = dessous if (cy < my and dessous + h <= z[3]) or dessus < z[1] else dessus
        rt = (x, y, x + w, y + h)
        reel = rect_texte()
        if reel:  # un très long texte dépasse de la place gardée
            rt = (min(rt[0], reel[0]), min(rt[1], reel[1]), max(rt[2], reel[2]), max(rt[3], reel[3]))

        def dans(c):
            if not all(z[0] + marge + demi <= x <= z[2] - marge - demi and z[1] + marge + demi <= y <= z[3] - marge - demi
                       for x, y in c):
                return False
            # jamais sur le texte (il reste collé à la bulle ; les boutons sortent ailleurs)
            return not rt or all(x + demi + 6 < rt[0] or x - demi - 6 > rt[2] or y + demi + 6 < rt[1] or y - demi - 6 > rt[3]
                                 for x, y in c)

        dir0 = math.atan2(my - cy, mx - cx)
        for r in (70, 74, 78, 82, 86, 94, 104):  # au plus près de la bulle
            ecart = 0.0 if n <= 1 else max(2 * math.asin(min(1.0, (demi + 5) / r)), math.radians(50 if n <= 3 else 0))
            for pas in range(37):
                for sens in (1, -1):
                    a0 = dir0 + sens * math.radians(5 * pas)
                    c = [(cx + math.cos(a0 + (k - (n - 1) / 2) * ecart) * r,
                          cy + math.sin(a0 + (k - (n - 1) / 2) * ecart) * r) for k in range(n)]
                    if dans(c):
                        return c
        # en ligne : vers le haut, le bas, la gauche ou la droite, la première qui tient et évite le texte
        lignes = [[(cx, cy + v * (60 + k * 52)) for k in range(n)] for v in ((1, -1) if cy < my else (-1, 1))]
        lignes += [[(cx + v * (60 + k * 52), cy) for k in range(n)] for v in ((1, -1) if cx < mx else (-1, 1))]
        # bulle collée à un bord : la ligne sur le côté, ramenée dans l'écran (leçon du 06/11/2026 : tout en bas, les
        # boutons finissaient sous le texte)
        yb = min(max(cy, z[1] + marge + demi), z[3] - marge - demi)
        xb = min(max(cx, z[0] + marge + demi), z[2] - marge - demi)
        lignes += [[(cx + v * (60 + k * 52), yb) for k in range(n)] for v in ((-1, 1) if cx > mx else (1, -1))]
        lignes += [[(xb, cy + v * (60 + k * 52)) for k in range(n)] for v in ((-1, 1) if cy > my else (1, -1))]
        # sur deux rangées si la ligne est trop longue
        moitie = (n + 1) // 2
        for v in ((-1, 1) if cx > mx else (1, -1)):
            lignes.append([(cx + v * (60 + (k % moitie) * 52), yb - (k // moitie) * 52) for k in range(n)])
        return next((c for c in lignes if dans(c)), lignes[-1 if cx > mx else 0])

    def boutons_voulus() -> tuple[str, ...]:
        if s.demande_droit:
            return ("son", "toujours", "refuser", "valider")
        from windows_mcp.pocketgeist import distant

        if s.demande_en_cours():
            if s.choix_appareil:  # après ✓ : où faire la tâche ? (décidé le 08/11/2026 : le choix se fait dans la bulle)
                return ("refuser", "ici", "appli")
            return ("son", "refuser", "valider")
        s.choix_appareil = False
        if s.distant and s.pause == "a_toi" and s.a_toi_ouvert:  # je suis dans l'écran du NAS : ✓ « J'ai fini »
            return ("son", "voir", "arret", "fini")
        if s.pause == "question":  # l'IA a une question : un bouton « Répondre » (▶ « Reprendre » n'avait pas de sens)
            return ("son", "voir", "arret", "repondre") if s.distant else ("son", "repondre", "arret")
        # le bouton des échanges est toujours là : écrire à l'IA à tout moment (26/11/2026)
        return (("son", "voir", "questions", "arret", "lecture" if s.pause else "pause") if s.distant
                else ("son", "questions", "arret", "lecture" if s.pause else "pause"))

    def image(nom: str) -> object:
        cache = images.setdefault("boutons", {})
        pastille = ""
        if nom == "infos" and not _pg.R.get("texte_visible", True):
            n = max(1, s.non_lus)
            pastille = "9+" if n > 9 else str(n)
        fond = {"infos": VIOLET if _pg.R.get("texte_visible", True) else GRIS, "arret": ROUGE, "pause": GRIS, "son": GRIS, "appareil": GRIS,
                "voir": (("#d9a528" if etat["pouls"] % 2 == 0 else "#f2c65a") if (s.distant and s.active() and not s.pause) else GRIS),  # l'IA travaille sur le navigateur du NAS : l'œil pulse en jaune
                "mode": VIOLET if _pg.A_DEUX else GRIS, "toujours": "#22a06b",
                "lecture": VIOLET if etat["pouls"] % 2 == 0 else "#9b82ff",
                "repondre": ("#d9a528" if etat["pouls"] % 2 == 0 else "#f2c65a"), "valider": "#22a06b", "fini": "#22a06b", "ici": VIOLET, "appli": VIOLET,
                "refuser": ROUGE, "questions": GRIS}.get(nom, GRIS)  # un bouton sans couleur prévue ne doit jamais faire planter le dessin (30/11/2026)
        from windows_mcp.pocketgeist import distant as _d

        icone = ("muet" if nom == "son" and not _pg.R.get("sons", True) else ("pc" if s.distant else "nas") if nom == "appareil"
                 else "voir_non" if nom == "voir" and _d.bureau_devant() else "valider" if nom == "fini" else "pc" if nom == "ici" else "nuage" if nom == "appli" else nom)
        cle = (icone, fond, pastille)
        if cle not in cache:
            cache[cle] = _image_bouton(icone, fond, pastille)  # image Pillow (RGBA), assemblée pour le calque
        return cache[cle]

    def dessiner_boutons(progres: float):
        """Une image (RGBA) avec tous les boutons ; le bouton survolé grossit un peu. Redessinée s'il y a du nouveau."""
        from PIL import Image

        echelles = tuple(round(survol["echelle"].get(n, 1.0), 2) for n in etat["boutons"])
        cle = (round(progres, 3), tuple(etat["boutons"]), tuple(etat["places"]),
               tuple(id(image(n)) for n in etat["boutons"]), echelles)
        if cle == etat.get("cle_boutons"):
            return
        etat["cle_boutons"] = cle
        toile = Image.new("RGBA", (ev_origine["w"], ev_origine["h"]), (0, 0, 0, 0))
        cx, cy = etat["x"] + BULLE / 2, etat["y"] + BULLE / 2
        for nom, (px, py), e in zip(etat["boutons"], etat["places"], echelles):
            im = image(nom)
            if e != 1.0:
                n = int(BOUTON * e)
                im = im.resize((n, n), Image.LANCZOS)
            x = cx + (px - cx) * progres - ev_origine["x"]
            y = cy + (py - cy) * progres - ev_origine["y"]
            toile.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))
            if nom in LIBELLES_CHOIX and progres > 0.6:  # le nom écrit sous le bouton
                from PIL import ImageDraw, ImageFont

                try:
                    f = ImageFont.truetype("seguisb.ttf", 12)
                except Exception:
                    f = ImageFont.load_default()
                texte = LIBELLES_CHOIX[nom]()
                dr = ImageDraw.Draw(toile)
                l = dr.textlength(texte, font=f)
                tx, ty = int(x - l / 2), int(y + BOUTON / 2 + 3)
                dr.rounded_rectangle((tx - 6, ty - 2, tx + l + 6, ty + 16), radius=8, fill=(19, 16, 30, 230))
                dr.text((tx, ty), texte, font=f, fill=(255, 255, 255, 255))
        ce.montrer(toile, ev_origine["x"], ev_origine["y"])

    def sous(x, y):
        for nom, (px, py) in zip(etat["boutons"], etat["places"]):
            if x is not None and math.hypot(x - px, y - py) <= BOUTON / 2 + 2:
                return nom
        return None

    def clic_eventail(x, y):
        """Le clic est repéré à sa position : le bouton dessous, s'il y en a un."""
        if etat["ouvert"]:
            nom = sous(x, y)
            if nom and not etat.get("clic_pris"):
                # on voit quel bouton est pris : il gonfle, puis il agit (l'éventail se referme souvent tout de suite)
                etat["clic_pris"] = True
                survol["echelle"][nom] = 1.34
                dessiner_boutons(1.0)

                def agir():
                    etat["clic_pris"] = False
                    clic_bouton(nom)

                racine.after(110, agir)

    def survoler(x, y):
        survol["nom"] = sous(x, y) if etat["ouvert"] else None

    ce.sur_clic = dans_tk(clic_eventail)
    ce.sur_survol = dans_tk(survoler)

    INFOS = {
        "infos": (t("Montrer / cacher le texte", "Show / hide the text", "Mostrar / ocultar el texto"), "Ctrl+Alt+M"),
        "appareil": (t("Le faire plutôt sur l'autre appareil", "Do it on the other device instead",
                        "Hacerlo mejor en el otro dispositivo"), ""),
        "voir": (t("Voir le navigateur dans le cloud", "See the browser in the cloud", "Ver el navegador en la nube"), ""),
        "son": (t("Couper / remettre le son", "Mute / unmute the sounds", "Silenciar / activar los sonidos"), ""),
        "mode": (t("Changer de mode (je reprends la main / à deux)", "Switch mode (I take over / together)", "Cambiar de modo (retomo el control / a dos)"), "Ctrl+Alt+D"),
        "arret": (t("Arrêter l'IA", "Stop the AI", "Detener la IA"), "Ctrl+Alt+S"),
        "pause": (t("Pause", "Pause", "Pausa"), "Ctrl+Alt+P"),
        "lecture": (t("Reprendre", "Resume", "Reanudar"), "Ctrl+Alt+P"),
        "repondre": (t("Répondre à la question", "Answer the question", "Responder a la pregunta"), ""),
        "questions": (t("Écrire à l'IA", "Write to the AI", "Escribir a la IA"), ""),
        "valider": (t("Autoriser", "Allow", "Permitir"), ""),
        "ici": (t("Faire la tâche sur ce PC", "Do it on this PC", "Hacerlo en este PC"), ""),
        "appli": (t("Faire la tâche dans le navigateur de l'IA, dans le cloud", "Do it in the AI's browser, in the cloud", "Hacerlo en el navegador de la IA, en la nube"), ""),
        "fini": (t("J'ai fini", "I'm done", "He terminado"), ""),
        "toujours": (t("Pour toujours", "Always", "Siempre"), "Ctrl+Alt+A"),
        "refuser": (t("Refuser", "Decline", "Rechazar"), ""),
    }

    def info_bulle():
        """Le nom et le raccourci du bouton survolé, dans une petite étiquette du côté opposé à la bulle."""
        nom = survol["nom"] if etat["ouvert"] else None
        flash = s.flash if s.flash and time.monotonic() < s.flash[1] else None
        if not flash and (not nom or nom not in etat["boutons"]):
            if ci.visible:
                ci.cacher()
                etat["info"] = None
            return
        if flash:  # le mode qu'on vient de choisir, au-dessus de la bulle
            nom, px, py = flash[0], etat["x"] + BULLE / 2, etat["y"] - 8
        else:
            px, py = etat["places"][etat["boutons"].index(nom)]
        if etat.get("info") == (nom, px, py):
            return
        etat["info"] = (nom, px, py)
        from PIL import Image, ImageDraw, ImageFont

        k = 2
        titre, raccourci = (nom, "") if flash else INFOS[nom]
        try:
            f1 = ImageFont.truetype("seguisb.ttf", 15 * k)  # le fichier s'appelle bien « seguisb » : avec un autre nom, Pillow
            f2 = ImageFont.truetype("segoeui.ttf", 14 * k)  # retombait sur sa police de secours, minuscule (retour du 06/11/2026)
        except OSError:
            f1 = f2 = ImageFont.load_default(15 * k)
        w1 = f1.getbbox(titre)[2]
        w2 = f2.getbbox(raccourci)[2] if raccourci else 0
        w, h = w1 + (w2 + 10 * k if raccourci else 0) + 24 * k, 32 * k
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=_hexa(FOND) + (240,), outline=_hexa(VIOLET) + (200,),
                            width=k)
        d.text((12 * k, h // 2), titre, font=f1, fill=(242, 238, 255), anchor="lm")
        if raccourci:
            d.text((12 * k + w1 + 10 * k, h // 2), raccourci, font=f2, fill=_hexa(ACCENT), anchor="lm")
        im = im.resize((w // k, h // k), Image.LANCZOS)
        cx, cy = etat["x"] + BULLE / 2, etat["y"] + BULLE / 2
        dx, dy = px - cx, py - cy
        n = math.hypot(dx, dy) or 1
        ex, ey = px + dx / n * (BOUTON * 0.62 + im.width / 2 + 2), py + dy / n * (BOUTON * 0.62 + im.height / 2 + 2)
        z = ecran()
        x = int(max(z[0] + 4, min(ex - im.width / 2, z[2] - im.width - 4)))
        y = int(max(z[1] + 4, min(ey - im.height / 2, z[3] - im.height - 4)))
        ci.montrer(im, x, y)

    def animer_survol() -> bool:
        """Le bouton survolé grossit en douceur (1 → 1,14), les autres reviennent ; vrai tant que ça bouge."""
        bouge = False
        for nom in etat["boutons"]:
            cible = 1.14 if nom == survol["nom"] else 1.0
            e = survol["echelle"].get(nom, 1.0)
            if abs(e - cible) > 0.005:
                survol["echelle"][nom] = e + (cible - e) * 0.45
                bouge = True
            else:
                survol["echelle"][nom] = cible
        return bouge

    def ouvrir_boutons():
        noms = boutons_voulus()
        etat["boutons"] = noms
        etat["places"] = calculer_places(len(noms))
        xs = [p[0] for p in etat["places"]] + [etat["x"] + BULLE / 2]
        ys = [p[1] for p in etat["places"]] + [etat["y"] + BULLE / 2]
        x0, y0 = int(min(xs) - BOUTON * 0.6 - 4), int(min(ys) - BOUTON * 0.6 - 4)
        x1, y1 = int(max(xs) + BOUTON * 0.6 + 4), int(max(ys) + BOUTON * 0.6 + 4)
        if any(n in LIBELLES_CHOIX for n in noms):  # place pour les noms écrits sous les boutons
            x0, x1, y1 = x0 - 34, x1 + 34, y1 + 24
        ev_origine.update(x=x0, y=y0, w=x1 - x0, h=y1 - y0)
        etat["ouvert"] = True
        etat["cle_boutons"] = None
        debut = time.monotonic()

        def pas():
            p = min(1.0, (time.monotonic() - debut) / 0.22)
            dessiner_boutons(1 - (1 - p) ** 3)  # décélération
            if p < 1 and etat["ouvert"]:
                etat["anim"] = racine.after(15, pas)
            else:
                etat["anim"] = None
                noter_zone()

        if etat["anim"]:
            racine.after_cancel(etat["anim"])
        pas()

    def fermer_boutons(force: bool = False):
        if not etat["ouvert"]:
            return
        if not force and s.pause and s.active():
            return  # en pause, les boutons restent : on voit qu'il faut appuyer sur ▶
        etat["ouvert"] = False
        if etat["anim"]:
            racine.after_cancel(etat["anim"])
            etat["anim"] = None
        debut = time.monotonic()

        def pas():
            p = min(1.0, (time.monotonic() - debut) / 0.16)
            dessiner_boutons((1 - p) ** 2)
            if p < 1 and not etat["ouvert"]:
                racine.after(15, pas)
            elif not etat["ouvert"]:
                ce.cacher()
                survol["nom"] = None
                noter_zone()

        pas()

    def clic_bouton(nom: str):
        if s.demande_droit and nom in ("valider", "toujours", "refuser"):
            s.repondre_droit({"valider": "seance", "toujours": "toujours", "refuser": "non"}[nom])
            fermer_boutons(force=True)
            return maj()
        if nom == "infos":
            visible = not _pg.R.get("texte_visible", True)
            _pg.regler(texte_visible=visible)
            if visible:
                s.non_lus = 0
            etat["cle_texte"] = etat["cle_boite"] = None
        elif nom == "appareil":
            s.choisir_autre_appareil()
            fermer_boutons(force=True)
        elif nom == "voir":
            from windows_mcp.pocketgeist import distant

            distant.ouvrir_vue()  # le vrai écran du NAS : l'onglet déjà ouvert, sinon un nouveau
            fermer_boutons(force=True)
        elif nom == "son":
            actifs = not _pg.R.get("sons", True)
            _pg.regler(sons=actifs)
            s.flash = (t("Son remis", "Sounds on", "Sonido activado") if actifs else t("Son coupé", "Sounds off", "Sonido desactivado"),
                       time.monotonic() + 2.5)
            etat["replie"] = True
            if not s.demande_droit:
                fermer_boutons(force=True)
        elif nom == "mode":
            s.changer_mode()
            etat["cle_texte"] = etat["cle_boite"] = None
            images.get("boutons", {}).clear()
            etat["replie"] = True
            if not s.demande_droit:
                fermer_boutons(force=True)
        elif nom == "arret":
            arreter_tout()
            fermer_boutons(force=True)
        elif nom == "pause":
            s.mettre_en_pause("manuelle")
            etat["replie"] = True
            fermer_boutons(force=True)
        elif nom == "lecture" and s.distant and s.pause == "a_toi":  # mon tour : ▶ m'emmène dans l'écran du NAS
            s.a_toi_ouvert = True
            from windows_mcp.pocketgeist import fenetre as _f

            _f.ouvrir("ecran")
        elif nom in ("repondre", "questions"):  # la page des échanges : répondre à l'IA, ou lui écrire
            from windows_mcp.pocketgeist import fenetre as _f

            if nom == "questions":
                s.ouvrir_les_echanges()  # l'IA attend pendant que j'écris

            threading.Thread(target=_f.ouvrir, args=("question",), daemon=True).start()
            fermer_boutons(force=True)
        elif nom in ("lecture", "fini"):
            s.reprendre()
            fermer_boutons(force=True)
        elif nom == "valider" and s.demande_en_cours() and distant_relie() and s.web_possible and not s.distant:  # ✓ puis : cet appareil, ou via l'appli
            s.choix_appareil = True
            s.flash = (t("Où faire la tâche ?", "Where should it be done?", "¿Dónde hacerlo?"), time.monotonic() + 6)
            fermer_boutons(force=True)
            racine.after(220, lambda: (etat.update(replie=False), ouvrir_boutons()))
        elif nom in ("ici", "appli"):
            s.choix_appareil = False
            # la demande vient de ce PC (outils du PC) ou du navigateur de l'IA (s.distant)
            from windows_mcp.pocketgeist import distant as _dist, fenetre as _f

            if nom == "ici" and not s.distant:
                s.accepter()
            elif nom == "ici":
                s.choisir_autre_appareil()
            elif s.distant:  # via l'appli : la séance est sur le navigateur de l'IA, l'appli s'ouvre dessus
                s.accepter()
                threading.Thread(target=_f.ouvrir, args=("ecran",), daemon=True).start()
            else:  # l'IA va passer sur le navigateur : sa demande sera déjà acceptée ici, et l'appli s'ouvrira dessus
                _dist.pre_accord = time.monotonic() + 180
                s.choisir_autre_appareil()
            fermer_boutons(force=True)
        elif nom == "valider":
            s.accepter()
            fermer_boutons(force=True)
        elif nom == "refuser":
            s.refuser()
            fermer_boutons(force=True)
        maj()

    # ---- la bulle : glisser = déplacer (le calque la suit lui-même, sans à-coups), clic = boutons ----
    # ================================================================ plusieurs IA : la liste (29/12/2026)
    lt = {"ouverte": False, "cle": None, "zones": [], "survol": "", "travaux": [], "signales": set(), "alpha": 1.0, "a": 0.0}

    def maj_liste():
        """Leur nombre sur la bulle ; la liste s'ouvre seule quand une IA qui n'est pas celle de la bulle attend la personne."""
        from windows_mcp.pocketgeist import travaux

        l = lt["travaux"] = travaux.liste()
        attendent = {x["cle"] + x["etat"] for x in l if travaux.attend(x) and not x["principal"]}
        nouvelle, lt["signales"] = attendent - lt["signales"], attendent
        if nouvelle and not lt["ouverte"] and not etat["tirer"]:
            ouvrir_liste()
        if len(l) < 2 or not cb.visible or etat["tirer"]:
            fermer_liste()
        if lt["ouverte"]:
            dessiner_liste()

    def ouvrir_liste():
        if etat["ouvert"]:
            fermer_boutons(force=True)
            etat["replie"] = True
        lt.update(ouverte=True, cle=None, a=time.monotonic())

    def fermer_liste():
        if lt["ouverte"]:
            lt.update(ouverte=False, cle=None, survol="")
            cl.cacher()
            etat["replie"] = False

    def dessiner_liste():
        from windows_mcp.pocketgeist import travaux

        p = min(1.0, (time.monotonic() - lt["a"]) / 0.16)
        cle = (repr(lt["travaux"]), lt["survol"], etat["x"], etat["y"], round(p, 2))
        if cle == lt["cle"]:
            return
        lt["cle"] = cle
        im, lt["zones"] = travaux.dessiner(lt["travaux"], lt["survol"])
        z = ecran()
        x = max(z[0] + 8, min(etat["x"] + BULLE // 2 - im.width // 2, z[2] - im.width - 8))
        bas = etat["y"] + BULLE + 8
        y = bas if bas + im.height <= z[3] - 8 else max(z[1] + 8, etat["y"] - im.height - 8)
        cl.montrer(im, int(x), int(y + 8 * (1 - p)), max(0.05, p))

    def dans_liste(x, y):
        if x is None or not cl.rect():
            return None
        g, h = cl.rect()[:2]
        return next(((c, n) for x0, y0, x1, y1, c, n in lt["zones"] if x0 <= x - g < x1 and y0 <= y - h < y1), None)

    def clic_liste(x, y):
        from windows_mcp.pocketgeist import travaux

        c = dans_liste(x, y)
        if not c:
            return
        if c[1] == "ouvrir":
            fermer_liste()
            ouvrir_boutons()
            return
        x_ = next((x for x in lt["travaux"] if x["cle"] == c[0]), None)
        if x_ and c[1] in travaux.gestes(x_):
            travaux.agir(x_, c[1])
            if c[1] in ("voir", "repondre"):
                fermer_liste()

    def survoler_liste(x, y):
        c = dans_liste(x, y)
        lt["survol"] = "|".join(c) if c else ""

    cl.sur_clic = dans_tk(clic_liste)
    cl.sur_survol = dans_tk(survoler_liste)

    def appui():
        etat["tirer"] = True

    def tirer(x, y):
        if etat["ouvert"]:
            etat["rouvrir"] = True  # les boutons reviennent au lâcher, replacés autour de la bulle et du texte
            etat["ouvert"] = False
            ce.cacher()
        etat["x"], etat["y"] = x, y
        etat["img_bulle"] = None
        placer_texte()
        noter_zone()

    def lacher(x, y, deplacee):
        global deplacements
        etat["tirer"] = None
        etat["x"], etat["y"] = x, y
        etat["img_bulle"] = None
        deplacements += 1
        _ecrire_etat({"x": etat["x"], "y": etat["y"]})
        placer_bulle()
        if s.pause or s.demande_en_cours() or etat.pop("rouvrir", False):
            ouvrir_boutons()
        etat["cle_texte"] = None
        maj()

    def clic_bulle(x, y):
        etat["tirer"] = None
        if math.hypot(x - etat["x"] - 12, y - etat["y"] - 12) <= 15:  # le petit bouton 💬 : une touche, pas deux
            clic_bouton("infos")
            return
        if lt["ouverte"]:
            fermer_liste()
        elif etat["ouvert"]:
            fermer_boutons()
        elif len(lt["travaux"]) > 1:  # plusieurs IA : la liste d'abord ; une seule : ses boutons, comme toujours
            ouvrir_liste()
        else:
            ouvrir_boutons()
        etat["cle_texte"] = None
        maj()

    cb.sur_appui = lambda: commande("appeler", appui)
    cb.sur_deplace = dans_tk(tirer)
    cb.sur_lache = dans_tk(lacher)
    cb.sur_clic = dans_tk(clic_bulle)

    # ================================================================ le texte sous la bulle
    fi = flottante(0.93)
    toile_t = tk.Canvas(fi, bg=CLE, highlightthickness=0, bd=0)
    toile_t.pack()
    police = ("Segoe UI Semibold", 10)
    boite = tk.Text(toile_t, bg=CARTE, fg="#e4defa", bd=0, highlightthickness=0, wrap="word", font=("Segoe UI", 10),
                    padx=2, pady=2, cursor="arrow", spacing1=3, spacing3=3)
    boite.tag_configure("num", foreground="#9d8fd0", font=("Segoe UI Semibold", 9))
    boite.tag_configure("courant", foreground="#ffffff", font=("Segoe UI Semibold", 10))
    replier = tk.Canvas(toile_t, width=28, height=28, bg=CARTE, highlightthickness=0, bd=0, cursor="hand2")
    images["replier"] = ImageTk.PhotoImage(_image_bouton("replier", GRIS, lisere=VIOLET, taille=28, derriere=CARTE))
    replier.create_image(14, 14, image=images["replier"])
    agrandir = tk.Canvas(toile_t, width=28, height=28, bg=FOND, highlightthickness=0, bd=0, cursor="hand2")
    images["agrandir"] = ImageTk.PhotoImage(_image_bouton("agrandir", GRIS, lisere=VIOLET, taille=28, derriere=FOND))
    agrandir.create_image(14, 14, image=images["agrandir"])
    agrandir.bind("<ButtonRelease-1>", lambda e: basculer_detail(True))

    def molette(e):
        boite.yview_scroll(int(-e.delta / 120) * 2, "units")
        return "break"

    boite.bind("<MouseWheel>", molette)
    toile_t.bind("<MouseWheel>", molette)
    boite.bind("<Key>", lambda e: "break")

    def arrondi(toile, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y1 + r, x1, y1]
        return toile.create_polygon(pts, smooth=True, **kw)

    def texte_courant() -> tuple[str, bool]:
        """(texte, est un état) : ce que fait l'IA, ou ce que la personne doit faire."""
        qui = s.qui()
        maintenant = time.monotonic()
        from windows_mcp.pocketgeist import tutoriel

        if etat["fin_jusqua"]:
            return etat["texte_fin"], True
        droit = s.demande_droit
        if droit:
            a, b, c = _pg.nom_droit(droit["cle"])
            pq = droit["raison"].rstrip(". ")
            return t(f"{qui} voudrait {a}" + (f" : « {pq} »" if pq else "") + ". Clique sur ✓ pour cette fois, ✓✓ pour toujours, ✕ pour refuser",
                     f"{qui} would like to {b}" + (f": “{pq}”" if pq else "") + ". Click ✓ for this time, ✓✓ for always, ✕ to decline",
                     f"{qui} quiere {c}" + (f": «{pq}»" if pq else "") + ". Pulsa ✓ para esta vez, ✓✓ para siempre, ✕ para rechazar"), True
        # la phrase dit où la tâche va se faire (26/11/2026) : dans le cloud, au choix (la question vient après ✓), ou ici
        from windows_mcp.pocketgeist import distant as _dist

        rs = (s.raison_demande or "").rstrip(". ")
        cite_fr, cite_en, cite_es = (f" : « {rs} »", f": “{rs}”", f": «{rs}»") if rs else ("", "", "")
        if s.demande_en_cours() and s.choix_appareil:
            r = t("Où faire la tâche : sur ce PC ou dans le cloud ?", "Where should this be done: on this PC or in the cloud?",
                  "¿Dónde hacer la tarea: en este PC o en la nube?"), True
        elif s.demande_en_cours() and s.rebours_fin:
            n = max(0, math.ceil(s.rebours_fin - maintenant))
            r = t(f"{qui} commence sur ce PC dans {n} s. Clique sur la bulle pour refuser", f"{qui} starts on this PC in {n} s. Click the bubble to decline",
                  f"{qui} empieza en este PC en {n} s. Pulsa la burbuja para rechazar"), True
        elif s.demande_en_cours() and s.distant:
            r = t(f"{qui} veut utiliser son navigateur dans le cloud{cite_fr}. Clique sur la bulle pour autoriser ou refuser",
                  f"{qui} wants to use its browser in the cloud{cite_en}. Click the bubble to allow or decline",
                  f"{qui} quiere usar su navegador en la nube{cite_es}. Pulsa la burbuja para permitir o rechazar"), True
        elif s.demande_en_cours() and s.web_possible and _dist.voir:
            r = (t(f"{qui} veut faire ceci{cite_fr}. Clique sur la bulle pour autoriser ou refuser",
                   f"{qui} wants to do this{cite_en}. Click the bubble to allow or decline",
                   f"{qui} quiere hacer esto{cite_es}. Pulsa la burbuja para permitir o rechazar") if rs else
                 t(f"{qui} demande ton accord pour une tâche. Clique sur la bulle pour autoriser ou refuser",
                   f"{qui} asks for your consent for a task. Click the bubble to allow or decline",
                   f"{qui} pide tu permiso para una tarea. Pulsa la burbuja para permitir o rechazar")), True
        elif s.demande_en_cours():
            r = t(f"{qui} demande à piloter ce PC{cite_fr}. Clique sur la bulle pour autoriser ou refuser",
                  f"{qui} asks to control this PC{cite_en}. Click the bubble to allow or decline",
                  f"{qui} pide controlar este PC{cite_es}. Pulsa la burbuja para permitir o rechazar"), True
        elif s.pause == "a_toi" and s.distant:
            r = t(f"À toi, dans le cloud : {s.a_toi_texte}. Clique sur ▶ pour ouvrir le navigateur, puis ✓ quand c'est fait",
                  f"Your turn, in the cloud: {s.a_toi_texte}. Click ▶ to open the browser, then ✓ when it is done",
                  f"Te toca, en la nube: {s.a_toi_texte}. Pulsa ▶ para abrir el navegador y luego ✓ cuando esté hecho"), True
        elif s.pause == "a_toi":
            r = t(f"À toi : {s.a_toi_texte}. Puis appuie sur ▶ pour que {qui} reprenne",
                  f"Your turn: {s.a_toi_texte}. Then press ▶ so {qui} can continue",
                  f"Te toca: {s.a_toi_texte}. Luego pulsa ▶ para que {qui} siga"), True
        elif s.pause == "question":
            q = s.question_texte
            q = q.rstrip() + ("" if q.rstrip()[-1:] in ".?!" else ".")
            r = t(f"❓ {qui} a une question : {q} Clique sur le bouton jaune Répondre", f"❓ {qui} has a question: {q} Click the yellow Answer button",
                  f"❓ {qui} tiene una pregunta: {q} Pulsa el botón amarillo Responder"), True
        elif s.pause == "ecran":
            r = t(f"{qui} a besoin de l'écran : appuie sur ▶ quand tu le lui laisses", f"{qui} needs the screen: press ▶ when you hand it over",
                  f"{qui} necesita la pantalla: pulsa ▶ cuando se la dejes"), True
        elif s.active() and not s.outil_en_cours and maintenant - s._derniere > 60:
            n = int((maintenant - s._derniere) // 60)
            r = t(f"{qui} ne donne plus de nouvelles depuis {n} min. Sans nouvelles à 3 min, Pocketgeist arrêtera",
                  f"{qui} has not been heard from for {n} min. With no news at 3 min, Pocketgeist will stop",
                  f"{qui} no da señales desde hace {n} min. Sin noticias a los 3 min, Pocketgeist se detendrá"), True
        elif s.pause and not (tutoriel.en_cours and s.consigne):
            r = t(f"En pause : {qui} attend. Appuie sur ▶ pour reprendre", f"Paused: {qui} is waiting. Press ▶ to resume",
                  f"En pausa: {qui} espera. Pulsa ▶ para reanudar"), True
        elif s.consigne and s.annonces:
            r = s.annonces[-1], True
        else:
            r = (s.annonces[-1] if s.annonces else t(f"{qui} réfléchit", f"{qui} is thinking", f"{qui} está pensando")), False
        # l'IA travaille dans le cloud : on le dit toujours, une seule fois (« À toi, dans le cloud » le dit déjà)
        if s.distant and s.active() and not s.demande_en_cours() and s.pause != "a_toi":
            from windows_mcp.pocketgeist import distant as _d

            n = f" ({_d.nom})" if _d.nom else ""  # le nom vient de l'appareil distant ; sans nom, rien entre parenthèses
            r = (t(f"☁ Sur le navigateur de l'IA{n} : ", f"☁ On the AI's browser{n}: ", f"☁ En el navegador de la IA{n}: ") + r[0], r[1])
        return r

    def touche_texte() -> bool:
        """Le texte a grandi (boîte ouverte…) et touche maintenant un bouton sorti : les boutons se replacent."""
        rt = rect_texte()
        return bool(rt) and any(r[0] < rt[2] and r[2] > rt[0] and r[1] < rt[3] and r[3] > rt[1]
                                for r in zones_boutons(etat["places"]))

    def zones_boutons(places) -> list[tuple[int, int, int, int]]:
        d = BOUTON / 2 + 6
        return [(int(x - d), int(y - d), int(x + d), int(y + d)) for x, y in places]

    def rect_texte() -> tuple[int, int, int, int] | None:
        """Le texte est toujours collé à la bulle : dessous (dessus si la bulle est en bas de l'écran) ;
        ce sont les boutons qui sortent ailleurs (calculer_places l'évite)."""
        if not _pg.R.get("texte_visible", True) or not (s.active() or s.demande_en_cours() or etat["fin_jusqua"]):
            return None
        z = ecran()
        # la taille demandée n'est à jour qu'après ce calcul : sans lui, la fenêtre gardait la taille du texte d'avant et
        # le message était coupé jusqu'à un clic (05/11/2026)
        toile_t.update_idletasks()
        w, h = toile_t.winfo_reqwidth(), toile_t.winfo_reqheight()  # (avant le premier texte, cget donne « 10c »)
        bx, by = etat["x"], etat["y"]
        a_droite = bx + BULLE / 2 > (z[0] + z[2]) / 2
        x = bx + BULLE - w if a_droite else bx
        x = max(z[0] + 8, min(x, z[2] - w - 8))
        dessous, dessus = by + BULLE + 6, by - h - 6
        y = dessous if (by + BULLE / 2 < (z[1] + z[3]) / 2 and dessous + h <= z[3]) or dessus < z[1] else dessus
        return int(x), int(y), int(x + w), int(y + h)

    def placer_texte():
        if not fi.winfo_viewable() and not etat.get("place_force"):
            return
        r = rect_texte()
        if r:
            fi.geometry(f"{r[2] - r[0]}x{r[3] - r[1]}+{r[0]}+{r[1]}")
        cb.devant()  # la bulle et ses boutons toujours devant le texte (sinon le texte capte les clics)
        if etat["ouvert"]:
            ce.devant()

    def raccourcis() -> str:
        mode = t("À deux", "Together", "A dos") if _pg.A_DEUX else t("Pause si je touche", "Pause when I touch", "Pausa si toco")
        if not _pg.R.get("aide_visible", True):
            return t("Ctrl+Alt+H montrer les raccourcis", "Ctrl+Alt+H show the shortcuts", "Ctrl+Alt+H mostrar los atajos")
        if s.demande_droit:
            return t("Ctrl+Alt+Y cette session · Ctrl+Alt+A toujours · Ctrl+Alt+N non",
                     "Ctrl+Alt+Y this session · Ctrl+Alt+A always · Ctrl+Alt+N no",
                     "Ctrl+Alt+Y esta sesión · Ctrl+Alt+A siempre · Ctrl+Alt+N no")
        if s.demande_en_cours():
            return t("Ctrl+Alt+Y autoriser · Ctrl+Alt+N refuser · Ctrl+Alt+H cacher",
                     "Ctrl+Alt+Y allow · Ctrl+Alt+N refuse · Ctrl+Alt+H hide",
                     "Ctrl+Alt+Y permitir · Ctrl+Alt+N rechazar · Ctrl+Alt+H ocultar")
        return t(f"✦ {mode} · Ctrl+Alt+P pause · Ctrl+Alt+S arrêter · Ctrl+Alt+D changer de mode · Ctrl+Alt+H cacher",
                 f"✦ {mode} · Ctrl+Alt+P pause · Ctrl+Alt+S stop · Ctrl+Alt+D switch mode · Ctrl+Alt+H hide",
                 f"✦ {mode} · Ctrl+Alt+P pausa · Ctrl+Alt+S detener · Ctrl+Alt+D cambiar de modo · Ctrl+Alt+H ocultar")

    # barre des raccourcis : en bas au milieu de l'écran pendant une séance ; masquée (Ctrl+Alt+H), il ne reste que la
    # commande pour la remontrer, en haut au milieu. Les clics la traversent ; elle n'est jamais sur les captures.
    # Dessinée comme la bulle (calque, image Pillow) depuis le 22/11/2026 : la fenêtre Tk d'avant était « visible » pour
    # Windows mais restait invisible à l'écran, malgré trois corrections.
    cr = calque.Calque("Pocketgeist raccourcis", souris=True, deplacable=True)  # ✕ pour la cacher, et on la déplace à la souris

    def retenue_recente() -> bool:
        try:
            from windows_mcp.desktop.control import get_controller

            return time.monotonic() - getattr(get_controller(), "_retenue", 0.0) < 3.0
        except Exception:
            return False

    def image_barre(texte_barre: str, fermer: bool = True, survol: str = "", appui: str = ""):
        from PIL import Image, ImageDraw, ImageFont

        k = 2
        try:
            fo = ImageFont.truetype("segoeui.ttf", 15 * k)
        except OSError:
            fo = ImageFont.load_default(15 * k)
        morceaux = [m.strip() for m in texte_barre.split("·")]
        ecart = 26 * k
        largeurs = [fo.getbbox(m)[2] for m in morceaux]
        bouton = 30 * k if fermer else 0  # le rond ✕ au bout de la barre
        poignee = 16 * k  # six points à gauche : on peut déplacer la barre (26/11/2026)
        w, h = sum(largeurs) + ecart * (len(morceaux) - 1) + 40 * k + bouton + poignee, 40 * k
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=_hexa(FOND) + (238,), outline=_hexa(VIOLET) + (220,), width=k)
        if fermer:
            cx, cy, r = w - 22 * k, h // 2, 12 * k
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=_hexa(GRIS) + (255,))
            d.line((cx - 5 * k, cy - 5 * k, cx + 5 * k, cy + 5 * k), fill=(242, 238, 255), width=2 * k)
            d.line((cx - 5 * k, cy + 5 * k, cx + 5 * k, cy - 5 * k), fill=(242, 238, 255), width=2 * k)
            etat["barre_fermer"] = (w - 40 * k) // k  # à partir de là (en pixels de la barre), c'est le bouton ✕
        for i in range(3):
            for j in range(2):
                cx0, cy0 = 16 * k + j * 5 * k, h // 2 + (i - 1) * 5 * k
                d.ellipse((cx0 - 1.5 * k, cy0 - 1.5 * k, cx0 + 1.5 * k, cy0 + 1.5 * k), fill=_hexa(DOUX) + (255,))
        etat["barre_poignee"] = (26 * k) // k
        x = 20 * k + poignee
        zones = []
        for i, (m, lw) in enumerate(zip(morceaux, largeurs)):
            if i:
                d.text((x - ecart // 2, h // 2), "·", font=fo, fill=_hexa(DOUX), anchor="mm")
            # chaque raccourci est aussi un bouton (24/11/2026 : un clic dessus fait la même chose que la touche)
            lettre = m.split(" ")[0].rsplit("+", 1)[-1].upper() if m.lower().startswith("ctrl+alt+") else ""
            if lettre:  # cliquable sans changer l'aspect (la barre reste sans pastilles, 24/11/2026)
                zones.append(((x - ecart // 2) // k, (x + lw + ecart // 2) // k, lettre))
                # au survol, le raccourci s'éclaire ; au clic, il s'allume un instant (on voit qu'on peut cliquer)
                if lettre == appui:
                    d.rounded_rectangle((x - 10 * k, 5 * k, x + lw + 10 * k, h - 5 * k), radius=(h - 10 * k) // 2,
                                        fill=_hexa(VIOLET) + (255,))
                elif lettre == survol:
                    d.rounded_rectangle((x - 10 * k, 5 * k, x + lw + 10 * k, h - 5 * k), radius=(h - 10 * k) // 2,
                                        fill=_hexa(CARTE) + (255,), outline=_hexa(LILAS) + (255,), width=k)
            elif m.startswith("⌨"):
                zones.append((0, w // k, "H"))
            # « Ctrl+Alt + P » en couleur, le reste en clair
            if m.lower().startswith("ctrl"):
                parts = m.split(" ", 3)
                touche = " ".join(parts[:3]) if len(parts) >= 3 and parts[1] == "+" else parts[0]
                d.text((x, h // 2), touche, font=fo, fill=(255, 255, 255) if lettre and lettre == appui else _hexa(ACCENT), anchor="lm")
                tw = fo.getbbox(touche + " ")[2]
                d.text((x + tw, h // 2), m[len(touche):].strip(), font=fo, fill=(242, 238, 255), anchor="lm")
            elif m[:1] in ("⌨", "✦"):  # symbole dans la police des symboles (Segoe UI ne l'a pas : carré vide)
                try:
                    fs = ImageFont.truetype("seguisym.ttf", 16 * k)
                except OSError:
                    fs = fo
                d.text((x, h // 2), m[0], font=fs, fill=_hexa(ACCENT), anchor="lm")
                d.text((x + fs.getbbox(m[0] + " ")[2], h // 2), m[1:].strip(), font=fo, fill=(242, 238, 255), anchor="lm")
            else:
                d.text((x, h // 2), m, font=fo, fill=(242, 238, 255), anchor="lm")
            x += lw + ecart
        etat["barre_zones"] = zones
        return im.resize((w // k, h // k), Image.LANCZOS)

    def clic_barre(x, y):
        dx = x - cr.x
        lettre_vue = next((z[2] for z in etat.get("barre_zones") or [] if z[0] <= dx <= z[1]), "")
        try:
            from windows_mcp.pocketgeist import journal as _jb

            _jb.note("clic_barre", dx=int(dx), lettre=lettre_vue, outil=bool(s.outil_en_cours),
                     cachee=bool(etat.get("barre_cachee")), zones=len(etat.get("barre_zones") or []))
        except Exception as e:
            ignoree("panneau.clic_barre", e)
        if s.outil_en_cours and time.monotonic() - getattr(_pg, "CLIC_PHYSIQUE", 0.0) > 1.0:
            return  # un clic de l'IA qui tombe sur la barre ; un vrai clic de la personne passe toujours (24/11/2026)
        if lettre_vue:
            etat["barre_appui"], etat["barre"] = lettre_vue, None  # le raccourci s'allume un instant

            def eteindre():
                etat["barre_appui"], etat["barre"] = "", None
            threading.Timer(0.22, lambda: commande("appeler", eteindre)).start()
        if etat.get("barre_cachee"):
            _pg.regler(aide_visible=True)
        elif dx >= etat.get("barre_fermer", 10 ** 6):
            _pg.regler(aide_visible=False)
        else:
            lettre = next((z[2] for z in etat.get("barre_zones") or [] if z[0] <= dx <= z[1]), "")
            if lettre == "P":
                s.basculer_pause()
            elif lettre == "S":
                arreter_tout()
            elif lettre == "H":
                _pg.regler(aide_visible=not _pg.R.get("aide_visible", True))
            elif lettre:
                ordre = {"D": "mode", "Y": "oui", "N": "non", "A": "toujours", "B": "boutons", "M": "texte"}.get(lettre)
                if ordre:
                    commande(ordre)
        etat["barre"] = None  # redessinée au prochain passage
        noter_zone()

    def lacher_barre(x, y, deplacee):
        if deplacee:
            memoire["barre"] = [x, y]
            _ecrire_etat({"barre": [x, y]})
            noter_zone()

    def survoler_barre(x, y):
        lettre = "" if x is None else next((z[2] for z in etat.get("barre_zones") or [] if z[0] <= x - cr.x <= z[1]), "")
        if lettre != etat.get("barre_survol", ""):
            etat["barre_survol"], etat["barre"] = lettre, None

    cr.sur_clic = dans_tk(clic_barre)
    cr.sur_survol = dans_tk(survoler_barre)
    cr.sur_lache = dans_tk(lacher_barre)
    cr.sur_deplace = dans_tk(lambda x, y: noter_zone())

    def fondu_barre(depuis: float, vers: float, duree_ms: int, puis=None):
        """Fondu de la barre (26/11/2026) ; un nouveau fondu remplace celui en cours."""
        etat["barre_fondu"] = n = etat.get("barre_fondu", 0) + 1
        pas = 6

        def etape(i):
            if etat.get("barre_fondu") != n:
                return
            cr.opacite(depuis + (vers - depuis) * i / pas)
            if i < pas:
                racine.after(max(1, duree_ms // pas), lambda: etape(i + 1))
            elif puis:
                puis()
        etape(1)

    cr.zone_deplacement = lambda x, y: x <= etat.get("barre_poignee", 0)

    def maj_barre():
        voir = s.active()  # seulement une fois la séance commencée (pas pendant la demande d'accord : 26/11/2026)
        if not voir:
            if etat.get("barre"):
                etat["barre"] = None
                etat_barre.update(visible=False)
                fondu_barre(1.0, 0.0, 180, lambda: (not s.active()) and cr.cacher())
            return
        retenue = retenue_recente()
        cle = (t("Souris et clavier retenus pendant que l'IA agit · Ctrl+Alt+P pause · Ctrl+Alt+S arrêter · Ctrl+Alt+D mode",
                 "Mouse and keyboard held while the AI acts · Ctrl+Alt+P pause · Ctrl+Alt+S stop · Ctrl+Alt+D mode",
                 "Ratón y teclado retenidos mientras la IA actúa · Ctrl+Alt+P pausa · Ctrl+Alt+S detener · Ctrl+Alt+D modo")
               if retenue else raccourcis())
        if cle == etat.get("barre") and not retenue:
            etat["barre_tic"] = etat.get("barre_tic", 0) + 1
            if etat["barre_tic"] % 10 == 0:
                cr.devant()  # le halo passe devant quand il s'affiche : la barre revient devant chaque seconde
            return
        etat["barre"] = cle
        visible_aide = _pg.R.get("aide_visible", True)
        if not visible_aide and not retenue:  # cachée par ✕ ou Ctrl+Alt+H : une petite pastille la ramène
            cle = t("⌨  Raccourcis", "⌨  Shortcuts", "⌨  Atajos")
        im = image_barre(cle, fermer=visible_aide and not retenue, survol=etat.get("barre_survol", ""),
                         appui=etat.get("barre_appui", ""))
        z = ecran()
        w, h = im.width, im.height
        place = memoire.get("barre") if isinstance(memoire.get("barre"), list) else None
        if place and z[0] <= place[0] <= z[2] - 40 and z[1] <= place[1] <= z[3] - 20:  # là où je l'ai posée
            x, y = min(place[0], z[2] - w), place[1]
        else:
            x = (z[0] + z[2] - w) // 2
            y = z[3] - h - 64  # au-dessus du halo, pas dedans
        if retenue:  # là où je regarde : juste sous mon curseur
            try:
                from ctypes import wintypes

                pt = wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                x = max(z[0] + 8, min(pt.x - w // 2, z[2] - w - 8))
                y = pt.y + 28 if pt.y + 28 + h < z[3] - 8 else pt.y - h - 20
            except Exception as e:
                ignoree("panneau.maj_barre", e)
        texte_change = etat.get("barre_texte") != cle
        etat["barre_texte"] = cle
        if retenue:
            cr.montrer(im, x, y)  # sous le curseur, elle suit la souris : sans fondu
        elif not cr.visible:
            cr.montrer(im, x, y, opacite=0.0)
            fondu_barre(0.0, 1.0, 180)  # elle apparaît en fondu
        elif texte_change:
            # elle change de taille (masquée, remontrée, autre texte) : l'ancienne s'efface, la nouvelle apparaît
            def nouvelle(im=im, x=x, y=y):
                cr.montrer(im, x, y, opacite=0.25)
                fondu_barre(0.25, 1.0, 140)
            fondu_barre(1.0, 0.25, 90, nouvelle)
        else:
            cr.montrer(im, x, y)  # survol ou clic d'un raccourci : tout de suite
        cr.devant()
        etat["barre_cachee"] = not visible_aide
        commande("appeler", noter_zone)  # ses clics ne mettent pas en pause
        etat_barre.update(visible=True, geometrie=f"{w}x{h}+{x}+{y}", ecran=list(z), texte=cle[:60], retenue=retenue,
                          windows={"calque": cr.hwnd, "rect": cr.rect(), "visible": cr.visible})

    def ecrire_texte_court(txt: str, est_etat: bool):
        boite_cachee()
        toile_t.delete("all")
        toile_t.config(cursor="hand2")
        # une action en cours : trois petits points animés, leur place est toujours réservée (le texte ne bouge pas)
        # pendant une demande, le texte reste en entier (pas de boîte) : le bouton n'aurait rien à ouvrir
        bouton = not (s.pause == "a_toi" or s.demande_droit or s.demande_en_cours())
        largeur = LARGEUR_TEXTE - 24 - (34 if bouton else 0)
        # une demande : la phrase autour en petit, ce que l'IA veut faire sur sa propre ligne, en gras et plus grand
        debut = min((txt.find(q) for q in "«“" if q in txt), default=-1)
        fin = max(txt.rfind("»"), txt.rfind("”"))
        if (s.demande_droit or s.demande_en_cours()) and 0 <= debut < fin:
            y = 7
            for morceau, fonte, couleur in ((txt[:debut].rstrip(" \u00a0:"), ("Segoe UI", 9), DOUX),
                                            (txt[debut + 1:fin].strip(" \u00a0"), ("Segoe UI Semibold", 11), TEXTE),
                                            (txt[fin + 1:].lstrip(". "), ("Segoe UI", 9), DOUX)):
                if morceau:
                    item = toile_t.create_text(12, y, text=morceau, anchor="nw", width=largeur, font=fonte, fill=couleur, tags=("texte",))
                    y = toile_t.bbox(item)[3] + 3
        else:
            item = toile_t.create_text(12, 7, text=txt if est_etat else txt + "...", anchor="nw", width=largeur,
                                       font=police, fill=ORANGE if s.pause == "a_toi" else DOUX if est_etat else LILAS, tags=("texte",))
        x1, y1, x2, y2 = toile_t.bbox("texte")
        etat["txt_base"], etat["points"] = txt, not est_etat
        w, h = x2 + 12 + (34 if bouton else 0), max(y2 + 8, 36 if bouton else 0)
        arrondi(toile_t, 1, 1, w - 1, h - 1, 14, fill=FOND, outline="", tags=("fond",))
        toile_t.tag_lower("fond")
        if bouton:
            toile_t.create_window(w - 5, 4, window=agrandir, anchor="ne")
        toile_t.config(width=w, height=h)
        toile_t.tag_bind("texte", "<ButtonRelease-1>", lambda e: basculer_detail(True))
        toile_t.tag_bind("fond", "<ButtonRelease-1>", lambda e: basculer_detail(True))
        etat["item_texte"] = item

    def boite_cachee():
        toile_t.delete("boite")
        etat["boite_visible"] = False

    def ecrire_boite(lignes: list[tuple[int | None, str]], suivre: bool):
        toile_t.delete("all")
        toile_t.config(cursor="arrow")
        w = LARGEUR_TEXTE + 10
        boite.configure(state="normal")
        boite.delete("1.0", "end")
        for i, (num, ligne) in enumerate(lignes):
            derniere = i == len(lignes) - 1
            if num is not None:
                boite.insert("end", f"{num}  ", ("num",))
            boite.insert("end", ligne, ("courant",) if derniere else ())
            if not derniere:
                boite.insert("end", "\n")
        largeur_texte = w - 12 - 40
        toile_t.create_window(12, 8, window=boite, anchor="nw", width=largeur_texte, height=40, tags=("boite",))
        toile_t.update_idletasks()
        try:
            n = boite.count("1.0", "end", "ypixels")
            hauteur = int(n[0] if isinstance(n, (tuple, list)) else n) + 8
        except Exception:
            hauteur = 20 * len(lignes)
        hauteur = max(36, min(hauteur, HAUTEUR_BOITE))
        toile_t.itemconfigure("boite", height=hauteur)
        h = hauteur + 16
        arrondi(toile_t, 1, 1, w - 1, h - 1, 14, fill=VIOLET, outline="", tags=("fond",))
        arrondi(toile_t, 2, 2, w - 2, h - 2, 13, fill=CARTE, outline="", tags=("fond",))
        toile_t.tag_lower("fond")
        toile_t.create_window(w - 8, 7, window=replier, anchor="ne", tags=("boite",))
        toile_t.config(width=w, height=h)
        boite.configure(state="disabled")
        if suivre:
            boite.see("end")
        etat["boite_visible"] = True

    replier.bind("<ButtonRelease-1>", lambda e: basculer_detail(False))

    def basculer_detail(detail: bool):
        """Texte court ↔ boîte, en fondu. Une demande s'affiche toujours en entier : rien à ouvrir."""
        if detail and (s.pause == "a_toi" or s.demande_droit or s.demande_en_cours()):
            return
        def apres():
            _pg.regler(texte_detail=detail)
            etat["cle_texte"] = etat["cle_boite"] = None
            maj()
            fondu(0.3, 0.93, 0.18)

        fondu(0.93, 0.3, 0.1, apres)

    def fondu(a, b, duree, ensuite=None):
        debut = time.monotonic()

        def pas():
            p = min(1.0, (time.monotonic() - debut) / duree)
            try:
                fi.attributes("-alpha", a + (b - a) * p)
            except Exception:
                return
            if p < 1:
                racine.after(15, pas)
            elif ensuite:
                ensuite()

        pas()

    def montrer_texte(txt: str, est_etat: bool):
        if not _pg.R.get("texte_visible", True):
            fi.withdraw()
            etat["cle_texte"] = etat["cle_boite"] = None
            return
        # une demande s'affiche en entier, jamais noyée dans la boîte des étapes (retour du 06/11/2026 : « je ne voyais pas la commande »)
        detail = _pg.R.get("texte_detail", False) and not (s.pause == "a_toi" or s.demande_droit or s.demande_en_cours())
        if detail:
            premier = s.total - len(s.annonces) + 1
            lignes = [(premier + i, a) for i, a in enumerate(list(s.annonces))]
            if not s.annonces or (est_etat and txt != s.annonces[-1]):
                lignes.append((None, txt))
            cle = (premier, tuple(lignes))
            if cle != etat["cle_boite"]:
                y = boite.yview()
                suivre = etat["cle_boite"] is None or y[1] >= 0.999
                ecrire_boite(lignes, suivre)
                if not suivre:
                    boite.yview_moveto(y[0])
                etat["cle_boite"] = cle
                etat["cle_texte"] = None
                etat["place_force"] = True
                placer_texte()
                etat["place_force"] = False
                boite.mark_set("points", "end-1c")
                boite.mark_gravity("points", "left")
            # dans la boîte aussi, la ligne en cours a ses trois points
            if not est_etat and "points" in boite.mark_names():
                boite.configure(state="normal")
                boite.delete("points", "end-1c")
                boite.insert("points", "." * (int(time.monotonic() * 2.5) % 4), ("courant",))
                boite.configure(state="disabled")
        else:
            cle = (txt, est_etat)
            if cle != etat["cle_texte"]:
                change = etat["cle_texte"] is not None and fi.winfo_viewable()
                ecrire_texte_court(txt, est_etat)
                etat["cle_texte"] = cle
                etat["cle_boite"] = None
                etat["place_force"] = True
                placer_texte()
                etat["place_force"] = False
                if change:
                    fondu(0.35, 0.93, 0.25)
            # l'action en cours « vit » : sa couleur ondule entre le lilas et le blanc
            if not est_etat and etat.get("item_texte"):
                v = (math.sin(time.monotonic() * 3) + 1) / 2
                c = tuple(int(a + (b - a) * v) for a, b in zip(_hexa(LILAS), (255, 255, 255)))
                n = int(time.monotonic() * 2.5) % 4
                toile_t.itemconfigure(etat["item_texte"], fill="#%02x%02x%02x" % c,
                                      text=etat.get("txt_base", txt) + "." * n)
        if not fi.winfo_viewable():
            fi.deiconify()
            _sans_focus(fi)
            placer_texte()

    # ================================================================ surbrillance (calque Windows, traversé par les clics)
    su_place = {"r": None, "visible": False}

    def surbrillance():
        from PIL import Image, ImageDraw

        r = None
        try:
            if cible_tuto is not None:
                r = cible_tuto()
            elif s.pause == "a_toi" and s.a_toi_element:
                r = _rect_element
        except Exception:
            r = None
        if cible_tuto is None:
            if s.pause != "a_toi":
                fin_ecart()
            elif r:
                ecarter_de(tuple(r))
        if not r:
            if su_place["visible"]:
                cs.cacher()
                su_place["visible"] = False
            return
        m = 10
        x, y, w, h = r[0] - m, r[1] - m, r[2] - r[0] + 2 * m, r[3] - r[1] + 2 * m
        ancien = su_place["r"]
        if not ancien or any(abs(a - b) > 3 for a, b in zip(ancien, (x, y, w, h))):
            su_place["r"] = (x, y, w, h)
        x, y, w, h = su_place["r"]
        p = (math.sin(time.monotonic() * 4.5) + 1) / 2
        k = 3
        im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        e = (2 + (1 - p) * 4) * k
        couleur = tuple(int(a + (b - a) * p) for a, b in zip((255, 208, 138), _hexa(ORANGE))) + (int(170 + 85 * p),)
        if abs(w - h) < 8:
            d.ellipse((e, e, w * k - e, h * k - e), outline=couleur, width=3 * k)
        else:
            d.rounded_rectangle((e, e, w * k - e, h * k - e), radius=14 * k, outline=couleur, width=3 * k)
        cs.montrer(im.resize((w, h), Image.LANCZOS), x, y)
        su_place["visible"] = True

    # ---- la bulle devant ce que la personne doit toucher (27/12/2026) : elle glisse à côté, puis revient à sa place ----
    ecart = {"origine": None, "deplacements": 0, "vers": None, "sans_place": None}

    def glisser_vers(place):
        ecart["vers"] = ((etat["x"], etat["y"]), place, time.monotonic(), etat["ouvert"])
        if etat["ouvert"]:
            etat["ouvert"] = False
            ce.cacher()

    def ecarter_de(r):
        if ecart["vers"] or etat["tirer"] or etat["anim"] or not cb.visible:
            return
        ici = (etat["x"], etat["y"])
        if ecart["origine"] is None:
            ecart.update(origine=ici, deplacements=deplacements)
        if ecart["deplacements"] != deplacements:  # la personne l'a déplacée depuis : son choix reste
            return
        n = len(boutons_voulus())

        def libre(p, tout=True):
            etat["x"], etat["y"] = p
            try:
                if se_touchent(r, (p[0], p[1], p[0] + BULLE, p[1] + BULLE), 8):
                    return False
                rt = rect_texte()
                if rt and se_touchent(r, rt, 8):
                    return False
                m = BOUTON / 2
                return not tout or not any(se_touchent(r, (x - m, y - m, x + m, y + m), 8) for x, y in calculer_places(n))
            finally:
                etat["x"], etat["y"] = ici

        if libre(ici) or ecart["sans_place"] == (r, ici, n):
            return
        z = ecran()
        places = [(x, y) for x in {ici[0], z[0] + 24, z[2] - BULLE - 24} for y in range(int(z[1]) + 16, int(z[3]) - BULLE - 16, 24)]
        # la bulle, son texte et ses boutons à côté ; sinon au moins la bulle et son texte
        place = place_la_plus_proche(ici, places, libre) or place_la_plus_proche(ici, places, lambda p: libre(p, False))
        if place is None or place == ici:
            ecart["sans_place"] = (r, ici, n)
            return
        glisser_vers(place)

    def fin_ecart():
        """Le geste est fait : la bulle revient où elle était, sauf si la personne l'a déplacée entre-temps."""
        if ecart["origine"] is None or ecart["vers"]:
            return
        origine, bouge = ecart["origine"], ecart["deplacements"] != deplacements
        ecart.update(origine=None, sans_place=None)
        if not bouge and origine != (etat["x"], etat["y"]):
            glisser_vers(origine)

    def avancer_glissement():
        if not ecart["vers"]:
            return
        (x0, y0), (x1, y1), debut, rouvrir = ecart["vers"]
        if etat["tirer"]:  # la personne la prend en main : elle décide
            ecart["vers"] = None
            return
        p = min(1.0, (time.monotonic() - debut) / 0.28)
        q = 1 - (1 - p) ** 3
        etat["x"], etat["y"] = int(x0 + (x1 - x0) * q), int(y0 + (y1 - y0) * q)
        etat["img_bulle"] = None
        cb.deplacer(etat["x"], etat["y"])
        placer_texte()
        if p >= 1:
            ecart["vers"] = None
            if rouvrir:
                ouvrir_boutons()

    # ================================================================ zones et cibles
    def noter_zone():
        zones = []
        cibles.clear()
        if cb.visible:
            zone = (etat["x"] - 1, etat["y"] - 1, etat["x"] + BULLE + 1, etat["y"] + BULLE + 1)
            zones.append(zone)
            cibles["bulle"] = zone
            cibles["infos"] = (etat["x"], etat["y"], etat["x"] + 24, etat["y"] + 24)
        if fi.winfo_viewable():
            x, y = fi.winfo_rootx(), fi.winfo_rooty()
            zone = (x - 1, y - 1, x + fi.winfo_width() + 1, y + fi.winfo_height() + 1)
            zones.append(zone)
            cibles["texte"] = zone
        if lt["ouverte"] and cl.visible and cl.rect():
            zones.append(tuple(cl.rect()))
        if etat["ouvert"] and ce.visible:
            for nom, r in zip(etat["boutons"], zones_boutons(etat["places"])):
                zones.append(r)
                cibles[nom] = (r[0] + 6, r[1] + 6, r[2] - 6, r[3] - 6)
        if etat.get("boite_visible") and fi.winfo_viewable():
            x, y = replier.winfo_rootx(), replier.winfo_rooty()
            cibles["replier"] = (x, y, x + 28, y + 28)
        if cr.visible and cr.rect():  # la barre des raccourcis : la cacher ou la déplacer n'est pas un geste qui met en pause
            zones.append(tuple(cr.rect()))
        if etat["ouvert"] and ce.visible and zones:  # les trous entre la bulle et ses boutons comptent comme la bulle
            zones.append((min(z[0] for z in zones), min(z[1] for z in zones), max(z[2] for z in zones), max(z[3] for z in zones)))
        _pg.ZONE_PANNEAU = tuple(zones) or None

    def cacher():
        fi.withdraw()
        fi.attributes("-alpha", 0.93)
        lt.update(ouverte=False, cle=None)
        for c in (cb, ce, cs, cl, ci):
            c.cacher()
        etat["ouvert"] = False
        etat["tirer"] = None  # tenue à la souris quand la séance finit : aucun « lâcher » n'arrivera
        su_place["visible"] = False
        etat["cle_texte"] = etat["cle_boite"] = None
        _pg.ZONE_PANNEAU = None
        cibles.clear()

    def prevenir(actif, raison):
        if sur_seance:
            threading.Thread(target=sur_seance, args=(actif, raison), daemon=True).start()

    # ================================================================ mise à jour (10 fois par seconde)
    def maj():
        maintenant = time.monotonic()
        actif = s.active()
        maj_barre()
        if actif and (not etat["actif"] or etat["numero"] != s.numero):
            etat.update(actif=True, numero=s.numero, fin_jusqua=0.0)
            fi.attributes("-alpha", 0.93)
            prevenir(True, "")
        if etat["actif"] and not actif:  # fin de séance : le texte le dit quelques secondes
            etat["actif"] = False
            raison = s.fin
            if raison == "a_cote":  # l'IA du cloud continue : rien n'est fini
                etat["texte_fin"] = ""
                etat["cle_texte"] = etat["cle_boite"] = None
                fermer_boutons(force=True)
                prevenir(False, raison)
            if not raison:
                from windows_mcp.pocketgeist import sons

                sons.fin()
                s.pilote = None
            qui = s.qui()
            etat["texte_fin"] = {
                "fini": t(f"✓ {qui} a fini", f"✓ {qui} is done", f"✓ {qui} terminó"),
                "arrete": t(f"■ Tu as arrêté {qui}", f"■ You stopped {qui}", f"■ Has detenido a {qui}"),
                "fini_distant": t(f"{qui} a fini dans le cloud", f"{qui} is done in the cloud", f"{qui} terminó en la nube"),
                "a_cote": "",
            }.get(raison, t(f"{qui} n'a plus donné de nouvelles : Pocketgeist a arrêté", f"{qui} went silent: Pocketgeist stopped",
                            f"{qui} dejó de dar señales: Pocketgeist se detuvo"))
            # ■ : le fantôme s'efface tout de suite ; « a fini » se lit 2 s avant
            etat["fin_jusqua"] = 0.0 if raison == "a_cote" else maintenant + (SORTIE if raison == "arrete" else DUREE_FIN)
            etat["cle_texte"] = etat["cle_boite"] = None
            fermer_boutons(force=True)
            prevenir(False, raison)
        if etat["fin_jusqua"] and maintenant >= etat["fin_jusqua"]:
            etat["fin_jusqua"] = 0.0
        if not actif and not etat["fin_jusqua"] and not s.demande_en_cours():  # la bulle passe à l'IA qui continue dans le cloud
            from windows_mcp.pocketgeist import distant as _dc

            _dc.reprendre_la_bulle()
            actif = s.active()
        visible = actif or s.demande_en_cours() or etat["fin_jusqua"]
        for c in (cb, ce, cl):  # traversées par les clics de l'IA pendant ses outils
            if c.hwnd and c.hwnd not in _hwnds:
                _hwnds.append(c.hwnd)
        if not visible:
            if cb.visible or fi.winfo_viewable():
                cacher()
            return
        if not cb.visible:
            placer_bulle()
            etat["img_bulle"] = None
            etat["entree"] = maintenant
        # pause : le halo s'efface ; les boutons sortent (▶ pulse)
        if s.pause != etat["pause"]:
            etat["pause"] = s.pause
            if sur_pause:
                threading.Thread(target=sur_pause, args=(s.pause is not None,), daemon=True).start()
        maj_liste()
        voulus = boutons_voulus()
        if s.pause != etat.get("pause_repli"):  # nouvelle pause (geste, « À toi ») : l'éventail peut se rouvrir
            etat["pause_repli"] = s.pause
            if s.pause != "manuelle":
                etat["replie"] = False
        from windows_mcp.pocketgeist import tutoriel

        if (s.demande_droit or (s.demande_en_cours() and tutoriel.en_cours) or (s.pause and actif and not etat.get("replie"))) and not lt["ouverte"] and not etat["ouvert"] and not etat["tirer"] and not ecart["vers"]:
            ouvrir_boutons()
        elif etat["ouvert"] and not etat["anim"] and (voulus != etat["boutons"] or touche_texte()):
            ouvrir_boutons()
        elif etat["ouvert"] and not etat["anim"]:
            if s.pause or (s.distant and s.active()):  # ▶ qui pulse en pause ; l'œil jaune pendant le travail sur le NAS
                etat["pouls"] = int(maintenant * 2)
            etat["survol_anim"] = animer_survol()
            dessiner_boutons(1.0)
        info_bulle()
        # pastilles de la bulle (boutons rentrés)
        rouge = ""
        if not _pg.R.get("texte_visible", True):
            n = max(1, s.non_lus)
            rouge = "9+" if n > 9 else str(n)
        else:
            rouge = "💬"
            s.non_lus = 0
        opacite, decalage = 1.0, 0
        if etat.get("entree") and maintenant - etat["entree"] < ENTREE:
            p = (maintenant - etat["entree"]) / ENTREE
            opacite, decalage = p, int(10 * (1 - p) ** 2)
        if etat["fin_jusqua"] and etat["fin_jusqua"] - maintenant < SORTIE:
            p = 1 - max(0.0, etat["fin_jusqua"] - maintenant) / SORTIE
            opacite, decalage = (1 - p) ** 1.5, -int(18 * p)
            try:
                fi.attributes("-alpha", 0.93 * (1 - p))
            except Exception as e:
                ignoree("panneau.maj", e)
        etat["fondu"] = opacite < 1
        avancer_glissement()
        dessiner_bulle(rouge, str(len(lt["travaux"])) if len(lt["travaux"]) > 1 else "", opacite, decalage)
        txt, est_etat = texte_courant()
        if lt["ouverte"]:  # la liste prend la place du texte
            fi.withdraw()
            etat["cle_texte"] = etat["cle_boite"] = None
        else:
            montrer_texte(txt, est_etat)
        noter_zone()
        surbrillance()

    # ================================================================ la fenêtre de l'appli (page web, fenetre.py)
    from windows_mcp.pocketgeist import fenetre as _fenetre

    def tour():
        global page_fenetre
        try:
            while True:
                ordre = _file.get_nowait()
                try:
                    if ordre[0] == "fenetre":
                        threading.Thread(target=_fenetre.ouvrir, args=(ordre[1],), daemon=True).start()
                    elif ordre[0] == "appeler":
                        ordre[1]()
                    elif ordre[0] == "boutons":  # Ctrl+Alt+B
                        if etat["ouvert"]:
                            etat["replie"] = True
                            fermer_boutons(force=True)
                        elif s.active() or s.demande_en_cours():
                            etat["replie"] = False
                            ouvrir_boutons()
                    elif ordre[0] == "aide":  # Ctrl+Alt+H
                        _pg.regler(aide_visible=not _pg.R.get("aide_visible", True))
                    elif ordre[0] in ("oui", "non", "toujours") and s.demande_droit:  # Ctrl+Alt+Y, A, N
                        s.repondre_droit({"oui": "seance", "toujours": "toujours", "non": "non"}[ordre[0]])
                        fermer_boutons(force=True)
                    elif ordre[0] in ("oui", "non"):  # Ctrl+Alt+Y, Ctrl+Alt+N
                        if s.demande_en_cours():
                            s.accepter() if ordre[0] == "oui" else s.refuser()
                            fermer_boutons(force=True)
                    elif ordre[0] == "mode":  # Ctrl+Alt+D
                        if s.active():
                            s.changer_mode()
                            etat["cle_texte"] = etat["cle_boite"] = None
                    elif ordre[0] == "texte":  # Ctrl+Alt+M
                        clic_bouton("infos")
                except Exception:
                    noter("ordre impossible : " + traceback.format_exc())
        except queue.Empty:
            pass
        try:
            maj()
        except Exception:
            noter("maj : " + traceback.format_exc())
        page_fenetre = _fenetre.page if _fenetre.ouverte() else ""
        vite = etat["anim"] or (lt["ouverte"] and time.monotonic() - lt["a"] < 0.3) or su_place["visible"] or etat["tirer"] or etat.get("survol_anim") or etat.get("fondu") or ecart["vers"]
        racine.after(30 if vite else 100, tour)

    racine.after(100, tour)
    racine.mainloop()
