"""Un ✓ ne vaut que pour l'IA et le lieu demandés ; Suppr sur des fichiers demande l'accord ; un autre connecteur repart à
zéro ; un « À toi » du cloud redemandé avec le même texte se montre de nouveau (relecture du 27/12/2026)."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import connecteur, distant, protections as pr, sons  # noqa: E402


class Accord(unittest.TestCase):
    def setUp(self):
        for cible, nom in ((sons, "demande"), (sons, "debut"), (sons, "a_toi"), (distant, "repondre")):
            p = mock.patch.object(cible, nom)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(pg.Seance, "_attendre_hors_appli_calme")
        p.start()
        self.addCleanup(p.stop)
        pg.R["accord"] = "demander"

    def lancer(self, s, sid, ouvertes):
        def outil():
            pg.ECHEANCE.set(time.monotonic() + 3)
            try:
                s.avant_outil("Snapshot", sid, sid)
                ouvertes.append(sid)
            except pg.Refus:
                pass
        f = threading.Thread(target=outil, daemon=True)
        f.start()
        return f

    def test_l_accord_donne_a_une_ia_n_ouvre_pas_la_seance_d_une_autre(self):
        for _ in range(12):
            s, ouvertes = pg.Seance(), []
            self.lancer(s, "claude", ouvertes)
            while not s.demande:
                time.sleep(0.005)
            self.lancer(s, "autre", ouvertes)
            time.sleep(0.02)
            self.assertEqual(s.pilote, "claude")
            s.accepter()
            fin = time.monotonic() + 1.5
            while not s.active() and time.monotonic() < fin:
                time.sleep(0.005)
            self.assertTrue(s.active())
            self.assertEqual(s.pilote, "claude")
            time.sleep(0.02)
            self.assertNotIn("autre", ouvertes)

    def test_un_accord_pour_le_cloud_n_ouvre_rien_sur_ce_pc(self):
        s, ouvertes = pg.Seance(), []
        s.distant, s.demande, s.derniere_demande = True, True, time.monotonic()
        self.lancer(s, "local", ouvertes)
        time.sleep(0.05)
        s.accepter()
        time.sleep(1.3)
        self.assertEqual(ouvertes, [])
        self.assertFalse(s.active())
        s.accepte_distant_a = 0.0   # la séance du cloud n'est jamais venue : l'IA locale demande SON accord
        fin = time.monotonic() + 2
        while not s.demande and time.monotonic() < fin:
            time.sleep(0.01)
        self.assertTrue(s.demande)
        self.assertFalse(s.distant)
        self.assertEqual(ouvertes, [])


class Clavier(unittest.TestCase):
    def envoi(self, raccourci, programme, focus):
        with mock.patch.object(pr, "_focus_bouton", return_value=focus):
            return pr._envoi_clavier("Shortcut", {}, raccourci, [(programme, "")], [])

    def test_supprimer_au_clavier(self):
        fichier = ("ListItemControl", "vacances.jpg")
        for r in ("delete", "shift+delete", "ctrl+d"):
            self.assertTrue(self.envoi(r, "explorer.exe", fichier), r)
        self.assertTrue(self.envoi("delete", "outlook.exe", fichier))
        self.assertIsNone(self.envoi("delete", "explorer.exe", ("EditControl", "Nom")))   # renommer un fichier
        self.assertIsNone(self.envoi("delete", "excel.exe", ("DataItemControl", "A1")))
        self.assertIsNone(self.envoi("ctrl+d", "excel.exe", ("DataItemControl", "A1")))


class Connecteur(unittest.TestCase):
    def test_l_identifiant_ne_sert_qu_au_connecteur_qui_l_a_donne(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(connecteur, "FICHIER", Path(d) / "c.bin"), \
                mock.patch("windows_mcp.pocketgeist.assistant._dpapi", side_effect=lambda b, _: b), \
                mock.patch.dict(pg.R, {"connecteur_adresse": ""}):
            connecteur.FICHIER.write_bytes(b'{"id": "a", "secret": "b"}')
            self.assertEqual(connecteur._identite().get("id"), "a")
            pg.R["connecteur_adresse"] = "https://le-mien.example"
            self.assertEqual(connecteur._identite(), {})

    def test_changer_d_adresse_ferme_la_liaison(self):
        with mock.patch.object(connecteur, "_fermer_liaison") as fermer, mock.patch.object(pg, "regler") as regler, \
                mock.patch.dict(pg.R, {"connecteur_adresse": ""}):
            connecteur.changer_adresse("")
            fermer.assert_not_called()
            connecteur.changer_adresse("https://le-mien.example")
            regler.assert_called_once_with(connecteur_adresse="https://le-mien.example", compte="", compte_nom="")
            fermer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
