"""L'assistant du PC avec n'importe quelle IA (27/12/2026) : clé reconnue à son début, modèles du service, boucle d'outils."""
import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import windows_mcp.pocketgeist as pg  # noqa: E402

try:
    import starlette  # noqa: E402,F401

    from windows_mcp.pocketgeist import assistant as A  # noqa: E402
except (ModuleNotFoundError, AttributeError, ImportError) as e:  # hors Windows, ou sans les composants du serveur
    raise unittest.SkipTest(str(e)) from e


class TestIA(unittest.TestCase):
    def setUp(self):
        self.avant = dict(pg.R)
        self.addCleanup(lambda: (pg.R.clear(), pg.R.update(self.avant)))
        for cible, nom, val in ((pg, "regler", lambda **v: pg.R.update(v)), (A, "enregistrer_cle", lambda c: setattr(self, "cle", c))):
            p = mock.patch.object(cible, nom, side_effect=val)
            p.start(); self.addCleanup(p.stop)
        self.cle = ""

    def test_reconnaitre(self):
        self.assertEqual(A.reconnaitre("sk-ant-x"), ("Claude", ""))
        self.assertEqual(A.reconnaitre("sk-or-x")[0], "OpenRouter")
        self.assertEqual(A.reconnaitre("sk-proj-x")[0], "ChatGPT")
        self.assertEqual(A.reconnaitre("AIzaX")[0], "Gemini")
        self.assertIsNone(A.reconnaitre("autre"))

    def test_connecter_une_cle_d_un_autre_service(self):
        with mock.patch.object(A, "_appel_service", return_value={"data": [{"id": "b"}, {"id": "a"}]}):
            self.assertEqual(A.connecter_cle("gsk_x"), {"ok": True, "choisir": True})
        self.assertEqual((self.cle, A.nom_ia(), A.modeles(), A.modele()), ("gsk_x", "Groq", {"a": "a", "b": "b"}, "a"))

    def test_cle_refusee_ou_inconnue_ne_change_rien(self):
        with mock.patch.object(A, "_appel_service", side_effect=OSError("401")):
            self.assertEqual(A.connecter_cle("gsk_x"), {"erreur": "cle_refusee"})
        self.assertEqual(A.connecter_cle("mystere"), {"erreur": "cle_inconnue"})
        self.assertEqual(self.cle, "")

    def test_une_reponse_coupee_ou_refusee_ne_passe_pas_pour_faite(self):
        for raison in ("max_tokens", "length", "refusal", "content_filter", "end_turn", None):
            self.assertNotIn("✓", A._reponse_finale("", raison))
        self.assertEqual(A._reponse_finale(" fini ", "end_turn"), "fini")
        self.assertTrue(A._reponse_finale("début", "max_tokens").startswith("début\n\n"))

    def test_la_boucle_execute_l_outil_demande_puis_repond(self):
        pg.R.update(assistant_cle_adresse="https://x/v1", assistant_modeles=["m"], assistant_modele="m")
        reponses = [{"choices": [{"message": {"content": None, "tool_calls": [{"id": "1", "function": {"name": "Snapshot", "arguments": '{"annonce": "Je lis"}'}}]}}]},
                    {"choices": [{"message": {"content": "C'est fait."}}]}]
        envois, outils = [], []

        class Mcp:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def list_tools(self): return [types.SimpleNamespace(name="Snapshot", description="d", inputSchema={"type": "object"})]

            async def call_tool(self, nom, args, **k):
                outils.append((nom, args))
                return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="écran")], is_error=False)

        faux = types.ModuleType("fastmcp"); faux.Client = lambda t: Mcp()
        cl = types.ModuleType("fastmcp.client"); tr = types.ModuleType("fastmcp.client.transports"); tr.StreamableHttpTransport = lambda *a, **k: None
        with mock.patch.dict(sys.modules, {"fastmcp": faux, "fastmcp.client": cl, "fastmcp.client.transports": tr}), \
                mock.patch.object(A, "_cle", return_value="k"), mock.patch.object(A, "_contexte", return_value=[{"role": "user", "content": "va"}]), \
                mock.patch.object(A, "_appel_service", side_effect=lambda a, c, ch, corps=None, delai=0: (envois.append(json.loads(json.dumps(corps))), reponses.pop(0))[1]):
            self.assertEqual(asyncio.run(A._boucle_compatible("s")), "C'est fait.")
        self.assertEqual(outils, [("Snapshot", {"annonce": "Je lis"}), ("EndSession", {})])
        self.assertEqual(envois[1]["messages"][-1], {"role": "tool", "tool_call_id": "1", "content": "écran"})


if __name__ == "__main__":
    unittest.main()
