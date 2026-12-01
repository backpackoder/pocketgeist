"""Tests de Pocketgeist Desktop : la séance, les protections et les commandes (lot 4 de l'évaluation du 14/11/2026).

Sans Windows : seule la logique est testée (le temps est simulé). Lancer : `python3 -m unittest discover -s tests/pocketgeist -t .`
depuis la racine du dépôt (ou `pytest tests/pocketgeist`).
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

# réglages et journal dans un dossier jetable, jamais celui de la personne
os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import actions  # noqa: E402


class Horloge:
    """Le temps qui passe, à la demande (time.monotonic remplacé)."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def avancer(self, s):
        self.t += s


def seance_acceptee(horloge) -> pg.Seance:
    s = pg.Seance()
    s._accord = True
    s._derniere = s.derniere_activite = horloge()
    return s


class TestSeance(unittest.TestCase):
    def setUp(self):
        self.h = Horloge()
        self.p = mock.patch("windows_mcp.pocketgeist.time.monotonic", self.h)
        self.p.start()
        self.addCleanup(self.p.stop)

    def test_fin_apres_trois_minutes_sans_signe_de_vie(self):
        s = seance_acceptee(self.h)
        self.assertEqual(pg.DUREE_SEANCE, 180.0)  # l'ancien réglage caché de 10 min ne la remplace plus
        self.h.avancer(170)
        self.assertTrue(s.active())
        self.h.avancer(15)
        self.assertFalse(s.active())

    def test_une_pause_qui_attend_la_personne_ne_finit_pas_la_seance(self):
        for raison in ("a_toi", "manuelle", "ecran"):
            s = seance_acceptee(self.h)
            s.pause = raison
            self.h.avancer(3600)
            self.assertTrue(s.active(), raison)

    def test_l_ia_qui_attend_le_play_garde_la_seance(self):
        # pause « la personne a touché » pendant 4 min : l'outil de l'IA attend ▶, la séance doit rester ouverte
        s = seance_acceptee(self.h)
        s.pause = "utilisateur"
        attente = []

        def dormir(_):
            self.h.avancer(10)
            attente.append(1)
            if len(attente) == 24:  # 4 min plus tard, la personne appuie sur ▶
                self.assertTrue(s.active())
                s.pause = None

        with mock.patch("time.sleep", dormir), mock.patch.object(pg, "ATTENTE_OUTIL", 10_000):
            s.attendre_reprise()
        self.assertTrue(s.active())

    def test_ecran_tenu_cinq_secondes_apres_une_action_a_l_ecran(self):
        s = seance_acceptee(self.h)
        self.assertFalse(s.ecran_pris())  # rien fait à l'écran : la personne garde son PC
        s.derniere_action_ecran = self.h()
        self.h.avancer(4)
        self.assertTrue(s.ecran_pris())
        self.h.avancer(2)
        self.assertFalse(s.ecran_pris())

    def test_un_clic_met_en_pause_quand_l_ia_tient_l_ecran_bouger_la_souris_jamais(self):
        """Mode « je reprends la main » : un clic ou une touche met en pause quand l'IA tient la souris ou le clavier ;
        bouger la souris, jamais."""
        s = seance_acceptee(self.h)
        with mock.patch.object(pg, "QUAND_JE_TOUCHE", "pause"):
            s.derniere_action_ecran = self.h()  # l'IA vient de cliquer
            s.geste_utilisateur("souris")
            self.assertIsNone(s.pause)
            self.h.avancer(1)
            s.geste_utilisateur("clic")
            self.assertEqual(s.pause, "utilisateur")
            self.assertTrue(s.humain_depuis)

    def test_l_ia_sans_souris_me_laisse_mon_pc(self):
        """30/11/2026 : l'IA travaille par l'extension ou les commandes, sans souris ni clavier : mes clics ne la
        mettent pas en pause ; elle relira l'écran avant d'y agir."""
        s = seance_acceptee(self.h)
        with mock.patch.object(pg, "QUAND_JE_TOUCHE", "pause"):
            s.derniere_action_ecran = 0.0
            s.geste_utilisateur("clic")
            s.geste_utilisateur("touche")
            self.assertIsNone(s.pause)
            self.assertTrue(s.humain_depuis)
            self.h.avancer(6)  # 5 s après son dernier geste à l'écran, l'IA ne le tient plus
            s.derniere_action_ecran = self.h() - 6
            s.geste_utilisateur("clic")
            self.assertIsNone(s.pause)

    def test_reprendre_la_souris_juste_apres_mon_clic_demande_la_main(self):
        """L'IA veut cliquer alors que je viens de cliquer ou de taper : pause « écran » (▶), elle ne m'arrache pas la main."""
        s = seance_acceptee(self.h)
        s.pilote = "ia"
        with mock.patch.object(pg, "QUAND_JE_TOUCHE", "pause"):
            s.geste_utilisateur("clic")
            self.h.avancer(2)
            with mock.patch.object(s, "attendre_reprise", lambda: None):
                s.avant_outil("Page", session="ia")  # la page web : pas de pause
                self.assertIsNone(s.pause)
                s.avant_outil("Click", session="ia")
            self.assertEqual(s.pause, "ecran")

    def test_mode_a_deux_rien_ne_met_en_pause(self):
        s = seance_acceptee(self.h)
        with mock.patch.object(pg, "QUAND_JE_TOUCHE", "a_deux"):
            s.geste_utilisateur("clic")
            self.assertIsNone(s.pause)

    def test_seance_sur_le_nas_jamais_de_pause_aux_gestes(self):
        s = seance_acceptee(self.h)
        s.distant = True
        s.derniere_action_ecran = self.h()
        s.geste_utilisateur("clic")
        self.assertIsNone(s.pause)

    def test_geste_recent_compte_clics_pas_souris(self):
        s = seance_acceptee(self.h)
        s.gestes.append(("souris", self.h()))
        self.assertFalse(s.geste_recent(15))
        self.assertTrue(s.geste_recent(15, souris=True))
        s.gestes.append(("clic", self.h()))
        self.assertTrue(s.geste_recent(15))
        self.h.avancer(20)
        self.assertFalse(s.geste_recent(15))

    def test_le_clic_qui_reprend_ne_remet_pas_en_pause(self):
        s = seance_acceptee(self.h)
        s.gestes.append(("clic", self.h()))  # le clic sur ▶
        s.reprise_a = self.h() + 0.1
        self.h.avancer(1)
        self.assertFalse(s.geste_recent(4, souris=True, depuis=max(s.accepte_a, s.reprise_a) + 0.5))
        s.gestes.append(("souris", self.h()))  # un vrai geste ensuite
        self.assertTrue(s.geste_recent(4, souris=True, depuis=max(s.accepte_a, s.reprise_a) + 0.5))

    def test_commande_pas_lisible_avant_un_et_demi_seconde(self):
        s = seance_acceptee(self.h)
        self.assertTrue(s.commande_lisible())  # aucune commande en attente
        s.commande_a_autoriser = "Remove-Item C:\\x"
        self.assertFalse(s.commande_lisible())  # jamais montrée
        s.commande_montree("autre")  # la fenêtre montre une autre commande : rien
        self.assertFalse(s.commande_vue_a)
        s.commande_montree(s.commande_id)
        self.h.avancer(1)
        self.assertFalse(s.commande_lisible())
        self.h.avancer(1)
        self.assertTrue(s.commande_lisible())

    def test_reprise_refusee_tant_que_la_commande_n_a_pas_ete_vue(self):
        s = seance_acceptee(self.h)
        s.pause = "a_toi"
        s.commande_a_autoriser = "Remove-Item C:\\x"
        with mock.patch("windows_mcp.pocketgeist.fenetre.ouvrir"):
            s.reprendre()
        self.assertEqual(s.pause, "a_toi")  # ▶ refusé : la commande n'a pas été montrée


class TestQuestion(unittest.TestCase):
    """La question de l'IA : la séance attend la réponse, sans la reposer quand l'IA rappelle l'outil."""

    def setUp(self):
        self.h = Horloge()
        p = mock.patch("windows_mcp.pocketgeist.time.monotonic", self.h)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch("windows_mcp.pocketgeist.sons.demande", lambda: None)
        q.start()
        self.addCleanup(q.stop)

    def test_reponse_rendue_a_l_ia_et_seance_reprise(self):
        s = seance_acceptee(self.h)
        n = s.poser_question("Quelle taille ?", "S|M|L")
        self.assertEqual((s.pause, s.question_choix), ("question", ["S", "M", "L"]))
        self.assertTrue(s.active())
        self.assertEqual(s.poser_question("Quelle taille ?", "S|M|L"), n)  # rappel : pas reposée
        self.assertTrue(s.repondre_question("M"))
        self.assertIsNone(s.pause)
        self.assertEqual(s.echanges, [("Quelle taille ?", "M")])
        self.assertFalse(s.repondre_question("L"))  # plus rien n'attend

    def test_le_bouton_lecture_ne_repond_pas_a_la_question(self):
        s = seance_acceptee(self.h)
        s.poser_question("Laquelle ?")
        with mock.patch("windows_mcp.pocketgeist.fenetre.ouvrir"):
            s.reprendre()
        self.assertEqual(s.pause, "question")

    def test_retirer_et_fin_de_seance(self):
        s = seance_acceptee(self.h)
        s.poser_question("Laquelle ?")
        s.retirer_question()
        self.assertEqual((s.pause, s.question_etat), (None, "retiree"))
        s.poser_question("Et maintenant ?")
        with mock.patch("windows_mcp.pocketgeist.sons.fin", lambda *a, **k: None, create=True):
            s.arreter("fini")
        self.assertEqual(s.question_etat, "retiree")
        self.assertEqual(s.echanges, [])

    def test_l_outil_rendu_apres_la_reponse(self):
        s = seance_acceptee(self.h)
        import threading as th

        def repondre():
            while s.question_etat != "attente":
                pass
            s.repondre_question("Le bleu")

        th.Thread(target=repondre, daemon=True).start()
        with mock.patch("windows_mcp.pocketgeist.time.sleep", lambda x: None):
            r = s.question("Quelle couleur ?", ["Rouge", "Bleu"])
        self.assertIn("Le bleu", r)


class TestCommandes(unittest.TestCase):
    """Une commande ne passe sans ▶ que si elle ne fait que lire, hors réseau, dans les dossiers permis."""

    def setUp(self):
        p = mock.patch("os.path.expanduser", lambda x: "C:\\Users\\moi" if x == "~" else x)
        p.start()
        self.addCleanup(p.stop)

    def test_lectures_permises(self):
        for c in ("Get-Process", "Get-Date", r"Get-ChildItem C:\Users\moi\Documents", r"Get-ChildItem ~\Downloads"):
            self.assertTrue(actions.lecture(c), c)

    def test_lectures_qui_demandent_le_bouton(self):
        for c in (r"Get-Content C:\Users\moi\.ssh\id_ed25519", r"Get-ChildItem \\nas-maison\Musique",
                  "Test-Connection google.com", "Resolve-DnsName nas.local", r"Get-Content $env:APPDATA\x",
                  "Get-Content C:\\Windows\\System32\\config\\SAM", "Remove-Item x", "Get-Process; Stop-Process -Id 4"):
            self.assertFalse(actions.lecture(c), c)


class TestReglagesPendantSeance(unittest.TestCase):
    def test_reglage_sensible_refuse_sans_geste_de_la_personne(self):
        from windows_mcp.pocketgeist import fenetre

        s = pg.seance
        with mock.patch.object(s, "active", return_value=True), mock.patch.object(s, "geste_recent", return_value=False):
            r = fenetre.regler({"mdp_ia": True})
        self.assertIn("erreur", r)
        self.assertFalse(pg.R.get("mdp_ia"))

    def test_reglage_ordinaire_permis_pendant_une_seance(self):
        from windows_mcp.pocketgeist import fenetre

        s = pg.seance
        with mock.patch.object(s, "active", return_value=True), mock.patch.object(s, "geste_recent", return_value=False):
            r = fenetre.regler({"sons": False})
        self.assertEqual(r, {"ok": True})


if __name__ == "__main__":
    unittest.main()


class TestProtections(unittest.TestCase):
    """protections.verifier, sans Windows : la fenêtre au premier plan et le champ actif sont simulés."""

    def verifier(self, nom, args, programme="chrome.exe", titre="page", interdite=False, mdp=False):
        from windows_mcp.pocketgeist import protections as pr

        with mock.patch.object(pr, "premier_plan", return_value=(programme, titre)), \
             mock.patch.object(pr, "appli_interdite", side_effect=lambda p: interdite and p == programme), \
             mock.patch.object(pr, "_focus_mot_de_passe", return_value=mdp), \
             mock.patch.object(pr, "_champ_mot_de_passe", return_value=mdp), \
             mock.patch.object(pr, "_page_de_connexion", return_value=False), \
             mock.patch.object(pr, "_points", return_value=[]), \
             mock.patch.object(pg, "autorise", return_value=False):
            pr.verifier(nom, args)

    def test_appli_interdite_seuls_les_raccourcis_qui_en_sortent(self):
        self.verifier("Shortcut", {"shortcut": "alt+tab"}, interdite=True)
        with self.assertRaises(pg.Refus):
            self.verifier("Shortcut", {"shortcut": "a"}, interdite=True)
        with self.assertRaises(pg.Refus):
            self.verifier("Click", {"loc": [10, 10]}, interdite=True)

    def test_mot_de_passe_aucune_touche_qui_ecrit(self):
        self.verifier("Shortcut", {"shortcut": "tab"}, mdp=True)  # se déplacer reste permis
        for t in ("a", "1", "ctrl+v", "shift+a"):
            with self.assertRaises(pg.Refus, msg=t):
                self.verifier("Shortcut", {"shortcut": t}, mdp=True)
        with self.assertRaises(pg.Refus):
            self.verifier("Type", {"text": "secret"}, mdp=True)

    def test_l_ia_n_agit_pas_dans_la_fenetre_de_pocketgeist(self):
        with self.assertRaises(pg.Refus):
            self.verifier("Click", {"loc": [10, 10]}, programme="msedge.exe", titre="Pocketgeist Desktop")
        self.verifier("Shortcut", {"shortcut": "alt+tab"}, programme="msedge.exe", titre="Pocketgeist Desktop")  # en sortir
        self.verifier("Snapshot", {}, programme="msedge.exe", titre="Pocketgeist Desktop")  # la lire reste permis

    def test_fenetre_changee_apres_ma_reprise_l_ia_relit_d_abord(self):
        """22/11/2026 : un lien prévu pour Chrome a été tapé dans la conversation Claude après ▶."""
        s = pg.seance
        with mock.patch.object(s, "premier_plan_vu", ("chrome.exe", "page")), mock.patch.object(s, "humain_depuis", True):
            with self.assertRaises(pg.Refus):
                self.verifier("Type", {"text": "https://support.cex.io"}, programme="claude.exe", titre="claude")
            self.verifier("Snapshot", {}, programme="claude.exe", titre="claude")  # relire reste permis
            self.verifier("Type", {"text": "x"}, programme="chrome.exe", titre="page")  # même fenêtre : rien à redire
        with mock.patch.object(s, "premier_plan_vu", ("chrome.exe", "page")), mock.patch.object(s, "humain_depuis", False):
            self.verifier("Type", {"text": "x"}, programme="claude.exe", titre="claude")  # c'est son propre geste qui a changé de fenêtre
