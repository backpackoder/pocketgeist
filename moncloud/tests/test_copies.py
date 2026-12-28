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


class EnvDistant(unittest.TestCase):
    def test_ecran_et_nom_propres(self):
        env = ["JETON=x", "VOIR=https://cloud.exemple/ecran", "NOM=NAS", "AUTRE=1"]
        d = dict(e.split("=", 1) for e in CP.env_distant(env, "navigateur-2", "Travail"))
        self.assertEqual(d["VOIR"], "https://cloud.exemple/ecran-navigateur-2")
        self.assertEqual(d["NOM"], "NAS · Travail")
        self.assertEqual((d["JETON"], d["AUTRE"]), ("x", "1"))

    def test_sans_nom_ni_ecran(self):
        d = dict(e.split("=", 1) for e in CP.env_distant(["VOIR=https://ailleurs/bureau"], "navigateur-3", ""))
        self.assertEqual(d["VOIR"], "https://ailleurs/bureau")   # une adresse d'écran inconnue n'est pas devinée
        self.assertEqual(d["NOM"], "Cloud · navigateur-3")

    def test_corps_reprend_env(self):
        corps = CP.corps_creation({"Config": {"Image": "i", "Env": ["A=1"]}, "HostConfig": {}}, "p", "distant-navigateur-2", {},
                                  mode_reseau="container:abc", env=["A=2"])
        self.assertEqual(corps["Env"], ["A=2"])



class DockerFactice:
    """Un Docker simulé : retient les appels, répond comme le vrai pour ce dont Copies a besoin."""
    def __init__(self, base, distant):
        self.appels, self.base, self.distant = [], base, distant
    def trouver_projet(self): return "kit"
    def conteneurs(self):
        return {"navigateur": {"Id": "id-nav"}, "distant": {"Id": "id-dist"}}
    def requete(self, methode, chemin, corps=None, delai=60):
        self.appels.append((methode, chemin.split("?")[0], corps))
        if chemin == "/containers/id-nav/json": return 200, self.base
        if chemin == "/containers/id-dist/json": return 200, self.distant
        if chemin.startswith("/containers/") and chemin.endswith("/json"): return 200, {"Config": {"Image": "moncloud:1"}}
        if chemin == "/volumes/create": return 201, {}
        if chemin.startswith("/containers/create"): return 201, {"Id": "c%d" % len(self.appels)}
        if chemin.endswith("/wait"): return 200, {"StatusCode": 0}
        return 204, None


class TestAjouter(unittest.TestCase):
    def distant(self):
        e = dict(BASE["Config"]["Labels"], **{"com.docker.compose.service": "distant"})
        return {"Config": {"Image": "distant", "Labels": e}, "HostConfig": {"Binds": ["/srv/kit/donnees:/donnees:rw"], "NetworkMode": "container:id-nav"},
                "Mounts": [{"Type": "bind", "Source": "/srv/kit/donnees", "Destination": "/donnees"}]}

    def test_copie_d_un_navigateur(self):
        d = DockerFactice(BASE, self.distant()); etat = {}
        app = CP.Copies(d, etat, lambda *a: None).ajouter("navigateur", "copie", "Pro", False, base_allumee=False)
        self.assertEqual(app, "navigateur-2")
        creations = [c for m, ch, c in d.appels if ch == "/containers/create"]
        aide = creations[0]
        self.assertEqual(aide["HostConfig"]["Binds"], ["kit_profil:/de:ro", "kit_navigateur-2:/vers"], "le profil principal recopié")
        self.assertIn("Singleton", aide["Cmd"][-1], "les verrous du profil sont effacés")
        self.assertTrue(any(m == "DELETE" and ch.startswith("/containers/c") for m, ch, _ in d.appels), "le conteneur de copie est retiré")
        self.assertIn("rm -f /session/.pocketgeist/largeur", creations[1]["Cmd"][-1], "une copie n'emporte pas le format du principal")
        self.assertEqual(creations[2]["Labels"]["com.docker.compose.service"], "navigateur-2")
        self.assertEqual(creations[3]["Labels"]["com.docker.compose.service"], "distant-navigateur-2")
        self.assertTrue(creations[3]["HostConfig"]["NetworkMode"].startswith("container:"))
        self.assertEqual(etat["extras"][0]["nom"], "Pro")

    def test_session_au_format_telephone(self):
        base = dict(BASE, Config=dict(BASE["Config"], Env=["SELKIES_MANUAL_WIDTH=1280", "BRAVE_CLI=--a --b='c d'"]))
        d = DockerFactice(base, self.distant())
        CP.Copies(d, {}, lambda *a: None).ajouter("navigateur", "vierge", "", False, False, "telephone")
        creations = [c for m, ch, c in d.appels if ch == "/containers/create"]
        self.assertEqual(creations[0]["HostConfig"]["Binds"], ["kit_navigateur-2:/session"])
        self.assertIn("printf %s 824 > /session/.pocketgeist/largeur", creations[0]["Cmd"][-1])
        self.assertIn("--force-device-scale-factor=1.6", creations[0]["Cmd"][-1])
        self.assertIn("FILE__SELKIES_MANUAL_WIDTH=/config/.pocketgeist/largeur", creations[1]["Env"])
        self.assertIn("SELKIES_MANUAL_WIDTH=1280", creations[1]["Env"], "sans fichier, l'ordinateur")

    def test_changer_de_format(self):
        d = DockerFactice(BASE, self.distant())
        c = CP.Copies(d, {}, lambda *a: None)
        with self.assertRaisesRegex(RuntimeError, "format_ancien_kit"):
            c.regler_format("navigateur", "telephone")
        d.base = dict(BASE, Config=dict(BASE["Config"], Env=CP.env_format(["BRAVE_CLI=--x"])))
        c.regler_format("navigateur", "telephone")
        self.assertIn("'--x --force-device-scale-factor=1.6'", [x for m, ch, x in d.appels if ch == "/containers/create"][-1]["Cmd"][-1])
        with self.assertRaises(ValueError):
            c.regler_format("navigateur", "tablette")

    def test_refus(self):
        d = DockerFactice(BASE, self.distant())
        c = CP.Copies(d, {}, lambda *a: None)
        with self.assertRaisesRegex(RuntimeError, "base_allumee"):
            c.ajouter("navigateur", "copie", "", False, base_allumee=True)
        with self.assertRaisesRegex(RuntimeError, "telephone_unique"):
            c.ajouter("telephone", "vierge", "", False, base_allumee=False)
        self.assertEqual(d.appels, [], "rien n'est créé quand c'est refusé")

    def test_une_copie_ratee_est_une_erreur(self):
        """La commande est lancée pour de vrai (sh) : une copie qui échoue le dit, des verrous absents ou présents non."""
        import subprocess, tempfile
        d = DockerFactice(BASE, self.distant())
        CP.Copies(d, {}, lambda *a: None).ajouter("navigateur", "copie", "", False, base_allumee=False)
        cmd = next(c for m, ch, c in d.appels if ch == "/containers/create")["Cmd"][-1]
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(t + "/de"); os.makedirs(t + "/vers"); open(t + "/de/a", "w").close(); open(t + "/de/SingletonLock", "w").close()
            sh = lambda de: subprocess.run(["sh", "-c", cmd.replace("/de/", de + "/").replace("/vers", t + "/vers")], capture_output=True).returncode
            self.assertEqual(sh(t + "/de"), 0)
            self.assertEqual(os.listdir(t + "/vers"), ["a"])
            self.assertNotEqual(sh(t + "/absent"), 0)

    def test_une_session_vierge_part_d_un_volume_neuf(self):
        d = DockerFactice(BASE, self.distant())
        CP.Copies(d, {}, lambda *a: None).ajouter("navigateur", "vierge", "", False, base_allumee=False)
        chemins = [(m, ch) for m, ch, _ in d.appels]
        self.assertLess(chemins.index(("DELETE", "/volumes/kit_navigateur-2")), chemins.index(("POST", "/volumes/create")))

    def test_un_effacement_refuse_n_est_pas_annonce_reussi(self):
        d = DockerFactice(BASE, self.distant()); orig = d.requete
        d.requete = lambda m, ch, corps=None, delai=60: (409, {}) if (m, ch) == ("DELETE", "/volumes/kit_navigateur-2") else orig(m, ch, corps, delai)
        etat = {"extras": [{"id": "navigateur-2", "genre": "navigateur", "donnees": "kit_navigateur-2"}]}
        with self.assertRaises(RuntimeError):
            CP.Copies(d, etat, lambda *a: None).supprimer("navigateur-2")
        self.assertEqual(len(etat["extras"]), 1, "la session reste dans la liste : on peut réessayer")

    def test_echec_annule_tout(self):
        d = DockerFactice(BASE, self.distant())
        orig = d.requete
        def requete(m, ch, corps=None, delai=60):
            if ch.startswith("/containers/create") and corps and corps.get("Labels", {}).get("com.docker.compose.service") == "distant-navigateur-2":
                d.appels.append((m, ch, corps)); return 400, {"message": "non"}
            return orig(m, ch, corps, delai)
        d.requete = requete
        etat = {}
        with self.assertRaises(RuntimeError):
            CP.Copies(d, etat, lambda *a: None).ajouter("navigateur", "vierge", "", False, base_allumee=False)
        self.assertIn(("DELETE", "/volumes/kit_navigateur-2", None), d.appels)
        self.assertTrue(any(m == "DELETE" and ch.startswith("/containers/c") for m, ch, _ in d.appels))
        self.assertEqual(etat["extras"], [])


if __name__ == "__main__":
    unittest.main()
