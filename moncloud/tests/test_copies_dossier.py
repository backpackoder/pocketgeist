"""Copie d'un appareil dont les données sont dans un dossier de la machine, pas dans un volume Docker (27/12/2026)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import copies as C  # noqa: E402

BIND = {"Mounts": [{"Type": "bind", "Source": "/srv/nav", "Destination": "/config"}],
        "Config": {"Image": "i", "Labels": {}}, "HostConfig": {"Binds": ["/srv/nav:/config:rw", "/srv/nav/D:/config/Downloads:rw"]}}


class TestDossier(unittest.TestCase):
    def test_source(self):
        self.assertEqual(C._source_donnees(BIND, "/config"), "/srv/nav")
        self.assertEqual(C._source_donnees({"Mounts": [{"Type": "volume", "Name": "v", "Source": "/x", "Destination": "/config"}]}, "/config"), "v")
        self.assertIsNone(C._source_donnees({}, "/config"))

    def test_la_copie_n_ecrit_jamais_dans_le_dossier_principal(self):
        hc = C.corps_creation(BIND, "p", "navigateur-2", {"/srv/nav": "p_navigateur-2"})["HostConfig"]
        self.assertEqual(hc["Binds"], ["p_navigateur-2:/config:rw", "/srv/nav/D:/config/Downloads:rw"])
        i = dict(BIND, HostConfig={"Mounts": [{"Type": "bind", "Source": "/srv/nav", "Target": "/config", "BindOptions": {}}]})
        self.assertEqual(C.corps_creation(i, "p", "navigateur-2", {"/srv/nav": "v2"})["HostConfig"]["Mounts"],
                         [{"Type": "volume", "Source": "v2", "Target": "/config"}])
        self.assertEqual(C.corps_creation(i, "p", "navigateur-2", {"/srv/nav": "/srv/seances/navigateur-2"})["HostConfig"]["Mounts"],
                         [{"Type": "bind", "Source": "/srv/seances/navigateur-2", "Target": "/config"}])

    def test_effacer_seulement_le_dossier_de_la_copie(self):
        c = C.Copies(None, {})
        faits = []
        c._executer = lambda commande, binds, projet, quoi: faits.append((commande, binds))
        for chemin, app in (("/srv/nav", "navigateur-2"), ("/srv/seances/autre", "navigateur-2"), ("/srv/seances/x;y", "x;y")):
            c._effacer_donnees(chemin, "p", app)
        self.assertEqual(faits, [])
        c._effacer_donnees("/srv/seances/navigateur-2", "p", "navigateur-2")
        self.assertEqual(faits, [("rm -rf /seances/navigateur-2", ["/srv/seances:/seances"])])

    def test_proprietaire(self):
        self.assertEqual(C.proprietaire("1001:100"), "uid=1001,gid=100")
        self.assertEqual(C.proprietaire(""), "uid=1000,gid=1000")


if __name__ == "__main__":
    unittest.main()
