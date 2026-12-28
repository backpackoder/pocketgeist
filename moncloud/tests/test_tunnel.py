"""Le tunnel vers le connecteur : une réponse ne part jamais par une autre liaison que celle de sa demande."""
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tunnel as TU  # noqa: E402


class FauxWS:
    def __init__(self):
        self.envois, self.ferme = [], False

    def envoyer(self, d, code=None):
        if self.ferme:
            raise OSError("fermé")
        self.envois.append(TU.lire_trame(d))

    def fermer(self):
        self.ferme = True


class TestTunnel(unittest.TestCase):
    def tunnel(self, port):
        t = TU.Tunnel.__new__(TU.Tunnel)
        t.port, t.jeton, t.journal, t.flux, t.locaux, t.ws = port, "j", print, {}, {}, FauxWS()
        return t

    def test_reponse_d_une_liaison_coupee(self):
        import http.server

        entree, suite = threading.Event(), threading.Event()

        class S(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                entree.set()
                suite.wait(10)
                self.send_response(200)
                self.send_header("Content-Length", "6")
                self.end_headers()
                self.wfile.write(b"secret")

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        t = self.tunnel(srv.server_port)
        t._trame(TU.trame(TU.T["REQ"], 7, '{"methode":"GET","chemin":"/"}'))
        t._trame(TU.trame(TU.T["REQ_FIN"], 7))
        self.assertTrue(entree.wait(5))
        ancienne, t.ws = t.ws, FauxWS()   # la liaison tombe, une autre s'ouvre ; le numéro 7 y est à quelqu'un d'autre
        ancienne.fermer()
        suite.set()
        for f in threading.enumerate():
            if f.name.endswith("(_requete)"):
                f.join(5)
        self.assertEqual(t.ws.envois, [])


class TestQuitterLeCompte(unittest.TestCase):
    """Quitter le compte ferme la liaison ouverte ; elle restait en place jusqu'à la prochaine coupure (28/12/2026)."""

    def test_liaison_fermee(self):
        import base64
        import hashlib
        import socket
        import time

        ecoute = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(ecoute.close)
        ouverts, fermes = [], threading.Event()

        def servir():
            c, _ = ecoute.accept()
            tete = b""
            while b"\r\n\r\n" not in tete:
                tete += c.recv(4096)
            cle = [l.split(b": ")[1] for l in tete.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
            h = base64.b64encode(hashlib.sha1(cle + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
            c.sendall(b"HTTP/1.1 101 X\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + h + b"\r\n\r\n")
            ouverts.append(1)
            while c.recv(4096):
                pass
            fermes.set()
            c.close()

        threading.Thread(target=servir, daemon=True).start()

        class Compte:
            connecteur = "http://127.0.0.1:%d" % ecoute.getsockname()[1]
            d = {"id": "a", "secret": "s", "compte": "t@exemple.fr"}

            def identite(self):
                return dict(self.d)

        compte = Compte()
        t = TU.Tunnel(compte, 1, "j", journal=lambda *_: None)

        def attendre(cond, s=5):
            fin = time.time() + s
            while time.time() < fin and not cond():
                time.sleep(0.02)
            return cond()

        self.assertTrue(attendre(lambda: t.etat == "relie" and ouverts))
        t.verifier()   # toujours dans le compte : rien ne change
        self.assertFalse(fermes.wait(0.3))
        compte.d = {"id": "a", "secret": "s"}
        t.verifier()
        self.assertTrue(fermes.wait(3))
        self.assertTrue(attendre(lambda: t.etat == "hors_compte"))


if __name__ == "__main__":
    unittest.main()
