"""Tests des protections du 01/12/2026 (relecture de sécurité) : boutons Envoyer, Payer, Supprimer, Publier, et lecture
du contenu des fichiers par Commande. Sans Windows : la fenêtre et le bouton sous le clic sont simulés."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import actions, protections as pr  # noqa: E402


class TestLibelles(unittest.TestCase):
    def test_boutons_sensibles(self):
        for t in ("Envoyer", "Send", "Enviar", "Payer", "Pay now", "Comprar", "Commander", "Place order", "Supprimer",
                  "Delete forever", "Borrar", "Publier.", "Post", "Transférer", "Confirmer le paiement", "Vider la corbeille",
                  # 01/12/2026 : le libellé COMMENCE par le mot (bouton avec un montant, un destinataire, un objet)
                  "Pay $12.00", "Payer 12,00 €", "Send message", "Envoyer le message", "Delete account",
                  "Supprimer le compte", "Place your order", "Order now", "Confirmer et payer", "Envoyer :", "send  \n message"):
            self.assertTrue(pr.libelle_sensible(t), t)

    def test_boutons_ordinaires(self):
        for t in ("", None, "Lire la suite", "Order history", "Envoi gratuit", "Paramètres", "Rechercher", "Payeur",
                  "PayPal", "Postuler", "Sender name"):
            self.assertFalse(pr.libelle_sensible(t), t)

    def test_un_mot_en_tete_suffit(self):
        # règle du préfixe (01/12/2026) : ces deux-là demandent maintenant l'accord ; c'est voulu (dans le doute, la
        # personne décide), même si le second ne fait que vider des filtres
        for t in ("Envoyer un message à Paul", "Supprimer les filtres de recherche avancée"):
            self.assertTrue(pr.libelle_sensible(t), t)

    def test_memes_mots_partout(self):
        # le téléphone, le PC et le navigateur du cloud (28/12/2026 : trois listes, qui ne disaient plus la même chose)
        import re
        racine = Path(__file__).resolve().parents[3]
        kt = (racine / "app/src/main/java/com/backpackoder/pocketgeist/pocketgeist/Regles.kt").read_text(encoding="utf-8")
        verbes = re.findall(r'"([^"]+)"', re.sub(r"//.*", "", kt.split("VERBES_SENSIBLES = listOf(")[1].split("val MOTS_SENSIBLES")[0]))
        nuage = (racine / "distant/serveur.py").read_text(encoding="utf-8").split("MOTS_SENSIBLES = re.compile(")[1].split(", re.I)")[0]
        nuage = re.compile("".join(re.findall(r'r"([^"]*)"', nuage)), re.I)
        self.assertGreater(len(verbes), 50)
        def formes(v):
            m = re.search(r"\(([^()]*)\)(\??)", v)
            if not m:
                return [re.sub(r"\[(.)[^\]]*\]", r"\1", v)]
            return [f for x in m[1].split("|") + ([""] if m[2] else []) for f in formes(v[:m.start()] + x + v[m.end():])]
        for t in (f for v in verbes for f in formes(v)):
            self.assertTrue(pr.libelle_sensible(t), "PC : " + t)
            self.assertTrue(nuage.match(t), "cloud : " + t)

    def test_motif_valable_en_javascript(self):
        # l'extension fait new RegExp(motif, "i") : pas de syntaxe propre à Python
        motif = pr.MOTS_SENSIBLES.pattern
        for interdit in ("(?P<", "(?i", "(?s", "(?x", "\\A", "\\Z", "(?#"):
            self.assertNotIn(interdit, motif)
        self.assertEqual(pr.MOTS_SENSIBLES.flags & ~(pr._re.IGNORECASE | pr._re.UNICODE), 0)


class TestClic(unittest.TestCase):
    def verifier(self, bouton, permis=False):
        with mock.patch.object(pr, "premier_plan", return_value=("chrome.exe", "page")), \
             mock.patch.object(pr, "appli_interdite", return_value=False), \
             mock.patch.object(pr, "_focus_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_champ_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_page_de_connexion", return_value=False), \
             mock.patch.object(pr, "_fenetre_sous", return_value=("", "")), \
             mock.patch.object(pr, "_points", return_value=[(10, 10)]), \
             mock.patch.object(pr, "_bouton_sensible", return_value=bouton), \
             mock.patch.object(pg, "autorise", side_effect=lambda cle: permis and cle == "envoi_ia"):
            pr.verifier("Click", {"loc": [10, 10]})

    def test_envoyer_sans_droit_refuse(self):
        with self.assertRaises(pg.Refus) as r:
            self.verifier("Envoyer")
        self.assertIn("ENVOI_PROTEGE", str(r.exception))
        self.assertIn("reglage=envoi_ia", str(r.exception))

    def test_envoyer_avec_droit_permis(self):
        self.verifier("Envoyer", permis=True)

    def test_bouton_ordinaire_permis(self):
        self.verifier(None)


class TestToutCeQuiClique(unittest.TestCase):
    """28/12/2026 : Type et MultiEdit cliquent d'abord à l'endroit visé, un glisser presse la souris à son départ."""

    def essayer(self, outil, args, chaine, page_de_connexion=False):
        import types
        parent = None
        for genre, nom in reversed(chaine):
            parent = types.SimpleNamespace(ControlTypeName=genre, Name=nom, GetParentControl=lambda p=parent: p)
        faux = types.ModuleType("windows_mcp.uia.controls"); faux.ControlFromPoint = lambda x, y: parent
        paquet = types.ModuleType("windows_mcp.uia"); paquet.controls = faux; paquet.__path__ = []
        with mock.patch.dict(sys.modules, {"windows_mcp.uia": paquet, "windows_mcp.uia.controls": faux}), \
             mock.patch.object(pr, "premier_plan", return_value=("chrome.exe", "page")), \
             mock.patch.object(pr, "appli_interdite", return_value=False), \
             mock.patch.object(pr, "_focus_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_champ_mot_de_passe", return_value=False), \
             mock.patch.object(pr, "_page_de_connexion", return_value=page_de_connexion), \
             mock.patch.object(pr, "_fenetre_sous", return_value=("", "")), \
             mock.patch.object(pr, "_noms_sous", return_value=[]), \
             mock.patch.object(pg, "autorise", side_effect=lambda cle: page_de_connexion and cle == "envoi_ia"):
            pr.verifier(outil, args)

    OUTILS = (("Type", {"loc": [10, 10], "text": "a"}), ("MultiEdit", {"locs": [[10, 10, "a"]]}),
              ("Move", {"loc": [12, 12], "from_loc": [10, 10], "drag": True}), ("Click", {"loc": [10, 10]}))

    def test_un_bouton_payer_ne_se_clique_par_aucun_outil(self):
        for outil, args in self.OUTILS:
            with self.subTest(outil), self.assertRaises(pg.Refus) as r:
                self.essayer(outil, args, [("TextControl", ""), ("ButtonControl", "Payer 12 €")])
            self.assertIn("ENVOI_PROTEGE", str(r.exception))

    def test_se_connecter_non_plus(self):
        for outil, args in self.OUTILS:
            with self.subTest(outil), self.assertRaises(pg.Refus) as r:
                self.essayer(outil, args, [("ButtonControl", "Se connecter")], page_de_connexion=True)
            self.assertIn("CONNEXION_PROTEGEE", str(r.exception))

    def test_un_champ_qui_commence_par_envoyer_reste_permis(self):
        self.essayer("Type", {"loc": [10, 10], "text": "a"}, [("EditControl", "Envoyer un message à Paul")])
        self.essayer("Click", {"loc": [10, 10]}, [("TextControl", "bonjour"), ("DocumentControl", "Supprimer un compte - Aide")])


class TestJetonEtRedirection(unittest.TestCase):
    def test_la_cle_ne_suit_pas_une_redirection(self):
        import threading
        import urllib.error
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from windows_mcp.pocketgeist import assistant, connecteur
        vus = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0)); self.do_GET()

            def do_GET(self):
                vus.append(self.path)
                if self.path.startswith("/ailleurs"):
                    self.send_response(200); self.end_headers(); self.wfile.write(b"{}"); return
                self.send_response(302); self.send_header("Location", "/ailleurs"); self.end_headers()
        s = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{s.server_port}"
        try:
            for f in (lambda: assistant._appel_service(base, "cle", "/v1/models"), lambda: connecteur._appel("/x", True),
                      lambda: assistant._serveur("/x", {}, 5)):
                with mock.patch.object(connecteur, "adresse", return_value=base), mock.patch.object(connecteur, "_identite", return_value={}), \
                     mock.patch.object(assistant, "_jeton_serveur", return_value="j"), mock.patch.dict(pg.R, {"assistant_serveur": base}), \
                     self.assertRaises(urllib.error.HTTPError):
                    f()
            self.assertNotIn("/ailleurs", vus)
        finally:
            s.shutdown(); s.server_close()


class TestLectureDeFichiers(unittest.TestCase):
    def test_lecture_de_contenu_reconnue(self):
        for c in ("Get-Content C:\\notes.txt", "gc a.txt", "type notes.txt", "cat a", "Select-String -Path a -Pattern b",
                  "[IO.File]::ReadAllText('a')", "Import-Csv a.csv", "certutil -encode a b", "${c:\\a.txt}"):
            self.assertTrue(actions.lit_fichier(c), c)

    def test_autres_commandes_non(self):
        for c in ("Get-ChildItem", "Get-Process", "Get-Date", "Test-Path C:\\a", "dir", "Get-Item a | Select Name, Length"):
            self.assertFalse(actions.lit_fichier(c), c)


if __name__ == "__main__":
    unittest.main()
