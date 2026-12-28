"""Changer de connecteur, ou quitter son compte : le partage d'écran ne reste pas branché sur l'ancien (28/12/2026)."""
import asyncio
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from windows_mcp import pocketgeist as _pg  # noqa: E402
from windows_mcp.pocketgeist import connecteur, partage  # noqa: E402


def attendre(cond, s=5.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.02)
    return cond()


class Serveur:
    """Un connecteur réduit au tunnel : note ce qui s'ouvre et ce qui se ferme."""

    def __init__(self):
        self.ouverts, self.fermes, self.port = 0, 0, 0
        self.boucle = asyncio.new_event_loop()
        pret = threading.Event()

        async def tunnel(ws):
            self.ouverts += 1
            try:
                async for _ in ws:
                    pass
            finally:
                self.fermes += 1

        async def servir():
            import websockets

            s = await websockets.serve(tunnel, "127.0.0.1", 0)
            self.port = s.sockets[0].getsockname()[1]
            pret.set()

        def fil():
            asyncio.set_event_loop(self.boucle)
            self.boucle.run_until_complete(servir())
            self.boucle.run_forever()

        threading.Thread(target=fil, daemon=True).start()
        assert pret.wait(5)


@pytest.fixture
def relie(monkeypatch):
    un, deux = Serveur(), Serveur()
    r = dict(_pg.R, compte="t•••@exemple.fr", compte_nom="PC", partage_actif=True, connecteur_adresse=f"ws://127.0.0.1:{un.port}")
    monkeypatch.setattr(_pg, "R", r)
    monkeypatch.setattr(_pg, "regler", lambda **v: r.update(v))
    monkeypatch.setattr(connecteur, "adresse", lambda: r["connecteur_adresse"])
    monkeypatch.setattr(connecteur, "inscrire", lambda: None)
    monkeypatch.setattr(connecteur, "_identite", lambda: {"id": "a", "secret": "b"})
    partage.demarrer()
    assert attendre(lambda: un.ouverts == 1 and partage.etat["tunnel"] == "relie")
    yield r, un, deux
    partage.arreter()
    assert attendre(lambda: not partage._fil.is_alive())


def test_changer_d_adresse_ferme_le_partage_et_oublie_le_compte(relie):
    r, un, deux = relie
    connecteur.changer_adresse(f"ws://127.0.0.1:{deux.port}")
    assert r["compte"] == "" and r["compte_nom"] == ""
    assert attendre(lambda: un.fermes == 1)
    r["compte"] = "t•••@exemple.fr"   # connecté à un compte sur le nouveau
    partage.demarrer()
    assert attendre(lambda: deux.ouverts == 1, 8)
    assert un.ouverts == 1


def test_retire_du_compte_depuis_un_autre_appareil(relie, monkeypatch):
    r, un, _ = relie
    monkeypatch.setattr(connecteur, "_appel_compte", lambda *_: {"compte": "", "appareils": []})
    connecteur.compte_appareils()
    assert r["compte"] == ""
    assert attendre(lambda: un.fermes == 1)
