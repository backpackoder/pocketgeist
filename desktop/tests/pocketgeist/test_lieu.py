"""Où l'IA travaille (27/12/2026) : ce PC, un navigateur du cloud, ou au choix de l'IA ; « Changer » relance la demande ailleurs."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402

try:
    import starlette  # noqa: E402,F401

    from windows_mcp.pocketgeist import assistant as A, distant as D  # noqa: E402
except (ModuleNotFoundError, AttributeError, ImportError) as e:
    raise unittest.SkipTest(str(e)) from e

OUTILS = [types.SimpleNamespace(name=n) for n in ("Snapshot", "Scrape", "NavigateurCloud")]


class TestLieu(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        for o, n, v in ((A, "FICHIER_SESSIONS", Path(d.name) / "s.json"), (D, "relie", lambda: True), (A, "_courante", None), (A, "_lieu_suivant", ""),
                        (A, "_en_cours", False), (A, "_relance", None), (A, "_nuage", {"liste": [], "repond": True}), (A, "configure", lambda: True)):
            p = mock.patch.object(o, n, v); p.start(); self.addCleanup(p.stop)
        A._arret.clear()

    def test_les_outils_suivent_l_endroit(self):
        noms = lambda l: [o.name for o in A._outils_permis(OUTILS, l)]
        self.assertEqual(noms("pc"), ["Snapshot", "Scrape"])
        self.assertEqual(noms("nav:navigateur"), ["NavigateurCloud"])
        self.assertEqual(noms(""), ["Snapshot", "NavigateurCloud"])
        with mock.patch.object(D, "relie", lambda: False):
            self.assertEqual(noms(""), ["Snapshot", "Scrape"])
            self.assertEqual([x["id"] for x in A.lieux()], ["pc"])

    def test_une_panne_ne_laisse_pas_l_assistant_occupe(self):
        with mock.patch.object(A, "_par_serveur", lambda s: "fait"), mock.patch.object(A, "moteur", lambda: "serveur"), \
                mock.patch.object(A, "_repondre", side_effect=OSError("disque plein")), self.assertRaises(OSError):
            A._en_cours = True
            A._executer("x")
        self.assertFalse(A._en_cours)
        with mock.patch.object(A, "_ecrire", side_effect=OSError("disque plein")), self.assertRaises(OSError):
            A.envoyer("bonjour")
        self.assertFalse(A._en_cours)

    def test_le_cloud_seulement_pendant_une_demande(self):
        with mock.patch.object(D, "appel_ia") as a:
            self.assertTrue(A.cloud("lire", {}).startswith("REFUSED"))
            a.assert_not_called()

    def test_choisir_avant_puis_pendant_la_conversation(self):
        self.assertEqual(A.commande({"quoi": "lieu", "lieu": "nav:inconnu"}), {"erreur": "lieu"})
        A.commande({"quoi": "lieu", "lieu": "nav:navigateur"})
        with mock.patch.object(A.threading, "Thread"):
            A.envoyer("bonjour")
        self.assertEqual((A.etat()["lieu"], A._lieu_suivant), ("nav:navigateur", ""))
        A._en_cours = False
        A.commande({"quoi": "lieu", "lieu": "pc"})
        self.assertEqual(A.etat()["lieu"], "pc")

    def test_changer_relance_la_meme_demande_ailleurs(self):
        with mock.patch.object(A.threading, "Thread"):
            A.envoyer("cherche le prix")
        vus = []

        def travail(sid):
            vus.append(A._lieu(A._session(A._sessions(), sid)))
            if len(vus) == 1:
                A.commande({"quoi": "lieu", "lieu": "nav:navigateur"})
                return "Arrêté."
            return "12 €"
        with mock.patch.object(A, "moteur", lambda: "serveur"), mock.patch.object(A, "_par_serveur", travail), \
                mock.patch.object(A, "_serveur", lambda *a, **k: {}), mock.patch.object(A.time, "sleep"):
            A._executer(A._courante)
        cour = A._session(A._sessions(), A._courante)
        self.assertEqual(vus, ["", "nav:navigateur"])
        self.assertEqual([m["texte"] for m in cour["messages"]], ["cherche le prix", "12 €"])
        self.assertFalse(A._en_cours)


if __name__ == "__main__":
    unittest.main()
