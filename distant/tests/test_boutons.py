"""Le navigateur du cloud ne laisse pas l'IA envoyer, payer ou se connecter par un chemin détourné.

Demande Playwright pour Python et un Chromium (CHROMIUM=/chemin/vers/chrome) ; sauté sinon.
Lancer : python -m unittest discover -s distant/tests
"""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("JETON", "essai-essai-essai-essai")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import serveur as S
    from playwright.sync_api import sync_playwright
except ImportError:
    S = None

PAGE = """<style>*{margin:0}body{font:16px sans-serif}.a{position:absolute}</style>
<form id=pay class=a style="left:0;top:0"><input id=nom><button id=payer style="width:160px;height:40px"><svg id=ico width=20 height=20><rect width=20 height=20 /></svg><span id=txt>Payer 12 €</span></button></form>
<form id=co class=a style="left:0;top:100px"><input id=mail><input id=mdp type=password><button id=conn><span id=conn2>Se connecter</span></button></form>
<form id=rech class=a style="left:0;top:200px" action=/search><input id=q name=q placeholder=Rechercher><button>OK</button></form>
<div id=msg class=a contenteditable=true role=textbox aria-label="Message" style="left:0;top:300px;width:200px;height:40px"></div>
<div id=env class=a role=button style="left:220px;top:300px">Envoyer</div>
<a id=lien class=a href="#x" style="left:0;top:400px">Horaires</a>
<iframe class=a style="left:400px;top:0;width:300px;height:100px;border:3px solid" srcdoc="<style>*{margin:0}</style><button id=p2 style='width:200px;height:50px'><b>Pay now</b></button>"></iframe>"""
LIBRE = {"connexion_ia": False, "envoi_ia": False, "mdp_ia": False}
PERMIS = {"connexion_ia": True, "envoi_ia": True, "mdp_ia": True}


@unittest.skipIf(S is None, "Playwright absent")
class Boutons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.nav = cls.pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None, args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls):
        cls.nav.close()
        cls.pw.stop()

    def setUp(self):
        self.p = self.nav.new_page(viewport={"width": 900, "height": 600})
        self.p.set_content(PAGE)
        self.p.wait_for_timeout(200)

    def tearDown(self):
        self.p.close()

    def refuse(self, f, debut):
        with self.assertRaises(S.Refus) as c:
            f()
        self.assertTrue(str(c.exception).startswith(debut), str(c.exception)[:60])

    def test_l_icone_et_le_texte_d_un_bouton_comptent_comme_le_bouton(self):
        for sel, debut in (("#payer", "ENVOI"), ("#ico", "ENVOI"), ("#txt", "ENVOI"), ("#env", "ENVOI"), ("#conn", "CONNEXION"), ("#conn2", "CONNEXION")):
            e = self.p.locator(sel).element_handle()
            self.refuse(lambda: S.verifier_bouton(e, LIBRE), debut)
            S.verifier_bouton(e, PERMIS)
        S.verifier_bouton(self.p.locator("#lien").element_handle(), LIBRE)

    def test_mot_de_passe_affiche_en_clair(self):
        """« Voir le mot de passe » : le champ devient du texte ; ni sa valeur, ni son image, ni la connexion ne s'ouvrent à l'IA."""
        self.p.set_content("<form><input id=u><input id=x type=password value=Secret123><input id=mot_de_passe value=Autre456><button id=ok>Suivant</button></form>")
        S.mot_de_passe(self.p.locator("#x").element_handle())
        self.p.evaluate("document.querySelector('#x').type = 'text'")
        lu = str(self.p.evaluate(S.LIRE, ""))
        self.assertNotIn("Secret123", lu)
        self.assertNotIn("Autre456", lu)
        self.assertTrue(S.mot_de_passe(self.p.locator("#x").element_handle()))
        self.assertFalse(S.mot_de_passe(self.p.locator("#u").element_handle()))
        self.refuse(lambda: S.verifier_bouton(self.p.locator("#ok").element_handle(), LIBRE), "CONNEXION")
        plein = S.capture(self.p)
        self.assertEqual("", self.p.evaluate("document.querySelector('#x').style.color"))
        self.p.evaluate("for (const i of document.querySelectorAll('input')) i.value = ''")
        self.assertEqual(plein, S.capture(self.p), "la capture montre le mot de passe")

    def test_coller_seulement_ce_que_l_ia_a_copie(self):
        S.S["copie_ia"] = False
        for t in ("Control+v", "Control+Shift+V", "Shift+Insert", "Meta+v"):
            self.refuse(lambda: S.verifier_presse_papiers(t, False), "PRESSE_PAPIERS")
            S.verifier_presse_papiers(t, True)   # un champ de mot de passe, avec le droit d'y écrire
        for t in ("v", "Shift+V", "Insert", "Control+a", "Control+c"):
            S.verifier_presse_papiers(t, False)
        S.S["copie_ia"] = True
        S.verifier_presse_papiers("Control+v", False)
        S.changer(pause="manuelle")   # la personne a repris la main : elle a pu copier autre chose
        self.refuse(lambda: S.verifier_presse_papiers("Control+v", False), "PRESSE_PAPIERS")
        S.changer(pause=None)

    def test_navigateur_du_telephone_meme_protection(self):
        js = Path(__file__).resolve().parents[2] / "app/src/main/assets/navigateur.js"
        if not js.exists():
            self.skipTest("sans l'appli Android")
        self.p.set_content("<form><input id=u value=moi><input id=x type=password value=Secret123><button id=ok>Suivant</button></form>")
        self.p.evaluate(js.read_text())
        self.p.evaluate("__pocketgeist.lire(); document.querySelector('#x').type = 'text'")
        lu = self.p.evaluate("__pocketgeist.lire()")
        self.assertNotIn("Secret123", str(lu))
        self.assertIn("moi", str(lu))
        self.assertTrue(lu["mot_de_passe"])
        self.assertTrue(self.p.evaluate("__pocketgeist.champ(2, '').passe"))
        self.assertTrue(self.p.evaluate("__pocketgeist.cible(3, '').connexion"))
        self.assertEqual(1, len(self.p.evaluate("__pocketgeist.secrets().zones")))
        # un composant du site (racine à part), sans formulaire
        self.p.set_content("<div id=h></div>")
        self.p.evaluate("document.querySelector('#h').attachShadow({mode:'open'}).innerHTML = '<input type=password value=Secret123><button>Entrer</button>'")
        self.p.evaluate(js.read_text())
        self.p.evaluate("__pocketgeist.lire()")
        self.assertTrue(self.p.evaluate("__pocketgeist.cible(2, '').connexion"))

    def test_bouton_a_cote_d_une_connexion(self):
        """Un menu « Log in » dans la page ne bloque que ses propres boutons ; au moindre doute, le bouton reste protégé."""
        js = Path(__file__).resolve().parents[2] / "app/src/main/assets/navigateur.js"
        co = "<input id=mail name=mail><input id=pw type=password>"
        cas = [  # page, #b est-il protégé ?
            (f"<form>{co}<button>Log In</button></form><div><input id=e name=pnr><button id=b>CONTINUE</button></div>", False),
            (f"<div>{co}<button type=button>Forgot password</button><button>Se connecter</button></div><div><input id=e name=pnr><button id=b>Continuer</button></div>", False),
            (f"<form>{co}<button>Log In</button></form><div><button id=b>Se connecter</button></div>", True),
            (f"<form>{co}</form><button id=b>Continue</button>", True),
            (f"<form>{co}<button>Show</button></form><button id=b>Continue</button>", True),
            (f"<div>{co}<button>Mot de passe oublié</button></div><button id=b>Valider</button>", True),
            (f"<div>{co}</div><div><input id=e name=otp><button id=b>Continue</button></div>", True),
            (f"<form>{co}<button id=b>Suivant</button></form>", True)]
        for page, protege in cas:
            self.p.set_content(page)
            e = self.p.locator("#b").element_handle()
            if protege:
                self.refuse(lambda: S.verifier_bouton(e, LIBRE), "CONNEXION")
            else:
                S.verifier_bouton(e, LIBRE)
                self.p.focus("#e")
                S.verifier_entree(self.p, LIBRE)
                self.p.focus("#mail")
                self.refuse(lambda: S.verifier_entree(self.p, LIBRE), "CONNEXION")
            if js.exists():
                self.p.goto("about:blank")
                self.p.set_content(page)
                self.p.evaluate(js.read_text())
                n = self.p.evaluate("__pocketgeist.lire().elements.length")
                self.assertEqual(protege, self.p.evaluate(f"__pocketgeist.cible({n}, '').connexion"), page)
                if not protege:
                    self.p.focus("#e")
                    self.assertFalse(self.p.evaluate("__pocketgeist.actif().page_connexion"), page)
                    self.p.focus("#mail")
                    self.assertTrue(self.p.evaluate("__pocketgeist.actif().page_connexion"), page)

    def test_cliquer_dans_un_cadre_integre(self):
        e = S.element_sous(self.p, 440, 20)
        self.assertEqual(e.evaluate("e => e.closest('button').id"), "p2")
        self.refuse(lambda: S.verifier_bouton(e, LIBRE), "ENVOI")

    def test_entree(self):
        def sur(sel, espace=False, r=LIBRE):
            self.p.focus(sel)
            return S.verifier_entree(self.p, r, espace)
        self.refuse(lambda: sur("#msg"), "ENVOI")      # un message
        self.refuse(lambda: sur("#nom"), "ENVOI")      # un formulaire de paiement
        self.refuse(lambda: sur("#mail"), "CONNEXION")
        self.refuse(lambda: sur("#payer"), "ENVOI")
        self.refuse(lambda: sur("#payer", espace=True), "ENVOI")
        sur("#q")                                      # une recherche
        sur("#msg", espace=True)                       # une espace dans un message
        sur("#msg", r=PERMIS)

    def test_entree_dans_un_cadre(self):
        self.p.frames[1].focus("#p2")
        self.refuse(lambda: S.verifier_entree(self.p, LIBRE), "ENVOI")


if __name__ == "__main__":
    unittest.main()
