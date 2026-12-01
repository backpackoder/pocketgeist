"""Tests des protections du 01/12/2026 (relecture de sécurité) : boutons Envoyer, Payer, Supprimer, Publier, et lecture
du contenu des fichiers par Commande. Sans Windows : la fenêtre et le bouton sous le clic sont simulés."""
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
from windows_mcp.pocketgeist import actions, protections as pr  # noqa: E402


class TestLibelles(unittest.TestCase):
    def test_boutons_sensibles(self):
        for t in ("Envoyer", "Send", "Enviar", "Payer", "Pay now", "Comprar", "Commander", "Place order", "Supprimer",
                  "Delete forever", "Borrar", "Publier.", "Post", "Transférer", "Confirmer le paiement", "Vider la corbeille"):
            self.assertTrue(pr.libelle_sensible(t), t)

    def test_boutons_ordinaires(self):
        for t in ("", None, "Lire la suite", "Envoyer un message à Paul", "Order history", "Paramètres", "Rechercher",
                  "Supprimer les filtres de recherche avancée"):
            self.assertFalse(pr.libelle_sensible(t), t)


class TestClic(unittest.TestCase):
    def verifier(self, bouton, permis=False):
        with mock.patch.object(pr, "premier_plan", return_value=("chrome.exe", "page")), \
             mock.patch.object(pr, "appli_interdite", return_value=False), \
             mock.patch.object(pr, "_focus_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_champ_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_page_de_connexion", return_value=False), \
             mock.patch.object(pr, "_fenetre_sous", return_value=("", "")), \
             mock.patch.object(pr, "_points", return_value=[(10, 10)]), \
             mock.patch.object(pr, "_bouton_sensible", return_value=bouton), \
             mock.patch.object(pg, "autorise", side_effect=lambda cle: permis and cle == "envoi_ia"):
            pr.verifier("Click", {"loc": [10, 10]})

    def test_envoyer_sans_droit_refuse(self):
        with self.assertRaises(pg.Refus) as r:
            self.verifier("Envoyer")
        self.assertIn("ENVOI_PROTEGE", str(r.exception))
        self.assertIn("reglage=envoi_ia", str(r.exception))

    def test_envoyer_avec_droit_permis(self):
        self.verifier("Envoyer", permis=True)

    def test_bouton_ordinaire_permis(self):
        self.verifier(None)


class TestLectureDeFichiers(unittest.TestCase):
    def test_lecture_de_contenu_reconnue(self):
        for c in ("Get-Content C:\\notes.txt", "gc a.txt", "type notes.txt", "cat a", "Select-String -Path a -Pattern b",
                  "[IO.File]::ReadAllText('a')", "Import-Csv a.csv", "certutil -encode a b", "${c:\\a.txt}"):
            self.assertTrue(actions.lit_fichier(c), c)

    def test_autres_commandes_non(self):
        for c in ("Get-ChildItem", "Get-Process", "Get-Date", "Test-Path C:\\a", "dir", "Get-Item a | Select Name, Length"):
            self.assertFalse(actions.lit_fichier(c), c)


if __name__ == "__main__":
    unittest.main()
