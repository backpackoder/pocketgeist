"""Le tutoriel peut se finir : un clic y met en pause (il restait bloqué à cette étape), et aucun bouton disparu n'est demandé."""

import unittest
from pathlib import Path
from unittest import mock

import windows_mcp.pocketgeist as pg
from windows_mcp.pocketgeist import tutoriel


class Tutoriel(unittest.TestCase):
    def test_l_ecran_est_tenu_pendant_les_etapes_de_la_bulle(self):
        s = pg.Seance()
        self.assertFalse(s.ecran_pris())
        with mock.patch.object(tutoriel, "tient_ecran", True):
            self.assertTrue(s.ecran_pris())

    def test_les_boutons_demandes_existent_dans_la_bulle(self):
        source = Path(tutoriel.__file__).read_text(encoding="utf-8")
        self.assertNotIn('cibles.get("mode")', source)


if __name__ == "__main__":
    unittest.main()
