"""Navigateurs et téléphones en plus (16/12/2026) : noms, étiquettes, volumes remplacés, rien de publié."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import copies as CP  # noqa: E402
import logique as L  # noqa: E402

BASE = {
    "Config": {"Image": "lscr.io/linuxserver/brave:x", "Env": ["PUID=1000"], "Labels": {
        "pocketgeist.cloud": "1", "com.docker.compose.project": "kit", "com.docker.compose.service": "navigateur",
        "com.docker.compose.config-hash": "abc"}, "ExposedPorts": {"3000/tcp": {}}},
    "HostConfig": {"Binds": None, "Mounts": [{"Type": "volume", "Source": "kit_profil", "Target": "/config"},
                                               {"Type": "volume", "Source": "kit_telechargements", "Target": "/config/Downloads"}],
                   "PortBindings": {"8043/tcp": [{"HostIp": "100.64.0.1", "HostPort": "8043"}]}, "ShmSize": 1 << 30,
                   "RestartPolicy": {"Name": "unless-stopped"}},
    "Mounts": [{"Type": "volume", "Name": "kit_profil", "Destination": "/config", "RW": True},
               {"Type": "volume", "Name": "kit_telechargements", "Destination": "/config/Downloads", "RW": True}],
    "NetworkSettings": {"Networks": {"kit_default": {}}},
}


class TestCopies(unittest.TestCase):
    def test_noms(self):
        self.assertEqual(CP.nouvel_id("navigateur", set()), "navigateur-2")
        self.assertEqual(CP.nouvel_id("navigateur", {"navigateur-2", "navigateur-3"}), "navigateur-4")
        for bon in ("navigateur-2", "telephone-9", "navigateur-12"):
            self.assertTrue(CP.id_valide(bon), bon)
        for mauvais in ("navigateur", "navigateur-1", "navigateur-0", "distant-navigateur-2", "../x", "navigateur-2/..", "telephone-100"):
            self.assertFalse(CP.id_valide(mauvais), mauvais)
        self.assertEqual(CP.compagnon("navigateur-3"), "distant-navigateur-3")
        self.assertIsNone(CP.compagnon("telephone-2"))

    def test_corps_creation(self):
        c = CP.corps_creation(BASE, "kit", "navigateur-2", {"kit_profil": "kit_navigateur-2"}, ("kit_default", "navigateur-2"))
        e = c["Labels"]
        self.assertEqual((e["com.docker.compose.service"], e["com.docker.compose.project"], e["pocketgeist.cloud"], e["pocketgeist.copie"]),
                         ("navigateur-2", "kit", "1", "1"))
        self.assertNotIn("com.docker.compose.config-hash", e)
        cibles = {m["Target"]: m["Source"] for m in c["HostConfig"]["Mounts"]}
        self.assertEqual(cibles["/config"], "kit_navigateur-2", "le profil est neuf (ou recopié)")
        self.assertEqual(cibles["/config/Downloads"], "kit_telechargements", "les téléchargements restent partagés")
        self.assertEqual(c["HostConfig"]["PortBindings"], {}, "rien n'est publié sur la machine")
        self.assertEqual(c["HostConfig"]["RestartPolicy"], {"Name": "no"})
        self.assertEqual(c["NetworkingConfig"]["EndpointsConfig"]["kit_default"]["Aliases"], ["navigateur-2"])
        self.assertTrue(L.autorise({"Labels": e}, "kit"), "Mon cloud peut ensuite l'allumer et l'éteindre")

    def test_distant_en_plus(self):
        d = {"Config": {"Image": "distant", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.service": "distant"}},
             "HostConfig": {"Binds": ["/srv/kit/donnees:/donnees:rw"], "NetworkMode": "container:abc", "Tmpfs": {"/tmp": ""}},
             "Mounts": [{"Type": "bind", "Source": "/srv/kit/donnees", "Destination": "/donnees"},
                        {"Type": "volume", "Name": "kit_telechargements", "Destination": "/telechargements", "RW": True}]}
        c = CP.corps_creation(d, "kit", "distant-navigateur-2", {}, mode_reseau="container:nouveau", sans_binds=("/donnees",),
                              tmpfs={"/donnees": "rw"})
        self.assertIsNone(c["HostConfig"]["Binds"], "pas le dossier de travail du Distant principal")
        self.assertEqual(c["HostConfig"]["NetworkMode"], "container:nouveau")
        self.assertIn("/donnees", c["HostConfig"]["Tmpfs"])
        self.assertNotIn("ExposedPorts", c)

    def test_services_connus(self):
        for s in ("navigateur", "distant", "navigateur-2", "distant-navigateur-2", "telephone-3"):
            self.assertTrue(L.service_connu(s), s)
        for s in ("autre", "distant-telephone-2", "navigateur-1", "copie-temporaire", "moncloud"):
            self.assertFalse(L.service_connu(s), s)

    def test_appareils_en_plus_jamais_toujours_allumes(self):
        r = dict(L.REGLAGES_DEFAUT, toujours=True, delai_min=30)
        self.assertEqual(L.marche_reglages(r, "navigateur"), (True, 30))
        self.assertEqual(L.marche_reglages(r, "navigateur-2"), (False, 30))
        self.assertEqual(L.marche_reglages(dict(r, tel_delai_min=20), "telephone-2"), (False, 20))


if __name__ == "__main__":
    unittest.main()
