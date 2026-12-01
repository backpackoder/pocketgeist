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


try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:  # pragma: no cover
    Ed25519PrivateKey = None


@unittest.skipIf(Ed25519PrivateKey is None, "cryptography absent")
class TestSignature(unittest.TestCase):
    def setUp(self):
        import base64
        self.cle = Ed25519PrivateKey.generate()
        self.pub = base64.b64encode(self.cle.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        self.b64 = base64.b64encode

    def test_signature_bonne(self):
        t = versions().encode()
        self.assertTrue(m.signature_valide(t, self.b64(self.cle.sign(t)).decode(), self.pub))

    def test_liste_modifiee_refusee(self):
        t = versions().encode()
        sig = self.b64(self.cle.sign(t)).decode()
        self.assertFalse(m.signature_valide(versions(sha256="c" * 64).encode(), sig, self.pub))

    def test_autre_cle_refusee(self):
        t = versions().encode()
        autre = Ed25519PrivateKey.generate()
        self.assertFalse(m.signature_valide(t, self.b64(autre.sign(t)).decode(), self.pub))

    def test_signature_vide_ou_illisible(self):
        t = versions().encode()
        for s in ("", "pas du base64 !", "AAAA"):
            self.assertFalse(m.signature_valide(t, s, self.pub), s)

    def test_vraie_cle_de_publication(self):
        # la clé du programme est bien une clé Ed25519 de 32 octets
        import base64
        self.assertEqual(len(base64.b64decode(m.CLE_PUBLIQUE)), 32)


if __name__ == "__main__":
    unittest.main()
