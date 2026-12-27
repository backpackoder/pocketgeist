"""La bulle ne reste pas devant ce que la personne doit toucher : choix de la place la plus proche."""

import unittest

from windows_mcp.pocketgeist import panneau as P


class Ecart(unittest.TestCase):
    def test_cadres_qui_se_touchent(self):
        self.assertTrue(P.se_touchent((0, 0, 10, 10), (5, 5, 20, 20)))
        self.assertFalse(P.se_touchent((0, 0, 10, 10), (12, 0, 20, 10)))
        self.assertTrue(P.se_touchent((0, 0, 10, 10), (12, 0, 20, 10), marge=8))

    def test_la_place_libre_la_plus_proche(self):
        places = [(0, 0), (0, 40), (0, 80), (0, 200)]
        self.assertEqual(P.place_la_plus_proche((0, 50), places, lambda p: p[1] != 40), (0, 80))
        self.assertIsNone(P.place_la_plus_proche((0, 50), places, lambda p: False))


if __name__ == "__main__":
    unittest.main()
