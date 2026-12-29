"""Audit du 29/12/2026 : ce qu'une IA pouvait encore faire ou lire autour d'une pause."""
import asyncio
import importlib.util
import types
import unittest
from pathlib import Path
from unittest import mock

from windows_mcp import pocketgeist as pg
from windows_mcp.pocketgeist import actions, distant, extension, protections


class TestMainDuCloud(unittest.TestCase):
    def test_les_gestes_de_la_personne_ne_passent_pas_par_l_ia(self):
        with mock.patch.dict(pg.R, {"distant_adresse": "http://cloud", "distant_jeton": "j"}), \
                mock.patch.object(distant, "_viser"), mock.patch.object(distant, "_appel", return_value={"ok": True}) as a:
            for action in ("main", "suivre", "vue/defiler"):
                self.assertIn("refusée", distant.appel_ia(action, {}).get("erreur", ""), action)
            a.assert_not_called()
            self.assertEqual(distant.appel_ia("lire", {}), {"ok": True})


class TestCommandeEnPause(unittest.TestCase):
    def lancer(self, pause):
        def popen(cmd, stdout=None, **k):
            stdout.write(b"SECRET")
            return types.SimpleNamespace(poll=lambda: 0, returncode=0, pid=1)

        with mock.patch("subprocess.Popen", popen), mock.patch.object(pg.seance, "pause", pause):
            return actions.executer_commande("Get-Date")

    def test_le_resultat_attend_la_reprise(self):
        self.assertIn("SECRET", self.lancer(None))
        r = self.lancer("manuelle")
        self.assertNotIn("SECRET", r)
        self.assertIn("finie", r)


class TestAccordApresUnePause(unittest.TestCase):
    """« Commencer tout de suite » : finir puis recommencer (ou attendre 5 s après ■) ne passe pas par-dessus la personne."""

    def essai(self, pause, raison):
        s = pg.Seance()
        s.pilote, s._accord, s.pause = "ia", True, pause
        with mock.patch("windows_mcp.pocketgeist.sons.fin"):
            s.arreter(raison)
        return s.redemander

    def test_quand_redemander(self):
        for pause, raison, attendu in (("manuelle", "fini", True), ("utilisateur", "fini", True), ("a_toi", "expire", True),
                                       (None, "arrete", True), (None, "fini", False), ("question", "fini", False)):
            self.assertEqual(self.essai(pause, raison), attendu, (pause, raison))

    def test_la_demande_attend_la_personne(self):
        s = pg.Seance()
        s.pilote, s.redemander = "ia", True
        with mock.patch.dict(pg.R, {"accord": "rien"}), mock.patch.object(pg, "relire_reglages"), mock.patch.object(pg, "regler"), \
                mock.patch.object(s, "_attendre_hors_appli_calme"), mock.patch("windows_mcp.pocketgeist.sons.demande"), \
                mock.patch.object(s, "_attendre_accord", side_effect=pg.Refus("PAUSE")), self.assertRaises(pg.Refus):
            s._demander_accord()
        self.assertFalse(s._accord)
        self.assertEqual(s.rebours_fin, 0.0)


class TestOngletDeLaPersonne(unittest.TestCase):
    def setUp(self):
        # le fichier seul : le paquet tools charge Windows
        chemin = Path(actions.__file__).parents[1] / "tools" / "page.py"
        spec = importlib.util.spec_from_file_location("page_essai", chemin)
        page = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(page)
        outils = {}
        mcp = types.SimpleNamespace(tool=lambda name, **k: lambda f: outils.setdefault(name, f))
        page.register(mcp, get_desktop=None, get_analytics=None)
        self.page = outils["Page"]
        for cible, nom, v in ((protections, "appli_interdite", lambda p: False), (pg.seance, "relire", True)):
            p = mock.patch.object(cible, nom, v)
            p.start()
            self.addCleanup(p.stop)

    def appel(self, **args):
        async def demander(action, **k):
            return {"ok": True}

        with mock.patch.object(extension, "demander", demander):
            return asyncio.run(self.page(**args))

    def test_apres_une_pause_l_onglet_affiche_est_peut_etre_le_sien(self):
        for args in ({"action": "ouvrir", "adresse": "https://a.fr"}, {"action": "retour"}, {"action": "fermer_onglet"}):
            self.assertTrue(self.appel(**args).startswith("RELIS"), args)
        for args in ({"action": "ouvrir", "adresse": "https://a.fr", "nouvel_onglet": True}, {"action": "fermer_onglet", "onglet": 4}):
            self.assertFalse(self.appel(**args).startswith("RELIS"), args)


if __name__ == "__main__":
    unittest.main()
