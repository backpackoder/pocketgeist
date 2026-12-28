"""Où une demande est faite : le téléphone, le navigateur du cloud ou un PC (27/12/2026). python3 -m unittest serveur/test_relais.py"""
import json
import os
import sys
import tempfile
import threading
import time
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


class TestArret(unittest.TestCase):
    """■ arrête vraiment la tâche faite sur un PC (28/12/2026 : le programme continuait jusqu'au bout)."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.temoin = os.path.join(d.name, "temoin")
        faire = os.path.join(d.name, "faire.py")
        with open(faire, "w") as f:
            f.write("import subprocess, sys\nif sys.argv[-1] == '-dis bonjour': print('recu', sys.argv[-2]); print('STATUT: OK'); sys.exit()\n"
                    f"subprocess.run(['sh', '-c', 'sleep 2; touch {self.temoin}'])\n")
        with open(os.path.join(d.name, "pc.json"), "w") as f:
            json.dump({"salon": {"mcp": "http://127.0.0.1:1/mcp"}}, f)
        self.args = types.SimpleNamespace(ordinateurs=f.name, pc_faire=faire, journal=None, delai=60)
        R.en_cours.update(arrete=False, proc=None)

    def test_stop_arrete_aussi_ce_que_le_programme_a_lance(self):
        def stop():
            while not R.en_cours["proc"]:
                time.sleep(0.02)
            time.sleep(0.3)
            R.en_cours["arrete"] = True
            R.tuer(R.en_cours["proc"])
        threading.Thread(target=stop).start()
        debut = time.time()
        self.assertEqual(R.executer_pc(self.args, "salon", "fais", 1)["resultat"], "Arrêté.")
        self.assertLess(time.time() - debut, 1.8)
        time.sleep(2.2)
        self.assertFalse(os.path.exists(self.temoin))

    def test_stop_avant_le_lancement(self):
        R.en_cours["arrete"] = True
        self.assertEqual(R.executer_pc(self.args, "salon", "fais", 1)["resultat"], "Arrêté.")
        self.assertTrue(R.lancer_une_fois(self.args, "c", "m", 5)[3])
        self.assertFalse(os.path.exists(self.temoin))

    def test_programme_absent_dit_pourquoi(self):
        a = types.SimpleNamespace(commande="/nexiste/pas {consigne}", commande_par_defaut=False, dossier="/tmp")
        res, texte, statut, arrete = R.lancer_une_fois(a, "x", "haiku", 5)
        self.assertEqual((res, statut, arrete), (None, "ECHEC", False))
        self.assertIn("/nexiste/pas", texte)

    def test_une_demande_peut_commencer_par_un_tiret(self):
        self.assertIn("recu --", R.executer_pc(self.args, "salon", "-dis bonjour", 1)["resultat"])


class TestConnecteur(unittest.TestCase):
    def test_la_liste_des_outils_se_construit(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
        import pocketgeist_connecteur as C
        import pocketgeist_mcp as M
        self.assertIn("ecran", C.outil_unique(M)["inputSchema"]["properties"]["action"]["enum"])

    def test_un_texte_a_plusieurs_endroits_n_est_pas_choisi_au_hasard(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
        import pocketgeist_mcp as M
        ligne = lambda y: {"texte": "Supprimer", "x": 900, "y": y}
        with mock.patch.object(M, "appel") as appel:
            with mock.patch.object(M, "elements", lambda t: ({}, [ligne(200), ligne(400)])), self.assertRaises(M.Erreur):
                M.faire_appui("t", {"texte": "Supprimer"})
            appel.assert_not_called()
            with mock.patch.object(M, "elements", lambda t: ({}, [ligne(200), ligne(205)])):   # le bouton et son texte
                M.faire_appui("t", {"texte": "Supprimer"})
            appel.assert_called_once()

    def test_ajouter_au_texte_n_efface_pas_le_champ(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
        import pocketgeist_mcp as M
        with mock.patch.object(M, "appel") as appel, mock.patch.object(M.time, "sleep"):
            M.faire_ecrire("t", {"texte": "suite", "champ": "Message", "effacer": False})
        self.assertEqual([c.args[2] for c in appel.call_args_list], ["/click", "/keyboard/input"])

    def test_ouvrir_par_le_nom_affiche(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
        import pocketgeist_mcp as M
        p = [{"label": "Booking.com", "packageName": "com.booking"}, {"label": "Google Maps", "packageName": "a.b"},
             {"label": "Google Agenda", "packageName": "a.c"}]
        self.assertEqual(M.paquet_de(p, "booking.com"), "com.booking")
        self.assertEqual(M.paquet_de(p, "com.sans.icone"), "com.sans.icone")
        self.assertRaises(M.Erreur, M.paquet_de, p, "google")

    def test_un_type_de_fichier_inconnu_est_une_erreur(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
        import pocketgeist_mcp as M
        with mock.patch.object(M, "appel", return_value={"erreur": "type inconnu"}), mock.patch.object(M.os, "makedirs"):
            self.assertRaises(M.Erreur, M.outil_fichiers, {"telephone": "t", "type": "../x"})


if __name__ == "__main__":
    unittest.main()
