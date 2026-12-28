"""Le compte Pocketgeist côté PC (27/12/2026) : le nom de ce PC, renommer, ouvrir le bon écran d'un cloud."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402

try:
    from windows_mcp.pocketgeist import connecteur as C  # noqa: E402
except ModuleNotFoundError as e:  # sans les composants du serveur (starlette…)
    raise unittest.SkipTest(str(e)) from e


class TestCompte(unittest.TestCase):
    def setUp(self):
        self.avant = dict(pg.R)
        self.addCleanup(lambda: (pg.R.clear(), pg.R.update(self.avant)))
        p = mock.patch.object(pg, "regler", side_effect=lambda **v: pg.R.update(v))
        p.start(); self.addCleanup(p.stop)

    def nom(self, windows, modele):
        with mock.patch.dict(os.environ, {"COMPUTERNAME": windows}), mock.patch.object(C, "_modele", return_value=modele):
            return C.nom_du_pc()

    def test_nom_choisi_garde_nom_automatique_remplace(self):
        self.assertEqual(self.nom("SALON", "ThinkBook"), "SALON")
        self.assertEqual(self.nom("DESKTOP-7F3K2A1", "ThinkBook 14"), "ThinkBook 14")
        self.assertEqual(self.nom("LAPTOP-7F3K2A1", ""), "LAPTOP-7F3K2A1")
        self.assertEqual(self.nom("", ""), "PC")

    def test_une_fiche_effacee_du_connecteur_se_refait(self):
        """Inscrit, jamais relié pendant 30 jours : le connecteur a effacé la fiche ; se connecter au compte marche quand même."""
        import io, tempfile, urllib.error
        ids = []

        def appel(chemin, auth, corps=None):
            if len(ids) == 1:
                raise urllib.error.HTTPError("x", 410, "", {}, io.BytesIO(b'{"erreur": "inconnu"}'))
            return {"ok": True}

        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "connecteur.bin"); f.write_text("vieux")
            with mock.patch.object(C, "FICHIER", f), mock.patch.object(C, "_appel", side_effect=appel), \
                    mock.patch.object(C, "inscrire", side_effect=lambda: ids.append(f.exists())):
                self.assertEqual(C.compte_code("a@exemple.fr"), {"ok": True})
        self.assertEqual(ids, [True, False], "l'ancien identifiant est oublié avant la nouvelle inscription")

    def appareils(self, nom):
        appels = []

        def appel(chemin, corps):
            appels.append((chemin, corps))
            if chemin == "/compte/appareils":
                return {"compte": "t", "appareils": [{"id": "x", "nom": "NAS", "moi": False}, {"id": "moi", "nom": nom, "moi": True}]}
            return {"ok": True}

        with mock.patch.object(C, "_appel_compte", side_effect=appel), mock.patch.object(C, "nom_du_pc", return_value="SALON"):
            r = C.compte_appareils()
        return r["appareils"][1]["nom"], appels

    def test_un_pc_inscrit_sans_nom_prend_le_sien_un_nom_choisi_reste(self):
        nom, appels = self.appareils("PC")
        self.assertEqual(nom, "SALON")
        self.assertIn(("/compte/renommer", {"appareil": "moi", "nom": "SALON"}), appels)
        self.assertEqual(pg.R["compte_nom"], "SALON")
        nom, appels = self.appareils("Mon bureau")
        self.assertEqual((nom, len(appels)), ("Mon bureau", 1))
        self.assertEqual(C.nom_affiche(), "Mon bureau")

    def ouvrir(self, vue):
        from windows_mcp.pocketgeist import fenetre
        url = C.adresse() + "/c/abcdefgh/?pgt=billet"
        with mock.patch.object(C, "_appel_compte", return_value={"url": url}), mock.patch.object(fenetre, "_edge", return_value=""), \
                mock.patch("webbrowser.open") as o:
            C.compte_ouvrir("abcdefgh", vue)
        return o.call_args[0][0]

    def test_ouvrir_montre_l_ecran_demande(self):
        self.assertIn("?pgt=billet&vue=telephone&seul=1&theme=", self.ouvrir("telephone"))
        self.assertTrue(self.ouvrir("").endswith("?pgt=billet"))
        self.assertTrue(self.ouvrir("&x=1").endswith("?pgt=billet"))


if __name__ == "__main__":
    unittest.main()
