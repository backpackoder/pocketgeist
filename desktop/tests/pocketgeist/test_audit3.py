"""Troisième audit (28/12/2026) : ce qui pouvait échapper à la personne, sans Windows."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from PIL import Image  # noqa: E402

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import notifications as n  # noqa: E402
from windows_mcp.pocketgeist import partage as P  # noqa: E402

APOSTROPHES = "'\u2018\u2019\u201a\u201b"


def attendre(cond, s=4.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.01)
    return cond()


def seance() -> pg.Seance:
    s = pg.Seance()
    s._accord, s.pilote, s._derniere = True, "ia", time.monotonic()
    return s


class TestPowerShell(unittest.TestCase):
    def test_aucune_apostrophe_ne_ferme_la_chaine(self):
        """PowerShell ferme une chaîne sur les cinq apostrophes : chacune doit être doublée."""
        for q in APOSTROPHES:
            for f in (n.ps_quote, n.ps_quote_for_xml):
                dedans = f(f"a{q}; calc; {q}b")[1:-1]
                self.assertEqual(re.sub(f"([{APOSTROPHES}])\\1", "", dedans).strip(APOSTROPHES[0]).count(q), 0, repr(q))

    def test_les_deux_copies_disent_pareil(self):
        source = (Path(P.__file__).parents[1] / "powershell" / "utils.py").read_text(encoding="utf-8")
        espace = {"re": re}
        exec(source[source.index("_PS_QUOTES ="):source.index("def ps_quote_for_xml")], espace)
        for t in ("l’agenda", "'droit'", "‘ ’ ‚ ‛", ""):
            self.assertEqual(espace["ps_quote"](t), n.ps_quote(t))


class TestCommande(unittest.TestCase):
    def setUp(self):
        from windows_mcp.pocketgeist import fenetre, extension

        for cible, nom in ((fenetre, "ouvrir"), (extension, "montrer_page_de_travail")):
            p = mock.patch.object(cible, nom)
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def essayer(s, c):
        try:
            return s.autoriser_commande(c)
        except pg.Refus as e:
            return str(e)

    def lancer(self, s, c="Remove-Item x"):
        r = {}
        f = threading.Thread(target=lambda: r.update(v=self.essayer(s, c)), daemon=True)
        f.start()
        self.assertTrue(attendre(lambda: s.pause == "a_toi"))
        s.commande_montree(s.commande_id)
        s.commande_vue_a -= 5   # affichée depuis assez longtemps
        return f, r

    def test_a_toi_ne_remplace_pas_une_commande_qui_attend(self):
        s = seance()
        f, r = self.lancer(s)
        texte = s.a_toi_texte
        def outil():
            jeton = pg.ECHEANCE.set(time.monotonic() + 1.0)
            try:
                s.avant_outil("AToi", session="ia")
                s.a_toi("clique sur ▶ pour continuer")
            except pg.Refus:
                pass
            finally:
                pg.ECHEANCE.reset(jeton)
        g = threading.Thread(target=outil, daemon=True)
        g.start()
        time.sleep(0.6)
        self.assertEqual(s.a_toi_texte, texte, "la bulle montre toujours la commande")
        s.arreter()
        f.join(20), g.join(3)

    def test_une_pause_finie_sans_lecture_ne_lance_rien(self):
        s = seance()
        f, r = self.lancer(s)
        s.pause = None   # la pause disparaît sans ▶
        f.join(20)
        self.assertTrue(str(r["v"]).startswith("REFUSED"), r)

    def test_un_vrai_play_lance(self):
        s = seance()
        f, r = self.lancer(s)
        s.reprendre()
        f.join(20)
        self.assertIsNone(r["v"])

    def test_play_pendant_le_rappel_compte_une_seule_fois(self):
        s = seance()
        with mock.patch.object(pg, "ATTENTE_OUTIL", 0.4):
            f, r = self.lancer(s)
            f.join(20)
        self.assertTrue(r["v"].startswith("PAUSE"), r)
        s.reprendre()
        self.assertIsNone(s.autoriser_commande("Remove-Item x"))
        with mock.patch.object(pg, "ATTENTE_OUTIL", 0.4):
            self.assertTrue(s.autoriser_commande("Remove-Item x").startswith("PAUSE"), "pas une deuxième fois")


class TestAccord(unittest.TestCase):
    def test_stop_annule_un_oui_pas_encore_pris(self):
        s = pg.Seance()
        s.pilote, s.demande = "ia", True
        s.accepter()
        s.arreter()
        with self.assertRaises(pg.Refus):
            s.avant_outil("Click", session="ia")
        self.assertFalse(s._accord)

    def test_deux_autorisations_ne_se_melangent_pas(self):
        s = seance()
        r = {}
        f = threading.Thread(target=lambda: r.update(a=s.demander_droit("mdp_ia")), daemon=True)
        f.start()
        self.assertTrue(attendre(lambda: s.demande_droit))
        self.assertTrue(s.demander_droit("envoi_ia").startswith("PAUSE"))
        self.assertEqual(s.demande_droit["cle"], "mdp_ia")
        s.repondre_droit("non")
        f.join(20)
        self.assertTrue(r["a"].startswith("REFUSED"))
        self.assertIsNone(s.demande_droit)


class TestReglages(unittest.TestCase):
    def test_fichier_illisible_un_instant_ne_perd_rien(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "r.json"
            with mock.patch.object(pg, "FICHIER_REGLAGES", f), mock.patch.object(pg, "DOSSIER", Path(d)), \
                    mock.patch.object(pg, "R", dict(pg.DEFAUTS)):
                pg.regler(compte="moi", mdp_ia=False)
                pg.relire_reglages()
                with mock.patch.object(Path, "read_text", side_effect=PermissionError("tenu")):
                    pg.relire_reglages()
                self.assertEqual(pg.R["compte"], "moi")
                pg.regler(texte_visible=True)
                self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["compte"], "moi")


class TestPartage(unittest.TestCase):
    def ouvrir(self, p, id_=7):
        p.recevoir(P.trame(P.T["WS_OUVRIR"], id_, json.dumps({"chemin": "/flux", "entetes": {"x-pg-appareil": "Pixel"}})))

    def test_un_petit_changement_part_tout_de_suite(self):
        ecran = Image.new("RGB", (1600, 900), (255, 255, 255))
        envois = []
        p = P.Partage(envois.append, lambda: ecran, None, None)
        s = P.Spectateur(7, "x")
        s.accepte = True
        p.spectateurs[7] = s
        etat = p._une_image(b"", 0.0)
        s.en_vol = 0
        etat = p._une_image(*etat)
        self.assertEqual(len(envois), 1, "rien n'a changé")
        ecran.paste((0, 0, 0), (100, 100, 106, 112))   # une lettre
        p._une_image(*etat)
        self.assertEqual(len(envois), 2)

    def test_un_geste_long_ne_bloque_pas_la_liaison(self):
        fait = []
        def agir(m):
            time.sleep(0.5)
            fait.append(m["n"])
        p = P.Partage(lambda b: None, lambda: None, agir, None)
        s = P.Spectateur(7, "x")
        s.accepte = True
        p.spectateurs[7] = s
        debut = time.time()
        for i in range(3):
            p._geste(s, json.dumps({"type": "toucher", "n": i}))
        self.assertLess(time.time() - debut, 0.3)
        self.assertTrue(attendre(lambda: fait == [0, 1, 2]), fait)
        p._geste(s, json.dumps({"type": "toucher", "n": 3}))
        p._geste(s, json.dumps({"type": "toucher", "n": 4}))
        time.sleep(0.1)
        p._geste(s, json.dumps({"type": "arreter"}))
        time.sleep(1.2)
        self.assertNotIn(4, fait, "« Arrêter » annule ce qui attendait")

    def test_demande_d_un_appareil_parti(self):
        ici = {"la": True}
        r = {}
        with mock.patch("windows_mcp.pocketgeist.fenetre.ouvrir"):
            f = threading.Thread(target=lambda: r.update(v=P.demander_accord("Pixel", lambda: ici["la"])), daemon=True)
            f.start()
            self.assertTrue(attendre(lambda: P._attente["de"] == "Pixel"))
            ici["la"] = False
            f.join(2)
        self.assertFalse(f.is_alive())
        self.assertIsNone(P._attente["de"])

    def test_un_nouvel_appareil_a_toujours_une_image(self):
        for _ in range(60):   # l'un part au moment où l'autre arrive
            envois = []
            p = P.Partage(lambda b: envois.append(P.lire_trame(b)), lambda: Image.new("RGB", (64, 64)), None, lambda *a: True)
            self.ouvrir(p, 1)
            attendre(lambda: any(g == P.T["WS_BINAIRE"] for g, _, _ in envois))
            p.retirer(1, fin=False)
            self.ouvrir(p, 2)
            self.assertTrue(attendre(lambda: any(g == P.T["WS_BINAIRE"] and i == 2 for g, i, _ in envois), 2))
            p.arreter_tout()


class TestConnecteur(unittest.TestCase):
    def test_clients_bornes_et_jamais_en_double(self):
        from windows_mcp.pocketgeist import connecteur as c

        ouverts, fermes = [], []

        class Client:
            def __init__(self, *a, **k): pass
            async def __aenter__(self):
                await asyncio.sleep(0.01); ouverts.append(self); return self
            async def __aexit__(self, *a): fermes.append(self)

        faux = {"fastmcp": mock.Mock(Client=Client), "fastmcp.client.transports": mock.Mock(), "fastmcp.client": mock.Mock(), "mcp.types": mock.Mock(), "mcp": mock.Mock()}

        async def essai():
            clients = {}
            await asyncio.gather(*(c._client(clients, "a", "x") for _ in range(4)))
            self.assertEqual(len(ouverts), 1)
            for i in range(30):
                await c._client(clients, f"s{i}", "x")
            self.assertLessEqual(len(clients), c.CLIENTS_MAX)
            self.assertEqual(len(ouverts) - len(fermes), len(clients))

        with mock.patch.dict(sys.modules, faux):
            asyncio.run(essai())


if __name__ == "__main__":
    unittest.main()


def test_le_jeton_du_cloud_ne_suit_pas_une_redirection():
    import http.server
    import threading

    from windows_mcp import pocketgeist as pg
    from windows_mcp.pocketgeist import distant

    recus = []

    class S(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            recus.append((self.path, self.headers.get("Authorization")))
            self.send_response(302)
            self.send_header("Location", "/ailleurs")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    avant = pg.R.get("distant_jeton", "")
    pg.R["distant_jeton"] = "j" * 32
    try:
        try:
            distant._appel("/etat", None, 5, base=f"http://127.0.0.1:{srv.server_port}")
        except OSError:
            pass
        assert [c for c, _ in recus] == ["/etat"]
    finally:
        pg.R["distant_jeton"] = avant
        srv.shutdown()
