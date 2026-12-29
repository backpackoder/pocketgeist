"""Pocketgeist Desktop : voir et piloter ce PC depuis un autre appareil du même compte (16/12/2026).

Comme sur le téléphone (Partage.kt) : quand la personne le permet (Réglages → Compte), le PC garde un tunnel ouvert vers
le connecteur (/tunnel/source, le même que Pocketgeist pour Linux) et répond lui-même à ce qui y passe, sans serveur
local : la page visionneuse.html (la même pour toutes les versions) et le WebSocket « flux » (images JPEG une à une, la
suivante quand la précédente est affichée ; gestes en retour).

Accord : à chaque ouverture, la fenêtre de Pocketgeist demande (Accepter, Refuser), avec le nom de l'appareil qui
demande ; sans réponse en 90 s, refusé. Réglage « Sans demander » : pour un PC sans personne devant. Tant que quelqu'un
regarde, la fenêtre le montre avec « Arrêter ». Écran principal seulement.

Gestes (coordonnées de 0 à 1 de l'image) : toucher = clic, appui long = clic droit, glisser = défiler, maintenir puis
glisser = glisser-déposer, molette, touches (Échap, Démarrer, Fenêtres), clavier d'un ordinateur, texte.
"""
from __future__ import annotations

import hashlib
import io
import json
import queue
import struct
import threading
import time
import urllib.parse
from pathlib import Path

from windows_mcp import pocketgeist as _pg
from windows_mcp.pocketgeist.erreurs import ignoree

T = dict(REQ=1, REQ_MORCEAU=2, REQ_FIN=3, REP=11, REP_MORCEAU=12, REP_FIN=13, REP_ERREUR=14,
         WS_OUVRIR=21, WS_OK=22, WS_REFUS=23, WS_TEXTE=24, WS_BINAIRE=25, WS_FERMER=26)
MORCEAU = 256 * 1024
COTE_MAX = 1600          # plus grand côté des images envoyées (pixels)
QUALITE = 65             # JPEG
ATTENTE_ACCORD = 90      # secondes
MEMOIRE_ACCORD = 600     # un appareil accepté il y a moins de 10 min n'est pas redemandé
EN_VOL = 2               # images envoyées pas encore affichées, au plus : la suivante part pendant le trajet de l'autre
PAGE = Path(__file__).with_name("visionneuse.html")

# touches du navigateur (KeyboardEvent.key) → noms de touches de Pocketgeist Desktop (outil Shortcut)
TOUCHES_NAVIGATEUR = {"Enter": "enter", "Backspace": "backspace", "Tab": "tab", "Escape": "esc", "Delete": "delete",
                      "Home": "home", "End": "end", "PageUp": "pageup", "PageDown": "pagedown", "ArrowUp": "up",
                      "ArrowDown": "down", "ArrowLeft": "left", "ArrowRight": "right", " ": "space", "Insert": "insert",
                      **{f"F{i}": f"f{i}" for i in range(1, 13)}}
TOUCHES_BARRE = {"echap": "esc", "demarrer": "win", "fenetres": "win+tab", "bureau": "win+d"}


def actif() -> bool:
    return bool(_pg.R.get("partage_actif", False))


def sans_demander() -> bool:
    return bool(_pg.R.get("partage_sans_demander", False))


def trame(genre: int, id_: int, contenu: bytes | str = b"") -> bytes:
    if isinstance(contenu, str):
        contenu = contenu.encode()
    return bytes([genre]) + struct.pack("<I", id_) + contenu


def lire_trame(b: bytes) -> tuple[int, int, bytes]:
    return b[0], struct.unpack("<I", b[1:5])[0], b[5:]


def raccourci_de_touche(d: dict) -> str | None:
    """Une touche tapée sur un ordinateur qui regarde → le raccourci à rejouer ici (« ctrl+c », « enter »…), ou None
    pour un simple caractère (tapé comme texte)."""
    cle = str(d.get("cle") or "")
    mods = [m for m, k in (("ctrl", "ctrl"), ("alt", "alt"), ("shift", "shift"), ("win", "meta")) if d.get(k)]
    nom = TOUCHES_NAVIGATEUR.get(cle)
    if nom is None:
        if len(cle) != 1:
            return ""          # touche inconnue (Dead, Unidentified, modificateur seul) : rien
        if not mods or mods == ["shift"]:
            return None        # un caractère : texte
        if "ctrl" in mods and "alt" in mods and not cle.isalnum():
            return None        # AltGr (« @ », « # », « € » sur un clavier français) : le caractère lui-même
        nom = cle.lower()
    return "+".join(mods + [nom])


class Spectateur:
    def __init__(self, id_: int, de: str):
        self.id, self.de = id_, de
        self.accepte = False
        self.en_vol = 0          # images envoyées, pas encore affichées (accusé « ok »)
        self.envoye_a = 0.0      # 0 : rien reçu encore, sa première image part même si l'écran n'a pas bougé

    @property
    def pret(self) -> bool:
        return self.en_vol < EN_VOL


class Partage:
    """La logique du partage, sans Windows : envoyer (vers le tunnel), capturer, agir et demander l'accord sont donnés
    (les essais les remplacent)."""

    def __init__(self, envoyer, capturer, agir, demander, signaler=lambda noms, mode: None, nom_pc=lambda: "PC"):
        self.envoyer, self.capturer, self.agir, self.demander = envoyer, capturer, agir, demander
        self.signaler, self.nom_pc = signaler, nom_pc
        self.spectateurs: dict[int, Spectateur] = {}
        self.acceptes: dict[str, float] = {}
        self.requetes: dict[int, list] = {}
        self.verrou = threading.Lock()
        self.capture: threading.Thread | None = None
        self.gestes: queue.Queue = queue.Queue()   # rejoués dans l'ordre par un seul fil (il n'y a qu'une souris)
        self._fil_gestes: threading.Thread | None = None

    # ---- le tunnel ----
    def recevoir(self, b: bytes) -> None:
        genre, id_, contenu = lire_trame(b)
        if genre == T["REQ"]:
            self.requetes[id_] = [json.loads(contenu), bytearray()]
        elif genre == T["REQ_MORCEAU"] and id_ in self.requetes:
            self.requetes[id_][1] += contenu
        elif genre == T["REQ_FIN"] and id_ in self.requetes:
            meta, _ = self.requetes.pop(id_)
            self._repondre(id_, meta)
        elif genre == T["WS_OUVRIR"]:
            threading.Thread(target=self._ouvrir_flux, args=(id_, json.loads(contenu)), daemon=True).start()
        elif genre == T["WS_TEXTE"] and id_ in self.spectateurs:
            self._geste(self.spectateurs[id_], contenu.decode("utf-8", "replace"))
        elif genre == T["WS_FERMER"]:
            self.retirer(id_, fin=False)

    def _texte(self, id_: int, o: dict) -> None:
        self.envoyer(trame(T["WS_TEXTE"], id_, json.dumps(o)))

    def _repondre(self, id_: int, meta: dict) -> None:
        chemin = str(meta.get("chemin", "/")).split("?")[0]
        if meta.get("methode", "GET") == "GET" and chemin in ("/", "/index.html"):
            corps, statut, type_ = PAGE.read_bytes(), 200, "text/html; charset=utf-8"
        else:
            corps, statut, type_ = b"introuvable", 404, "text/plain; charset=utf-8"
        self.envoyer(trame(T["REP"], id_, json.dumps({"statut": statut, "entetes": {"Content-Type": type_, "Cache-Control": "no-store"}})))
        for i in range(0, len(corps), MORCEAU):
            self.envoyer(trame(T["REP_MORCEAU"], id_, corps[i:i + MORCEAU]))
        self.envoyer(trame(T["REP_FIN"], id_))

    # ---- les spectateurs ----
    def _ouvrir_flux(self, id_: int, meta: dict) -> None:
        if str(meta.get("chemin", "")).split("?")[0] != "/flux":
            self.envoyer(trame(T["WS_REFUS"], id_))
            return
        entetes = {str(k).lower(): v for k, v in (meta.get("entetes") or {}).items()}
        de = urllib.parse.unquote(str(entetes.get("x-pg-appareil") or "")).strip()[:40] or _pg.texte(
            "Un autre appareil", "Another device", "Otro dispositivo")
        s = Spectateur(id_, de)
        with self.verrou:
            self.spectateurs[id_] = s
        self.envoyer(trame(T["WS_OK"], id_, json.dumps({"protocole": ""})))
        if sans_demander() or self.acceptes.get(de, 0) > time.time() - MEMOIRE_ACCORD:
            oui = True
        else:
            self._texte(id_, {"type": "attente"})
            oui = self.demander(de, lambda: self.spectateurs.get(id_) is s)
        if self.spectateurs.get(id_) is not s:
            return   # parti pendant la demande
        if oui is not True:
            self._texte(id_, {"type": "refus", "raison": "sans_reponse" if oui is None else "refus"})
            self.retirer(id_, fin=False)
            self.envoyer(trame(T["WS_FERMER"], id_))
            return
        self.acceptes[de] = time.time()
        s.accepte = True
        self._texte(id_, {"type": "info", "genre": "pc", "nom": self.nom_pc(), "mode": "fluide", "pilotage": True})
        self._signaler()
        with self.verrou:
            if self.capture is None:
                self.capture = threading.Thread(target=self._boucle_capture, name="pocketgeist-partage", daemon=True)
                self.capture.start()

    def retirer(self, id_: int, fin: bool) -> None:
        with self.verrou:
            s = self.spectateurs.pop(id_, None)
        if s and fin:
            self._texte(id_, {"type": "fin"})
            self.envoyer(trame(T["WS_FERMER"], id_))
        if s:
            self._signaler()

    def arreter_tout(self) -> None:
        """« Arrêter » ici (ou le réglage coupé) : tous les spectateurs partent."""
        for id_ in list(self.spectateurs):
            self.retirer(id_, fin=True)
        self.acceptes.clear()

    def noms(self) -> list[str]:
        return sorted({s.de for s in self.spectateurs.values() if s.accepte})

    def _signaler(self) -> None:
        try:
            self.signaler(self.noms(), "fluide")
        except Exception as e:
            ignoree("partage._signaler", e)

    # ---- l'image ----
    def _boucle_capture(self) -> None:
        signature, dernier = b"", 0.0
        while True:
            with self.verrou:   # la fin se décide avec l'arrivée d'un autre : jamais un nouvel appareil sans image
                if not any(s.accepte for s in self.spectateurs.values()):
                    self.capture = None
                    return
            try:
                signature, dernier = self._une_image(signature, dernier)
            except Exception as exc:   # jamais d'arrêt silencieux : noté, puis on continue
                from windows_mcp.pocketgeist import journal as _j

                _j.note("partage_image_erreur", erreur=repr(exc)[:200])
                time.sleep(0.5)

    def _une_image(self, signature: bytes, dernier: float) -> tuple[bytes, float]:
        """Une image pour les spectateurs prêts (ceux qui ont affiché la précédente), si l'écran a changé ou toutes les 2 s."""
        maintenant = time.time()
        for s in list(self.spectateurs.values()):
            if s.en_vol and maintenant - s.envoye_a > 5:
                s.en_vol = 0      # images perdues : on repart
        prets = [s for s in list(self.spectateurs.values()) if s.accepte and s.pret]
        if not prets:
            time.sleep(0.015)
            return signature, dernier
        try:
            image = self.capturer()
        except Exception:
            image = None
        if image is None:
            time.sleep(0.2)
            return signature, dernier
        f = min(1.0, COTE_MAX / max(image.size))
        if f < 1.0:
            image = image.resize((int(image.width * f), int(image.height * f)))
        # l'image entière : sur une vignette, un mot tapé ne changeait rien et n'arrivait que 2 s plus tard (28/12/2026)
        sig = hashlib.blake2b(image.tobytes(), digest_size=8).digest()
        if sig == signature and maintenant - dernier < 2 and all(s.envoye_a for s in prets):
            time.sleep(0.04)
            return signature, dernier
        tampon = io.BytesIO()
        image.convert("RGB").save(tampon, "JPEG", quality=QUALITE)
        jpeg = tampon.getvalue()
        signature, dernier = sig, maintenant
        for s in prets:
            s.en_vol, s.envoye_a = s.en_vol + 1, maintenant
            self.envoyer(trame(T["WS_BINAIRE"], s.id, jpeg))
        return signature, dernier

    # ---- les gestes ----
    def _geste(self, s: Spectateur, texte: str) -> None:
        if not s.accepte:
            return
        try:
            m = json.loads(texte)
        except ValueError:
            return
        t = m.get("type")
        if t == "ok":
            s.en_vol = max(0, s.en_vol - 1)
        elif t == "arreter":
            self.retirer(s.id, fin=False)
        elif t in ("toucher", "appui_long", "glisser", "maintenir", "molette", "touche", "cle", "texte"):
            # à part : un glisser-déposer dure jusqu'à 3 s, et la liaison (images, « Arrêter ») ne doit pas l'attendre
            with self.verrou:
                self.gestes.put((s, m))
                if self._fil_gestes is None:
                    self._fil_gestes = threading.Thread(target=self._boucle_gestes, name="pocketgeist-partage-gestes", daemon=True)
                    self._fil_gestes.start()

    def _boucle_gestes(self) -> None:
        while True:
            try:
                s, m = self.gestes.get(timeout=30)
            except queue.Empty:
                with self.verrou:
                    if self.gestes.empty():
                        self._fil_gestes = None
                        return
                continue
            if self.spectateurs.get(s.id) is not s:   # parti ou arrêté : ses gestes en attente ne se font plus
                continue
            try:
                self.agir(m)
            except Exception as exc:
                from windows_mcp.pocketgeist import journal as _j

                _j.note("partage_geste_erreur", geste=m.get("type"), erreur=str(exc)[:120])


# ---- Windows : capture, gestes, tunnel ----------------------------------------------------------------------
def taille_ecran() -> tuple[int, int]:
    import ctypes

    u = ctypes.windll.user32
    return u.GetSystemMetrics(0), u.GetSystemMetrics(1)   # l'écran principal, en pixels réels


def capturer_ecran():
    """L'écran principal, par GDI (mss, sinon Pillow) : ≈ 40 ms, sans les arrêts de la capture DXGI (dxcam), qui
    échoue par moments (essai du 16/12/2026 : « No module named cv2 » une fois sur deux, et plus d'image ensuite)."""
    from windows_mcp import uia
    from windows_mcp.desktop import screenshot

    l, h = taille_ecran()
    for moteur in ("mss", "pillow"):
        try:
            image, _ = screenshot.capture(uia.Rect(0, 0, l, h), backend=moteur)
            if image is not None:
                return image
        except Exception:
            continue
    return None


def agir_windows(m: dict) -> None:
    """Rejoue ici un geste reçu (souris et clavier de Windows, comme une personne devant le PC)."""
    from windows_mcp import uia
    from windows_mcp.desktop.service import sendkeys_de_raccourci

    l, h = taille_ecran()

    def px(v, n):
        return int(min(1.0, max(0.0, float(v or 0))) * (n - 1))

    t = m.get("type")
    if t == "toucher":
        uia.Click(px(m.get("x"), l), px(m.get("y"), h), waitTime=0.05)
    elif t == "appui_long":
        uia.RightClick(px(m.get("x"), l), px(m.get("y"), h), waitTime=0.05)
    elif t == "maintenir":   # glisser-déposer
        uia.DragDrop(px(m.get("x1"), l), px(m.get("y1"), h), px(m.get("x2"), l), px(m.get("y2"), h),
                     waitTime=0.05, duration=min(3.0, max(0.1, float(m.get("ms") or 300) / 1000)))
    elif t in ("glisser", "molette"):
        if t == "glisser":   # le doigt monte : la page descend (comme sur un écran tactile)
            x, y, crans = m.get("x1"), m.get("y1"), round((float(m.get("y1") or 0) - float(m.get("y2") or 0)) * 15)
        else:
            x, y, crans = m.get("x"), m.get("y"), round(float(m.get("dy") or 0) / 100)
        uia.SetCursorPos(px(x, l), px(y, h))
        crans = max(-30, min(30, crans))
        if crans > 0:
            uia.WheelDown(crans, interval=0.01, waitTime=0.02)
        elif crans < 0:
            uia.WheelUp(-crans, interval=0.01, waitTime=0.02)
    elif t == "touche":
        r = TOUCHES_BARRE.get(str(m.get("nom")))
        if r:
            uia.SendKeys(sendkeys_de_raccourci(r), interval=0.01, waitTime=0.05)
    elif t == "cle":
        r = raccourci_de_touche(m)
        if r is None:
            ecrire(str(m.get("cle")))
        elif r:
            uia.SendKeys(sendkeys_de_raccourci(r), interval=0.01, waitTime=0.02)
    elif t == "texte":
        ecrire(str(m.get("texte") or "")[:5000])


def ecrire(texte: str) -> None:
    from windows_mcp import uia
    from windows_mcp.desktop.service import sendkeys_de_raccourci

    if not texte:
        return
    if len(texte) > 20 or not texte.isascii():   # long ou accentué : par le presse-papiers (fiable, comme l'outil Type)
        uia.SetClipboardText(texte, hors_historique=True)
        uia.SendKeys(sendkeys_de_raccourci("ctrl+v"), interval=0.01, waitTime=0.05)
    else:
        uia.SendKeys("".join("{" + c + "}" if c in "{}+^%~()[]" else c for c in texte), interval=0.01, waitTime=0.02)


# l'accord : la fenêtre de Pocketgeist le demande ; la réponse revient par repondre()
_attente = {"de": None, "fin": threading.Event(), "oui": None}
_verrou_accord = threading.Lock()


def demander_accord(de: str, encore=lambda: True) -> bool | None:
    """« encore » : l'appareil qui demande est toujours là ; parti, sa demande s'efface et laisse la place à la suivante."""
    with _verrou_accord:   # une demande à la fois
        if not encore():
            return None
        _attente.update(de=de, oui=None, fin=threading.Event())
        from windows_mcp.pocketgeist import fenetre

        threading.Thread(target=fenetre.ouvrir, args=("partage|" + de,), daemon=True).start()
        fin = time.monotonic() + ATTENTE_ACCORD
        while encore() and time.monotonic() < fin and not _attente["fin"].wait(0.3):
            pass
        oui = _attente["oui"]
        _attente["de"] = None
        return oui


def repondre(oui: bool) -> None:
    if _attente["de"] is not None:
        _attente["oui"] = bool(oui)
        _attente["fin"].set()


etat = {"noms": [], "tunnel": "arrete"}
_partage: Partage | None = None
_fil: threading.Thread | None = None
_arret = threading.Event()


def _signaler(noms: list[str], mode: str) -> None:
    etat["noms"] = noms


def demarrer() -> None:
    """Ouvre le tunnel si le partage est permis et que ce PC est dans un compte ; sinon ne fait rien."""
    global _fil
    if not actif() or not _pg.R.get("compte"):
        return
    _arret.clear()
    if _fil and _fil.is_alive():
        return
    import asyncio

    _fil = threading.Thread(target=lambda: asyncio.run(_boucle()), name="pocketgeist-partage-tunnel", daemon=True)
    _fil.start()


def arreter() -> None:
    _arret.set()
    if _partage:
        _partage.arreter_tout()
    _fermer_tunnel()


_liaison: dict = {"ws": None, "boucle": None}  # le tunnel ouvert, pour le fermer d'ici


def _fermer_tunnel() -> None:
    """Tout de suite : sans ça il restait ouvert jusqu'à 30 s, et rallumer entre-temps gardait l'ancien connecteur."""
    import asyncio

    ws, boucle = _liaison["ws"], _liaison["boucle"]
    if ws is not None and boucle is not None and boucle.is_running():
        asyncio.run_coroutine_threadsafe(ws.close(), boucle)


def arreter_spectateurs() -> None:
    if _partage:
        _partage.arreter_tout()


async def _boucle() -> None:
    import asyncio

    import websockets

    from windows_mcp.pocketgeist import connecteur

    global _partage
    attente = 2
    while actif() and not _arret.is_set():
        try:
            connecteur.inscrire()
            i, ici = connecteur._identite(), connecteur.adresse()
            url = ici.replace("https://", "wss://") + "/tunnel/source"
            async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {i['id']}:{i['secret']}"},
                                          user_agent_header=connecteur.NAVIGATEUR, ping_interval=None, max_size=8 * 1024 * 1024) as ws:
                boucle = asyncio.get_running_loop()
                _liaison.update(ws=ws, boucle=boucle)
                if _arret.is_set() or not actif() or connecteur.adresse() != ici:   # changé pendant la connexion
                    _liaison["ws"] = None
                    continue
                file: asyncio.Queue = asyncio.Queue()

                def envoyer(b: bytes) -> None:   # appelé depuis n'importe quel fil
                    boucle.call_soon_threadsafe(file.put_nowait, b)

                _partage = Partage(envoyer, capturer_ecran, agir_windows, demander_accord, _signaler,
                                   nom_pc=lambda: connecteur.nom_affiche())
                etat["tunnel"], attente = "relie", 2

                async def ecrire():
                    while True:
                        await ws.send(await file.get())

                async def vie():
                    while True:
                        await asyncio.sleep(30)
                        await ws.send("ping")

                taches = [asyncio.create_task(ecrire()), asyncio.create_task(vie())]
                try:
                    async for message in ws:
                        if _arret.is_set() or not actif():
                            break
                        if isinstance(message, bytes):
                            _partage.recevoir(message)
                finally:
                    _liaison["ws"] = None
                    for t in taches:
                        t.cancel()
                    _partage.arreter_tout()
                    raison = getattr(ws, "close_reason", "") or ""
                    if raison == "remplacé":   # une autre installation avec la même identité : on ne se le dispute pas
                        attente = max(attente, 60)
        except Exception as exc:
            from windows_mcp.pocketgeist import journal as _j

            _j.note("partage_tunnel", erreur=str(exc)[:160])
        etat["tunnel"], etat["noms"] = "coupe", []
        for _ in range(attente * 2):
            if _arret.is_set() or not actif():
                etat["tunnel"] = "arrete"
                return
            await asyncio.sleep(0.5)
        attente = min(120, attente * 2)
    etat["tunnel"] = "arrete"
