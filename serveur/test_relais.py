"""Où une demande est faite : le téléphone, le navigateur du cloud ou un PC (27/12/2026). python3 -m unittest serveur/test_relais.py"""
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pocketgeist_relais as R  # noqa: E402

ARGS = types.SimpleNamespace(ordinateurs="x", pc_faire="y")
PCS = [{"id": "pc:salon", "nom": "SALON", "en_ligne": True}, {"id": "pc:vieux", "nom": "VIEUX", "en_ligne": False}]


class TestLieu(unittest.TestCase):
    def faire(self, d, reponse_ia="fait", but="fais ça"):
        self.pc, self.tel = [], []

        def pc(args, nom, but, limite, session="", modele=""):
            self.pc.append((nom, but, session))
            return {"resultat": "sur le PC", "statut": "OK", "session": "0123456789ab"}

        def tel(args, telephone, but, mode, limite, session, contexte, modele, escalade, budget, ou):
            self.tel.append((session, ou))
            return {"resultat": reponse_ia, "statut": "OK", "session": "abcdef0123"}
        R.en_cours.update(arrete=False, lieu="")
        with mock.patch.object(R, "executer_pc", pc), mock.patch.object(R, "executer", tel), mock.patch.object(R, "ordinateurs_en_ligne", lambda a: PCS):
            return R.tache_telephone(ARGS, "tel", but, d, 10, 0)

    def test_endroit_choisi(self):
        self.faire({"lieu": "telephone"})
        self.assertEqual(self.tel[0][1], R.OU_ICI)
        self.faire({"lieu": "nav:navigateur-2", "navigateur": True})
        self.assertIn('navigateur="navigateur-2"', self.tel[0][1])
        r = self.faire({"lieu": "pc:salon"})
        self.assertEqual((self.tel, self.pc[0][0], r["session"]), ([], "salon", "pc:salon:0123456789ab"))

    def test_automatique(self):
        self.faire({"lieu": "", "navigateur": True})
        self.assertIn("telephone_cloud", self.tel[0][1])
        self.assertIn("salon", self.tel[0][1])
        self.assertNotIn("vieux", self.tel[0][1])
        self.faire({})
        self.assertNotIn("telephone_cloud", self.tel[0][1])

    def test_l_ia_envoie_sur_un_pc_allume_seulement(self):
        self.assertEqual(self.faire({}, "LIEU: salon")["resultat"], "sur le PC")
        self.faire({}, "LIEU: vieux")
        self.assertEqual(self.pc, [])
        self.faire({"lieu": "telephone"}, "LIEU: salon")
        self.assertEqual(self.pc, [])

    def test_suite_d_une_session_du_pc(self):
        s = "pc:salon:0123456789ab"
        self.faire({"session": s, "reponse": True})
        self.assertEqual(self.pc[0][2], "0123456789ab")
        self.faire({"session": s, "contexte": "avant"})   # nouvelle demande : l'IA choisit de nouveau, sans la session du PC
        self.assertEqual((self.pc, self.tel[0][0]), ([], ""))

    def test_un_lieu_invente_est_ignore(self):
        self.faire({"lieu": "pc:../x y"})
        self.assertEqual((self.pc, len(self.tel)), ([], 1))

    def test_consignes(self):
        for c in (R.CONSIGNE, R.SUITE):
            self.assertIn("ICI", c.format(telephone="t", but="b", contexte="", ou="ICI"))


if __name__ == "__main__":
    unittest.main()
