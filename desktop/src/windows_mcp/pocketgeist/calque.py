"""Pocketgeist Desktop : fenêtres « calques » de Windows (transparence pixel par pixel, bords lisses).

La bulle, ses boutons et la surbrillance sont dessinés en images RGBA (Pillow) et affichés par UpdateLayeredWindow :
les bords des ronds sont nets et lisses (la transparence par couleur de Tk laissait un liseré sale), et un clic sur
une zone transparente traverse vers la fenêtre dessous. Ces fenêtres ne prennent jamais le focus, n'apparaissent pas
dans Alt+Tab, et (réglage) sont absentes des captures de l'IA. La souris devient une main sur leurs zones visibles.

Toutes vivent dans un seul fil Windows (boucle de messages) ; les autres fils leur passent des ordres par une file.
Les événements de souris (clic, glisser, survol) sont rendus par des fonctions appelées dans ce fil : elles doivent
seulement noter l'événement (le fil Tk le traite ensuite), sauf le glisser, géré ici pour être fluide.
"""

from __future__ import annotations

import ctypes
import queue
import threading
from ctypes import wintypes
from typing import Callable
from windows_mcp.pocketgeist.erreurs import ignoree

# nos propres instances des DLL : régler leurs types ne touche pas ceux du reste du programme (ctypes.windll est partagé)
user32 = ctypes.WinDLL("user32", use_last_error=True) if hasattr(ctypes, "WinDLL") and hasattr(ctypes, "windll") else None
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True) if user32 else None
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if user32 else None
erreurs: list[str] = []  # dernières erreurs (diagnostic : GET /pocketgeist/diag)


def _noter(texte: str) -> None:
    erreurs.append(texte)
    del erreurs[:-10]
    try:
        from windows_mcp.pocketgeist.panneau import noter

        noter("calque : " + texte)
    except Exception as e:
        ignoree("calque._noter", e)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
WM_APP = 0x8000
WM_SETCURSOR, WM_MOUSEACTIVATE, WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSELEAVE = (
    0x0020, 0x0021, 0x0200, 0x0201, 0x0202, 0x02A3)
WM_MOUSEWHEEL = 0x020A


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte), ("SourceConstantAlpha", ctypes.c_ubyte),
                ("AlphaFormat", ctypes.c_ubyte)]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("hwndTrack", wintypes.HWND),
                ("dwHoverTime", wintypes.DWORD)]


if user32:
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetCapture.argtypes = [wintypes.HWND]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                                    wintypes.UINT]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TrackMouseEvent.argtypes = [ctypes.c_void_p]
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.LoadCursorW.restype = wintypes.HANDLE
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
    user32.SetCursor.argtypes = [wintypes.HANDLE]
    user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                           ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                           wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                       wintypes.HANDLE, wintypes.DWORD]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.UINT]

_ordres: "queue.Queue[Callable[[], None]]" = queue.Queue()
_fil: threading.Thread | None = None
_tid = 0
_pret = threading.Event()
_calques: dict[int, "Calque"] = {}
_classe = "PocketgeistCalque"
_proc_ref = None
_main = None
_croix = None  # flèches dans les quatre sens : on peut déplacer


def _x(lp: int) -> int:
    v = lp & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _y(lp: int) -> int:
    v = (lp >> 16) & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _proc(hwnd, msg, wp, lp):
    c = _calques.get(hwnd)
    if c is not None:
        try:
            r = c._message(msg, wp, lp)
            if r is not None:
                return r
        except Exception:
            import traceback

            _noter(traceback.format_exc(limit=3))
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


def _boucle() -> None:
    global _tid, _proc_ref, _main
    _tid = kernel32.GetCurrentThreadId()
    _proc_ref = WNDPROC(_proc)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = _proc_ref
    wc.hInstance = kernel32.GetModuleHandleW(None)
    wc.lpszClassName = _classe
    if not user32.RegisterClassExW(ctypes.byref(wc)):
        _noter(f"RegisterClassExW a échoué ({ctypes.get_last_error()})")
    _main = user32.LoadCursorW(None, ctypes.c_void_p(32649))  # IDC_HAND
    global _croix
    _croix = user32.LoadCursorW(None, ctypes.c_void_p(32646))  # IDC_SIZEALL
    msg = wintypes.MSG()
    user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # crée la file de messages du fil
    _pret.set()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_APP and not msg.hWnd:
            while True:
                try:
                    _ordres.get_nowait()()
                except queue.Empty:
                    break
                except Exception:
                    import traceback

                    _noter(traceback.format_exc(limit=3))
            continue
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def demarrer() -> None:
    global _fil
    if _fil and _fil.is_alive():
        return
    _fil = threading.Thread(target=_boucle, name="pocketgeist-calques", daemon=True)
    _fil.start()
    _pret.wait(3.0)


def ordre(f: Callable[[], None]) -> None:
    """Exécute f dans le fil des calques (depuis n'importe quel fil)."""
    _ordres.put(f)
    if _tid:
        user32.PostThreadMessageW(_tid, WM_APP, 0, 0)


class Calque:
    """Une fenêtre calque. Méthodes appelables depuis n'importe quel fil (passent par ordre())."""

    def __init__(self, nom: str, souris: bool = True, deplacable: bool = False) -> None:
        self.nom = nom
        self.souris = souris
        self.deplacable = deplacable
        self.hwnd = 0
        self.x = self.y = 0
        self.w = self.h = 0
        self.visible = False
        self.alpha_masque: bytes = b""  # alpha des pixels (main seulement sur les zones visibles)
        # fonctions appelées dans le fil des calques (x, y : coordonnées d'écran)
        self.sur_clic: Callable[[int, int], None] | None = None
        self.sur_survol: Callable[[int | None, int | None], None] | None = None
        self.zone_deplacement: Callable[[int, int], bool] | None = None  # vrai : curseur de déplacement à cet endroit
        self.sur_deplace: Callable[[int, int], None] | None = None   # pendant le glisser (position de la fenêtre)
        self.sur_lache: Callable[[int, int, bool], None] | None = None  # (x, y, a été déplacée)
        self.sur_appui: Callable[[], None] | None = None
        self._tire: tuple[int, int, int, int] | None = None
        self._deplacee = False
        self._suivi = False
        self.cacher_des_captures = True
        ordre(self._creer)

    def _creer(self) -> None:
        ex = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000  # LAYERED | TOPMOST | TOOLWINDOW | NOACTIVATE
        if not self.souris:
            ex |= 0x00000020  # TRANSPARENT : les clics la traversent
        self.hwnd = user32.CreateWindowExW(ex, _classe, self.nom, 0x80000000, 0, 0, 1, 1, None, None,
                                           kernel32.GetModuleHandleW(None), None)  # WS_POPUP
        if not self.hwnd:
            _noter(f"CreateWindowExW a échoué pour {self.nom} ({ctypes.get_last_error()})")
            return
        _calques[self.hwnd] = self
        try:
            user32.SetWindowDisplayAffinity(self.hwnd, 0x11 if self.cacher_des_captures else 0)
        except Exception as e:
            ignoree("calque._creer", e)

    # ---- dessin -----------------------------------------------------------------------------------------------
    def montrer(self, image, x: int, y: int, opacite: float = 1.0) -> None:
        """Affiche l'image (PIL RGBA) avec son coin en haut à gauche en (x, y), écran ; « opacite » pour un fondu."""
        donnees, w, h = _bgra_premultiplie(image)
        alpha = image.getchannel("A").tobytes()
        self._derniere = (donnees, w, h, alpha)
        ordre(lambda: self._montrer(donnees, w, h, int(x), int(y), alpha, opacite))

    def opacite(self, valeur: float) -> None:
        """La même image, plus ou moins transparente (fondu à l'apparition, à la disparition, au changement)."""
        d = getattr(self, "_derniere", None)
        if d:
            ordre(lambda: self._montrer(d[0], d[1], d[2], self.x, self.y, d[3], valeur))

    def _montrer(self, donnees: bytes, w: int, h: int, x: int, y: int, alpha: bytes, opacite: float = 1.0) -> None:
        if not self.hwnd:
            return
        ecran = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(ecran)
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth, bmi.biHeight, bmi.biPlanes, bmi.biBitCount = w, -h, 1, 32
        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, donnees, len(donnees))
        ancien = gdi32.SelectObject(dc, bmp)
        melange = BLENDFUNCTION(0, 0, max(0, min(255, int(255 * opacite))), 1)  # AC_SRC_OVER, alpha par pixel et global
        pos, taille, src = wintypes.POINT(x, y), wintypes.SIZE(w, h), wintypes.POINT(0, 0)
        if not user32.UpdateLayeredWindow(self.hwnd, ecran, ctypes.byref(pos), ctypes.byref(taille), dc,
                                          ctypes.byref(src), 0, ctypes.byref(melange), 2):  # ULW_ALPHA
            _noter(f"UpdateLayeredWindow a échoué pour {self.nom} ({ctypes.get_last_error()})")
        gdi32.SelectObject(dc, ancien)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(dc)
        user32.ReleaseDC(None, ecran)
        self.x, self.y, self.w, self.h, self.alpha_masque = x, y, w, h, alpha
        if not self.visible:
            user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            self.visible = True
            # au premier plan seulement à l'apparition : à chaque image, les boutons repassaient au-dessus de l'écran de
            # capture de Windows (ils restaient seuls à l'écran pendant une capture ; 05/11/2026)
            user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)

    def deplacer(self, x: int, y: int) -> None:
        ordre(lambda: self._deplacer(int(x), int(y)))

    def _deplacer(self, x: int, y: int) -> None:
        if self.hwnd and (x, y) != (self.x, self.y):
            user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)  # NOSIZE|NOZORDER|NOACTIVATE
            self.x, self.y = x, y

    def cacher(self) -> None:
        ordre(self._cacher)

    def _cacher(self) -> None:
        if self._tire is not None:  # un appui en cours sur une fenêtre qui disparaît : on rend la souris
            self._tire = None
            user32.ReleaseCapture()
        if self.hwnd and self.visible:
            user32.ShowWindow(self.hwnd, 0)
            self.visible = False

    def devant(self) -> None:
        ordre(lambda: self.hwnd and user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010))

    def captures(self, cacher: bool) -> None:
        self.cacher_des_captures = cacher
        ordre(lambda: self.hwnd and user32.SetWindowDisplayAffinity(self.hwnd, 0x11 if cacher else 0))

    def rect(self) -> tuple[int, int, int, int] | None:
        return (self.x, self.y, self.x + self.w, self.y + self.h) if self.visible else None

    def opaque(self, cx: int, cy: int) -> bool:
        i = cy * self.w + cx
        return 0 <= cx < self.w and 0 <= cy < self.h and i < len(self.alpha_masque) and self.alpha_masque[i] > 20

    # ---- souris -----------------------------------------------------------------------------------------------
    def _message(self, msg, wp, lp):
        if msg == WM_MOUSEACTIVATE:
            return 3  # MA_NOACTIVATE : jamais le focus
        if msg == WM_SETCURSOR:
            # une main : on peut cliquer ; des flèches là où on peut seulement déplacer (la poignée de la barre)
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            deplacer = self.zone_deplacement is not None and self.zone_deplacement(pt.x - self.x, pt.y - self.y)
            user32.SetCursor(_croix if deplacer and _croix else _main)
            return 1
        if not self.souris:
            return None
        if msg == WM_LBUTTONDOWN:
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            self._tire = (pt.x, pt.y, self.x, self.y)
            self._deplacee = False
            user32.SetCapture(self.hwnd)
            if self.sur_appui:
                self.sur_appui()
            return 0
        if msg == WM_MOUSEMOVE:
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            if not self._suivi:
                tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), 0x2, self.hwnd, 0)  # TME_LEAVE
                user32.TrackMouseEvent(ctypes.byref(tme))
                self._suivi = True
            if self._tire and self.deplacable:
                x0, y0, wx, wy = self._tire
                if abs(pt.x - x0) > 6 or abs(pt.y - y0) > 6:
                    self._deplacee = True
                if self._deplacee:
                    self._deplacer(wx + pt.x - x0, wy + pt.y - y0)
                    if self.sur_deplace:
                        self.sur_deplace(self.x, self.y)
            elif self.sur_survol and not self._tire:
                self.sur_survol(pt.x, pt.y)
            return 0
        if msg == 0x0215:  # WM_CAPTURECHANGED : la souris est rendue, plus d'appui en cours
            self._tire = None
            return 0
        if msg == WM_MOUSELEAVE:
            self._suivi = False
            if self.sur_survol:
                self.sur_survol(None, None)
            return 0
        if msg == WM_LBUTTONUP:
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            tire, self._tire = self._tire, None  # avant ReleaseCapture : il envoie WM_CAPTURECHANGED tout de suite
            user32.ReleaseCapture()
            if tire is None:
                return 0
            if self._deplacee:
                if self.sur_lache:
                    self.sur_lache(self.x, self.y, True)
            elif self.sur_clic:
                self.sur_clic(pt.x, pt.y)
            return 0
        return None


def _bgra_premultiplie(image) -> tuple[bytes, int, int]:
    """Image PIL RGBA → octets BGRA prémultipliés (ce qu'attend UpdateLayeredWindow)."""
    from PIL import Image, ImageChops

    im = image.convert("RGBA")
    r, g, b, a = im.split()
    r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
    return Image.merge("RGBA", (b, g, r, a)).tobytes(), im.width, im.height
