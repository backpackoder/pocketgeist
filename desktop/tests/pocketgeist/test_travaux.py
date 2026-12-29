"""Plusieurs IA en même temps (29/12/2026) : une seule bulle, aucune ne perd sa séance, aucune n'agit pour une autre."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import distant, travaux  # noqa: E402

TRAVAILLE = {"version": 1, "etat": "accepte", "par": "pc", "nom": "Salon", "ia": "Claude", "annonces": ["Compare les vols"], "pause": None}


class PlusieursIA(unittest.TestCase):
    def setUp(self):
        for q in ("sons.debut", "sons.demande", "sons.fin", "sons.a_toi", "relire_reglages", "Seance._attendre_hors_appli_calme"):
            p = mock.patch("windows_mcp.pocketgeist." + q)
            p.start()
            self.addCleanup(p.stop)
        self.s = pg.Seance()
        for cible in ("windows_mcp.pocketgeist.seance",):
            p = mock.patch(cible, self.s)
            p.start()
            self.addCleanup(p.stop)
        self.envois = []
        p = mock.patch.object(distant, "repondre", lambda quoi, texte=None, base="": self.envois.append((quoi, base)))
        p.start()
        self.addCleanup(p.stop)
        pg.R.update(accord="rien", distant_adresse="http://cloud", distant_jeton="j" * 32)
        distant._cote.update(dernier=None, actif=False)
        distant._autres.clear()
        distant._vu.update(en_seance=False, annonces=[], a_toi="", question=None)
        travaux.oublier_les_autres()

    def ia_locale(self):
        self.s.avant_outil("Commande", "Codex", "autre", raison="Range les fichiers")

    def test_une_ia_du_pc_ne_coupe_pas_celle_du_cloud(self):
        distant._appliquer(dict(TRAVAILLE))
        self.assertTrue(self.s.distant and self.s.active())
        self.assertEqual(1, len(travaux.liste()))
        debut = time.monotonic()
        self.ia_locale()
        self.assertLess(time.monotonic() - debut, 3)          # elle n'attend plus la fin de l'autre
        self.assertFalse(self.s.distant)
        self.assertEqual([], self.envois)                     # rien n'est dit au cloud : il continue
        self.assertEqual(["ecran", "cloud"], [t["lieu"] for t in travaux.liste()])
        self.s.arreter("fini")
        distant.reprendre_la_bulle()                          # le PC est libre : elle reprend la bulle
        self.assertTrue(self.s.distant and self.s.active())
        self.assertEqual(1, len(travaux.liste()))

    def test_arreter_l_ia_du_pc_n_arrete_pas_celle_du_cloud(self):
        self.ia_locale()
        distant._appliquer(dict(TRAVAILLE))
        self.s.arreter()
        self.assertEqual([], self.envois)

    def test_l_accord_donne_au_cloud_ne_vaut_pas_pour_ce_pc(self):
        pg.R["accord"] = "demander"
        distant._appliquer(dict(TRAVAILLE))
        with mock.patch.object(pg, "_trop_long", lambda d: True), self.assertRaises(pg.Refus):
            self.ia_locale()
        self.assertTrue(self.s.demande_en_cours())
        self.assertFalse(self.s.active())

    def test_une_demande_du_cloud_se_voit_a_cote(self):
        self.ia_locale()
        distant._appliquer({"version": 2, "etat": "demande", "raison": "Chercher un hôtel", "nom": "Salon"})
        t = travaux.liste()[1]
        self.assertEqual(("demande", "Chercher un hôtel"), (t["etat"], t["texte"]))
        self.assertTrue(self.s.active())
        travaux.agir(t, "valider")
        self.assertEqual("oui", self.envois[0][0])

    def test_sur_un_autre_appareil_on_ne_peut_que_ralentir(self):
        for lieu in ("telephone", "pc"):
            for etat in travaux.ETATS:
                g = travaux.gestes({"lieu": lieu, "etat": etat})
                self.assertFalse({"valider", "lecture", "fini", "repondre"} & set(g))
        self.ia_locale()
        travaux.recevoir({"appareil": {"id": "abc", "genre": "telephone", "nom": "Téléphone"}, "travaux": [
            {"cle": "p-1", "etat": "travaille", "texte": "x", "ia": "Claude"}, {"cle": "z", "etat": "nimporte"}]})
        self.assertEqual("abc/p-1", travaux.liste()[1]["cle"])
        for quoi in ("oui", "reprendre", "ok"):
            self.s.mettre_en_pause("manuelle")
            travaux.ordre_recu({"cle": "p", "quoi": quoi})
            self.assertEqual("manuelle", self.s.pause)
        travaux.ordre_recu({"cle": "p", "quoi": "arret"})
        self.assertFalse(self.s.active())

    def test_refuser_de_loin_une_autorisation_en_cours_de_seance(self):
        self.ia_locale()
        self.s.demande_droit = {"cle": "mdp_ia", "raison": "Taper le code", "reponse": None}
        self.assertEqual("demande", travaux.principal()["etat"])
        travaux.ordre_recu({"cle": "p", "quoi": "non"})
        self.assertEqual("non", self.s.demande_droit["reponse"])
        self.assertTrue(self.s.active())
        self.s.demande_droit = None

    def test_seul_le_travail_de_ce_pc_est_dit_aux_autres(self):
        distant._appliquer(dict(TRAVAILLE))
        self.assertEqual([], travaux.pour_les_autres())
        self.ia_locale()
        self.assertEqual(1, len(travaux.pour_les_autres()))

    def test_deux_navigateurs_du_cloud(self):
        distant._appliquer(dict(TRAVAILLE))
        with mock.patch.object(distant, "_appel", lambda *a, **k: (time.sleep(0.05), dict(TRAVAILLE, nom="Deux"))[1]):
            distant._viser("http://cloud/distant-navigateur-2")
            time.sleep(0.4)
            self.assertEqual("http://cloud", distant._base())   # la bulle ne quitte pas celui qui travaille
            self.assertEqual(["Salon", "Deux"], [t["nom"] for t in travaux.liste()])
            distant._autres.clear()

    def test_le_dessin(self):
        self.ia_locale()
        distant._appliquer({"version": 2, "etat": "demande", "raison": "Chercher un hôtel " * 12, "nom": "Salon"})
        im, zones = travaux.dessiner(travaux.liste())
        self.assertEqual({"refuser", "valider", "ouvrir"}, {z[5] for z in zones})
        self.assertTrue(all(0 <= z[0] < z[2] <= im.width and z[3] <= im.height for z in zones))


if __name__ == "__main__":
    unittest.main()
