"""Tests de Pocketgeist Desktop : un message écrit à l'IA pendant qu'un outil attend la personne (01/12/2026).

Bug vu en vrai : pendant un « À toi », la personne écrit dans « Parler à Claude » ; l'outil continue d'attendre ▶ et l'IA
ne voit jamais le message. Maintenant chaque attente (À toi, question, pause, accord, autorisation, commande) s'arrête
dès qu'un message arrive, et l'outil le rend à l'IA avec ce qui attend encore. Lancer :
`python3 -m unittest discover -s tests/pocketgeist -t .`
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402

from tests.pocketgeist.test_seance import Horloge, seance_acceptee  # noqa: E402


class TestMessagePendantUneAttente(unittest.TestCase):
    def setUp(self):
        self.h = Horloge()
        for cible, valeur in (("windows_mcp.pocketgeist.time.monotonic", self.h),
                              ("windows_mcp.pocketgeist.sons.demande", lambda: None),
                              ("windows_mcp.pocketgeist.sons.a_toi", lambda: None),
                              ("windows_mcp.pocketgeist.sons.debut", lambda: None),
                              ("windows_mcp.pocketgeist.sons.fin", lambda: None),
                              ("windows_mcp.pocketgeist.fenetre.ouvrir", lambda *a, **k: None),
                              ("windows_mcp.pocketgeist.extension.montrer_page_de_travail", lambda *a, **k: False),
                              ("windows_mcp.pocketgeist.regler", lambda **k: pg.R.update(k))):
            p = mock.patch(cible, valeur)
            p.start()
            self.addCleanup(p.stop)

    def ecrire_pendant(self, s, texte="Sélectionnez au moins une autorisation"):
        """time.sleep remplacé : au premier tour d'attente, la personne écrit (et l'outil doit s'arrêter aussitôt)."""
        tours, moi, vrai = [], threading.get_ident(), time.sleep

        def dormir(duree):
            if threading.get_ident() != moi:  # un fil d'un autre test, encore en vie : time.sleep est le même pour tous
                return vrai(duree)
            tours.append(1)
            self.h.avancer(0.3)
            if len(tours) == 1:
                self.assertGreater(s.attentes, 0)  # la fenêtre sait qu'un outil attend : « remis tout de suite »
                self.assertTrue(s.ecrire_a_l_ia(texte))
            if len(tours) > 5:
                raise AssertionError("l'attente ne s'est pas arrêtée au message")

        return mock.patch("windows_mcp.pocketgeist.time.sleep", dormir)

    def test_a_toi_rend_le_message_tout_de_suite(self):
        s = seance_acceptee(self.h)
        with self.ecrire_pendant(s):
            r = s.a_toi("clique Autoriser", "Autoriser")
        self.assertTrue(r.startswith("MESSAGE"), r)
        self.assertIn("Sélectionnez au moins une autorisation", r)
        self.assertIn("clique Autoriser", r)  # ce qui attend encore
        self.assertEqual(s.pause, "a_toi")  # la consigne reste, la pause aussi
        self.assertEqual(s.echanges[-1], ("", "Sélectionnez au moins une autorisation", "remis"))
        self.assertEqual((s.messages_a_donner, s.attentes), ([], 0))
        # rappel pour attendre encore : rien n'est reposé, et ▶ termine normalement
        with mock.patch("windows_mcp.pocketgeist.time.sleep", lambda _: setattr(s, "pause", None)):
            r = s.a_toi("clique Autoriser", "Autoriser")
        self.assertIn("▶", r)

    def test_question_rend_le_message(self):
        s = seance_acceptee(self.h)
        with self.ecrire_pendant(s, "laquelle ?"):
            r = s.question("Quel compte ?", ["Perso", "Pro"])
        self.assertTrue(r.startswith("MESSAGE"), r)
        self.assertIn("ta question attend", r)
        self.assertEqual((s.pause, s.question_etat), ("question", "attente"))

    def test_pause_rend_le_message_sans_reprendre(self):
        s = seance_acceptee(self.h)
        s.mettre_en_pause("utilisateur")
        with self.ecrire_pendant(s, "attends, je regarde"):
            with self.assertRaises(pg.Refus) as e:
                s.attendre_reprise()
        self.assertIn("attends, je regarde", str(e.exception))
        self.assertIn("n'a PAS été exécuté", str(e.exception))
        self.assertEqual(s.pause, "utilisateur")

    def test_demande_d_accord_rend_le_message_et_reste_affichee(self):
        s = pg.Seance()
        with mock.patch("windows_mcp.pocketgeist.relire_reglages", lambda: None), \
                mock.patch.dict(pg.R, {"accord": "demander", "applis_calmes": []}), self.ecrire_pendant(s, "plutôt Chrome"):
            with self.assertRaises(pg.Refus) as e:
                s._demander_accord()
        self.assertIn("plutôt Chrome", str(e.exception))
        self.assertIn("demande d'accord", str(e.exception))
        self.assertTrue(s.demande)  # toujours affichée : l'IA rappelle l'outil pour attendre encore
        self.assertFalse(s.active())

    def test_autorisation_rend_le_message_et_garde_la_demande(self):
        s = seance_acceptee(self.h)
        sons = []
        with mock.patch("windows_mcp.pocketgeist.sons.a_toi", lambda: sons.append(1)), self.ecrire_pendant(s, "oui vas-y"):
            r = s.demander_droit("envoi_ia", "envoyer le mail")
        self.assertTrue(r.startswith("MESSAGE"), r)
        self.assertIsNotNone(s.demande_droit)  # la bulle garde la question
        # rappel : pas de nouvelle demande (pas de son), la réponse donnée dans la bulle est rendue
        s.repondre_droit("seance")
        with mock.patch("windows_mcp.pocketgeist.sons.a_toi", lambda: sons.append(1)), \
                mock.patch("windows_mcp.pocketgeist.time.sleep", lambda _: None):
            r = s.demander_droit("envoi_ia", "envoyer le mail")
        self.assertIn("cette séance", r)
        self.assertEqual(len(sons), 1)
        self.assertIsNone(s.demande_droit)

    def test_refus_donne_avant_le_rappel_n_est_pas_repose(self):
        s = seance_acceptee(self.h)
        with self.ecrire_pendant(s, "non merci"):
            s.demander_droit("envoi_ia", "envoyer le mail")
        s.repondre_droit("non")

        def pas_d_attente(_):
            raise AssertionError("la demande est reposée")

        with mock.patch("windows_mcp.pocketgeist.time.sleep", pas_d_attente):
            self.assertTrue(s.demander_droit("envoi_ia", "envoyer le mail").startswith("REFUSED"))

    def test_commande_rend_le_message_sans_rien_lancer(self):
        s = seance_acceptee(self.h)
        with self.ecrire_pendant(s, "non, pas ce dossier"):
            r = s.autoriser_commande("Remove-Item C:\\x")
        self.assertTrue(r.startswith("MESSAGE"), r)
        self.assertIn("commande attend", r)
        self.assertEqual(s.commande_a_autoriser, "Remove-Item C:\\x")  # toujours affichée, toujours pas lancée

    def test_l_outil_suivant_n_agit_pas_avant_d_avoir_lu(self):
        s = seance_acceptee(self.h)
        s.pilote = "ia"
        self.assertTrue(s.ecrire_a_l_ia("arrête-toi"))
        self.assertEqual(s.echanges[-1][2], "attente")
        with self.assertRaises(pg.Refus) as e:
            s.avant_outil("Click", session="ia")
        self.assertIn("arrête-toi", str(e.exception))
        self.assertIn("n'a PAS été exécuté", str(e.exception))
        self.assertEqual(s.echanges[-1][2], "remis")
        s.avant_outil("Click", session="ia")  # lu : l'outil suivant passe

    def test_page_des_echanges_qui_avait_mis_en_pause(self):
        s = seance_acceptee(self.h)
        s.ouvrir_les_echanges()
        self.assertEqual(s.pause, "manuelle")
        s.ecrire_a_l_ia("prends le deuxième")
        self.assertIsNone(s.pause)  # l'envoi fait reprendre…
        self.assertEqual(s.messages_a_donner, ["prends le deuxième"])  # …et le message part avant le geste suivant

    def test_sans_seance_rien_n_est_accepte_et_fin_de_seance_vide_la_file(self):
        s = pg.Seance()
        self.assertFalse(s.ecrire_a_l_ia("allô"))
        s = seance_acceptee(self.h)
        s.ecrire_a_l_ia("pour plus tard")
        s.arreter("arrete")
        self.assertEqual(s.messages_a_donner, [])

    def test_texte_pour_l_ia(self):
        t = pg.Seance.texte_messages(["un", "deux"])
        self.assertEqual(t.count("MESSAGE de la personne"), 2)
        self.assertEqual(pg.Seance.texte_messages([]), "")



class TestOngletSpectateur(unittest.TestCase):
    """« Reprendre la main » dans l'onglet où l'IA travaille : la même pause qu'un clic sur le PC."""

    def setUp(self):
        self.h = Horloge()
        p = mock.patch("windows_mcp.pocketgeist.time.monotonic", self.h)
        p.start()
        self.addCleanup(p.stop)

    def test_reprendre_la_main_met_en_pause(self):
        from windows_mcp.pocketgeist import extension

        s = seance_acceptee(self.h)
        with mock.patch.object(pg, "seance", s):  # mettre_en_pause ignore le contrôleur absent (Linux)
            self.assertEqual(extension.etat_seance()["active"], True)
            self.assertTrue(extension.reprendre_la_main())
            self.assertEqual(s.pause, "utilisateur")
            self.assertTrue(s.humain_depuis)
            self.assertFalse(extension.reprendre_la_main())  # déjà en pause : rien
            self.assertEqual(extension.etat_seance()["pause"], "utilisateur")

    def test_sans_seance_ou_seance_distante_rien(self):
        from windows_mcp.pocketgeist import extension

        s = pg.Seance()
        with mock.patch.object(pg, "seance", s):
            self.assertFalse(extension.reprendre_la_main())
            s = seance_acceptee(self.h)
            s.distant = True
        with mock.patch.object(pg, "seance", s):
            self.assertFalse(extension.etat_seance()["active"])  # l'IA travaille ailleurs : rien dans ce navigateur
            self.assertFalse(extension.reprendre_la_main())


if __name__ == "__main__":
    unittest.main()
