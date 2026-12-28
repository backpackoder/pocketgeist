"""Mon cloud relié au PC (01/12/2026, étape 3) : appairage par code (appel HTTP simulé), réglages enregistrés, lien de
connexion de la fenêtre, adresses permises ; thèmes de la fenêtre."""

import io
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from windows_mcp import pocketgeist as pg
from windows_mcp.pocketgeist import distant, fenetre, moncloud, page


class Reponse:
    def __init__(self, statut: int, corps: dict):
        self.status, self._corps = statut, json.dumps(corps).encode()

    def read(self):
        return self._corps

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def erreur_http(code: int, corps: dict) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://x", code, "non", {}, io.BytesIO(json.dumps(corps).encode()))


class Base(unittest.TestCase):
    def setUp(self):
        dossier = Path(tempfile.mkdtemp())
        for nom, valeur in (("DOSSIER", dossier), ("FICHIER_REGLAGES", dossier / "reglages.json")):
            p = mock.patch.object(pg, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        avant = dict(pg.R)
        self.addCleanup(lambda: (pg.R.clear(), pg.R.update(avant)))
        pg.R.update(moncloud_adresse="", moncloud_nom="", distant_adresse="", distant_jeton="", langue="fr")
        p = mock.patch.object(pg.seance, "active", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(distant, "voir", "")
        p.start()
        self.addCleanup(p.stop)
        self.appels = []

    def serveur(self, *reponses):
        """Le faux serveur : chaque appel rend la réponse suivante (ou lève l'exception donnée)."""
        suite = list(reponses)

        def ouvrir(req, timeout=None):
            self.appels.append(req)
            r = suite.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        p = mock.patch.object(moncloud._ouvreur, "open", side_effect=ouvrir)
        p.start()
        self.addCleanup(p.stop)

    def lu_sur_disque(self) -> dict:
        return json.loads(pg.FICHIER_REGLAGES.read_text(encoding="utf-8"))


class TestAdresses(Base):
    def test_normaliser(self):
        n = moncloud.normaliser
        self.assertEqual(n("100.64.0.1:8045"), "http://100.64.0.1:8045")
        self.assertEqual(n("192.168.1.50:8045/"), "http://192.168.1.50:8045")
        self.assertEqual(n("moncloud.exemple.fr"), "https://moncloud.exemple.fr")
        self.assertEqual(n("https://moncloud.exemple.fr/"), "https://moncloud.exemple.fr")
        self.assertEqual(n("http://127.0.0.1:8045"), "http://127.0.0.1:8045")
        for refusee in ("http://exemple.fr", "ftp://100.64.0.1", "https://a b", "", "https://u:p@x.fr",
                        "https://x.fr/?a=1", "javascript:alert(1)", "http://8.8.8.8:8045"):
            self.assertEqual(n(refusee), "", refusee)

    def test_adresse_deduite_de_voir(self):
        """« Autre façon » (Distant et jeton à la main) : Mon cloud se déduit de VOIR, donné par Distant."""
        pg.R["distant_adresse"] = "http://100.64.0.1:8043"
        with mock.patch.object(distant, "voir", "http://100.64.0.1:8045/ecran"):
            self.assertEqual(moncloud.adresse(), "http://100.64.0.1:8045")
        with mock.patch.object(distant, "voir", "http://100.64.0.1:3000"):  # kit plus ancien, sans Mon cloud
            self.assertEqual(moncloud.adresse(), "")
            self.assertFalse(moncloud.relie())


class TestAppairage(Base):
    def test_appairer_enregistre_tout(self):
        self.serveur(Reponse(200, {"adresse": "http://10.0.0.5:8045", "distant": "http://100.64.0.1:8043",
                                   "jeton": "j" * 64, "nom": "NAS"}))
        r = moncloud.appairer(" 100.64.0.1:8045/ ", "123 456")
        self.assertEqual(r, {"ok": True})
        req = self.appels[0]
        self.assertEqual(req.full_url, "http://100.64.0.1:8045/appairer")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(json.loads(req.data), {"code": "123456"})
        entetes = {k.lower() for k in req.header_items() for k in [k[0]]}
        self.assertNotIn("authorization", entetes)  # le code seul : aucun jeton n'est encore connu
        self.assertNotIn("origin", entetes)
        attendu = {"moncloud_adresse": "http://100.64.0.1:8045", "moncloud_nom": "NAS",
                   "distant_adresse": "http://100.64.0.1:8043", "distant_jeton": "j" * 64}
        disque = self.lu_sur_disque()
        for k, v in attendu.items():
            self.assertEqual(pg.R[k], v, k)  # l'adresse tapée (qui a répondu) est gardée pour Mon cloud
            self.assertEqual(disque[k], v, k)

    def test_codes_d_erreur(self):
        for code, corps, mot in ((401, {"erreur": "code_faux"}, "Code faux"), (401, {"erreur": "pas_de_code"}, "Aucun code"),
                                 (429, {"erreur": "trop_d_essais"}, "Trop d'essais"), (403, {"erreur": "origine"}, "403")):
            self.serveur(erreur_http(code, corps))
            r = moncloud.appairer("100.64.0.1:8045", "123456")
            self.assertIn(mot, r.get("erreur", ""), code)
        self.assertEqual(pg.R["distant_jeton"], "")
        self.assertFalse(pg.FICHIER_REGLAGES.exists())

    def test_injoignable(self):
        self.serveur(urllib.error.URLError("refusé"))
        self.assertIn("ne répond pas", moncloud.appairer("100.64.0.1:8045", "123456")["erreur"])

    def test_pas_d_appel_si_adresse_ou_code_refuses(self):
        self.serveur()
        self.assertIn("erreur", moncloud.appairer("http://exemple.fr", "123456"))
        self.assertIn("erreur", moncloud.appairer("100.64.0.1:8045", "12345"))
        self.assertIn("erreur", moncloud.appairer("100.64.0.1:8045", "abcdef"))
        self.assertEqual(self.appels, [])

    def test_reponse_sans_jeton(self):
        self.serveur(Reponse(200, {"adresse": "x", "distant": "http://100.64.0.1:8043", "jeton": "court"}))
        self.assertIn("erreur", moncloud.appairer("100.64.0.1:8045", "123456"))
        self.assertEqual(pg.R["distant_adresse"], "")

    def test_sans_adresse_de_distant(self):
        """Relié, mais l'IA ne pourra pas s'en servir : on le dit ; l'adresse d'un autre cloud ne reçoit pas la nouvelle clé."""
        pg.R["distant_adresse"] = "http://100.64.0.9:8043"
        self.serveur(Reponse(200, {"distant": "", "jeton": "j" * 64, "nom": ""}))
        r = moncloud.appairer("100.64.0.1:8045", "123456")
        self.assertTrue(r["ok"])
        self.assertIn("avertissement", r)
        self.assertEqual(pg.R["distant_adresse"], "")
        pg.R["distant_adresse"] = "http://100.64.0.1:8043"   # le même serveur : gardée
        self.serveur(Reponse(200, {"distant": "", "jeton": "j" * 64, "nom": ""}))
        moncloud.appairer("100.64.0.1:8045", "123456")
        self.assertEqual(pg.R["distant_adresse"], "http://100.64.0.1:8043")

    def test_pendant_une_seance_sans_geste(self):
        self.serveur()
        with mock.patch.object(pg.seance, "active", return_value=True), \
                mock.patch.object(pg.seance, "geste_recent", return_value=False):
            for r in (moncloud.appairer("100.64.0.1:8045", "123456"), moncloud.oublier(),
                      moncloud.regler_a_la_main("100.64.0.1:8043", "j" * 64)):
                self.assertIn("erreur", r)
        self.assertEqual(self.appels, [])

    def test_a_la_main_et_oublier(self):
        pg.R.update(moncloud_adresse="http://100.64.0.1:8045", moncloud_nom="NAS")
        self.assertIn("erreur", moncloud.regler_a_la_main("100.64.0.1:8043", ""))  # pas encore de jeton
        self.assertEqual(moncloud.regler_a_la_main("100.64.0.1:8043", "j" * 64), {"ok": True})
        self.assertEqual((pg.R["distant_adresse"], pg.R["distant_jeton"], pg.R["moncloud_adresse"]),
                         ("http://100.64.0.1:8043", "j" * 64, ""))
        self.assertEqual(moncloud.regler_a_la_main("100.64.0.1:8044", ""), {"ok": True})  # jeton vide : gardé
        self.assertEqual(pg.R["distant_jeton"], "j" * 64)
        self.assertIn("erreur", moncloud.regler_a_la_main("https://autre.exemple", ""))  # l'ancien jeton n'y part pas
        self.assertEqual(pg.R["distant_adresse"], "http://100.64.0.1:8044")
        moncloud.oublier()
        disque = self.lu_sur_disque()
        for k in ("moncloud_adresse", "moncloud_nom", "distant_adresse", "distant_jeton"):
            self.assertEqual(disque[k], "", k)

    def test_commande_de_la_page(self):
        self.serveur(Reponse(200, {"distant": "http://100.64.0.1:8043", "jeton": "j" * 64, "nom": "NAS"}))
        self.assertEqual(moncloud.commande({"quoi": "appairer", "adresse": "100.64.0.1:8045", "code": "123456"}), {"ok": True})
        self.assertEqual(moncloud.commande({"quoi": "?"}), {"erreur": "inconnu"})


class TestFenetreMonCloud(Base):
    def setUp(self):
        super().setUp()
        pg.R.update(moncloud_adresse="http://100.64.0.1:8045", distant_adresse="http://100.64.0.1:8043", distant_jeton="j" * 64)

    def test_lien_de_connexion(self):
        self.serveur(Reponse(200, {"lien": "/connexion?c=abc", "expire_s": 60}))
        self.assertEqual(moncloud.lien_connexion(), "http://100.64.0.1:8045/connexion?c=abc")
        req = self.appels[0]
        self.assertEqual(req.full_url, "http://100.64.0.1:8045/api/lien-connexion")
        self.assertEqual(req.get_header("Authorization"), "Bearer " + "j" * 64)
        self.assertEqual(json.loads(req.data), {"suite": "/?vue=navigateur&theme=systeme"})

    def test_lien_absent_ou_douteux(self):
        """Un serveur sans ce lien (404) ou un lien vers ailleurs : la page de Mon cloud elle-même."""
        for r in (erreur_http(404, {"erreur": "introuvable"}), Reponse(200, {"lien": "//ailleurs.fr/x"}),
                  Reponse(200, {"lien": "https://ailleurs.fr/connexion?c=1"}), urllib.error.URLError("x")):
            self.serveur(r)
            self.assertEqual(moncloud.lien_connexion(), "http://100.64.0.1:8045/?vue=navigateur&theme=systeme")

    def test_redirection_jamais_suivie(self):
        """Une redirection emporterait le jeton vers une autre adresse."""
        from windows_mcp.pocketgeist.reseau import SansRedirection
        h = SansRedirection()
        self.assertIsNone(h.redirect_request(mock.Mock(), None, 302, "x", {}, "https://ailleurs.fr/"))

    def test_un_nom_dans_un_bouton_reste_du_texte(self):
        """Un nom avec une apostrophe (modèle, programme, appareil) devenait du code dans onclick (28/12/2026)."""
        import re
        from windows_mcp.pocketgeist import page
        for attribut in re.findall(r'on(?:click|change|input)="[^"]*"', page.PAGE):
            self.assertNotIn("'${esc(", attribut)

    def test_etat_du_serveur(self):
        self.serveur(Reponse(200, {"nom": "NAS", "navigateur": {"etat": "allume", "main": {"qui": "Claude"}},
                                   "telephone": {"disponible": False, "raison": "binder"}}), erreur_http(401, {}))
        e = moncloud.etat_serveur()
        self.assertEqual(e["navigateur"], {"etat": "allume", "main": "Claude", "disponible": True})
        self.assertFalse(e["telephone"]["disponible"])
        self.assertEqual(moncloud.etat_serveur(), {"erreur": "jeton"})

    def test_ecran_ouvre_mon_cloud(self):
        """La bulle et l'accueil ouvrent « ecran » : Mon cloud relié, c'est sa fenêtre à lui."""
        with mock.patch.object(moncloud, "ouvrir_fenetre") as o, mock.patch.object(fenetre, "_edge") as edge:
            fenetre.ouvrir("ecran")
            for _ in range(100):  # ouverte à côté, dans un fil
                if o.called:
                    break
                time.sleep(0.01)
        o.assert_called_once()
        edge.assert_not_called()

    def test_reglages_de_la_page(self):
        """La page change le thème, jamais l'adresse de Mon cloud ; le jeton n'est pas renvoyé à la page."""
        fenetre.regler({"theme": "clair", "moncloud_adresse": "http://ailleurs", "moncloud_nom": "x"})
        self.assertEqual(pg.R["theme"], "clair")
        self.assertEqual(pg.R["moncloud_adresse"], "http://100.64.0.1:8045")
        self.assertIn("theme", fenetre.REGLAGES_PERMIS)
        self.assertNotIn("moncloud_adresse", fenetre.REGLAGES_PERMIS)
        r = moncloud.resume()
        self.assertNotIn("j" * 64, json.dumps(r))
        source = Path(fenetre.__file__).read_text(encoding="utf-8")
        self.assertIn('k != "distant_jeton"', source)


class TestThemes(unittest.TestCase):
    def test_chaque_theme_a_toutes_les_couleurs(self):
        cles = set(page.THEMES["sombre"])
        for nom, t in page.THEMES.items():
            self.assertEqual(set(t), cles, nom)
        self.assertTrue({"bouton", "sur-bouton", "danger", "fond", "texte"} <= cles)

    def test_classes_dans_la_page(self):
        self.assertNotIn("/*THEMES*/", page.PAGE)
        for nom in ("clair", "sombre", "systeme"):
            self.assertIn(f"html.theme-{nom}", page.PAGE)
        self.assertIn("prefers-color-scheme: light", page.PAGE)
        self.assertEqual(pg.DEFAUTS["theme"], "systeme")
        for v in ("'systeme'", "'clair'", "'sombre'"):
            self.assertIn(v, page.PAGE)

    def test_texte_des_boutons(self):
        """Le texte des boutons suit le thème (sur-bouton), jamais un blanc écrit en dur."""
        style = page.PAGE[page.PAGE.index("button.b{"):]
        style = style[:style.index("}")]
        self.assertIn("color:var(--sur-bouton)", style)


if __name__ == "__main__":
    unittest.main()
