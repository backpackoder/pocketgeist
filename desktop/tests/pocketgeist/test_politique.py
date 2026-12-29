"""Tests de la porte « refus par défaut » (politique.py, lot 2 de la relecture de sécurité du 01/12/2026) : chaque outil
enregistré par le serveur est dans la table, un outil ou une action de Page inconnus sont refusés avant tout le reste,
et les listes de protections, de la séance et du contrôle sont tirées de la table. Sans Windows : sources lues avec
ast, serveur MCP simulé."""
from __future__ import annotations

import ast
import asyncio
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

if "pocketgeist-essai-" not in os.environ.get("HOME", ""):
    os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
RACINE = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(RACINE))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import politique as po, protections as pr  # noqa: E402
from tests.pocketgeist.test_securite import Controleur, Fenetre, _modules_simules  # noqa: E402

SOURCES = RACINE / "windows_mcp"


def _outils_enregistres() -> tuple[set[str], list[str]]:
    """Les noms de tous les @mcp.tool(name=...) des sources, et tout enregistrement qu'on ne sait pas lire (sans nom
    écrit en clair, add_tool, Tool.from_function…), qui doit faire échouer le test."""
    noms, illisibles = set(), []
    for f in sorted(SOURCES.rglob("*.py")):
        arbre = ast.parse(f.read_text(encoding="utf-8"), str(f))
        for n in ast.walk(arbre):
            if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
                continue
            ou = f"{f.relative_to(SOURCES)}:{n.lineno}"
            if n.func.attr in ("add_tool", "from_function"):
                illisibles.append(f"{ou} {n.func.attr}")
            if n.func.attr != "tool":
                continue
            nom = next((k.value for k in n.keywords if k.arg == "name"), None)
            if isinstance(nom, ast.Constant) and isinstance(nom.value, str):
                noms.add(nom.value)
            else:
                illisibles.append(f"{ou} tool() sans name=\"...\"")
    return noms, illisibles


class TestTable(unittest.TestCase):
    def test_chaque_outil_enregistre_est_dans_la_table(self):
        noms, illisibles = _outils_enregistres()
        self.assertEqual(illisibles, [], "enregistrement d'outil impossible à classer")
        self.assertGreaterEqual(len(noms), 20)  # la lecture des sources trouve bien les outils
        self.assertEqual(noms - set(po.OUTILS), set(), "outil enregistré absent de politique.OUTILS")
        self.assertEqual(set(po.OUTILS) - noms, set(), "outil de la table qui n'existe plus")

    def test_modules_d_outils_tous_enregistres(self):
        # tools/__init__.py enregistre chaque module qui a une fonction register (aucun oublié, aucun en plus)
        init = ast.parse((SOURCES / "tools" / "__init__.py").read_text(encoding="utf-8"))
        liste = next(n.value for n in init.body if isinstance(n, ast.Assign) and n.targets[0].id == "_MODULES")
        enregistres = {e.id for e in liste.elts}
        avec_register = {f.stem for f in (SOURCES / "tools").glob("*.py")
                         if any(isinstance(n, ast.FunctionDef) and n.name == "register"
                                for n in ast.parse(f.read_text(encoding="utf-8")).body)}
        self.assertEqual(enregistres, avec_register)

    def test_actions_de_page_identiques_a_l_outil(self):
        src = ast.parse((SOURCES / "tools" / "page.py").read_text(encoding="utf-8"))
        lit = next(n.value for n in src.body if isinstance(n, ast.Assign) and n.targets[0].id == "ACTIONS")
        self.assertEqual({e.value for e in lit.slice.elts}, set(po.PAGE_ACTIONS))

    def test_chaque_outil_a_un_seul_chemin(self):
        # dans control_notifications : hors séance, sans prise de main, lecture, ou geste ; jamais aucun
        for nom, cat in po.OUTILS.items():
            chemins = [nom in po.HORS_SEANCE, nom in po.SANS_PRISE_DE_MAIN and nom not in po.HORS_SEANCE,
                       cat == po.LECTURE, cat == po.ACTION]
            self.assertEqual(sum(chemins), 1, nom)

    def test_listes_tirees_de_la_table(self):
        self.assertEqual(pr.ACTIONS, {"Click", "Type", "Scroll", "Move", "Shortcut", "MultiSelect", "MultiEdit"})
        self.assertEqual(pr.LECTURES, {"Snapshot", "Screenshot", "Scrape", "WaitFor"})
        self.assertEqual(pr.SORTIES, {"App", "Navigateur", "Shortcut", "Wait", "DisplayInventory"})
        self.assertEqual(pg.SANS_ECRAN, {"Commande", "AToi", "Autoriser", "ControlStatus", "EndSession", "Notification",
                                         "NavigateurCloud", "Question"})
        self.assertEqual(pg.SANS_SOURIS, pg.SANS_ECRAN | {"Page", "Snapshot", "Screenshot", "Scrape", "DisplayInventory",
                                                          "Wait", "WaitFor"})
        # chaque geste ou lecture de l'écran passe par protections.verifier (rien entre les deux)
        self.assertEqual(pr.ACTIONS | pr.LECTURES | po.ACTIONS_A_PART | {"Wait", "DisplayInventory"},
                         po.outils(po.ACTION, po.LECTURE))

    def test_table_incoherente_refusee_au_chargement(self):
        with mock.patch.dict(po.OUTILS, {"Nouveau": "inconnue"}), self.assertRaises(RuntimeError):
            po._controler_la_table()
        with mock.patch.object(po, "SORTIES", po.SORTIES | {"Snapshot"}), self.assertRaises(RuntimeError):
            po._controler_la_table()
        with mock.patch.object(po, "HORS_SEANCE", po.HORS_SEANCE | {"Fantome"}), self.assertRaises(RuntimeError):
            po._controler_la_table()


class TestRefusParDefaut(unittest.TestCase):
    def test_outil_inconnu(self):
        for nom in ("PowerShell", "Registry", "FileSystem", "Clipboard", "Process", "click", "", None, 3):
            with self.assertRaises(pg.Refus) as r:
                po.verifier_appel(nom, {})
            self.assertTrue(str(r.exception).startswith("INCONNU:"), nom)

    def test_outils_connus(self):
        for nom, cat in po.OUTILS.items():
            args = {"action": "lire"} if nom == "Page" else {}
            self.assertEqual(po.verifier_appel(nom, args), po.LECTURE if nom == "Page" else cat)

    def test_action_de_page_inconnue(self):
        for args in ({"action": "eval"}, {"action": "Lire"}, {"action": None}, {}, None, {"action": ["lire"]}):
            with self.assertRaises(pg.Refus) as r:
                po.verifier_appel("Page", args)
            self.assertIn("INCONNU", str(r.exception))
        self.assertEqual(po.verifier_appel("Page", {"action": "script"}), po.COMMANDE)
        self.assertEqual(po.verifier_appel("Page", {"action": "cliquer"}), po.ACTION)

    def test_protections_refusent_aussi_un_inconnu(self):
        with Fenetre(), self.assertRaises(pg.Refus) as r:
            pr.verifier("PowerShell", {"command": "calc"})
        self.assertIn("INCONNU", str(r.exception))

    def test_waitfor_dans_une_appli_interdite(self):
        # WaitFor lit l'écran (le texte attendu sert de sonde) : refusé comme Snapshot ; Wait reste permis
        with Fenetre(), mock.patch.object(pr, "appli_interdite", return_value=True):
            with self.assertRaises(pg.Refus) as r:
                pr.verifier("WaitFor", {"condition": "text_exists", "text": "code"})
            self.assertIn("APPLI_PROTEGEE", str(r.exception))
            pr.verifier("Wait", {"duration": 1})
            pr.verifier("DisplayInventory", {})


class TestPorteDuServeur(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(sys.modules, _modules_simules())
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("windows_mcp.tools.control_notifications", None)
        import windows_mcp.tools.control_notifications as cn

        self.addCleanup(sys.modules.pop, "windows_mcp.tools.control_notifications", None)
        self.cn = cn
        self.porte = cn.ControlToolGate(Controleur(), types.SimpleNamespace(remember=lambda c: None))
        self.avant = mock.MagicMock()
        for cible, valeur, faux in ((pg.seance, "avant_outil", self.avant), (pg.seance, "annoncer", lambda *a, **k: None),
                                    (pg.seance, "apres_outil", lambda *a, **k: None),
                                    (pg.seance, "note_personne", lambda *a, **k: ""), (pg.seance, "active", lambda: True)):
            q = mock.patch.object(cible, valeur, faux)
            q.start()
            self.addCleanup(q.stop)

    def appel(self, nom, args):
        ctx = types.SimpleNamespace(message=types.SimpleNamespace(name=nom, arguments=args), fastmcp_context=None)
        vus = []

        async def suite(c):
            vus.append(c.message.name)
            return types.SimpleNamespace(content=[])

        try:
            return asyncio.run(self.porte._pg_appel(ctx, suite)), vus
        except Exception as exc:
            return exc, vus

    def test_outil_inconnu_refuse_avant_tout(self):
        r, vus = self.appel("PowerShell", {"command": "calc", "annonce": "je lance"})
        self.assertIsInstance(r, Exception)
        self.assertIn("INCONNU", str(r))
        self.assertEqual(vus, [])
        self.avant.assert_not_called()  # pas même une demande d'accord dans la bulle

    def test_action_de_page_inconnue_refusee(self):
        r, vus = self.appel("Page", {"action": "eval", "code": "1"})
        self.assertIn("INCONNU", str(r))
        self.assertEqual(vus, [])
        self.avant.assert_not_called()

    def test_page_connue_passe(self):
        r, vus = self.appel("Page", {"action": "lire"})
        self.assertNotIsInstance(r, Exception)
        self.assertEqual(vus, ["Page"])

    def test_etat_et_fin_toujours_permis(self):
        for nom in ("ControlStatus", "EndSession"):
            r, vus = self.appel(nom, {})
            self.assertNotIsInstance(r, Exception)
            self.assertEqual(vus, [nom])
        self.avant.assert_not_called()

    def test_lecture_passe(self):
        with mock.patch.object(pr, "verifier", return_value=None) as v:
            r, vus = self.appel("Snapshot", {})
        self.assertNotIsInstance(r, Exception)
        self.assertEqual(vus, ["Snapshot"])
        v.assert_called_once()

    def test_en_pause_ou_apres_la_seance_rien_de_lu_ne_part(self):
        """La pause (ou ■) arrive pendant que l'outil lit : l'IA n'en voit rien (29/12/2026)."""
        def secret():
            return types.SimpleNamespace(content=["SECRET"], structured_content={"x": "SECRET"})

        with mock.patch.object(pr, "verifier", return_value=None):
            for pause, active in (("manuelle", True), (None, False)):
                with mock.patch.object(pg.seance, "pause", pause), mock.patch.object(pg.seance, "active", lambda a=active: a):
                    for nom, args in (("Snapshot", {}), ("Screenshot", {}), ("Page", {"action": "lire"})):
                        r, _ = self.appel(nom, args)
                        self.assertIsInstance(r, Exception, nom)
                    r = secret()
                    self.porte._pg_sans_contenu(False, r)
                    self.assertNotIn("SECRET", str(vars(r)))
        r = secret()
        self.porte._pg_sans_contenu(True, r)
        self.assertEqual(r.content, ["SECRET"])

    def test_liste_sans_outil_inconnu(self):
        def outil(nom):
            return types.SimpleNamespace(name=nom, parameters={"properties": {}},
                                         model_copy=lambda update, nom=nom: types.SimpleNamespace(name=nom, **update))

        async def suite(c):
            return [outil("Snapshot"), outil("PowerShell"), outil("EndSession")]

        liste = asyncio.run(self.porte.on_list_tools(None, suite))
        self.assertEqual([o.name for o in liste], ["Snapshot", "EndSession"])
        self.assertIn("annonce", liste[0].parameters["properties"])


if __name__ == "__main__":
    unittest.main()
