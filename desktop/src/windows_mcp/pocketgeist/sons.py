"""Pocketgeist Desktop : sons du pilotage (comme sur le téléphone). Début : deux notes qui montent ; fin : deux notes qui
descendent ; demande d'accord : une note. Réglage « Sons du pilotage » (activé par défaut)."""

from __future__ import annotations

import io
import math
import struct
import threading
import wave

FREQ = 22050


def _ton(notes: list[tuple[float, float]], volume: float = 0.22) -> bytes:
    echantillons = bytearray()
    for frequence, duree in notes:
        n = int(FREQ * duree)
        for i in range(n):
            enveloppe = min(1.0, i / (FREQ * 0.01)) * min(1.0, (n - i) / (FREQ * 0.06))  # attaque et fin douces
            v = math.sin(2 * math.pi * frequence * i / FREQ) * volume * enveloppe
            echantillons += struct.pack("<h", int(v * 32767))
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FREQ)
        w.writeframes(bytes(echantillons))
    return tampon.getvalue()


_SONS: dict[str, bytes] = {}


def _jouer(nom: str, notes: list[tuple[float, float]]) -> None:
    from windows_mcp import pocketgeist as _pg

    if not _pg.R.get("sons", True):
        return

    def jouer() -> None:
        try:
            import winsound

            if nom not in _SONS:
                _SONS[nom] = _ton(notes)
            winsound.PlaySound(_SONS[nom], winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except Exception:
            pass

    threading.Thread(target=jouer, name="pocketgeist-son", daemon=True).start()


def debut() -> None:
    _jouer("debut", [(660, 0.12), (880, 0.16)])


def fin() -> None:
    _jouer("fin", [(880, 0.12), (587, 0.18)])


def demande() -> None:
    _jouer("demande", [(740, 0.18)])


def a_toi() -> None:
    """C'est à la personne d'agir : plus marqué qu'une demande."""
    _jouer("a_toi", [(880, 0.11), (1175, 0.11), (880, 0.11), (1175, 0.16)])
