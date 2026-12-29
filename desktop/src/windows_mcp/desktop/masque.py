"""Pocketgeist Desktop (29/12/2026) : les mots de passe sont noircis sur les images de l'écran données à l'IA.

La lecture en texte les cache déjà (tree/views.py), mais un site peut les afficher en clair : l'image les montrait.
On demande à chaque fenêtre visible où sont ses champs de saisie secrets, puis on noircit ces endroits. Une fenêtre qui
ne répond pas à temps est noircie en entier : dans le doute, rien ne sort."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

DELAI = 2.5  # secondes laissées à toutes les fenêtres ensemble
ATTENTE_PAGE = 1.5  # la première fois qu'on voit un navigateur : le temps qu'il décrive sa page
CLASSES_WEB = {"Chrome_WidgetWin_1", "MozillaWindowClass"}  # Chrome, Edge, Brave, les applis faites avec, et Firefox
_prets: set[int] = set()  # les navigateurs qui ont déjà décrit leur page
MARGE = 3
NOIR = (0, 0, 0)

Zone = tuple[int, int, int, int]


@dataclass
class Fenetre:
    zone: Zone                 # à l'écran : gauche, haut, droite, bas
    opaque: bool = True        # cache vraiment ce qu'il y a dessous
    secrets: list[Zone] | None = field(default_factory=list)  # None : la fenêtre n'a pas répondu


def _contient(a: Zone, b: Zone) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def appliquer(image, fenetres: list[Fenetre], origine: tuple[int, int]):
    """`fenetres` de la plus haute à la plus basse. On peint du fond vers le dessus : une fenêtre opaque qui a répondu
    remet ses propres pixels sur les zones noircies en dessous d'elle."""
    if not any(f.secrets is None or f.secrets for f in fenetres):
        return image
    sortie = image.copy()
    cadre = (0, 0, image.width, image.height)

    def ici(z: Zone, marge: int = 0) -> Zone | None:
        g, h = max(cadre[0], int(z[0]) - origine[0] - marge), max(cadre[1], int(z[1]) - origine[1] - marge)
        d, b = min(cadre[2], int(z[2]) - origine[0] + marge), min(cadre[3], int(z[3]) - origine[1] + marge)
        return (g, h, d, b) if d > g and b > h else None

    noirci = False
    for f in reversed(fenetres):
        zone = ici(f.zone)
        if zone is None:
            continue
        if f.secrets is None:
            sortie.paste(NOIR, zone)
            noirci = True
            continue
        if f.opaque and noirci:
            sortie.paste(image.crop(zone), zone[:2])
        for s in f.secrets:
            z = ici(s, MARGE)
            if z:
                sortie.paste(NOIR, z)
                noirci = True
    return sortie


def visibles(fenetres: list[tuple[int, Zone, bool]], cadre: Zone) -> list[tuple[int, Zone, bool]]:
    """Les fenêtres qui se voient dans le cadre : pas celles qu'une seule fenêtre opaque recouvre en entier."""
    gardees: list[tuple[int, Zone, bool]] = []
    for h, z, opaque in fenetres:
        if z[2] <= cadre[0] or z[3] <= cadre[1] or z[0] >= cadre[2] or z[1] >= cadre[3]:
            continue
        vue = (max(z[0], cadre[0]), max(z[1], cadre[1]), min(z[2], cadre[2]), min(z[3], cadre[3]))
        if any(o and _contient(d, vue) for _, d, o in gardees):
            continue
        gardees.append((h, z, opaque))
    return gardees


def interroger(poignees: list[int], chercher, delai: float = DELAI) -> dict[int, list[Zone]]:
    """`chercher(poignée)` pour chaque fenêtre, chacune dans son fil : une fenêtre bloquée ne retient pas les autres.
    Une fenêtre absente du résultat n'a pas répondu."""
    reponses: dict[int, list[Zone]] = {}

    def un(h: int) -> None:
        try:
            reponses[h] = chercher(h)
        except Exception:
            logger.debug("masque : fenêtre sans réponse", exc_info=True)

    fils = [threading.Thread(target=un, args=(h,), daemon=True, name="masque") for h in poignees]
    for f in fils:
        f.start()
    fin = time.monotonic() + delai
    for f in fils:
        f.join(max(0.0, fin - time.monotonic()))
    return dict(reponses)


def _fenetres_windows() -> list[tuple[int, Zone, bool]]:
    import ctypes
    from ctypes import wintypes

    import win32con
    import win32gui

    dwm = ctypes.windll.dwmapi
    liste: list[tuple[int, Zone, bool]] = []

    def voir(h, _):
        try:
            if not win32gui.IsWindowVisible(h) or win32gui.IsIconic(h):
                return True
            cachee = wintypes.DWORD()
            dwm.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(cachee), 4)  # DWMWA_CLOAKED
            if cachee.value:
                return True
            r = wintypes.RECT()  # sans l'ombre autour de la fenêtre (DWMWA_EXTENDED_FRAME_BOUNDS)
            if dwm.DwmGetWindowAttribute(wintypes.HWND(h), 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
                z = (r.left, r.top, r.right, r.bottom)
            else:
                z = win32gui.GetWindowRect(h)
            if z[2] - z[0] < 8 or z[3] - z[1] < 8:
                return True
            style = win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE)
            liste.append((h, z, not style & (win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT)))
        except Exception:
            logger.debug("masque : fenêtre disparue", exc_info=True)
        return True

    win32gui.EnumWindows(voir, None)  # de la plus haute à la plus basse
    return liste


def _chercher_windows(poignee: int) -> list[Zone]:
    """Les champs de mot de passe de la fenêtre, affichés en points ou en clair."""
    import win32gui

    import windows_mcp.uia as uia
    from windows_mcp.tree.views import nom_secret
    from windows_mcp.uia import core
    from windows_mcp.uia.enums import PropertyId, TreeScope

    with uia.UIAutomationInitializerInThread():
        fenetre = uia.ControlFromHandle(poignee)
        if fenetre is None:
            return []
        demande = core.CreateCacheRequest()
        for p in (PropertyId.NameProperty, PropertyId.AutomationIdProperty, PropertyId.IsPasswordProperty,
                  PropertyId.BoundingRectangleProperty, PropertyId.ControlTypeProperty):
            demande.AddProperty(p)
        saisie = core.CreatePropertyCondition(PropertyId.ControlTypeProperty, 50004)
        zones = []
        page_web = win32gui.GetClassName(poignee) in CLASSES_WEB and poignee not in _prets
        fin = time.monotonic() + ATTENTE_PAGE
        while page_web and time.monotonic() < fin:
            # un navigateur ne décrit sa page qu'une fois qu'on l'a demandée : la première image montrait tout
            doc = fenetre.FindFirst(TreeScope.TreeScope_Descendants,
                                    core.CreatePropertyCondition(PropertyId.ControlTypeProperty, 50030))
            if doc is not None and doc.GetFirstChildControl() is not None:
                break
            time.sleep(0.1)
        _prets.add(poignee)
        for c in fenetre.FindAllBuildCache(TreeScope.TreeScope_Descendants, saisie, demande):
            if c.CachedIsPassword or nom_secret(c.CachedName) or nom_secret(c.CachedAutomationId):
                r = c.CachedBoundingRectangle
                if r and r.right > r.left and r.bottom > r.top:
                    zones.append((r.left, r.top, r.right, r.bottom))
        return zones


def masquer(image, origine: tuple[int, int]):
    """L'image de l'écran sans les mots de passe. `origine` : le coin en haut à gauche de l'image, à l'écran."""
    import os

    import win32process

    cadre = (origine[0], origine[1], origine[0] + image.width, origine[1] + image.height)
    vues = visibles(_fenetres_windows(), cadre)
    # nos propres fenêtres (bulle, halo) : pas de mot de passe, et les interroger depuis notre programme peut bloquer
    a_lire = [h for h, _, _ in vues if win32process.GetWindowThreadProcessId(h)[1] != os.getpid()]
    reponses = interroger(a_lire, _chercher_windows)
    return appliquer(image, [Fenetre(z, o, reponses.get(h) if h in a_lire else []) for h, z, o in vues], origine)
