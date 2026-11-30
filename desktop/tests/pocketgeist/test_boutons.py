"""Chaque bouton que la bulle peut afficher a son image : couleur, icône, libellé (30/11/2026 : le bouton « questions »
n'avait pas de couleur, le dessin des boutons plantait à chaque séance depuis la version 135)."""

import re
import unittest
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[2] / "src" / "windows_mcp" / "pocketgeist" / "panneau.py").read_text(encoding="utf-8")


def noms_affiches() -> set[str]:
    """Les noms des listes de boutons rendues par boutons_voulus (« return ("son", "arret"…) »)."""
    voulus = bloc("def boutons_voulus", "def image(")
    noms = set()
    for t in re.findall(r"return \(*(\([^()]*\))", voulus) + re.findall(r"else (\([^()]*\))", voulus):
        noms |= set(re.findall(r'"([a-z_]+)"', t))
    return noms


def bloc(debut: str, fin: str) -> str:
    i = SOURCE.index(debut)
    return SOURCE[i:SOURCE.index(fin, i)]


class TestBoutons(unittest.TestCase):
    def test_chaque_bouton_affiche_a_une_couleur(self):
        noms = noms_affiches()
        self.assertIn("questions", noms)
        couleurs = set(re.findall(r'"([a-z_]+)":', bloc("fond = {", "from windows_mcp.pocketgeist import distant as _d")))
        manquants = noms - couleurs
        self.assertFalse(manquants, f"boutons sans couleur : {manquants}")

    def test_chaque_bouton_affiche_a_un_libelle(self):
        noms = noms_affiches()
        libelles = bloc("INFOS = {", "\n    }")
        manquants = {n for n in noms if f'"{n}":' not in libelles}
        self.assertFalse(manquants, f"boutons sans libellé : {manquants}")


if __name__ == "__main__":
    unittest.main()
