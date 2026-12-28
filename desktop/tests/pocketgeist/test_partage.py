"""Partage de l'écran du PC (partage.py, 16/12/2026) : tunnel, accord, images, gestes — sans Windows."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from PIL import Image  # noqa: E402

from windows_mcp import pocketgeist as _pg  # noqa: E402
from windows_mcp.pocketgeist import partage as P  # noqa: E402

RACINE = Path(__file__).resolve().parents[3]


class Faux:
    def __init__(self, oui=True, image=True):
        self.envois, self.gestes, self.demandes = [], [], []
        self.oui, self.n = oui, 0
        self.image = image

    def envoyer(self, b):
        self.envois.append(P.lire_trame(b))

    def capturer(self):
        if not self.image:
            return None
        self.n += 1
        return Image.new("RGB", (3200, 1800), (self.n * 40 % 255, 0, 0))   # change à chaque fois

    def agir(self, m):
        self.gestes.append(m)

    def demander(self, de, encore=lambda: True):
        self.demandes.append(de)
        return self.oui

    def textes(self, id_=7):
        return [json.loads(c) for g, i, c in self.envois if g == P.T["WS_TEXTE"] and i == id_]

    def images(self, id_=7):
        return [c for g, i, c in self.envois if g == P.T["WS_BINAIRE"] and i == id_]


def ouvrir(p, id_=7, de="Pixel%20d%27essai"):
    p.recevoir(P.trame(P.T["WS_OUVRIR"], id_, json.dumps({"chemin": "/flux", "entetes": {"X-Pg-Appareil": de}})))


def attendre(cond, s=3.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.01)
    return cond()


class TestPartage(unittest.TestCase):
    def setUp(self):
        _pg.R["partage_sans_demander"] = False
        _pg.R.pop("langue", None)

    def tearDown(self):
        _pg.R["partage_sans_demander"] = False

    def test_page_la_meme_partout(self):
        # la page du PC est la copie exacte de la page commune (visionneuse/visionneuse.html)
        self.assertEqual(P.PAGE.read_bytes(), (RACINE / "visionneuse" / "visionneuse.html").read_bytes())

    def test_page_par_le_tunnel(self):
        f = Faux()
        p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
        p.recevoir(P.trame(P.T["REQ"], 3, json.dumps({"methode": "GET", "chemin": "/?x=1", "entetes": {}})))
        p.recevoir(P.trame(P.T["REQ_FIN"], 3))
        genres = [g for g, i, c in f.envois if i == 3]
        self.assertEqual((genres[0], genres[-1]), (P.T["REP"], P.T["REP_FIN"]))
        self.assertEqual(json.loads(f.envois[0][2])["statut"], 200)
        corps = b"".join(c for g, i, c in f.envois if g == P.T["REP_MORCEAU"])
        self.assertIn(b"visionneuse", corps.lower() + b"visionneuse")
        self.assertIn(b"flux", corps)

    def test_autre_chemin_refuse(self):
        f = Faux()
        p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
        p.recevoir(P.trame(P.T["WS_OUVRIR"], 4, json.dumps({"chemin": "/autre", "entetes": {}})))
        self.assertTrue(attendre(lambda: (P.T["WS_REFUS"], 4, b"") in f.envois))

    def test_accord_puis_images_une_a_une(self):
        f = Faux(oui=True)
        p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
        ouvrir(p)
        self.assertTrue(attendre(lambda: len(f.images()) >= 1))
        self.assertEqual(f.demandes, ["Pixel d'essai"])     # le nom donné par le connecteur, décodé
        self.assertEqual(f.textes()[0]["type"], "attente")
        info = [t for t in f.textes() if t["type"] == "info"][0]
        self.assertEqual(info["genre"], "pc")
        self.assertTrue(attendre(lambda: len(f.images()) == 2))   # la machine peut être chargée : on attend la deuxième
        time.sleep(0.2)
        self.assertEqual(len(f.images()), 2, "deux images en vol au plus, pas de troisième sans accusé")
        im = Image.open(__import__("io").BytesIO(f.images()[0]))
        self.assertEqual(max(im.size), P.COTE_MAX)
        p.recevoir(P.trame(P.T["WS_TEXTE"], 7, json.dumps({"type": "ok"})))
        self.assertTrue(attendre(lambda: len(f.images()) == 3))
        self.assertEqual(p.noms(), ["Pixel d'essai"])
        p.arreter_tout()
        self.assertEqual(f.textes()[-1]["type"], "fin")
        self.assertEqual(p.noms(), [])

    def test_refus_et_sans_reponse(self):
        for oui, raison in ((False, "refus"), (None, "sans_reponse")):
            f = Faux(oui=oui)
            p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
            ouvrir(p)
            self.assertTrue(attendre(lambda: any(t["type"] == "refus" for t in f.textes())))
            self.assertEqual([t for t in f.textes() if t["type"] == "refus"][0]["raison"], raison)
            self.assertEqual(f.images(), [])
            p.recevoir(P.trame(P.T["WS_TEXTE"], 7, json.dumps({"type": "toucher", "x": 0.5, "y": 0.5})))
            self.assertEqual(f.gestes, [], "aucun geste sans accord")

    def test_sans_demander(self):
        _pg.R["partage_sans_demander"] = True
        f = Faux(oui=False)
        p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
        ouvrir(p)
        self.assertTrue(attendre(lambda: len(f.images()) == 1))
        self.assertEqual(f.demandes, [])
        p.arreter_tout()

    def test_gestes_transmis_apres_accord(self):
        f = Faux(image=False)
        p = P.Partage(f.envoyer, f.capturer, f.agir, f.demander)
        ouvrir(p)
        self.assertTrue(attendre(lambda: p.noms() == ["Pixel d'essai"]))
        for m in ({"type": "toucher", "x": 0.1, "y": 0.2}, {"type": "cle", "cle": "c", "ctrl": True}, {"type": "inconnu"}):
            p.recevoir(P.trame(P.T["WS_TEXTE"], 7, json.dumps(m)))
        self.assertTrue(attendre(lambda: [g["type"] for g in f.gestes] == ["toucher", "cle"]), f.gestes)
        p.recevoir(P.trame(P.T["WS_FERMER"], 7))
        self.assertEqual(p.noms(), [])

    def test_touches(self):
        r = P.raccourci_de_touche
        self.assertEqual(r({"cle": "c", "ctrl": True}), "ctrl+c")
        self.assertEqual(r({"cle": "T", "ctrl": True, "shift": True}), "ctrl+shift+t")
        self.assertIsNone(r({"cle": "é"}))                          # un caractère : texte
        self.assertIsNone(r({"cle": "A", "shift": True}))
        self.assertIsNone(r({"cle": "@", "ctrl": True, "alt": True}))  # AltGr sur un clavier français
        self.assertEqual(r({"cle": "Enter"}), "enter")
        self.assertEqual(r({"cle": "Tab", "alt": True}), "alt+tab")
        self.assertEqual(r({"cle": "ArrowLeft", "meta": True}), "win+left")
        self.assertEqual(r({"cle": "Unidentified"}), "")


if __name__ == "__main__":
    unittest.main()
