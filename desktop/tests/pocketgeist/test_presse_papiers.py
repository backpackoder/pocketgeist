"""29/12/2026 : ce que la personne a copié (un mot de passe, un code…) ne se colle pas à l'écran, où l'IA le lirait."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import protections as pr  # noqa: E402


class TestPressePapiers(unittest.TestCase):
    def setUp(self):
        self.numero = 10
        pr._presse_ia = None
        for cible, valeur in (("numero_presse_papiers", lambda: self.numero), ("premier_plan", lambda: ("notepad.exe", "note")),
                              ("_fenetre_sous", lambda x, y: ("notepad.exe", "note")), ("_page_de_connexion", lambda: False),
                              ("_controle", lambda *a: None)):
            p = mock.patch.object(pr, cible, valeur)
            p.start()
            self.addCleanup(p.stop)
        pg.seance.humain_depuis = False
        pg.seance.relire = False

    def refuse(self, nom, **args):
        try:
            pr.verifier(nom, args)
        except pg.Refus as e:
            return str(e).startswith("PRESSE_PAPIERS")
        return False

    def geste(self, nom, change=True, humain=False):
        avant = self.numero
        self.numero += change
        pr.suivre_presse_papiers(nom, avant, humain)

    def test_ce_que_la_personne_a_copie(self):
        for t in ("ctrl+v", "Ctrl+Shift+V", "shift+insert", "control+v", "win+v"):
            self.assertTrue(self.refuse("Shortcut", shortcut=t), t)
        for t in ("ctrl+c", "v", "ctrl+a", "insert", "win+e"):
            self.assertFalse(self.refuse("Shortcut", shortcut=t), t)

    def test_ce_que_l_ia_a_copie(self):
        self.geste("Shortcut")
        self.assertFalse(self.refuse("Shortcut", shortcut="ctrl+v"))
        self.assertTrue(self.refuse("Shortcut", shortcut="win+v"))  # l'historique montre aussi le reste
        self.geste("Type")  # colle un long texte, puis remet ce qu'il y avait : toujours à elle
        self.assertFalse(self.refuse("Shortcut", shortcut="ctrl+v"))
        self.numero += 1    # la personne copie autre chose
        self.assertTrue(self.refuse("Shortcut", shortcut="ctrl+v"))
        self.geste("Type")  # remet ce que la personne avait copié : ça reste à elle
        self.assertTrue(self.refuse("Shortcut", shortcut="ctrl+v"))

    def test_la_personne_copie_pendant_un_geste(self):
        self.geste("Click", humain=True)
        self.assertTrue(self.refuse("Shortcut", shortcut="ctrl+v"))

    def test_presse_papiers_illisible(self):
        with mock.patch.object(pr, "numero_presse_papiers", lambda: None):
            self.assertFalse(pr.presse_papiers_de_l_ia())

    def test_bouton_coller(self):
        def sous(nom, sorte="MenuItemControl"):
            return lambda *a: N(ControlTypeName=sorte, Name=nom, GetParentControl=lambda: None, IsPassword=False, ControlType=0)
        for nom, sorte, attendu in (("Coller", "MenuItemControl", True), ("Paste as plain text", "ButtonControl", True),
                                    ("Copier", "MenuItemControl", False), ("Collection", "ButtonControl", False),
                                    ("Coller ici", "EditControl", False)):
            with mock.patch.object(pr, "_controle", sous(nom, sorte)):
                self.assertEqual(self.refuse("Click", loc=[5, 5]), attendu, nom)


if __name__ == "__main__":
    unittest.main()
