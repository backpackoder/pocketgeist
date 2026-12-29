"""29/12/2026 : les mots de passe affichés en clair sont noircis sur l'image de l'écran."""
from __future__ import annotations

import importlib.util
import threading
import time
import unittest
from pathlib import Path

from PIL import Image

# seul, sans le reste du programme (qui demande Windows)
_spec = importlib.util.spec_from_file_location(
    "masque_essai", Path(__file__).resolve().parents[2] / "src" / "windows_mcp" / "desktop" / "masque.py")
m = importlib.util.module_from_spec(_spec)
import sys  # noqa: E402

sys.modules["masque_essai"] = m
_spec.loader.exec_module(m)
BLANC, NOIR = (255, 255, 255), (0, 0, 0)


class TestMasque(unittest.TestCase):
    def image(self):
        return Image.new("RGB", (200, 100), BLANC)

    def test_rien_a_cacher(self):
        i = self.image()
        self.assertIs(m.appliquer(i, [m.Fenetre((0, 0, 200, 100))], (0, 0)), i)

    def test_champ_noirci_avec_un_ecran_a_gauche(self):
        i = m.appliquer(self.image(), [m.Fenetre((-200, 0, 0, 100), True, [(-150, 20, -100, 40)])], (-200, 0))
        self.assertEqual(i.getpixel((75, 30)), NOIR)
        self.assertEqual(i.getpixel((20, 30)), BLANC)
        self.assertEqual(i.getpixel((150, 30)), BLANC)

    def test_une_fenetre_devant_garde_son_image(self):
        devant = m.Fenetre((60, 0, 120, 100))
        dessous = m.Fenetre((0, 0, 200, 100), True, [(50, 20, 150, 40)])
        i = m.appliquer(self.image(), [devant, dessous], (0, 0))
        self.assertEqual([i.getpixel((x, 30)) for x in (55, 90, 140)], [NOIR, BLANC, NOIR])
        # une fenêtre qui laisse voir à travers (la bulle, un halo) ne rend rien visible
        devant.opaque = False
        self.assertEqual(m.appliquer(self.image(), [devant, dessous], (0, 0)).getpixel((90, 30)), NOIR)

    def test_fenetre_sans_reponse_noircie(self):
        i = m.appliquer(self.image(), [m.Fenetre((0, 0, 50, 50), True, None), m.Fenetre((0, 0, 200, 100))], (0, 0))
        self.assertEqual((i.getpixel((10, 10)), i.getpixel((100, 80))), (NOIR, BLANC))

    def test_fenetres_visibles(self):
        cadre = (0, 0, 200, 100)
        plein, halo = (0, 0, 200, 100), (0, 0, 200, 100)
        self.assertEqual([h for h, _, _ in m.visibles([(1, halo, False), (2, plein, True), (3, (10, 10, 50, 50), True),
                                                      (4, (300, 0, 400, 50), True)], cadre)], [1, 2])

    def test_une_fenetre_bloquee_ne_retient_pas_les_autres(self):
        fin = threading.Event()
        self.addCleanup(fin.set)

        def chercher(h):
            if h == 1:
                fin.wait(20)
            if h == 3:
                raise OSError("fenêtre fermée")
            return [(0, 0, 1, 1)]

        debut = time.monotonic()
        self.assertEqual(m.interroger([1, 2, 3], chercher, 0.3), {2: [(0, 0, 1, 1)]})
        self.assertLess(time.monotonic() - debut, 5)


if __name__ == "__main__":
    unittest.main()
