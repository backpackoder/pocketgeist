import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from windows_mcp.pocketgeist import mise_a_jour as m  # noqa: E402

SHA = "b" * 64


def versions(**pc):
    d = {"version": "0.8.8+pocketgeist.137", "adresse": "Installer-Pocketgeist-Desktop.exe", "sha256": SHA, "taille": 12_000_000}
    d.update(pc)
    return json.dumps({"pc": d})


class TestMiseAJour(unittest.TestCase):
    def test_numero(self):
        self.assertEqual(m.numero("0.8.8+pocketgeist.136"), 136)
        self.assertEqual(m.numero("?"), 0)

    def test_adresse_relative_completee(self):
        v = m.lire_versions(versions())
        self.assertEqual(v["adresse"], "https://pocketgeist.pages.dev/Installer-Pocketgeist-Desktop.exe")
        self.assertEqual(v["numero"], 137)

    def test_adresses_refusees(self):
        for a in ("http://exemple.org/x.exe", "file:///C:/x.exe", "../x.exe"):
            self.assertIsNone(m.lire_versions(versions(adresse=a)), a)

    def test_empreinte_et_taille(self):
        self.assertIsNone(m.lire_versions(versions(sha256="123")))
        self.assertIsNone(m.lire_versions(versions(taille=0)))
        self.assertIsNone(m.lire_versions(versions(taille=10**10)))

    def test_illisible(self):
        self.assertIsNone(m.lire_versions("pas du json"))
        self.assertIsNone(m.lire_versions('{"android": {}}'))


if __name__ == "__main__":
    unittest.main()
