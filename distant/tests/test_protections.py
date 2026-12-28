"""Le navigateur du cloud : adresses interdites par tous les chemins, mots de passe, messages d'une autre séance, journal.

Demande Playwright pour Python et un Chromium (CHROMIUM=/chemin/vers/chrome) ; sauté sinon.
"""
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

os.environ.setdefault("JETON", "essai-essai-essai-essai")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import serveur as S
    from playwright.sync_api import sync_playwright
except ImportError:
    S = None

PAGE = """<input id=nom><input id=mdp type=PASSWORD>
<iframe srcdoc="<input id=mdp2 type=password>"></iframe><div id=hote></div>
<script>document.getElementById('hote').attachShadow({mode: 'open'}).innerHTML = '<input id=mdp3 type=password>'</script>"""


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/part":
            self.send_response(302); self.send_header("Location", f"http://interdit.test:{self.server.server_port}/secret"); self.end_headers()
            return
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
        corps = "SECRET" if self.path == "/secret" else f'bonjour<iframe src="http://interdit.test:{self.server.server_port}/secret"></iframe>' if self.path == "/cadre" else PAGE
        self.wfile.write(corps.encode())


@unittest.skipIf(S is None, "Playwright absent")
class Protections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.nav = cls.pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None,
                                         args=["--no-sandbox", "--host-resolver-rules=MAP *.test 127.0.0.1"])

    @classmethod
    def tearDownClass(cls):
        cls.nav.close()
        cls.pw.stop()
        cls.site.shutdown()

    def setUp(self):
        self.p = self.nav.new_context().new_page()
        S.etat.update(page=self.p, onglets_avant=None)
        self.base = f"http://permis.test:{self.site.server_port}"
        for m in (mock.patch.object(S, "page", lambda: S.etat["page"]),
                  mock.patch.object(S, "reglages", lambda: {**S.DEFAUTS, "sites_interdits": ["interdit.test"]})):
            m.start(); self.addCleanup(m.stop)

    def tearDown(self):
        self.p.context.close()

    def refuse(self, debut, action, **d):
        with self.assertRaises(S.Refus) as c:
            S.faire(action, d)
        self.assertTrue(str(c.exception).startswith(debut), str(c.exception)[:80])

    def test_un_nouvel_onglet_n_ouvre_que_des_pages_web(self):
        for a in ("file:///etc/passwd", "chrome://settings", "view-source:file:///etc/passwd", "data:text/html,x"):
            self.refuse("SITE_PROTEGE", "nouvel_onglet", adresse=a)
            self.refuse("SITE_PROTEGE", "ouvrir", adresse=a)
        self.assertEqual(S.faire("nouvel_onglet", {})["onglets"], 2)

    def test_les_programmes_du_kit_sont_fermes_a_l_ia(self):
        for a in ("http://navigateur:3000/", "http://navigateur-2:3000/", "http://ecran-telephone:8000/", "http://moncloud:8045/",
                  "http://telephone:5555/", "http://distant:8043/", "http://essai-navigateur-1:3000/", "http://navigateur.:3000/"):
            with mock.patch.object(S.socket, "getaddrinfo", lambda h, *a: [(0, 0, 0, "", ("172.20.0.5" if "navigateur" in h else "172.20.0.9", 0))]):
                S.adresses_du_kit.cache_clear()
                self.refuse("SITE_PROTEGE", "ouvrir", adresse=a)
        S.adresses_du_kit.cache_clear()

    def test_une_redirection_vers_un_site_interdit_n_est_pas_lue(self):
        self.refuse("SITE_PROTEGE", "ouvrir", adresse=self.base + "/part")
        self.refuse("SITE_PROTEGE", "lire")
        self.assertIn("elements", S.faire("ouvrir", {"adresse": self.base + "/"}), "l'IA peut repartir ailleurs")

    def test_un_cadre_interdit_n_est_pas_lu(self):
        r = S.faire("ouvrir", {"adresse": self.base + "/cadre"})
        self.assertIn("bonjour", r["texte"]); self.assertNotIn("SECRET", r["texte"])

    def test_un_mot_de_passe_ne_se_tape_par_aucun_chemin(self):
        S.faire("ouvrir", {"adresse": self.base + "/"})
        self.p.wait_for_timeout(200)
        for ou, sel in ((self.p, "#mdp"), (self.p.frames[1], "#mdp2"), (self.p, "#mdp3")):
            ou.focus(sel)
            self.refuse("MOT_DE_PASSE", "taper", texte="a")
            for t in ("a", "Shift+A", "KeyA", "Control+v", "Shift+Insert", "Space"):
                self.refuse("MOT_DE_PASSE", "touche", nom=t)
        S.faire("touche", {"nom": "Tab"})
        self.p.focus("#nom")
        S.faire("touche", {"nom": "a"}); S.faire("taper", {"texte": "bc"})
        self.assertEqual(self.p.input_value("#nom"), "abc")

    def test_un_message_ne_passe_pas_a_la_seance_suivante(self):
        S.changer(etat="accepte", messages=[])
        S.repondre_bulle("message", texte="pour toi")
        with mock.patch.object(S, "fin_seance"):
            S.repondre_bulle("arret")
        self.assertEqual(S.S["messages"], [])
        S.changer(etat="libre", arret=0.0, messages=["vieux"])
        with mock.patch.object(S, "ATTENTE", 0), self.assertRaises(S.Refus):
            S.garde("x", "IA")
        self.assertEqual(S.S["messages"], [])
        S.changer(etat="libre")

    def test_le_journal_ne_grossit_pas_sans_fin(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "JOURNAL", t + "/j"), mock.patch.object(S, "JOURNAL_MAX", 2000):
            for i in range(200):
                S.noter("a%d" % i, True)
            lignes = Path(t, "j").read_text().splitlines()
            self.assertLess(Path(t, "j").stat().st_size, 2200)
            self.assertIn('"a199"', lignes[-1])
            self.assertTrue(all(l.startswith("{") for l in lignes))


if __name__ == "__main__":
    unittest.main()
