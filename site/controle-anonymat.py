#!/usr/bin/env python3
"""Aucune trace personnelle dans ce qui devient public : à lancer avant chaque envoi et chaque publication (27/12/2026).

  controle-anonymat.py git <dépôt>          tout l'historique (messages, auteurs, contenus) de main et des étiquettes
  controle-anonymat.py fichiers <chemin>…   des fichiers à publier, archives et installateur (.exe) ouverts

Les mots à chercher (une expression par ligne) sont dans un fichier privé, jamais dans ce dépôt : ~/.config/pocketgeist/
anonymat.txt, ou $POCKETGEIST_ANONYMAT. Sans ce fichier (chez un contributeur), le contrôle ne dit rien. Code 1 : trouvé.
Leçon : un prénom dans un commentaire, et le nom d'un compte Windows écrit par un outil dans un fichier de l'installateur."""
import io
import os
import re
import subprocess
import sys
import zipfile
import zlib


def motif():
    p = os.environ.get("POCKETGEIST_ANONYMAT") or os.path.expanduser("~/.config/pocketgeist/anonymat.txt")
    if not os.path.exists(p):
        return None
    mots = [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    return re.compile("|".join(f"(?:{m})" for m in mots).encode(), re.I) if mots else None


def fouiller(nom, d, m, prof=0):
    t = [(nom, d[max(0, x.start() - 30):x.end() + 20]) for x in m.finditer(d)]
    if d.count(b"\0") > len(d) // 4:   # textes de Windows (UTF-16)
        t += [(nom, x.group()) for x in m.finditer(d.replace(b"\0", b""))]
    if prof < 3 and d[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(d))
        for n in z.namelist():
            t += fouiller(nom + "!" + n, z.read(n), m, prof + 1)
    elif prof == 0 and d[:2] == b"MZ":   # installateur : morceaux compressés l'un après l'autre
        for x in re.finditer(rb"\x78[\x01\x9c\xda]", d):
            try:
                c = zlib.decompressobj().decompress(d[x.start():], 60_000_000)
            except zlib.error:
                continue
            if len(c) > 200:
                t += fouiller(f"{nom}@{x.start()}", c, m, 1)
    return t


def main():
    m = motif()
    if m is None:
        return 0
    if sys.argv[1] == "git":
        d = subprocess.run(["git", "-C", sys.argv[2], "log", "main", "--tags", "-p", "--text", "--format=%an %ae %cn %ce %B"], capture_output=True).stdout
        trouve = fouiller("historique", d, m, 3)
    else:
        trouve = [x for p in sys.argv[2:] for x in fouiller(os.path.basename(p), open(p, "rb").read(), m)]
    for nom, extrait in trouve[:20]:
        print("TRACE PERSONNELLE", nom, repr(extrait)[:140])
    print("anonymat :", "ARRÊT, " + str(len(trouve)) + " trace(s)" if trouve else "rien trouvé")
    return 1 if trouve else 0


if __name__ == "__main__":
    sys.exit(main())
