"""Pocketgeist pour Linux : le tunnel de ce cloud vers le connecteur (16/12/2026).

Quand ce cloud est dans un compte Pocketgeist, il garde une connexion sortante (WebSocket) vers le connecteur commun ;
les appareils du même compte ouvrent alors sa page par https://…/c/<cloud>/, de n'importe où, sans Tailscale ni port
ouvert chez la personne. Chaque requête qui arrive par le tunnel est rejouée sur la page locale (127.0.0.1), avec le
jeton du kit : mêmes règles que pour la page (une main à la fois, écrans, historique). Rien n'est gardé de ce qui passe.

Trames (binaire) : 1 octet de genre, 4 octets de numéro de flux (petit-boutiste), puis le contenu. Genres : voir T.
Un client WebSocket minimal est écrit ici (bibliothèque standard seulement, comme le reste du kit).
"""
import base64
import http.client
import json
import os
import socket
import ssl
import struct
import threading
import time
from urllib.parse import urlparse

T = dict(REQ=1, REQ_MORCEAU=2, REQ_FIN=3, REP=11, REP_MORCEAU=12, REP_FIN=13, REP_ERREUR=14,
         WS_OUVRIR=21, WS_OK=22, WS_REFUS=23, WS_TEXTE=24, WS_BINAIRE=25, WS_FERMER=26)
MORCEAU = 256 * 1024
RETIRES = {"host", "connection", "upgrade", "sec-websocket-key", "sec-websocket-version", "sec-websocket-extensions",
           "content-length", "transfer-encoding", "accept-encoding"}


def trame(genre, id_, contenu=b""):
    if isinstance(contenu, str):
        contenu = contenu.encode()
    return bytes([genre]) + struct.pack("<I", id_) + contenu


def lire_trame(b):
    return b[0], struct.unpack("<I", b[1:5])[0], b[5:]


class WS:
    """Client WebSocket minimal (RFC 6455) : texte, binaire, ping/pong, fermeture, trames fragmentées."""

    def __init__(self, url, entetes=None, delai=20):
        u = urlparse(url)
        securise = u.scheme == "wss"
        port = u.port or (443 if securise else 80)
        s = socket.create_connection((u.hostname, port), timeout=delai)
        if securise:
            s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname)
        cle = base64.b64encode(os.urandom(16)).decode()
        chemin = (u.path or "/") + ("?" + u.query if u.query else "")
        lignes = [f"GET {chemin} HTTP/1.1", f"Host: {u.hostname}" + (f":{u.port}" if u.port else ""), "Upgrade: websocket",
                  "Connection: Upgrade", f"Sec-WebSocket-Key: {cle}", "Sec-WebSocket-Version: 13"]
        for k, v in (entetes or {}).items():
            lignes.append(f"{k}: {v}")
        s.sendall(("\r\n".join(lignes) + "\r\n\r\n").encode())
        reponse = b""
        while b"\r\n\r\n" not in reponse:
            bout = s.recv(4096)
            if not bout:
                raise ConnectionError("fermé pendant l'ouverture")
            reponse += bout
        tete, self.reste = reponse.split(b"\r\n\r\n", 1)
        lignes = tete.decode("latin-1").split("\r\n")
        if " 101 " not in lignes[0] + " ":
            raise ConnectionError(lignes[0])
        self.entetes = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip() for l in lignes[1:] if ":" in l}
        s.settimeout(None)
        if hasattr(socket, "TCP_USER_TIMEOUT"):   # réseau disparu sans prévenir : le « ping » resté sans accusé coupe en 1 min
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, 60_000)   # (avant : un quart d'heure injoignable)
        self.s = s
        self.verrou = threading.Lock()
        self.ferme = False

    def _lire(self, n):
        while len(self.reste) < n:
            bout = self.s.recv(65536)
            if not bout:
                raise ConnectionError("fermé")
            self.reste += bout
        d, self.reste = self.reste[:n], self.reste[n:]
        return d

    def envoyer(self, donnees, code=None):
        if isinstance(donnees, str):
            donnees, code = donnees.encode(), code or 1
        code = code or 2
        n = len(donnees)
        tete = bytes([0x80 | code])
        tete += bytes([0x80 | n]) if n < 126 else (bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        masque = os.urandom(4)
        corps = bytes(b ^ masque[i % 4] for i, b in enumerate(donnees)) if n < 4096 else _masquer(donnees, masque)
        with self.verrou:
            self.s.sendall(tete + masque + corps)

    def recevoir(self):
        """(code, données) : 1 texte (str), 2 binaire (bytes) ; None quand la connexion se ferme."""
        morceaux, code0 = [], None
        while True:
            a, b = self._lire(2)
            fin, code, n = a & 0x80, a & 0x0F, b & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._lire(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._lire(8))[0]
            masque = self._lire(4) if b & 0x80 else None
            d = self._lire(n)
            if masque:
                d = _masquer(d, masque)
            if code == 8:
                self.fermer()
                return None
            if code == 9:
                self.envoyer(d, 10)
                continue
            if code == 10:
                continue
            if code in (1, 2):
                code0 = code
            morceaux.append(d)
            if fin:
                tout = b"".join(morceaux)
                return (1, tout.decode("utf-8", "replace")) if code0 == 1 else (2, tout)

    def couper(self):
        """Ferme d'un autre fil : « close » seul ne réveille pas celui qui attend un message."""
        try:
            self.envoyer(b"", 8)
        except OSError:
            pass
        self.ferme = True
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def fermer(self):
        if self.ferme:
            return
        self.ferme = True
        try:
            self.envoyer(b"", 8)
        except OSError:
            pass
        try:
            self.s.close()
        except OSError:
            pass


def _masquer(d, m):
    n = len(d)
    cle = (m * (n // 4 + 1))[:n]
    return (int.from_bytes(d, "big") ^ int.from_bytes(cle, "big")).to_bytes(n, "big")


class Tunnel:
    """Garde le tunnel ouvert tant que ce cloud est dans un compte ; rejoue chaque requête sur la page locale."""

    def __init__(self, compte, port_local, jeton, journal=print):
        self.compte, self.port, self.jeton, self.journal = compte, port_local, jeton, journal
        self.ws = None
        self.flux = {}       # requêtes en cours : numéro → [méta, corps]
        self.locaux = {}     # WebSockets locales : numéro → WS
        self.etat = "arrete"
        self.ident = None    # l'identifiant de la liaison ouverte
        threading.Thread(target=self._boucle, daemon=True).start()

    def verifier(self):
        """Le compte a changé (quitté, retiré d'ailleurs, fiche refaite) : la liaison ouverte avec l'ancien se ferme tout de
        suite (elle restait ouverte jusqu'à la prochaine coupure ; audit du 28/12/2026)."""
        ws, i = self.ws, self.compte.identite()
        if ws is not None and not ws.ferme and (not i.get("compte") or i.get("id") != self.ident):
            ws.couper()

    def _boucle(self):
        attente = 2
        while True:
            ident = self.compte.identite()
            if not (ident.get("id") and ident.get("compte")):
                self.etat = "hors_compte"
                time.sleep(10)
                continue
            base = self.compte.connecteur
            url = ("wss://" + base[8:] if base.startswith("https://") else "ws://" + base[7:]) + "/tunnel/source"
            try:
                self.ws = WS(url, {"Authorization": f"Bearer {ident['id']}:{ident['secret']}", "User-Agent": "Pocketgeist-Linux/1.0"})
                self.ident = ident["id"]
                self.verifier()   # quitté pendant la connexion
                self.etat, attente = "relie", 2
                self.journal("tunnel : relié au connecteur")
                threading.Thread(target=self._garder_en_vie, args=(self.ws,), daemon=True).start()
                while True:
                    m = self.ws.recevoir()
                    if m is None:
                        break
                    if m[0] == 2:
                        self._trame(m[1])
            except Exception as e:  # coupure, connecteur injoignable, refus : on réessaie (de plus en plus lentement)
                self.journal("tunnel : " + str(e)[:120])
            self.etat = "coupe"
            for w in list(self.locaux.values()):
                w.fermer()
            self.locaux.clear(); self.flux.clear()
            time.sleep(attente)
            attente = min(attente * 2, 120)

    def _garder_en_vie(self, ws):
        while not ws.ferme:
            time.sleep(30)
            try:
                ws.envoyer("ping")
            except OSError:
                return

    def _envoyer(self, ws, genre, id_, contenu=b""):
        """Répond par la liaison d'où venait la demande, jamais par une nouvelle : les numéros y désignent autre chose."""
        try:
            ws.envoyer(trame(genre, id_, contenu))
        except (OSError, AttributeError):
            pass

    def _entetes(self, entetes):
        h = {k: v for k, v in (entetes or {}).items() if k.lower() not in RETIRES}
        h["Authorization"] = "Bearer " + self.jeton   # le tunnel vaut le jeton du kit : les appareils du compte sont chez eux
        return h

    def _trame(self, b):
        genre, id_, contenu = lire_trame(b)
        if genre == T["REQ"]:
            self.flux[id_] = [json.loads(contenu), bytearray()]
        elif genre == T["REQ_MORCEAU"] and id_ in self.flux:
            self.flux[id_][1] += contenu
        elif genre == T["REQ_FIN"] and id_ in self.flux:
            meta, corps = self.flux.pop(id_)
            threading.Thread(target=self._requete, args=(self.ws, id_, meta, bytes(corps)), daemon=True).start()
        elif genre == T["WS_OUVRIR"]:
            threading.Thread(target=self._ouvrir_ws, args=(self.ws, id_, json.loads(contenu)), daemon=True).start()
        elif genre in (T["WS_TEXTE"], T["WS_BINAIRE"]) and id_ in self.locaux:
            try:
                self.locaux[id_].envoyer(contenu.decode("utf-8", "replace") if genre == T["WS_TEXTE"] else contenu)
            except OSError:
                self.locaux.pop(id_, None)
        elif genre == T["WS_FERMER"] and id_ in self.locaux:
            self.locaux.pop(id_).fermer()

    def _requete(self, ws, id_, meta, corps):
        try:
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=300)   # un Distant peut faire attendre 4 min 30
            c.request(meta.get("methode", "GET"), meta.get("chemin", "/"), body=corps or None, headers=self._entetes(meta.get("entetes")))
            r = c.getresponse()
            self._envoyer(ws, T["REP"], id_, json.dumps({"statut": r.status, "entetes": dict(r.getheaders())}))
            while True:
                bout = r.read(MORCEAU)
                if not bout:
                    break
                self._envoyer(ws, T["REP_MORCEAU"], id_, bout)
            self._envoyer(ws, T["REP_FIN"], id_)
            c.close()
        except Exception as e:
            self._envoyer(ws, T["REP_ERREUR"], id_, str(e)[:200])

    def _ouvrir_ws(self, ws, id_, meta):
        h = self._entetes(meta.get("entetes"))
        h.pop("origin", None); h.pop("Origin", None)
        try:
            w = WS(f"ws://127.0.0.1:{self.port}{meta.get('chemin', '/')}", h)
        except Exception:
            self._envoyer(ws, T["WS_REFUS"], id_)
            return
        if ws is not self.ws or ws.ferme:   # la liaison a été coupée entre-temps
            w.fermer()
            return
        self.locaux[id_] = w
        self._envoyer(ws, T["WS_OK"], id_, json.dumps({"protocole": w.entetes.get("sec-websocket-protocol", "")}))
        try:
            while True:
                m = w.recevoir()
                if m is None:
                    break
                self._envoyer(ws, T["WS_TEXTE"] if m[0] == 1 else T["WS_BINAIRE"], id_, m[1])
        except Exception:
            pass
        if self.locaux.get(id_) is w:
            self.locaux.pop(id_, None)
            self._envoyer(ws, T["WS_FERMER"], id_)
