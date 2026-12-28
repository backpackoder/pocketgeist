"""« Mon serveur » : la clé d'un serveur ne part pas chez un autre, et un essai raté ne change rien (28/12/2026)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from windows_mcp import pocketgeist as _pg  # noqa: E402
from windows_mcp.pocketgeist import assistant, reseau  # noqa: E402


class Reponse:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b'{"ia": "Claude"}'


@pytest.fixture
def relie(tmp_path, monkeypatch):
    r = dict(_pg.R, assistant_moteur="serveur", assistant_serveur="http://100.64.0.1:8790", assistant_nom="Avant")
    monkeypatch.setattr(_pg, "R", r)
    monkeypatch.setattr(_pg, "regler", lambda **v: r.update(v))
    monkeypatch.setattr(assistant, "FICHIER_JETON_SERVEUR", tmp_path / "jeton.bin")
    monkeypatch.setattr(assistant, "_dpapi", lambda b, chiffrer: b)
    (tmp_path / "jeton.bin").write_bytes(b"ancienne")
    vus = []

    def ouvrir(req, timeout=0):
        vus.append((req.full_url, req.get_header("Authorization")))
        if "absent" in req.full_url:
            raise OSError("injoignable")
        return Reponse()
    monkeypatch.setattr(reseau.ouvreur, "open", ouvrir)
    return r, vus, tmp_path / "jeton.bin"


def test_un_autre_serveur_ne_recoit_pas_l_ancienne_cle(relie):
    r, vus, jeton = relie
    assert "erreur" not in assistant.commande({"quoi": "serveur", "url": "http://autre.example:8790", "jeton": ""})
    assert vus == [("http://autre.example:8790/etat", None)]
    assert r["assistant_serveur"] == "http://autre.example:8790" and not jeton.exists()


def test_le_meme_serveur_garde_sa_cle(relie):
    _, vus, jeton = relie
    assistant.commande({"quoi": "serveur", "url": "100.64.0.1:8790/", "jeton": ""})
    assert vus[0][1] == "Bearer ancienne" and jeton.read_bytes() == b"ancienne"


def test_un_essai_rate_ne_change_rien(relie):
    r, _, jeton = relie
    assert assistant.commande({"quoi": "serveur", "url": "http://absent.example", "jeton": "nouvelle"}) == {"erreur": "serveur"}
    assert r["assistant_serveur"] == "http://100.64.0.1:8790" and r["assistant_nom"] == "Avant"
    assert jeton.read_bytes() == b"ancienne"
