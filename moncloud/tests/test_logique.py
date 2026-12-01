"""Tests de la logique pure de Mon cloud : mains, délais, jeton et session, appairage, filtre des conteneurs."""
import os, sys, tempfile, unittest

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
                "appareils": {"navigateur": {"main": main}}, "dernier_usage": usage}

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
        a.e["dernier_usage"] = 10_000 - 15 * 60
        self.assertEqual(a.eteint_dans_min("allume"), 45)
        self.assertIsNone(a.eteint_dans_min("eteint"))
        a.e["reglages"]["toujours"] = True
        self.assertIsNone(a.eteint_dans_min("allume"))

    def test_reglages_bornes(self):
        r = dict(L.REGLAGES_DEFAUT)
        self.assertEqual(L.appliquer_reglages(r, {"delai_min": 4, "main_page_min": 0, "main_ia_min": True, "toujours": "oui"}), [])
        self.assertEqual(r, L.REGLAGES_DEFAUT)
        self.assertEqual(sorted(L.appliquer_reglages(r, {"delai_min": 120, "toujours": False})), ["delai_min", "toujours"])
        self.assertEqual((r["delai_min"], r["toujours"]), (120, False))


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
        self.assertFalse(L.autorise({"Labels": None}, "pg"))
        self.assertFalse(L.autorise({}, "pg"))


if __name__ == "__main__":
    unittest.main()
