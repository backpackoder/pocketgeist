"""Tests de la relecture de sécurité du 01/12/2026 : lancement de programmes (▶), terminaux et fenêtre « Exécuter »,
Win+R / Win+X, commandes trop longues ou illisibles, classement des lectures, Entrée qui envoie, glisser sur la
Corbeille, un seul ▶ par commande, protections revérifiées juste avant le geste. Sans Windows : fenêtres, éléments
et serveur MCP simulés."""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ["HOME"] = tempfile.mkdtemp(prefix="pocketgeist-essai-")
RACINE = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(RACINE))

import windows_mcp.pocketgeist as pg  # noqa: E402
from windows_mcp.pocketgeist import actions, protections as pr  # noqa: E402

PROFIL = "c:\\users\\moi"


class Fenetre:
    """Simule la fenêtre au premier plan, celle sous les points, l'élément visé et les droits accordés."""

    def __init__(self, programme="notepad.exe", titre="sans titre", sous=("", ""), droits=(), page_web=True,
                 focus=("EditControl", ""), noms_sous=()):
        self.p = [
            mock.patch.object(pr, "premier_plan", return_value=(programme, titre)),
            mock.patch.object(pr, "appli_interdite", return_value=False),
            mock.patch.object(pr, "_focus_mot_de_passe", return_value=False),
            mock.patch.object(pr, "_champ_mot_de_passe", return_value=False),
            mock.patch.object(pr, "_page_de_connexion", return_value=False),
            mock.patch.object(pr, "_fenetre_sous", return_value=sous),
            mock.patch.object(pr, "_bouton_sensible", return_value=None),
            mock.patch.object(pr, "_dans_page_web", return_value=page_web),
            mock.patch.object(pr, "_focus_bouton", return_value=focus),
            mock.patch.object(pr, "_noms_sous", return_value=list(noms_sous)),
            mock.patch.object(pr, "_position_souris", return_value=(1, 1)),
            mock.patch.object(pg, "autorise", side_effect=lambda cle: cle in droits),
            mock.patch.object(pg.seance, "humain_depuis", False),
            mock.patch.object(pg.seance, "relire", False),
        ]

    def __enter__(self):
        for x in self.p:
            x.start()
        return self

    def __exit__(self, *a):
        for x in reversed(self.p):
            x.stop()


def refus(test, nom, args, code, **fenetre):
    with Fenetre(**fenetre), test.assertRaises(pg.Refus) as r:
        pr.verifier(nom, args)
    test.assertIn(code, str(r.exception))
    return str(r.exception)


def permis(nom, args, **fenetre):
    with Fenetre(**fenetre):
        pr.verifier(nom, args)


# ---- 1. App(mode="launch_executable") ------------------------------------------------------------------------------
class TestLancement(unittest.TestCase):
    def test_touche_pocketgeist_refuse_sans_demander(self):
        with mock.patch.object(pg.seance, "autoriser_commande") as a:
            for exe, args in (("notepad.exe", ["C:\\Users\\moi\\.windows-mcp\\mcp-jetons.json"]),
                              ("C:\\Users\\moi\\AppData\\Local\\Pocketgeist\\bin\\pocketgeist-pc.exe", []),
                              ("curl.exe", ["http://127.0.0.1:8000/pocketgeist/api/regler"]),
                              ("windows-mcp", ["serve"])):
                with self.assertRaises(pg.Refus) as r:
                    actions.autoriser_lancement(exe, args, None)
                self.assertIn("REGLAGES_PROTEGES", str(r.exception))
            a.assert_not_called()

    def test_tout_lancement_attend_le_play_avec_la_ligne_entiere(self):
        with mock.patch.object(pg.seance, "autoriser_commande", return_value=None) as a:
            msg, chemin = actions.autoriser_lancement("powershell", '["-c", "Remove-Item C:\\\\x -Recurse"]', "C:\\tmp",
                                                      resoudre=lambda e: "C:\\Windows\\powershell.exe")
        self.assertIsNone(msg)
        self.assertEqual(chemin, "C:\\Windows\\powershell.exe")
        ligne = a.call_args.args[0]
        self.assertIn("C:\\Windows\\powershell.exe", ligne)
        self.assertIn('"Remove-Item C:\\x -Recurse"', ligne)
        self.assertIn("C:\\tmp", ligne)
        self.assertTrue(a.call_args.kwargs.get("programme"))

    def test_pause_rendue_a_l_ia(self):
        with mock.patch.object(pg.seance, "autoriser_commande", return_value="PAUSE: pas encore"):
            msg, _ = actions.autoriser_lancement("notepad.exe", None, None)
        self.assertTrue(msg.startswith("PAUSE"))

    def test_args_invalides(self):
        with self.assertRaises(pg.Refus):
            actions.autoriser_lancement("notepad.exe", "pas du json", None)
        with self.assertRaises(pg.Refus):
            actions.autoriser_lancement("notepad.exe", [1, 2], None)

    def test_hotes_de_script(self):
        for e in ("powershell", "PowerShell.exe", "C:\\Windows\\System32\\cmd.exe", "wscript", "mshta.exe", "rundll32",
                  "regsvr32", "msiexec", "wmic", "bash", "wsl.exe", "python", "pwsh", "cscript", "a.ps1", "x.bat", "y.hta"):
            self.assertTrue(actions.hote_de_script(e), e)
        for e in ("notepad", "chrome.exe", "calc", "mspaint"):
            self.assertFalse(actions.hote_de_script(e), e)


# ---- 2. terminaux, fenêtre « Exécuter », Win+R / Win+X ---------------------------------------------------------------
class TestConsoles(unittest.TestCase):
    def test_ecrire_dans_un_terminal_refuse(self):
        for prog in ("cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe",
                     "openconsole.exe"):
            for nom, args in (("Type", {"loc": [5, 5], "text": "calc"}), ("Click", {"loc": [5, 5]}),
                              ("Shortcut", {"shortcut": "enter"}), ("Shortcut", {"shortcut": "ctrl+v"}),
                              ("MultiEdit", {"locs": [[5, 5, "x"]]}), ("MultiSelect", {"locs": [[5, 5]]}),
                              ("Move", {"loc": [5, 5], "drag": True, "from_loc": [9, 9]})):
                msg = refus(self, nom, args, "CONSOLE_PROTEGEE", programme=prog, titre="invite")
                self.assertIn("Commande", msg)

    def test_lire_un_terminal_permis(self):
        for nom, args in (("Snapshot", {}), ("Screenshot", {}), ("Scroll", {"loc": [5, 5]}), ("Move", {"loc": [5, 5]}),
                          ("Shortcut", {"shortcut": "alt+tab"}), ("Shortcut", {"shortcut": "up"})):
            permis(nom, args, programme="cmd.exe", titre="invite")

    def test_fenetre_executer(self):
        for titre in ("exécuter", "run", "ejecutar"):
            refus(self, "Type", {"loc": [5, 5], "text": "cmd /c calc"}, "CONSOLE_PROTEGEE", programme="explorer.exe",
                  titre=titre)
        permis("Type", {"loc": [5, 5], "text": "notes"}, programme="explorer.exe", titre="documents")

    def test_terminal_sous_le_point(self):
        refus(self, "Click", {"loc": [5, 5]}, "CONSOLE_PROTEGEE", programme="chrome.exe", titre="page",
              sous=("cmd.exe", "invite"))

    def test_win_r_et_win_x(self):
        for t in ("win+r", "Win+R", "super+r", "win+x", "r+win", "windows+x"):
            refus(self, "Shortcut", {"shortcut": t}, "REGLAGES_PROTEGES")
            permis("Shortcut", {"shortcut": t}, droits=("reglages_ia",))
        permis("Shortcut", {"shortcut": "win+d"})

    def test_description_du_raccourci_sans_win_r(self):
        texte = (RACINE / "windows_mcp" / "tools" / "input.py").read_text(encoding="utf-8")
        self.assertNotIn('"win+r" (Run dialog)', texte)


# ---- 3 et 7. une commande : affichée en entier, un seul ▶ pour elle seule ------------------------------------------
class TestApprobation(unittest.TestCase):
    def setUp(self):
        self.s = pg.Seance()
        self.s._accord = True
        p = mock.patch("windows_mcp.pocketgeist.fenetre.ouvrir")
        p.start()
        self.addCleanup(p.stop)

    def test_trop_longue_refusee(self):
        with self.assertRaises(pg.Refus) as r:
            self.s.autoriser_commande("a" * (pg.COMMANDE_MAX + 1))
        self.assertIn("COMMANDE_TROP_LONGUE", str(r.exception))

    def test_caracteres_invisibles_refuses(self):
        for c in ("Get-Date\rstart calc", "a\x0bb", "a\u2028b", "a\u202eb", "a\u200bb", "a\x0cb"):
            with self.assertRaises(pg.Refus) as r:
                self.s.autoriser_commande(c)
            self.assertIn("COMMANDE_ILLISIBLE", str(r.exception))

    def test_play_sans_que_la_commande_soit_affichee(self):
        with mock.patch.object(self.s, "a_toi", return_value="La personne a appuyé sur ▶."):
            r = self.s.autoriser_commande("Remove-Item C:\\x")
        self.assertTrue(r.startswith("REFUSED"))
        self.assertEqual(self.s.commande_a_autoriser, "")

    def test_play_sur_la_commande_affichee(self):
        def a_toi(*a, **k):
            self.s.commande_montree(self.s.commande_id)
            self.s.commande_vue_a -= 2  # affichée depuis assez longtemps pour être lue
            self.s.pause = "a_toi"
            self.s.reprendre()
            return "La personne a appuyé sur ▶."

        with mock.patch.object(self.s, "a_toi", side_effect=a_toi):
            self.assertIsNone(self.s.autoriser_commande("Remove-Item C:\\x"))

    def test_une_seule_commande_attend(self):
        entree, sortie = threading.Event(), threading.Event()

        def a_toi(*a, **k):
            entree.set()
            sortie.wait(5)
            return "PAUSE: pas encore"

        with mock.patch.object(self.s, "a_toi", side_effect=a_toi):
            fil = threading.Thread(target=self.s.autoriser_commande, args=("Remove-Item A",))
            fil.start()
            self.assertTrue(entree.wait(5))
            with self.assertRaises(pg.Refus) as r:
                self.s.autoriser_commande("Remove-Item B")
            self.assertIn("COMMANDE_EN_ATTENTE", str(r.exception))
            self.assertEqual(self.s.commande_a_autoriser, "Remove-Item A")  # pas écrasée
            sortie.set()
            fil.join(5)

    def test_autre_commande_apres_pause_doit_etre_revue(self):
        self.s.commande_a_autoriser = "Remove-Item A"
        self.s.commande_montree(self.s.commande_id)
        vu = self.s.commande_vue_id

        def a_toi(*a, **k):
            self.assertNotEqual(self.s.commande_vue_id, vu)  # B remplace A : il faut la revoir
            return "La personne a appuyé sur ▶."

        with mock.patch.object(self.s, "a_toi", side_effect=a_toi):
            self.assertTrue(self.s.autoriser_commande("Remove-Item B").startswith("REFUSED"))

    def test_bouton_executer_de_la_fenetre_vaut_pour_la_commande_affichee(self):
        from windows_mcp.pocketgeist import fenetre

        self.s.pause, self.s.commande_a_autoriser = "a_toi", "Remove-Item A"
        with mock.patch.object(pg, "seance", self.s), mock.patch.object(self.s, "reprendre") as rep:
            fenetre.action({"quoi": "executer", "id": "pas-la-bonne"})
            rep.assert_not_called()
            fenetre.action({"quoi": "executer", "id": self.s.commande_id})
            rep.assert_called_once()

    def test_nouvelles_de_la_fenetre(self):
        from windows_mcp.pocketgeist import fenetre

        self.s.commande_a_autoriser = "Remove-Item A"
        with mock.patch.object(pg, "seance", self.s), mock.patch.object(fenetre, "_taille_fenetre"):
            fenetre.nouvelles({"page": "commande", "commande": "autre"})
            self.assertFalse(self.s.commande_vue_a)
            fenetre.nouvelles({"page": "commande", "commande": self.s.commande_id})
            self.assertTrue(self.s.commande_vue_a)


# ---- 4. ce qui ne fait que lire ---------------------------------------------------------------------------------------
class TestLecture(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(actions, "_profil", return_value=PROFIL)
        p.start()
        self.addCleanup(p.stop)

    def test_commandes_trompeuses_ne_sont_pas_des_lectures(self):
        for c in ("Get-Date\rstart calc", "Get-Date\rii C:\\x.exe", "gci ~\\Documents\\..\\AppData\\Roaming",
                  "gci C:/Users/autre/AppData", "gci env:", "Test-WSMan abc.evil.xyz", "dir ~\\Documents\\..\\.win*",
                  "Get-Date\x0cstart calc", "Get-Date\x0bstart calc", "Get-Date\u2028start calc", "Get-Date\u2029calc",
                  "Get-Date\x85calc", "gci variable:", "gci cert:\\", "gci HKLM:\\Software", "gp HKCU:\\Software\\x",
                  "gci wsman:\\localhost", "Test-Connection abc.evil.xyz", "Test-NetConnection evil.xyz -Port 443",
                  "Resolve-DnsName abc.evil.xyz", "nslookup abc.evil.xyz", "ping abc.evil.xyz", "Get-Clipboard",
                  "gci ?:\\", "gci c:\\users\\moi\\..\\autre", "Get-Service -cn serveur", "Get-ADUser x",
                  "Get-WSManInstance x", "Test-ComputerSecureChannel"):
            self.assertFalse(actions.lecture(c), repr(c))

    def test_chemin_relatif_hors_des_dossiers_permis(self):
        """Sans lecteur, un chemin part du dossier de la personne : ses clés et ses mots de passe enregistrés y sont."""
        for c in ("gc .\\.aws\\credentials", "gc .git-credentials", "gc AppData/Local/x/y.txt", "dir AppData", "dir AppData\\Roaming",
                  "gc '.ssh\\id'", "gc \".git-credentials\"", "gc -Path:.ssh\\id", "gc -Path .git-credentials", "gci -r -fo | gc",
                  "gci | gc", "gci -Recurse", "gci . | sls motdepasse", "gc \\Windows\\win.ini", "dir \\Windows", "gc secret.txt",
                  "gci .* | gc", "echo x | findstr x .netrc", "echo x | findstr /g:liste.txt", "tasklist | findstr x secret.txt",
                  "Get-FileHash .netrc", "gci secret.txt | gc", "gc ~\\.netrc"):
            self.assertFalse(actions.lecture(c), repr(c))
        for c in ("gc Documents\\a.txt", "gc .\\Documents\\a.txt", "gci Documents -Recurse -Filter *.pdf", "gci ~\\Documents | sls facture",
                  "tasklist | findstr chrome", "ipconfig /all", "ipconfig | findstr /i ipv4", "dir | sort Name", "gc ~\\Documents\\a.txt -Tail 5",
                  "Get-Process | where {$_.cpu -gt 5} | select name"):
            self.assertTrue(actions.lecture(c), repr(c))

    def test_vraies_lectures(self):
        for c in ("Get-Date", "Get-Process", "dir", "gci ~\\Documents", "gci C:/Users/moi/Documents/x",
                  "Get-ChildItem ~\\Documents\\*.pdf", "Test-Path ~\\Documents\\a.txt", "Resolve-Path ~\\Documents",
                  "Get-Item a | Select Name, Length"):
            self.assertTrue(actions.lecture(c), repr(c))

    def test_lectures_de_contenu(self):
        for c in ("Select-Xml -Path a -XPath /", "Get-Clipboard", "gcb", "Import-PowerShellDataFile a.psd1"):
            self.assertTrue(actions.lit_fichier(c), c)

    def test_pocketgeist_vu_a_travers_points_et_jokers(self):
        for c in ("dir ~\\Documents\\..\\.win*", "gci ~\\.win*", "gc ~\\*\\mcp-jetons.json", "gc ~\\.*\\m*",
                  "gci C:/Users/moi/AppData/Local/Pocket*", "gci $env:LOCALAPPDATA\\P*\\bin",
                  "gc ~\\Documents\\..\\.windows-mcp\\x", "gci .win*", "gc c:\\users\\moi\\documents\\..\\.windows-mcp\\a",
                  "type %USERPROFILE%\\.w*\\fenetre-jeton", "gc ~\\*\\a"):
            self.assertTrue(actions.touche_pocketgeist(c), c)

    def test_pas_pocketgeist(self):
        for c in ("gci ~\\*", "gci ~\\Documents\\*\\*", "gci C:\\P*", "gci ~\\Documents\\..\\AppData\\Roaming",
                  "Get-ChildItem ~\\Documents\\*.pdf", "dir *"):
            self.assertFalse(actions.touche_pocketgeist(c), c)


# ---- 5. Entrée, Espace, Corbeille ---------------------------------------------------------------------------------------
class TestEnvoiClavier(unittest.TestCase):
    def test_entree_dans_une_page_web(self):
        for nom, args in (("Type", {"loc": [5, 5], "text": "salut", "press_enter": True}),
                          ("Type", {"loc": [5, 5], "text": "salut\nça va"}),
                          ("Type", {"loc": [5, 5], "text": "salut", "press_enter": "true"}),
                          ("MultiEdit", {"locs": [[5, 5, "a\nb"]]}),
                          ("MultiEdit", {"labels": "[[3, \"a\\nb\"]]"}),
                          ("Shortcut", {"shortcut": "enter"}), ("Shortcut", {"shortcut": "ctrl+enter"}),
                          ("Shortcut", {"shortcut": "return"}), ("Shortcut", {"shortcut": "numpadenter"})):
            for prog in ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"):
                refus(self, nom, args, "ENVOI_PROTEGE", programme=prog, titre="page")
                permis(nom, args, programme=prog, titre="page", droits=("envoi_ia",))

    def test_barre_d_adresse_du_navigateur_permise(self):
        permis("Type", {"loc": [5, 5], "text": "https://exemple.fr", "press_enter": True}, programme="chrome.exe",
               page_web=False)

    def test_messageries_partout(self):
        for prog, titre in (("whatsapp.exe", "whatsapp"), ("whatsapp.root.exe", "x"), ("telegram.exe", "x"),
                            ("discord.exe", "x"), ("slack.exe", "x"), ("ms-teams.exe", "x"), ("teams.exe", "x"),
                            ("outlook.exe", "x"), ("olk.exe", "x"), ("thunderbird.exe", "x"), ("signal.exe", "x"),
                            ("messenger.exe", "x"), ("applicationframehost.exe", "whatsapp")):
            refus(self, "Type", {"loc": [5, 5], "text": "ok", "press_enter": True}, "ENVOI_PROTEGE", programme=prog,
                  titre=titre, page_web=False)

    def test_retour_a_la_ligne_permis(self):
        permis("Shortcut", {"shortcut": "shift+enter"}, programme="discord.exe")
        permis("Type", {"loc": [5, 5], "text": "salut"}, programme="chrome.exe")

    def test_ailleurs_entree_permise(self):
        for prog in ("notepad.exe", "winword.exe", "excel.exe", "code.exe"):
            permis("Type", {"loc": [5, 5], "text": "a\nb", "press_enter": True}, programme=prog)
            permis("Shortcut", {"shortcut": "enter"}, programme=prog)

    def test_espace(self):
        refus(self, "Shortcut", {"shortcut": "space"}, "ENVOI_PROTEGE", programme="chrome.exe",
              focus=("ButtonControl", "Suivre"))
        permis("Shortcut", {"shortcut": "space"}, programme="chrome.exe", focus=("EditControl", ""))
        permis("Shortcut", {"shortcut": "space"}, programme="notepad.exe", focus=("ButtonControl", "Lecture"))

    def test_entree_ou_espace_sur_un_bouton_sensible_partout(self):
        for t in ("enter", "space"):
            refus(self, "Shortcut", {"shortcut": t}, "ENVOI_PROTEGE", programme="monappli.exe",
                  focus=("ButtonControl", "Payer 12,00 €"))
            permis("Shortcut", {"shortcut": t}, programme="monappli.exe", focus=("ButtonControl", "Payer 12,00 €"),
                   droits=("envoi_ia",))

    def test_glisser_sur_la_corbeille(self):
        for nom in ("Corbeille", "Recycle Bin", "Papelera de reciclaje"):
            refus(self, "Move", {"loc": [5, 5], "drag": True, "from_loc": [50, 50]}, "ENVOI_PROTEGE",
                  programme="explorer.exe", titre="documents", noms_sous=(nom,))
            permis("Move", {"loc": [5, 5], "drag": True, "from_loc": [50, 50]}, programme="explorer.exe",
                   titre="documents", noms_sous=(nom,), droits=("envoi_ia",))
        permis("Move", {"loc": [5, 5], "drag": True}, programme="explorer.exe", titre="documents",
               noms_sous=("Images",))
        permis("Move", {"loc": [5, 5]}, programme="explorer.exe", titre="documents", noms_sous=("Corbeille",))


# ---- 9. le point de départ d'un glisser --------------------------------------------------------------------------------
class TestPointsDuGlisser(unittest.TestCase):
    def test_depart_compte(self):
        with mock.patch.object(pr, "_position_souris", return_value=(7, 7)):
            self.assertIn((50, 60), pr._points("Move", {"loc": [5, 5], "drag": True, "from_loc": [50, 60]}))
            self.assertIn((7, 7), pr._points("Move", {"loc": [5, 5], "drag": True}))  # sans from_loc : la souris
            self.assertEqual(pr._points("Move", {"loc": [5, 5]}), [(5, 5)])

    def test_depart_dans_une_appli_protegee(self):
        sous = {(5, 5): ("explorer.exe", "documents"), (50, 60): ("cmd.exe", "invite")}
        with Fenetre(programme="explorer.exe", titre="documents"), \
                mock.patch.object(pr, "_fenetre_sous", side_effect=lambda x, y: sous[(x, y)]), \
                self.assertRaises(pg.Refus):
            pr.verifier("Move", {"loc": [5, 5], "drag": True, "from_loc": [50, 60]})


# ---- 1 et 8. le contrôle avant chaque outil (serveur MCP simulé) -----------------------------------------------------
def _modules_simules() -> dict:
    """Juste assez de fastmcp, mcp et du contrôle de la souris pour charger control_notifications.py sous Linux."""
    class ToolError(Exception):
        pass

    class ControlBlocked(Exception):
        def __init__(self, code, status):
            super().__init__(code)
            self.code, self.status = code, status

    m = {}
    for nom in ("fastmcp", "fastmcp.exceptions", "fastmcp.server", "fastmcp.server.middleware",
                "fastmcp.server.dependencies", "mcp", "mcp.types", "windows_mcp.desktop.control",
                "windows_mcp.desktop.control_ledger", "windows_mcp.pocketgeist.panneau"):
        m[nom] = types.ModuleType(nom)
    m["fastmcp.exceptions"].ToolError = ToolError
    m["fastmcp.server.middleware"].Middleware = object
    m["fastmcp.server.middleware"].MiddlewareContext = object
    m["fastmcp.server.dependencies"].get_http_headers = lambda include_all=True: {}
    m["mcp.types"].TextContent = lambda **k: k
    m["windows_mcp.desktop.control"].ControlBlocked = ControlBlocked
    m["windows_mcp.desktop.control_ledger"].InputUnavailable = type("InputUnavailable", (Exception,), {})
    m["windows_mcp.pocketgeist.panneau"].traversable = lambda v: None
    outils = types.ModuleType("windows_mcp.tools")
    outils.__path__ = [str(RACINE / "windows_mcp" / "tools")]
    m["windows_mcp.tools"] = outils
    return m


class Controleur:
    _last_physical_event = 0.0

    def status(self):
        return {"state": "ai", "generation": 0}

    def begin_call(self, nom):
        return 1

    def checkpoint(self, jeton):
        pass

    def end_call(self, jeton):
        pass

    def ceder(self):
        pass


class TestPorte(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(sys.modules, _modules_simules())
        p.start()
        self.addCleanup(p.stop)
        sys.modules.pop("windows_mcp.tools.control_notifications", None)
        import windows_mcp.tools.control_notifications as cn

        self.addCleanup(sys.modules.pop, "windows_mcp.tools.control_notifications", None)
        self.cn = cn
        self.porte = cn.ControlToolGate(Controleur(), types.SimpleNamespace(remember=lambda c: None))
        for cible, valeur in ((pg.seance, "avant_outil"), (pg.seance, "annoncer"), (pg.seance, "apres_outil")):
            q = mock.patch.object(cible, valeur, lambda *a, **k: None)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(pg.seance, "note_personne", lambda *a, **k: "")
        q.start()
        self.addCleanup(q.stop)

    def appel(self, nom, args):
        ctx = types.SimpleNamespace(message=types.SimpleNamespace(name=nom, arguments=args), fastmcp_context=None)
        vus = []

        async def suite(c):
            vus.append(dict(c.message.arguments))
            return types.SimpleNamespace(content=[])

        return asyncio.run(self.porte._pg_appel(ctx, suite)), vus

    def test_protections_revues_juste_avant_le_geste(self):
        appels = []

        def verifier(nom, args):
            appels.append(nom)
            if len(appels) >= 2:  # la fenêtre a changé pendant l'attente du tour
                raise pg.Refus("CONSOLE_PROTEGEE: un terminal est passé devant")

        with mock.patch.object(pr, "verifier", side_effect=verifier):
            with self.assertRaises(Exception) as r:
                self.appel("Type", {"loc": [5, 5], "text": "calc"})
        self.assertIn("CONSOLE_PROTEGEE", str(r.exception))
        self.assertEqual(len(appels), 2)

    def test_geste_permis_passe(self):
        with mock.patch.object(pr, "verifier", return_value=None) as v:
            _, vus = self.appel("Type", {"loc": [5, 5], "text": "calc"})
        self.assertEqual(len(vus), 1)
        self.assertEqual(v.call_count, 2)

    def test_lancement_attend_le_play(self):
        with mock.patch.object(pr, "verifier", return_value=None), \
                mock.patch.object(actions, "autoriser_lancement", return_value=("PAUSE: pas encore", "x")):
            with self.assertRaises(Exception) as r:
                self.appel("App", {"mode": "launch_executable", "executable": "powershell", "args": ["-c", "calc"]})
        self.assertIn("PAUSE", str(r.exception))

    def test_lancement_autorise_exactement(self):
        with mock.patch.object(pr, "verifier", return_value=None), \
                mock.patch.object(actions, "autoriser_lancement", return_value=(None, "C:\\Windows\\notepad.exe")), \
                mock.patch.object(pg.seance, "lancement_autorise", None):
            _, vus = self.appel("App", {"mode": "launch_executable", "executable": "notepad", "args": '["a.txt"]'})
            self.assertEqual(vus[0]["executable"], "C:\\Windows\\notepad.exe")
            self.assertEqual(vus[0]["args"], ["a.txt"])
            self.assertEqual(pg.seance.lancement_autorise, ("C:\\Windows\\notepad.exe", ("a.txt",), None))

    def test_refus_du_lancement(self):
        with mock.patch.object(pr, "verifier", return_value=None), \
                mock.patch.object(actions, "autoriser_lancement", side_effect=pg.Refus("REGLAGES_PROTEGES: non")):
            with self.assertRaises(Exception) as r:
                self.appel("App", {"mode": "launch_executable", "executable": "pocketgeist-pc"})
        self.assertIn("REGLAGES_PROTEGES", str(r.exception))


if __name__ == "__main__":
    unittest.main()
