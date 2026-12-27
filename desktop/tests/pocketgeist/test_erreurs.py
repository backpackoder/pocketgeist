"""Les erreurs surmontées sont notées une fois par heure et par endroit, sans leur message."""

import unittest
from unittest import mock

from windows_mcp.pocketgeist import erreurs, journal


class Erreurs(unittest.TestCase):
    def setUp(self):
        erreurs._vues.clear()

    def test_une_ligne_par_heure_avec_le_nombre(self):
        self.assertEqual([erreurs.a_noter("a X", t) for t in (0, 10, 20)], [1, 0, 0])
        self.assertEqual(erreurs.a_noter("b X", 20), 1)
        self.assertEqual(erreurs.a_noter("a X", 3601), 3)

    def test_le_message_n_est_jamais_note(self):
        with mock.patch.object(journal, "note") as note:
            erreurs.ignoree("page.lire", ValueError("mot de passe : secret"))
        note.assert_called_once_with("ignoree", ou="page.lire", quoi="ValueError", nombre=1)


if __name__ == "__main__":
    unittest.main()
