"""Le navigateur de ce PC en séances (16/12/2026) : noms, profils séparés, ligne de commande, suppression."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="pocketgeist-essai-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from windows_mcp import pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import navigateur as nav  # noqa: E402


class TestNavigateur(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(pg, "DOSSIER", Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_noms_et_ordre(self):
        a = nav.creer("Séance"); b = nav.creer("Séance")
        self.assertEqual((a["nom"], b["nom"]), ("Séance 1", "Séance 2"))
        nav.supprimer(a["id"])
        self.assertEqual(nav.creer("Séance")["nom"], "Séance 1", "le premier numéro libre")

    def test_profil_refuse_un_chemin_venu_de_dehors(self):
        for mauvais in ("", "../x", "C:\\Windows", "abc/def", "ABC"):
            with self.assertRaises(ValueError):
                nav.profil(mauvais)

    def test_commande_profil_separe(self):
        s = nav.creer("Séance")
        with mock.patch.object(nav, "chemin", return_value="C:/Brave/brave.exe"):
            c = nav.commande("brave", s["id"], "https://exemple.fr")
        self.assertEqual(c[0], "C:/Brave/brave.exe")
        self.assertIn(f"--user-data-dir={nav.profil(s['id'])}", c)
        self.assertEqual(c[-1], "https://exemple.fr")

    def test_navigateur_absent_propose_la_page_officielle(self):
        s = nav.creer("Séance")
        with mock.patch.object(nav, "chemin", return_value=None), mock.patch.dict(pg.R, {"navigateur": "brave"}):
            r = nav.ouvrir(s["id"])
        self.assertEqual(r["erreur"], "absent")
        self.assertEqual(r["telecharger"], "https://brave.com/download/")

    def test_suppression_efface_le_profil(self):
        s = nav.creer("Séance")
        d = nav.profil(s["id"]); d.mkdir(parents=True); (d / "Cookies").write_text("x")
        self.assertTrue(nav.supprimer(s["id"]))
        self.assertFalse(d.exists())
        self.assertEqual(nav.toutes(), [])

    def test_session_ouverte_jamais_effacee_a_moitie(self):
        s = nav.creer("Séance")
        d = nav.profil(s["id"]); d.mkdir(parents=True); (d / "Cookies").write_text("x")
        with mock.patch.object(Path, "rename", side_effect=PermissionError("utilisé")), self.assertRaises(ValueError) as r:
            nav.supprimer(s["id"])
        self.assertEqual(str(r.exception), "ouverte")
        self.assertTrue((d / "Cookies").exists())
        self.assertEqual([x["id"] for x in nav.toutes()], [s["id"]], "elle reste dans la liste")

    def test_choix_par_defaut(self):
        with mock.patch.dict(pg.R, {"navigateur": ""}), mock.patch.object(nav, "installes", return_value=["edge", "chrome"]):
            self.assertEqual(nav.choisi(), "edge")
        with mock.patch.dict(pg.R, {"navigateur": "chrome"}):
            self.assertEqual(nav.choisi(), "chrome")
