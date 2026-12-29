"""L'extension du navigateur ne se laisse pas contourner par ce qu'il y a dans un bouton (28/12/2026).

Demande Playwright pour Python et un Chromium (CHROMIUM=/chemin/vers/chrome) ; sauté sinon."""
import os
import re
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(RACINE))
try:
    from playwright.sync_api import sync_playwright

    from windows_mcp.pocketgeist import protections as pr
except ImportError as e:
    raise unittest.SkipTest(str(e)) from e

FOND = (RACINE / "windows_mcp/pocketgeist/extension_chrome/fond.js").read_text(encoding="utf-8")
PERMIS = {"envoi": False, "connexion": False, "mdp": False, "mots_envoi": pr.MOTS_SENSIBLES.pattern, "mots_connexion": pr.MOTS_CONNEXION.pattern}
PAGE = """<button id=payer aria-label="Payer"><span id=prix>12,00 €</span></button><div role=button id=env title=Envoyer><b id=fleche>➤</b></div>
<button id=lire type=button>Lire la suite</button><label for=ok id=lab>Mon accord</label><input type=submit id=ok value="Supprimer">
<div style="height:5000px"></div>"""


def fonction(nom):
    return re.search(r"^function " + nom + r"\(.*?^}", FOND, re.S | re.M)[0]


class Extension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.nav = cls.pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None, args=["--no-sandbox"])
        cls.addClassCleanup(cls.nav.close)

    def setUp(self):
        self.p = self.nav.new_page()
        self.addCleanup(self.p.close)

    def clic(self, sel):
        return self.p.evaluate("([d, p]) => {" + fonction("pgAgir") + ";return pgAgir(d, p)}", [{"action": "cliquer", "selecteur": sel}, PERMIS])

    def test_ce_qui_est_dans_un_bouton_sensible(self):
        self.p.set_content(PAGE)
        for sel in ("#prix", "#payer", "#fleche", "#env", "#ok", "#lab"):
            self.assertIn("ENVOI_PROTEGE", self.clic(sel).get("erreur", ""), sel)
        self.assertTrue(self.clic("#lire").get("ok"))

    def test_page_de_connexion(self):
        self.p.set_content("<form onsubmit='return false'><input type=password><button><i id=ic>→</i></button></form>")
        self.assertIn("CONNEXION_PROTEGEE", self.clic("#ic").get("erreur", ""))

    def test_mot_de_passe_affiche_en_clair(self):
        """« Voir le mot de passe » change le type du champ : l'IA ne le lit pas, n'y écrit pas et ne valide pas la connexion."""
        self.p.set_content("<form onsubmit='return false'><input id=x type=password value=Secret123><input id=mot_de_passe value=Autre456><button id=ok>OK</button></form>")
        lire = lambda: str(self.p.evaluate("(o) => {" + fonction("pgLire") + ";return pgLire(o)}", {}))
        lire()
        self.p.evaluate("document.querySelector('#x').type = 'text'")
        lu = lire()
        self.assertNotIn("Secret123", lu)
        self.assertNotIn("Autre456", lu)
        self.assertIn("'page_de_connexion': True", lu)
        self.assertIn("CONNEXION_PROTEGEE", self.clic("#ok").get("erreur", ""))
        r = self.p.evaluate("([d, p]) => {" + fonction("pgAgir") + ";return pgAgir(d, p)}", [{"action": "ecrire", "selecteur": "#x", "texte": "a"}, PERMIS])
        self.assertIn("MOT_DE_PASSE", r.get("erreur", ""))

    def test_haut_remonte_d_un_ecran(self):
        self.p.set_content(PAGE)
        aller = lambda v: self.p.evaluate("(d) => {" + fonction("pgDefiler") + ";pgDefiler(d);return scrollY}", {"vers": v})
        self.assertGreater(aller("fin"), 3000)
        self.assertGreater(aller("haut"), 2000)
        self.assertEqual(aller("debut"), 0)

    def test_pocketgeist_sous_tous_ses_noms(self):
        r = lambda a: self.p.evaluate("(a) => {" + fonction("interdite") + ";return interdite(a)}", a)
        for a in ("http://localhost.:8000/", "http://x.localhost:8000/", "http://127.0.0.2:8000/", "http://0.0.0.0:8000/", "http://[::1]:8000/",
                  "http://[::ffff:127.0.0.1]:8000/", "http://127.1:8000/"):
            self.assertTrue(r(a), a)
        for a in ("https://exemple.fr/", "http://localhost:3000/", "https://localhost.exemple.fr:8000/"):
            self.assertFalse(r(a), a)


if __name__ == "__main__":
    unittest.main()
