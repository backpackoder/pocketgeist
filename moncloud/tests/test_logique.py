"""Tests de la logique pure de Mon cloud : mains, délais, jeton et session, appairage, filtre des conteneurs, et le
téléphone (variables d'installer.sh, binder dans le noyau, état de son conteneur, détection par detecter-telephone.sh)."""
import os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import logique as L  # noqa: E402


class Horloge:
    def __init__(self, t=1_000_000):
        self.t = t

    def __call__(self):
        return self.t


def appareils(h=None):
    notes = []
    a = L.Appareils({}, lambda app, qui, quoi, detail="": notes.append((qui, quoi, detail)), h or Horloge())
    return a, notes


class Mains(unittest.TestCase):
    def test_prendre_puis_un_autre_est_refuse(self):
        a, notes = appareils()
        self.assertEqual(a.prendre("navigateur", "Anne", "courses"), (True, ""))
        self.assertEqual(a.prendre("navigateur", "Bob"), (False, "occupe"))
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Anne")
        self.assertIn(("Anne", "main_prise", "courses"), notes)

    def test_demander_ceder(self):
        a, notes = appareils()
        a.prendre("navigateur", "Anne")
        self.assertEqual(a.demander("navigateur", "Bob", "réserver"), (True, "demandee"))
        self.assertFalse(a.repondre("navigateur", "Bob", True))   # seul celui qui a la main répond
        self.assertTrue(a.repondre("navigateur", "Anne", True))
        m = a.info("navigateur")["main"]
        self.assertEqual((m["qui"], m["tache"]), ("Bob", "réserver"))
        self.assertIn(("Anne", "main_cedee", "Bob"), notes)

    def test_demander_refuser(self):
        a, notes = appareils()
        a.prendre("navigateur", "Anne")
        a.demander("navigateur", "Bob")
        self.assertTrue(a.repondre("navigateur", "Anne", False))
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Anne")
        self.assertNotIn("demande", a.info("navigateur"))
        self.assertIn(("Anne", "demande_refusee", "Bob"), notes)

    def test_demander_quand_libre_prend(self):
        a, _ = appareils()
        self.assertEqual(a.demander("navigateur", "Bob"), (True, ""))
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Bob")

    def test_lacher_donne_a_celui_qui_attend(self):
        a, _ = appareils()
        a.prendre("navigateur", "Anne")
        a.demander("navigateur", "Bob")
        self.assertFalse(a.lacher("navigateur", "Bob"))   # on ne lâche pas la main d'un autre
        self.assertTrue(a.lacher("navigateur", "Anne"))
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Bob")

    def test_annuler_demande(self):
        a, _ = appareils()
        a.prendre("navigateur", "Anne")
        a.demander("navigateur", "Bob")
        self.assertFalse(a.annuler_demande("navigateur", "Anne"))
        self.assertTrue(a.annuler_demande("navigateur", "Bob"))
        self.assertNotIn("demande", a.info("navigateur"))

    def test_eteint_libere(self):
        a, notes = appareils()
        a.prendre("navigateur", "Anne")
        a.demander("navigateur", "Bob")
        a.eteint("navigateur")
        self.assertIsNone(a.info("navigateur")["main"])
        self.assertNotIn("demande", a.info("navigateur"))
        self.assertIn(("Anne", "main_liberee_eteint", ""), notes)

    def test_spectateurs_oublies(self):
        h = Horloge()
        a, _ = appareils(h)
        a.regarder("navigateur", "Anne")
        a.regarder("navigateur", "Bob")
        h.t += L.SPECTATEUR_VU + 1
        a.regarder("navigateur", "Bob")
        self.assertEqual(sorted(a.info("navigateur")["spectateurs"]), ["Bob"])


class MainsOubliees(unittest.TestCase):
    def test_page_quittee(self):
        h = Horloge()
        a, notes = appareils(h)
        a.prendre("navigateur", "Anne", page=True)
        a.partir("navigateur", "Anne")
        h.t += 59
        a.surveiller_mains()
        self.assertIsNotNone(a.info("navigateur")["main"])
        h.t += 2
        a.surveiller_mains()
        self.assertIsNone(a.info("navigateur")["main"])
        self.assertEqual(notes[-1][1], "main_liberee_page_quittee")

    def test_retour_sur_la_page_garde_la_main(self):
        h = Horloge()
        a, _ = appareils(h)
        a.prendre("navigateur", "Anne", page=True)
        a.partir("navigateur", "Anne")
        h.t += 30
        a.regarder("navigateur", "Anne")
        h.t += 45
        a.surveiller_mains()
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Anne")

    def test_page_fermee_sans_prevenir(self):
        h = Horloge()
        a, notes = appareils(h)
        a.prendre("navigateur", "Anne", page=True)
        h.t += L.PAGE_SILENCE + 1
        a.surveiller_mains()
        self.assertIsNone(a.info("navigateur")["main"])
        self.assertEqual(notes[-1][1], "main_liberee_page_fermee")

    def test_ia_silencieuse_selon_le_reglage(self):
        h = Horloge()
        a, notes = appareils(h)
        a.e["reglages"]["main_ia_min"] = 20
        a.prendre("navigateur", "IA")
        h.t += 19 * 60
        a.surveiller_mains()
        self.assertIsNotNone(a.info("navigateur")["main"])
        h.t += 61
        a.surveiller_mains()
        self.assertIsNone(a.info("navigateur")["main"])
        self.assertEqual(notes[-1][1:], ("main_liberee_inactivite", "20"))

    def test_demande_accordee_d_office(self):
        h = Horloge()
        a, notes = appareils(h)
        a.prendre("navigateur", "IA")
        a.demander("navigateur", "Anne", page=True)
        h.t += L.ABSENT_DEMANDE_IA + 1
        a.surveiller_mains()
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Anne")
        self.assertIn(("IA", "main_cedee_office", "Anne"), notes)


class Delais(unittest.TestCase):
    def etat(self, toujours=False, delai=60, usage=0, main=None):
        return {"reglages": dict(L.REGLAGES_DEFAUT, toujours=toujours, delai_min=delai),
                "appareils": {"navigateur": {"main": main, "dernier_usage": usage}}}

    def test_toujours_allume_rallume(self):
        self.assertEqual(L.decider(self.etat(True), "navigateur", "eteint", 0, 10_000), "allumer")
        self.assertIsNone(L.decider(self.etat(True), "navigateur", "allume", 0, 10_000))

    def test_eteint_apres_le_delai(self):
        e = self.etat(delai=30, usage=1000)
        self.assertIsNone(L.decider(e, "navigateur", "allume", 0, 1000 + 30 * 60 - 1))
        self.assertEqual(L.decider(e, "navigateur", "allume", 0, 1000 + 30 * 60 + 1), "eteindre")

    def test_main_prise_empeche_l_arret(self):
        e = self.etat(delai=30, usage=0, main={"qui": "Anne"})
        self.assertIsNone(L.decider(e, "navigateur", "allume", 0, 10**7))

    def test_usage_de_l_ia_compte(self):
        e = self.etat(delai=30, usage=0)
        self.assertIsNone(L.decider(e, "navigateur", "allume", 10**7 - 60, 10**7))

    def test_rien_si_eteint_ou_absent(self):
        self.assertIsNone(L.decider(self.etat(), "navigateur", "eteint", 0, 10**7))
        self.assertIsNone(L.decider(self.etat(True), "navigateur", "absent", 0, 10**7))

    def test_minutes_restantes(self):
        h = Horloge(10_000)
        a, _ = appareils(h)
        a.e["reglages"].update(toujours=False, delai_min=60)
        a.info("navigateur")["dernier_usage"] = 10_000 - 15 * 60
        self.assertEqual(a.eteint_dans_min("navigateur", "allume"), 45)
        self.assertIsNone(a.eteint_dans_min("navigateur", "eteint"))
        a.e["reglages"]["toujours"] = True
        self.assertIsNone(a.eteint_dans_min("navigateur", "allume"))

    def test_ancien_dernier_usage_repris(self):
        a = L.Appareils({"dernier_usage": 1234})   # état écrit par l'étape 1 : un seul dernier usage
        self.assertEqual(a.info("navigateur")["dernier_usage"], 1234)
        self.assertNotIn("dernier_usage", a.e)

    def test_reglages_bornes(self):
        r = dict(L.REGLAGES_DEFAUT)
        self.assertEqual(L.appliquer_reglages(r, {"delai_min": 4, "main_page_min": 0, "main_ia_min": True, "toujours": "oui"}), [])
        self.assertEqual(r, L.REGLAGES_DEFAUT)
        self.assertEqual(sorted(L.appliquer_reglages(r, {"delai_min": 120, "toujours": False})), ["delai_min", "toujours"])
        self.assertEqual((r["delai_min"], r["toujours"]), (120, False))


class DelaisTelephone(unittest.TestCase):
    """Le téléphone a ses propres réglages de marche ; regarder le navigateur ne l'empêche pas de s'éteindre."""

    def test_reglages_propres(self):
        h = Horloge(100_000)
        a, _ = appareils(h)
        self.assertEqual(L.marche_reglages(a.e["reglages"], "telephone"), (False, 60))   # à la demande par défaut
        self.assertEqual(L.marche_reglages(a.e["reglages"], "navigateur"), (True, 60))   # toujours allumé par défaut
        a.regarder("telephone", "Anne")
        h.t += 61 * 60
        a.regarder("navigateur", "Anne")   # on regarde le navigateur, plus le téléphone
        self.assertEqual(L.decider(a.e, "telephone", "allume", 0, h.t), "eteindre")
        self.assertIsNone(L.decider(a.e, "navigateur", "allume", 0, h.t))
        self.assertEqual(a.eteint_dans_min("telephone", "allume"), 0)

    def test_toujours_et_delai_du_telephone(self):
        r = dict(L.REGLAGES_DEFAUT)
        self.assertEqual(sorted(L.appliquer_reglages(r, {"tel_toujours": True, "tel_delai_min": 30})), ["tel_delai_min", "tel_toujours"])
        e = {"reglages": r, "appareils": {}}
        self.assertEqual(L.decider(e, "telephone", "eteint", 0, 10**7), "allumer")
        r["tel_toujours"] = False
        e["appareils"]["telephone"] = {"dernier_usage": 10**7 - 31 * 60}
        self.assertEqual(L.decider(e, "telephone", "allume", 0, 10**7), "eteindre")
        e["appareils"]["telephone"]["main"] = {"qui": "Anne"}
        self.assertIsNone(L.decider(e, "telephone", "allume", 0, 10**7))
        self.assertEqual(L.appliquer_reglages(r, {"tel_delai_min": 4, "tel_toujours": "oui"}), [])

    def test_mains_separees(self):
        a, _ = appareils()
        a.prendre("navigateur", "Anne")
        self.assertEqual(a.prendre("telephone", "Bob"), (True, ""))
        a.eteint("telephone")
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Anne")


class Telephone(unittest.TestCase):
    MISC = "260 binder\n261 hwbinder\n262 vndbinder\n272 binder4\n273 hwbinder4\n274 vndbinder4\n 58 memory_bandwidth\n"
    FS = "nodev\tsysfs\nnodev\tproc\n\text4\n"

    def test_variables_de_l_installateur(self):
        self.assertEqual(L.telephone_possible({"TELEPHONE": "oui", "TELEPHONE_RAISON": "binderfs"}), (True, "binderfs"))
        self.assertEqual(L.telephone_possible({"TELEPHONE": "non", "TELEPHONE_RAISON": "conteneur"}), (False, "conteneur"))
        self.assertEqual(L.telephone_possible({"TELEPHONE": "non", "TELEPHONE_RAISON": "<script>"}), (False, "pas_de_binder"))
        self.assertEqual(L.telephone_possible({}), (False, "inconnu"))             # kit d'avant l'étape 2
        self.assertEqual(L.telephone_possible({"TELEPHONE": "peut-etre"}), (False, "inconnu"))

    def test_suffixe(self):
        self.assertEqual(L.suffixe_binder("4"), "4")
        for v in ("", None, "0", "04", "100", "a", "4;rm", " "):
            self.assertEqual(L.suffixe_binder(v), "", v)

    def test_binder_present(self):
        self.assertTrue(L.binder_present(self.MISC, self.FS))
        self.assertTrue(L.binder_present(self.MISC, self.FS, "4"))
        self.assertFalse(L.binder_present(self.MISC, self.FS, "3"))                # jeu choisi absent
        self.assertFalse(L.binder_present("260 binder\n", self.FS))               # binder seul (Debian par défaut)
        self.assertTrue(L.binder_present("", self.FS + "nodev\tbinder\n"))        # binderfs
        self.assertFalse(L.binder_present("", self.FS + "nodev\tbinder\n", "4"))  # binderfs n'a pas de jeu numéroté
        self.assertFalse(L.binder_present("", ""))
        self.assertFalse(L.binder_present(None, None))

    def test_marche_du_conteneur(self):
        self.assertEqual(L.marche_telephone(None, True), "absent")
        self.assertEqual(L.marche_telephone({"State": "created"}, True), "eteint")
        self.assertEqual(L.marche_telephone({"State": "exited", "Status": "Exited (137)"}, True), "eteint")
        self.assertEqual(L.marche_telephone({"State": "running", "Status": "Up 5 seconds (health: starting)"}, True), "demarrage")
        self.assertEqual(L.marche_telephone({"State": "running", "Status": "Up 2 minutes (unhealthy)"}, True), "demarrage")
        self.assertEqual(L.marche_telephone({"State": "running", "Status": "Up 2 minutes (healthy)"}, False), "demarrage")
        self.assertEqual(L.marche_telephone({"State": "running", "Status": "Up 2 minutes (healthy)"}, True), "allume")


SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cloud", "detecter-telephone.sh")


class Detection(unittest.TestCase):
    """detecter-telephone.sh (lancé par installer.sh sur le serveur), avec un faux /proc, un faux /dev, un faux modprobe."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.proc, self.dev = os.path.join(self.d.name, "proc"), os.path.join(self.d.name, "dev")
        os.makedirs(self.proc)
        os.makedirs(self.dev)
        self.ecrire("proc/meminfo", "MemTotal:       16303428 kB\nMemFree: 1 kB\n")
        self.ecrire("proc/filesystems", "nodev\tsysfs\n\text4\n")
        self.modprobe = os.path.join(self.d.name, "modprobe")
        self.ecrire("modprobe", "#!/bin/sh\nexit 1\n")
        os.chmod(self.modprobe, 0o755)

    def tearDown(self):
        self.d.cleanup()

    def ecrire(self, chemin, texte):
        with open(os.path.join(self.d.name, chemin), "w") as f:
            f.write(texte)

    def devices(self, suffixe="", noms=("binder", "hwbinder", "vndbinder")):
        for n in noms:
            self.ecrire("dev/" + n + suffixe, "")

    def lancer(self, *args, uid="0", arch="x86_64", **env):
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PG_PROC": self.proc, "PG_DEV": self.dev,
             "PG_MODPROBE": self.modprobe, "PG_UID": uid, "PG_ARCH": arch,
             "PG_CONTENEUR": os.path.join(self.d.name, "pas-de-conteneur"), **env}
        return subprocess.run(["sh", SCRIPT, *args], env=e, capture_output=True, text=True, timeout=30).stdout.strip()

    def test_binder_deja_la(self):
        self.devices()
        self.assertEqual(self.lancer(uid="1000"), "oui binder")

    def test_binderfs(self):
        self.ecrire("proc/filesystems", "nodev\tsysfs\nnodev\tbinder\n")
        self.assertEqual(self.lancer(uid="1000"), "oui binderfs")

    def test_binder_incomplet(self):
        self.devices(noms=("binder",))
        self.assertEqual(self.lancer(), "non binder_incomplet")

    def test_sans_root(self):
        self.assertEqual(self.lancer(uid="1000"), "non sans_root")

    def test_module_charge(self):
        self.ecrire("modprobe", f"#!/bin/sh\n[ \"$2\" = devices=binder,hwbinder,vndbinder ] || exit 1\n"
                                f"for n in binder hwbinder vndbinder; do : > '{self.dev}'/$n; done\n")
        self.assertEqual(self.lancer(), "oui module_charge")

    def test_pas_de_binder(self):
        self.assertEqual(self.lancer(), "non pas_de_binder")

    def test_conteneur(self):
        os.makedirs(os.path.join(self.proc, "vz"))   # OpenVZ
        self.assertEqual(self.lancer(), "non conteneur")

    def test_jeu_choisi(self):
        self.devices()
        self.assertEqual(self.lancer("4"), "non binder_choisi_absent")
        self.devices("4")
        self.assertEqual(self.lancer("4"), "oui binder_choisi")

    def test_architecture_memoire_desactive(self):
        self.devices()
        self.assertEqual(self.lancer(arch="armv7l"), "non architecture")
        self.assertEqual(self.lancer(POCKETGEIST_TELEPHONE="non"), "non desactive")
        self.ecrire("proc/meminfo", "MemTotal:        2000000 kB\n")
        self.assertEqual(self.lancer(), "non memoire")

    def test_raisons_connues_de_la_page(self):
        """Chaque raison que le script peut écrire est connue de logique (et donc traduite par la page)."""
        with open(SCRIPT) as f:
            texte = f.read()
        import re
        vues = set(re.findall(r'echo "(?:oui|non) ([a-z_]+)"', texte))
        self.assertTrue(vues)
        self.assertLessEqual(vues, L.RAISONS_OUI | L.RAISONS_NON)


class JetonSession(unittest.TestCase):
    J = "a" * 64

    def test_jeton(self):
        self.assertTrue(L.jeton_ok("Bearer " + self.J, self.J))
        self.assertFalse(L.jeton_ok("Bearer " + self.J[:-1] + "b", self.J))
        self.assertFalse(L.jeton_ok(self.J, self.J))
        self.assertFalse(L.jeton_ok("Bearer ", ""))
        self.assertFalse(L.jeton_ok("", self.J))

    def test_session(self):
        s = L.nouvelle_session(self.J, 1000, 100)
        self.assertTrue(L.session_ok(s, self.J, 1050))
        self.assertFalse(L.session_ok(s, self.J, 1101))           # expirée
        self.assertFalse(L.session_ok(s, "b" * 64, 1050))         # autre jeton : toutes les sessions tombent
        exp = s.split(".")
        exp[1] = str(int(exp[1]) + 10**6)                         # expiration changée : signature fausse
        self.assertFalse(L.session_ok(".".join(exp), self.J, 1050))
        self.assertFalse(L.session_ok("n'importe quoi", self.J, 1050))
        self.assertFalse(L.session_ok(None, self.J, 1050))

    def test_origine(self):
        self.assertTrue(L.origine_ok(None, "100.1.2.3:8045"))
        self.assertTrue(L.origine_ok("http://100.1.2.3:8045", "100.1.2.3:8045"))
        self.assertFalse(L.origine_ok("https://mechant.example", "100.1.2.3:8045"))
        self.assertFalse(L.origine_ok("null", "100.1.2.3:8045"))

    def test_nom(self):
        self.assertIsNone(L.nom_valide("   "))
        self.assertEqual(L.nom_valide("  Anne \n B "), "Anne B")
        self.assertEqual(len(L.nom_valide("x" * 100)), 60)


class Appairage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.h = Horloge()
        self.p = L.Appairage(os.path.join(self.d.name, "code.json"), "secret", self.h)

    def tearDown(self):
        self.d.cleanup()

    def test_code_juste_une_fois(self):
        c = self.p.nouveau_code()
        self.assertRegex(c, r"^\d{6}$")
        with open(self.p.fichier) as f:
            self.assertNotIn(c, f.read())   # seulement l'empreinte est écrite
        self.assertEqual(self.p.essayer(c, "1.1.1.1"), "ok")
        self.assertEqual(self.p.essayer(c, "1.1.1.1"), "aucun")

    def test_code_expire(self):
        c = self.p.nouveau_code()
        self.h.t += 601
        self.assertEqual(self.p.essayer(c, "1.1.1.1"), "aucun")

    def test_nouveau_code_remplace(self):
        c1 = self.p.nouveau_code()
        c2 = self.p.nouveau_code()
        if c1 != c2:
            self.assertEqual(self.p.essayer(c1, "1.1.1.1"), "faux")
        self.assertEqual(self.p.essayer(c2, "1.1.1.1"), "ok")

    def test_cinq_essais_par_adresse(self):
        c = self.p.nouveau_code()
        faux = "000000" if c != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.p.essayer(faux, "1.1.1.1"), "faux")
        self.assertEqual(self.p.essayer(c, "1.1.1.1"), "limite")   # même le bon code est refusé
        self.assertEqual(self.p.essayer(c, "2.2.2.2"), "ok")       # une autre adresse n'est pas bloquée
        self.h.t += 601
        self.assertFalse(self.p.bloque("1.1.1.1"))                 # 10 minutes après, de nouveau permis

    def test_limite_globale(self):
        c = self.p.nouveau_code()
        faux = "000000" if c != "000000" else "111111"
        for i in range(20):
            self.p.essayer(faux, f"10.0.0.{i}")
        self.assertEqual(self.p.essayer(c, "10.0.1.1"), "limite")

    def test_formats_refuses(self):
        self.p.nouveau_code()
        for x in ("", None, "12345", "1234567", "abcdef"):
            self.assertIn(self.p.essayer(x, "3.3.3.3"), ("faux", "limite"))


class Conteneurs(unittest.TestCase):
    def c(self, **lab):
        return {"Labels": lab}

    def test_seulement_notre_kit(self):
        bon = {L.ETIQUETTE: "1", L.ETIQUETTE_PROJET: "pg", L.ETIQUETTE_SERVICE: "navigateur"}
        self.assertTrue(L.autorise(self.c(**bon), "pg"))
        self.assertTrue(L.autorise({"Config": {"Labels": bon}}, "pg"))            # forme de l'inspection
        self.assertFalse(L.autorise(self.c(**{**bon, L.ETIQUETTE: "0"}), "pg"))
        self.assertFalse(L.autorise(self.c(**{k: v for k, v in bon.items() if k != L.ETIQUETTE}), "pg"))
        self.assertFalse(L.autorise(self.c(**bon), "autre-projet"))
        self.assertFalse(L.autorise(self.c(**bon), None))
        self.assertFalse(L.autorise(self.c(**{**bon, L.ETIQUETTE_SERVICE: "moncloud"}), "pg"))
        for service in ("distant", "telephone", "ecran-telephone"):   # les services du téléphone en sont
            self.assertTrue(L.autorise(self.c(**{**bon, L.ETIQUETTE_SERVICE: service}), "pg"), service)
        self.assertFalse(L.autorise(self.c(**{**bon, L.ETIQUETTE_SERVICE: "telephone-virtuel"}), "pg"))
        self.assertFalse(L.autorise({"Labels": None}, "pg"))
        self.assertFalse(L.autorise({}, "pg"))


class Gestes(unittest.TestCase):
    @staticmethod
    def trame(b, opcode=1, fin=True, m=b"\x09\x08\x07\x06"):
        n = bytes([0x80 | len(b)]) if len(b) < 126 else bytes([0xFE]) + len(b).to_bytes(2, "big") if len(b) < 65536 else bytes([0xFF]) + len(b).to_bytes(8, "big")
        return bytes([(0x80 if fin else 0) | opcode]) + n + m + bytes(x ^ m[i % 4] for i, x in enumerate(b))

    def test_filtre(self):
        import gzip
        T = self.trame
        garde = [T(b"SETTINGS,{}"), T(b"START_VIDEO"), T(b"CLIENT_FRAME_ACK 12"), T(b"", 9), T(b"_gz,1"), T(b"\x05" + gzip.compress(b"SETTINGS,{}"), 2), T(b"\x03\xe8", 8)]
        retire = [T(b"kd,65"), T(b"m,1,2,0,0"), T(b"cw,YQ=="), T(b"cmd,ls"), T(b"REQUEST_CLIPBOARD"), T(b"\x01" + b"f" * 70000, 2), T(b"\x05" + gzip.compress(b"cw," + b"a" * 9000), 2),
                  T(b"cws,", 1, False) + T(b"kdsuite", 0)]
        flux = b"".join(x for paire in zip(garde, retire + [b""] * 9) for x in paire) + retire[-1]
        for pas in (1, 7, 5000, len(flux)):
            f = L.FiltreGestes("navigateur", lambda: False)
            self.assertEqual(b"".join(f.lire(flux[i:i + pas]) for i in range(0, len(flux), pas)), b"".join(garde), pas)
            f = L.FiltreGestes("navigateur", lambda: True)
            self.assertEqual(b"".join(f.lire(flux[i:i + pas]) for i in range(0, len(flux), pas)), flux, pas)

    def test_un_geste_coupe_en_morceaux_ne_passe_pas(self):
        import gzip, os as _os
        T, gz = self.trame, gzip.compress(b"cw," + b"a" * 90)
        for flux in (T(b"k", 1, False) + T(b"d,65", 0), T(b"", 1, False) + T(b"kd,65", 0), T(b"\x05" + gz[:40], 2, False) + T(gz[40:], 0),
                     T(b"\x05" + gzip.compress(b"cw," + _os.urandom(1 << 21)), 2)):
            self.assertEqual(L.FiltreGestes("navigateur", lambda: False).lire(flux), b"")
            self.assertEqual(L.FiltreGestes("navigateur", lambda: True).lire(flux), flux)

    def test_adresse_avec_cle(self):
        self.assertEqual(L.sans_cle("/ecran/~" + "a" * 16 + "/x?y=1", "/ecran"), ("/ecran/x?y=1", "a" * 16))
        self.assertEqual(L.sans_cle("/ecran/x", "/ecran"), ("/ecran/x", ""))
        self.assertEqual(L.sans_cle("/ecran/~court/x", "/ecran"), ("/ecran/~court/x", ""))

    def test_noms(self):
        t = [1000]
        a = L.Appareils({}, lambda *x: None, horloge=lambda: t[0])
        self.assertEqual([a.nom_pour("c1", "Android"), a.nom_pour("c2", "Android"), a.nom_pour("c1", "Android")], ["Android", "Android 2", "Android"])
        a.prendre("navigateur", "Android 2", page=True)
        self.assertEqual(a.nom_pour("c2", "Salon"), "Salon")
        self.assertEqual(a.info("navigateur")["main"]["qui"], "Salon", "la main suit le nouveau nom")
        self.assertTrue(a.peut_toucher("navigateur", "c2")); self.assertFalse(a.peut_toucher("navigateur", "c1"))
        t[0] += L.CLIENT_OUBLIE + 1
        self.assertEqual(a.nom_pour("c3", "Salon"), "Salon", "un nom oublié redevient libre")


if __name__ == "__main__":
    unittest.main()


class TestLiensDeConnexion(unittest.TestCase):
    def test_un_lien_sert_une_fois_et_expire(self):
        liens = {}
        c = L.nouveau_lien(liens, 1000.0, "/?vue=telephone")
        self.assertGreaterEqual(len(c), 32)
        self.assertEqual(L.utiliser_lien(liens, c, 1010.0), "/?vue=telephone")
        self.assertIsNone(L.utiliser_lien(liens, c, 1011.0), "déjà utilisé")
        c2 = L.nouveau_lien(liens, 1000.0)
        self.assertIsNone(L.utiliser_lien(liens, c2, 1000.0 + L.LIEN_DUREE + 1), "expiré")
        self.assertIsNone(L.utiliser_lien(liens, "faux", 1000.0))

    def test_suite_jamais_ailleurs(self):
        for s in ("https://evil.example", "//evil.example", "/ecran/../../x", "/\\\\evil", None, "/autre"):
            self.assertIn(L.suite_permise(s), L.SUITES_PERMISES, s)
        self.assertEqual(L.suite_permise("/ecran/"), "/ecran/")
        for s in ("/?vue=navigateur&seul=1&theme=systeme", "/?vue=telephone&seul=1", "/?vue=navigateur-2&seul=1&theme=clair"):
            self.assertEqual(L.suite_permise(s), s)
        self.assertEqual(L.suite_permise("/?vue=navigateur&seul=1&x=//evil"), "/")

    def test_pas_plus_de_cinq_liens(self):
        liens = {}
        for i in range(12):
            L.nouveau_lien(liens, 1000.0 + i)
        self.assertLessEqual(len(liens), L.LIENS_MAX)
