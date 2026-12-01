"""Tests de Pocketgeist Desktop : les notifications de Windows des demandes de l'IA (01/12/2026). Seule la logique est
testée (quoi montrer, quand retirer) ; l'affichage par Windows ne l'est pas ici."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import notifications as n  # noqa: E402

from tests.pocketgeist.test_seance import Horloge, seance_acceptee  # noqa: E402


class TestDemandes(unittest.TestCase):
    def setUp(self):
        self.h = Horloge()
        p = mock.patch("windows_mcp.pocketgeist.time.monotonic", self.h)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.dict(pg.R, {"langue": "fr"})
        q.start()
        self.addCleanup(q.stop)

    def test_rien_sans_demande(self):
        self.assertIsNone(n.demande_actuelle(pg.Seance(), self.h()))
        self.assertIsNone(n.demande_actuelle(seance_acceptee(self.h), self.h()))

    def test_accord(self):
        s = pg.Seance()
        s.demande, s.derniere_demande, s.raison_demande, s.nom_ia = True, self.h(), "Trier tes mails", "Claude"
        d = n.demande_actuelle(s, self.h())
        self.assertEqual((d["cle"][0], d["cible"]), ("accord", "accueil"))
        self.assertIn("Claude demande à piloter ce PC", d["titre"])
        self.assertIn("Trier tes mails", d["texte"])

    def test_a_toi_commande_question_droit(self):
        s = seance_acceptee(self.h)
        s.nom_ia = "Claude"
        s.pause, s.a_toi_texte = "a_toi", "tape ton mot de passe"
        d = n.demande_actuelle(s, self.h())
        self.assertEqual(d["titre"], "Claude attend ton ▶")
        self.assertEqual(d["texte"], "À toi : tape ton mot de passe")
        s.commande_a_autoriser = "Remove-Item x"
        self.assertEqual(n.demande_actuelle(s, self.h())["cible"], "commande")
        s.commande_a_autoriser, s.pause, s.question_etat, s.question_texte = "", "question", "attente", "Quel compte ?"
        d = n.demande_actuelle(s, self.h())
        self.assertEqual((d["cible"], d["texte"]), ("question", "Quel compte ?"))
        s.pause, s.question_etat = None, "repondue"
        s.demande_droit = {"cle": "envoi_ia", "raison": "", "reponse": None}
        self.assertEqual(n.demande_actuelle(s, self.h())["cle"][0], "droit")
        s.demande_droit["reponse"] = "non"
        self.assertIsNone(n.demande_actuelle(s, self.h()))

    def test_pause_seulement_si_l_ia_attend_depuis_un_moment(self):
        s = seance_acceptee(self.h)
        s.mettre_en_pause("utilisateur")
        self.assertIsNone(n.demande_actuelle(s, self.h()))  # personne n'attend
        s.attentes = 1
        self.assertIsNone(n.demande_actuelle(s, self.h()))  # je viens de cliquer moi-même : pas de notification
        self.h.avancer(n.PAUSE_AVANT_NOTIF)
        self.assertEqual(n.demande_actuelle(s, self.h())["cle"][0], "pause")
        s.pause_pour_ecrire = True  # j'écris à l'IA : elle attend, c'est voulu
        self.assertIsNone(n.demande_actuelle(s, self.h()))


class TestSuivi(unittest.TestCase):
    def setUp(self):
        self.faits = []
        self.suivi = n.Suivi(lambda d: self.faits.append(("montrer", d["cle"])), lambda d: self.faits.append(("retirer", d["cle"])))

    def d(self, *cle):
        return {"cle": cle, "titre": "t", "texte": "x", "cible": "accueil"}

    def test_une_notification_par_demande(self):
        for _ in range(5):  # la même demande, vue à chaque tour : une seule notification
            self.suivi.tic(self.d("a_toi", 1, "geste"))
        self.assertEqual(self.faits, [("montrer", ("a_toi", 1, "geste"))])

    def test_retiree_des_qu_elle_n_attend_plus(self):
        self.suivi.tic(self.d("accord", 0, False))
        self.suivi.tic(None)  # accord donné ou refusé, ▶, réponse, fin de séance
        self.suivi.tic(None)
        self.assertEqual(self.faits, [("montrer", ("accord", 0, False)), ("retirer", ("accord", 0, False))])

    def test_nouvelle_demande_remplace_l_ancienne(self):
        self.suivi.tic(self.d("a_toi", 1, "un"))
        self.suivi.tic(self.d("a_toi", 1, "deux"))
        self.assertEqual(self.faits[1:], [("retirer", ("a_toi", 1, "un")), ("montrer", ("a_toi", 1, "deux"))])

    def test_reglage_coupe(self):
        self.suivi.tic(self.d("question", 3))
        self.suivi.tic(self.d("question", 3), active=False)
        self.assertEqual(self.faits[-1], ("retirer", ("question", 3)))
        self.suivi.tic(self.d("question", 3), active=False)
        self.assertEqual(len(self.faits), 2)


class TestScripts(unittest.TestCase):
    def test_textes_echappes_et_cible_bornee(self):
        d = {"cle": ("a_toi", 1, "x"), "titre": "Claude attend ton ▶", "texte": "clique « OK » & <b>'go'</b>", "cible": "ailleurs"}
        sc = n.script_montrer(d)
        self.assertIn("pocketgeist://demande/accueil", sc)  # une cible inconnue ne passe pas
        self.assertIn("&lt;b&gt;", sc)
        self.assertIn("&amp;", sc)
        self.assertNotIn("<b>", sc)
        self.assertEqual(len(n.etiquette(d)), 14)  # Windows : 16 caractères au plus
        self.assertIn(n.etiquette(d), n.script_retirer(d))


if __name__ == "__main__":
    unittest.main()
