#!/usr/bin/env python3
"""Icônes de Pocketgeist à partir de la source unique `identite/icone.svg` (sans dépendance).

Génère la bulle ronde et l'icône ronde de l'appli de Pocketgeist PC (`pocketgeist-pc/src/windows_mcp/pocketgeist/icone.py`), l'icône du connecteur (`connecteur-cloudflare/src/icone.js` : servie en /favicon.ico, /icon.png, /icon.svg et
annoncée à l'appli Claude) et `identite/icone-192.png`.
Changer le logo : modifier `identite/icone.svg` (et les mêmes formes dans
`app/src/main/res/drawable/ic_pocketgeist_*.xml`), puis `python3 outils/icones.py` et republier le connecteur.

Sous-ensemble SVG compris : rect (rx), path (M L H V A Q Z, absolus et relatifs), fill (couleur ou dégradé linéaire),
fill-rule, stroke simple. Rendu par sur-échantillonnage 4×4.
"""
import base64
import json
import math
import os
import re
import struct
import zlib
import xml.etree.ElementTree as ET

ICI = os.path.dirname(os.path.abspath(__file__))
SVG = os.path.join(ICI, "..", "identite", "icone.svg")
NS = "{http://www.w3.org/2000/svg}"


def couleur(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def arc(x1, y1, rx, ry, grand, sens, x2, y2):
    """Arc elliptique (sans rotation) en points, d'après la paramétrisation SVG."""
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    l = (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry)
    if l > 1:
        rx, ry = rx * math.sqrt(l), ry * math.sqrt(l)
    num = rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx
    den = rx * rx * dy * dy + ry * ry * dx * dx
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if grand == sens:
        k = -k
    cx, cy = k * rx * dy / ry + (x1 + x2) / 2, -k * ry * dx / rx + (y1 + y2) / 2
    a1 = math.atan2((y1 - cy) / ry, (x1 - cx) / rx)
    a2 = math.atan2((y2 - cy) / ry, (x2 - cx) / rx)
    da = a2 - a1
    if sens and da < 0:
        da += 2 * math.pi
    if not sens and da > 0:
        da -= 2 * math.pi
    return [(cx + rx * math.cos(a1 + da * j / 24), cy + ry * math.sin(a1 + da * j / 24)) for j in range(1, 25)]


def chemin(d):
    """Découpe un chemin SVG en polygones (listes de points)."""
    jetons = re.findall(r"[MmLlHhVvAaQqZz]|-?\d*\.?\d+(?:e-?\d+)?", d)
    polys, cour = [], []
    x = y = 0.0
    depart = (0.0, 0.0)
    i, cmd = 0, None

    def nb():
        nonlocal i
        v = float(jetons[i])
        i += 1
        return v

    while i < len(jetons):
        if re.match(r"[A-Za-z]", jetons[i]):
            cmd = jetons[i]
            i += 1
            if cmd in "Zz":
                if cour:
                    polys.append(cour)
                cour = []
                x, y = depart
                continue
        rel, c = cmd.islower(), cmd.upper()
        if c == "M":
            if cour:
                polys.append(cour)
            nx, ny = nb(), nb()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            cour, depart = [(x, y)], (x, y)
            cmd = "l" if rel else "L"
        elif c == "L":
            nx, ny = nb(), nb()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            cour.append((x, y))
        elif c == "H":
            nx = nb()
            x = x + nx if rel else nx
            cour.append((x, y))
        elif c == "V":
            ny = nb()
            y = y + ny if rel else ny
            cour.append((x, y))
        elif c == "Q":
            cx, cy, nx, ny = nb(), nb(), nb(), nb()
            if rel:
                cx, cy, nx, ny = x + cx, y + cy, x + nx, y + ny
            for k in range(1, 13):
                t = k / 12
                cour.append(((1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * nx,
                             (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ny))
            x, y = nx, ny
        elif c == "A":
            rx, ry, _rot, grand, sens, nx, ny = nb(), nb(), nb(), nb(), nb(), nb(), nb()
            if rel:
                nx, ny = x + nx, y + ny
            cour += arc(x, y, rx, ry, int(grand), int(sens), nx, ny)
            x, y = nx, ny
    if cour:
        polys.append(cour)
    return polys


def dedans(polys, px, py, pair):
    n = 0
    for p in polys:
        for j in range(len(p)):
            (xa, ya), (xb, yb) = p[j], p[(j + 1) % len(p)]
            if (ya > py) != (yb > py):
                xc = xa + (py - ya) * (xb - xa) / (yb - ya)
                if xc > px:
                    n += 1 if pair else (1 if yb > ya else -1)
    return (n % 2 == 1) if pair else n != 0


def pres_du_trait(polys, px, py, demi):
    for p in polys:
        for j in range(len(p) - 1):
            (xa, ya), (xb, yb) = p[j], p[j + 1]
            vx, vy = xb - xa, yb - ya
            t = max(0.0, min(1.0, ((px - xa) * vx + (py - ya) * vy) / ((vx * vx + vy * vy) or 1)))
            if math.hypot(px - (xa + t * vx), py - (ya + t * vy)) <= demi:
                return True
    return False


def rendre(taille, rond=False, lisere=True):
    """rond=True : variante ronde (bulle de Pocketgeist PC : avec liseré blanc ; icône d'appli : lisere=False),
    premier plan un peu moins agrandi."""
    racine = ET.parse(SVG).getroot()
    if rond:
        for g in racine.iter(NS + "g"):
            g.set("transform", (g.get("transform") or "").replace("scale(1.32)", "scale(1.2)"))
    vb = [float(v) for v in racine.get("viewBox").split()]
    degrades = {}
    for g in racine.iter(NS + "linearGradient"):
        arrets = [couleur(s.get("stop-color")) for s in g.findall(NS + "stop")]
        degrades[g.get("id")] = (float(g.get("x1", 0)), float(g.get("y1", 0)), float(g.get("x2", 1)), float(g.get("y2", 0)), arrets)
    formes = []

    def matrice(t):
        """translate(...) et scale(...) enchaînés, appliqués de droite à gauche comme en SVG."""
        m = (1.0, 0.0, 1.0, 0.0)  # (sx, tx, sy, ty) : x' = sx*x + tx
        for op, args in reversed(re.findall(r"(translate|scale)\(([^)]*)\)", t or "")):
            v = [float(a) for a in re.split(r"[ ,]+", args.strip())]
            if op == "translate":
                tx, ty = v[0], (v[1] if len(v) > 1 else 0.0)
                m = (m[0], m[1] + tx, m[2], m[3] + ty)
            else:
                sx, sy = v[0], (v[1] if len(v) > 1 else v[0])
                m = (m[0] * sx, m[1] * sx, m[2] * sy, m[3] * sy)
        return m

    elements = []
    for el in racine:
        if el.tag.replace(NS, "") == "g":
            m = matrice(el.get("transform"))
            elements += [(e, m) for e in el]
        else:
            elements.append((el, (1.0, 0.0, 1.0, 0.0)))
    for el, m in elements:
        tag = el.tag.replace(NS, "")
        if tag == "rect":
            w, h = float(el.get("width")), float(el.get("height"))
            if rond and lisere:  # liseré blanc puis disque du fond
                formes.append(("rect", (0.0, 0.0, w, h, w / 2), ET.Element("rect", {"fill": "#FFFFFF"})))
                formes.append(("rect", (3.5, 3.5, w - 7, h - 7, (w - 7) / 2), el))
            elif rond:  # disque du fond seul (icône d'appli ronde)
                formes.append(("rect", (1.0, 1.0, w - 2, h - 2, (w - 2) / 2), el))
            else:
                formes.append(("rect", (0.0, 0.0, w, h, float(el.get("rx", 0))), el))
        elif tag == "path":
            polys = [[(m[0] * x + m[1], m[2] * y + m[3]) for x, y in p] for p in chemin(el.get("d"))]
            if el.get("stroke-width"):
                el.set("stroke-width", str(float(el.get("stroke-width")) * m[0]))
            formes.append(("path", polys, el))
    ss = 4
    lignes = bytearray()
    for py_ in range(taille):
        lignes.append(0)
        for px_ in range(taille):
            r = g = b = a = 0
            for sy in range(ss):
                for sx in range(ss):
                    x = vb[0] + (px_ + (sx + 0.5) / ss) * vb[2] / taille
                    y = vb[1] + (py_ + (sy + 0.5) / ss) * vb[3] / taille
                    c = None
                    for genre, geo, el in formes:
                        if genre == "rect":
                            ox, oy, w, h, rx = geo
                            lx, ly = x - ox, y - oy
                            qx, qy = min(max(lx, rx), w - rx), min(max(ly, rx), h - rx)
                            if 0 <= lx <= w and 0 <= ly <= h and math.hypot(lx - qx, ly - qy) <= rx + 1e-9:
                                m = re.match(r"url\(#(.+)\)", el.get("fill", ""))
                                if m:
                                    x1, y1, x2, y2, arr = degrades[m.group(1)]
                                    t = ((lx / w - x1) * (x2 - x1) + (ly / h - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2)
                                    t = max(0.0, min(1.0, t))
                                    c = tuple(int(arr[0][k] + (arr[-1][k] - arr[0][k]) * t) for k in range(3))
                                else:
                                    c = couleur(el.get("fill"))
                        else:
                            remp = el.get("fill", "#000000")
                            if remp != "none" and dedans(geo, x, y, el.get("fill-rule") == "evenodd"):
                                c = couleur(remp)
                            if el.get("stroke") and pres_du_trait(geo, x, y, float(el.get("stroke-width", 1)) / 2):
                                c = couleur(el.get("stroke"))
                    if c:
                        r += c[0]; g += c[1]; b += c[2]; a += 1
            if a:
                lignes += bytes([r // a, g // a, b // a, 255 * a // (ss * ss)])
            else:
                lignes += b"\0\0\0\0"

    def bloc(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", taille, taille, 8, 6, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress(bytes(lignes), 9)) + bloc(b"IEND", b""))


if __name__ == "__main__":
    png = rendre(192)
    svg = open(SVG, encoding="utf-8").read().strip()
    with open(os.path.join(ICI, "..", "connecteur-cloudflare", "src", "icone.js"), "w", encoding="utf-8") as f:
        f.write("// Généré par outils/icones.py depuis identite/icone.svg : ne pas modifier à la main.\n")
        f.write(f"export const ICONE_PNG = {json.dumps(base64.b64encode(png).decode())};\n")
        f.write(f"export const ICONE_SVG = {json.dumps(svg, ensure_ascii=False)};\n")
    with open(os.path.join(ICI, "..", "identite", "icone-192.png"), "wb") as f:
        f.write(png)
    # bulle ronde de Pocketgeist PC (dépôt voisin pocketgeist-pc, s'il est là)
    pc = os.path.join(ICI, "..", "..", "pocketgeist-pc", "src", "windows_mcp", "pocketgeist")
    if os.path.isdir(pc):
        bulle = rendre(64, rond=True)
        appli = rendre(256, rond=True, lisere=False)  # icône ronde de l'appli (menu Démarrer, barre des tâches, horloge)
        with open(os.path.join(pc, "icone.py"), "w", encoding="utf-8") as f:
            f.write("# Généré par pocketgeist/outils/icones.py depuis identite/icone.svg : ne pas modifier à la main.\n")
            f.write(f"BULLE_PNG = {json.dumps(base64.b64encode(bulle).decode())}\n")
            f.write(f"APPLI_PNG = {json.dumps(base64.b64encode(appli).decode())}\n")
        with open(os.path.join(ICI, "..", "identite", "appli-256.png"), "wb") as f:
            f.write(appli)
        with open(os.path.join(ICI, "..", "identite", "bulle-64.png"), "wb") as f:
            f.write(bulle)
    print("icônes générées :", len(png), "octets")
