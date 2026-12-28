"""Les petits fichiers du PC : une lecture ratée un instant n'efface jamais ce qui était enregistré (audit du 28/12/2026)."""

import json
import threading
from pathlib import Path

import pytest

from windows_mcp.pocketgeist import assistant, fichiers, jetons, navigateur


@pytest.fixture
def tenu(monkeypatch):
    """Un autre programme tient le fichier : les n premières lectures échouent (comme sous Windows)."""
    monkeypatch.setattr(fichiers, "PAUSE", 0.001)
    vraies = {n: getattr(Path, n) for n in ("read_bytes", "read_text")}

    def poser(fichier, n):
        reste = [n]

        def fausse(nom):
            def lire(self, *a, **k):
                if self == fichier and reste[0] > 0:
                    reste[0] -= 1
                    raise PermissionError("tenu")
                return vraies[nom](self, *a, **k)
            return lire
        for nom in vraies:
            monkeypatch.setattr(Path, nom, fausse(nom))
    return poser


@pytest.mark.parametrize("fois", [1, 1000])
def test_les_acces_des_clients_restent(tmp_path, monkeypatch, tenu, fois):
    f = tmp_path / "mcp-jetons.json"
    f.write_text(json.dumps({"serveur": "a", "pocketgeist": "b"}))
    monkeypatch.setattr(jetons, "FICHIER", f)
    tenu(f, fois)
    try:
        jetons.creer("nouveau")
    except OSError:
        pass
    monkeypatch.undo()
    assert json.loads(f.read_text())["serveur"] == "a"


@pytest.mark.parametrize("fois", [1, 1000])
def test_les_conversations_restent(tmp_path, monkeypatch, tenu, fois):
    f = tmp_path / "s.json"
    f.write_text(json.dumps([{"id": "a", "messages": []}, {"id": "b", "messages": []}]))
    monkeypatch.setattr(assistant, "FICHIER_SESSIONS", f)
    tenu(f, fois)
    try:
        assistant.commande({"quoi": "supprimer", "id": "a"})
    except OSError:
        pass
    monkeypatch.undo()
    assert "b" in [x["id"] for x in json.loads(f.read_text())]


@pytest.mark.parametrize("fois", [1, 1000])
def test_les_sessions_du_navigateur_restent(tmp_path, monkeypatch, tenu, fois):
    monkeypatch.setattr(navigateur, "dossier", lambda: tmp_path)
    s = navigateur.creer("Session")
    f = navigateur._fichier()
    tenu(f, fois)
    try:
        navigateur.creer("Session")
    except OSError:
        pass
    monkeypatch.undo()
    assert s["id"] in [x["id"] for x in json.loads(f.read_text())]


def test_un_fichier_abime_est_garde_a_cote(tmp_path):
    f = tmp_path / "x.json"
    f.write_text('[{"id": "a"')
    assert fichiers.lire(f, []) == []
    assert (tmp_path / "x.json.abime").read_text() == '[{"id": "a"'
    assert fichiers.lire(f, []) == []


def test_deux_fils_ne_se_perdent_rien(tmp_path, monkeypatch):
    monkeypatch.setattr(navigateur, "dossier", lambda: tmp_path)
    fils = [threading.Thread(target=navigateur.creer, args=("Session",)) for _ in range(12)]
    [t.start() for t in fils]
    [t.join() for t in fils]
    assert len({s["nom"] for s in navigateur.toutes()}) == 12
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("fois", [1, 1000])
def test_le_pc_ne_se_reinscrit_pas_quand_son_identite_est_tenue(tmp_path, monkeypatch, tenu, fois):
    """Une réinscription en faisait un nouvel appareil : compte et liaisons perdus."""
    from windows_mcp.pocketgeist import connecteur

    f = tmp_path / "connecteur.bin"
    f.write_text(json.dumps({"id": "ancien", "secret": "s", "adresse": connecteur.adresse()}))
    monkeypatch.setattr(connecteur, "FICHIER", f)
    monkeypatch.setattr(assistant, "_dpapi", lambda b, chiffrer: b)
    monkeypatch.setattr(connecteur, "_appel", lambda *a, **k: {"appareil_id": "nouveau", "secret": "x"})
    tenu(f, fois)
    try:
        connecteur._inscrire()
    except OSError:
        pass
    connecteur.comptes()   # l'état de la fenêtre ne tombe pas en panne
    monkeypatch.undo()
    assert json.loads(f.read_text())["id"] == "ancien"


@pytest.mark.parametrize("fois", [6, 1000])
def test_reglages_tenus_au_demarrage(tmp_path, monkeypatch, tenu, fois):
    from windows_mcp import pocketgeist as pg

    f = tmp_path / "r.json"
    f.write_text(json.dumps({"compte": "moi", "distant_jeton": "j"}))
    for nom, v in (("FICHIER_REGLAGES", f), ("DOSSIER", tmp_path), ("ANCIEN_FICHIER", tmp_path / "x.toml"), ("R", dict(pg.DEFAUTS)),
                   ("_deja_lus", False), ("_a_relire", False)):
        monkeypatch.setattr(pg, nom, v, raising=False)
    tenu(f, fois)
    pg.relire_reglages()
    pg.regler(texte_visible=False)
    assert pg.R["texte_visible"] is False
    monkeypatch.undo()
    d = json.loads(f.read_text())
    assert d["compte"] == "moi" and d["distant_jeton"] == "j"


def test_reglages_abimes_gardes_a_cote(tmp_path, monkeypatch):
    from windows_mcp import pocketgeist as pg

    f = tmp_path / "r.json"
    f.write_text('{"compte": "moi", ')
    for nom, v in (("FICHIER_REGLAGES", f), ("DOSSIER", tmp_path), ("ANCIEN_FICHIER", tmp_path / "x.toml"), ("R", dict(pg.DEFAUTS)),
                   ("_deja_lus", False), ("_a_relire", False)):
        monkeypatch.setattr(pg, nom, v, raising=False)
    pg.relire_reglages()
    pg.regler(texte_visible=True)
    assert "moi" in (tmp_path / "r.json.abime").read_text()
    assert json.loads(f.read_text())["texte_visible"] is True


def test_adresse_changee_pendant_l_inscription(tmp_path, monkeypatch):
    """La fiche reçue d'un connecteur ne sert pas chez un autre : il la refuserait sans fin."""
    from windows_mcp.pocketgeist import connecteur

    f, a = tmp_path / "connecteur.bin", ["https://un"]
    monkeypatch.setattr(connecteur, "FICHIER", f)
    monkeypatch.setattr(connecteur, "adresse", lambda: a[0])
    monkeypatch.setattr(assistant, "_dpapi", lambda b, chiffrer: b)

    def appel(*_, **__):
        a[0] = "https://deux"
        return {"appareil_id": "n", "secret": "x"}
    monkeypatch.setattr(connecteur, "_appel", appel)
    connecteur._inscrire()
    assert connecteur._identite() == {}
