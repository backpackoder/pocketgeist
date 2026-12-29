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

    def test_une_ia_ne_rend_pas_la_main_a_la_place_de_la_personne(self):
        """« main » passe par les mêmes adresses que les actions de l'IA : sans l'en-tête de Mon cloud, la pause reste (29/12/2026)."""
        import http.client, json, threading
        from http.server import ThreadingHTTPServer
        self.addCleanup(lambda: S.changer(etat="libre", pause=None, arret=0.0, main_personne=None, pause_main=False))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Requete)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)

        def main(corps, **entetes):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
            c.request("POST", "/main", json.dumps(corps), {"Authorization": "Bearer essai", **entetes})
            return c.getresponse().status

        with mock.patch.object(S, "JETONS", ["essai"]), mock.patch.object(S, "noter"):
            S.changer(etat="accepte", pause=None, arret=0.0)
            self.assertEqual(main({"depuis": 100}), 200)   # prendre la main met toujours en pause, même d'un Mon cloud plus ancien
            self.assertEqual(main({}), 403)
            self.assertEqual(S.S["pause"], "manuelle")
            self.assertEqual(main({"depuis": None}, **{"X-Pocketgeist-Main": "rendue"}), 200)
            self.assertIsNone(S.S["pause"])

    def test_l_ia_ne_leve_pas_la_pause_par_une_question_ni_en_recommencant(self):
        self.addCleanup(lambda: S.changer(etat="libre", pause=None, arret=0.0, redemander=False, question=None))
        S.changer(etat="accepte", pause="manuelle", arret=0.0)
        with self.assertRaises(S.Refus):
            S.question("Rouge ou bleu ?", [])
        S.question("", [], retirer=True)
        self.assertEqual(S.S["pause"], "manuelle")
        self.assertTrue(S.en_pause_voulue())   # « terminer » maintenant : la prochaine demande n'est plus acceptée d'office
        S.changer(etat="demande", redemander=True, pause=None)
        self.assertTrue(S.suivre(-1)["redemander"])
        S.repondre_bulle("oui")
        self.assertFalse(S.S["redemander"])

    def test_la_main_de_la_personne_met_l_ia_en_pause(self):
        self.addCleanup(lambda: S.changer(etat="libre", pause=None, arret=0.0, main_personne=None, pause_main=False))
        S.changer(etat="accepte", pause=None, arret=0.0)
        S.main_personne(100)
        with self.assertRaises(S.Refus):
            S.encore_permis()
        S.main_personne(None); S.encore_permis()
        S.main_personne(200); S.repondre_bulle("reprendre"); S.main_personne(200)
        S.encore_permis()   # ▶ alors qu'elle a encore la main : c'est elle qui décide
        S.repondre_bulle("pause"); S.main_personne(None)
        with self.assertRaises(S.Refus):
            S.encore_permis()   # sa pause à elle reste
        S.changer(etat="demande", pause=None); S.main_personne(300); S.repondre_bulle("oui")
        with self.assertRaises(S.Refus):
            S.encore_permis()   # séance acceptée pendant qu'elle se sert du navigateur

    def test_le_journal_ne_grossit_pas_sans_fin(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "JOURNAL", t + "/j"), mock.patch.object(S, "JOURNAL_MAX", 2000):
            for i in range(200):
                S.noter("a%d" % i, True)
            lignes = Path(t, "j").read_text().splitlines()
            self.assertLess(Path(t, "j").stat().st_size, 2200)
            self.assertIn('"a199"', lignes[-1])
            self.assertTrue(all(l.startswith("{") for l in lignes))


    # --- 28/12/2026
    def test_un_cadre_du_serveur_ne_se_voit_ni_ne_se_touche(self):
        S.faire("ouvrir", {"adresse": self.base + "/cadre"})
        S.faire("cliquer_ici", {"x": 5, "y": 5})
        S._interne_vu.cache_clear(); self.addCleanup(S._interne_vu.cache_clear)
        with mock.patch.object(S, "hote_interne", lambda h: h == "interdit.test"):
            for a, d in (("capture", {}), ("cliquer_ici", {"x": 5, "y": 5}), ("taper", {"texte": "a"}), ("touche", {"nom": "Tab"})):
                self.refuse("SITE_PROTEGE", a, **d)

    def test_une_espace_tapee_n_actionne_pas_un_bouton_payer(self):
        self.p.set_content("<button id=b onclick='window.paye=1'>Payer 12 €</button><input id=i>")
        self.p.focus("#b")
        self.refuse("ENVOI_PROTEGE", "taper", texte=" ")
        self.assertIsNone(self.p.evaluate("window.paye || null"))
        self.p.focus("#i"); S.faire("taper", {"texte": "un deux, plus de vingt lettres"})
        self.assertEqual(self.p.input_value("#i"), "un deux, plus de vingt lettres")

    def test_arret_au_milieu_d_un_long_texte(self):
        self.p.set_content("<input id=i>"); self.p.focus("#i")
        S.changer(etat="accepte", arret=0.0, pause=None); self.addCleanup(lambda: S.changer(etat="libre", arret=0.0))
        n = []

        def permis():
            n.append(1)
            if len(n) == 3:
                raise S.Refus("STOPPED")
        with mock.patch.object(S, "encore_permis", permis):
            self.refuse("STOPPED", "taper", texte="a" * 200, _arretable=True)
        self.assertEqual(len(self.p.input_value("#i")), 40)

    def test_reglages_illisibles_gardent_les_sites_interdits(self):
        mock.patch.stopall()
        with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "REGLAGES", t + "/r.json"), mock.patch.object(S, "derniers_reglages", None):
            self.assertEqual(S.reglages(), S.DEFAUTS)
            Path(t, "r.json").write_text('{"sites_inter')
            self.assertRaises(S.Refus, S.reglages)
            Path(t, "r.json").write_text('{"sites_interdits": ["banque.test"]}')
            self.assertEqual(S.reglages()["sites_interdits"], ["banque.test"])
            Path(t, "r.json").write_text("")
            self.assertEqual(S.reglages()["sites_interdits"], ["banque.test"])


@unittest.skipIf(S is None, "Playwright absent")
class ArretEnFile(unittest.TestCase):
    def test_une_action_en_file_ne_se_fait_plus_apres_arret_ou_pause(self):
        import queue
        for etat, attendu in (({"etat": "libre", "arret": S.time.time(), "pause": None}, "STOPPED"),
                              ({"etat": "accepte", "arret": 0.0, "pause": "manuelle"}, "PAUSE"),
                              ({"etat": "accepte", "arret": 0.0, "pause": None}, "fait")):
            travaux, fait = queue.Queue(), []
            S.changer(**etat)
            with mock.patch.object(S, "travaux", travaux), mock.patch.object(S, "sync_playwright"), \
                 mock.patch.object(S, "faire", lambda a, d: fait.append(a) or "fait"):
                sortie = queue.Queue()
                travaux.put(("cliquer", {"_ia": True, "_seance": True}, sortie, S.time.time() + 9))
                threading.Thread(target=S.ouvrier, daemon=True).start()
                ok, r = sortie.get(timeout=5)
            self.assertTrue(str(r).startswith(attendu), r)
            self.assertEqual(fait, ["cliquer"] if attendu == "fait" else [])
        S.changer(etat="libre", arret=0.0, pause=None)


@unittest.skipIf(S is None, "Playwright absent")
class PauseEtHorsSeance(unittest.TestCase):
    """En pause ou sans séance, rien de l'écran ne part vers l'IA (29/12/2026)."""

    def tearDown(self):
        S.changer(etat="libre", arret=0.0, pause=None)

    def test_la_page_lue_juste_avant_la_pause_ne_part_pas(self):
        S.changer(etat="accepte", arret=0.0, pause="manuelle")
        for action in ("lire", "capture", "onglets"):
            with self.assertRaises(S.Refus) as c:
                S.sans_contenu(action, {"texte": "SECRET"})
            self.assertTrue(str(c.exception).startswith("PAUSE"))
        r = S.sans_contenu("cliquer", {"texte": "SECRET"})
        self.assertTrue(r["fait"])
        self.assertNotIn("SECRET", str(r))

    def test_sans_pause_la_page_part(self):
        S.changer(etat="accepte", arret=0.0, pause=None)
        self.assertEqual(S.sans_contenu("lire", {"texte": "bonjour"}), {"texte": "bonjour"})


if __name__ == "__main__":
    unittest.main()
