"""Relier un autre cloud : la clé du nouveau ne part jamais chez l'ancien, et la bulle ne suit plus l'ancien (28/12/2026)."""
import http.server
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from windows_mcp import pocketgeist as _pg  # noqa: E402
from windows_mcp.pocketgeist import distant, moncloud  # noqa: E402

ANCIENNE, NOUVELLE = "a" * 32, "n" * 32


def attendre(cond, s=6.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.02)
    return cond()


class Cloud:
    """Un Pocketgeist Distant réduit à /suivre (attente longue) : note les clés reçues."""

    def __init__(self, nom):
        self.recus = []
        moi = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                moi.recus.append((self.path, self.headers.get("Authorization", "")[7:]))
                if len(moi.recus) > 1:
                    time.sleep(2)
                b = json.dumps({"version": 40, "etat": "accepte", "par": "telephone", "nom": nom, "voir": moi.url + "/ecran/"}).encode()
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    self.wfile.write(b)
                except OSError:
                    pass

            def log_message(self, *a):
                pass

        self.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_port}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def cles(self):
        return {c for _, c in self.recus}


@pytest.fixture
def deux(monkeypatch):
    un, autre = Cloud("un"), Cloud("deux")
    r = dict(_pg.R, moncloud_adresse="", moncloud_nom="", distant_adresse=un.url, distant_jeton=ANCIENNE)
    monkeypatch.setattr(_pg, "R", r)
    monkeypatch.setattr(_pg, "regler", lambda **v: r.update(v))
    yield un, autre
    moncloud.oublier()
    un.s.shutdown()
    autre.s.shutdown()


def test_autre_cloud(deux):
    un, autre = deux
    distant._suivre_cible(un.url + "/distant-navigateur-2")   # l'IA se servait d'un navigateur en plus
    distant.demarrer()
    assert attendre(lambda: distant.nom == "un" and len(un.recus) >= 2)
    assert moncloud.adresse() == un.url
    assert moncloud.regler_a_la_main(autre.url, NOUVELLE) == {"ok": True}
    assert moncloud.adresse() in ("", autre.url)              # plus jamais la page de l'ancien
    assert attendre(lambda: distant.nom == "deux", 4)         # suivi tout de suite, sans attendre la fin de l'attente
    n = len(un.recus)
    time.sleep(2.5)
    assert len(un.recus) == n
    assert un.cles() == {ANCIENNE} and autre.cles() == {NOUVELLE}


def test_plus_de_cloud(deux):
    un, _ = deux
    moncloud.regler_a_la_main(un.url, ANCIENNE)
    distant.demarrer()
    assert attendre(lambda: distant.nom == "un")
    moncloud.oublier()
    assert distant.voir == "" and distant.nom == "" and moncloud.adresse() == ""
    time.sleep(2.5)
    assert distant.voir == ""                                 # la réponse encore en route ne ramène rien
