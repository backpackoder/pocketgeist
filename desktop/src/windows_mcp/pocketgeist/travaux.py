"""Plusieurs IA en même temps (29/12/2026) : ce que chacune fait, où, et ce que la personne peut lui dire. Une seule bulle
les montre toutes (panneau.py) : leur nombre sur le fantôme, et leur liste quand on le touche. Avec une seule, rien ne change.
Les IA des autres appareils du compte arrivent par la liaison du connecteur : ce qu'elles font, jamais leur écran."""
from __future__ import annotations

import threading
import time

from windows_mcp import pocketgeist as _pg

ETATS = ("demande", "a_toi", "question", "pause", "travaille")
OUBLI = 300.0
_autres: dict[str, tuple[float, list[dict]]] = {}
_verrou = threading.Lock()
question_ouverte = ""   # la question d'une IA à côté que montre la page des échanges


def attend(t: dict) -> bool:
    """L'IA ne peut pas continuer sans la personne."""
    return t["etat"] in ("demande", "a_toi", "question")


def gestes(t: dict) -> tuple[str, ...]:
    """Sur un autre appareil, on peut seulement ralentir l'IA ou aller voir : ✓ et ▶ se touchent là où elle travaille, parce
    que la personne est peut-être en train d'y taper quelque chose."""
    if t["lieu"] in ("telephone", "pc"):
        return {"demande": ("voir", "refuser"), "travaille": ("voir", "pause", "arret")}.get(t["etat"], ("voir", "arret"))
    return {"demande": ("refuser", "valider"), "question": ("repondre", "arret"), "a_toi": ("voir", "fini", "arret"),
            "pause": ("voir", "lecture", "arret")}.get(t["etat"], ("voir", "pause", "arret"))


def du_cloud(cle: str, r: dict | None) -> dict | None:
    """L'état d'un navigateur du cloud (réponse de /suivre) ; None : libre."""
    r = r or {}
    if r.get("etat") == "demande":
        etat, dit = "demande", r.get("raison")
    elif r.get("etat") == "accepte":
        p = r.get("pause")
        etat = {None: "travaille", "": "travaille", "a_toi": "a_toi", "question": "question"}.get(p, "pause")
        dit = {"a_toi": r.get("a_toi"), "question": (r.get("question") or {}).get("texte")}.get(etat) or ((r.get("annonces") or [""])[-1])
    else:
        return None
    return {"cle": cle, "lieu": "cloud", "nom": str(r.get("nom") or "").strip()[:40] or _pg.texte("Cloud", "Cloud", "Nube"),
            "ia": str(r.get("ia") or ""), "texte": str(dit or "").strip()[:220], "etat": etat, "principal": False}


def principal() -> dict | None:
    """Le travail que montre la bulle elle-même."""
    s = _pg.seance
    if not (s.active() or s.demande_en_cours()):
        return None
    if s.demande_en_cours() or s.demande_droit:
        etat, dit = "demande", (s.demande_droit or {}).get("raison") or s.raison_demande
    elif s.pause in ("a_toi", "question"):
        etat, dit = s.pause, s.a_toi_texte if s.pause == "a_toi" else s.question_texte
    else:
        etat, dit = ("pause" if s.pause else "travaille"), (s.annonces[-1] if s.annonces else "")
    from windows_mcp.pocketgeist import distant

    return {"cle": "p", "lieu": "cloud" if s.distant else "ecran", "ia": s.qui(), "texte": str(dit or "")[:220], "etat": etat, "principal": True,
            "nom": (distant.nom or _pg.texte("Cloud", "Cloud", "Nube")) if s.distant else _pg.texte("Ce PC", "This PC", "Este PC")}


def liste() -> list[dict]:
    """Toutes les IA qui travaillent pour la personne, celle de la bulle d'abord ; vide si la bulle n'a rien à montrer."""
    p = principal()
    if not p:
        return []
    from windows_mcp.pocketgeist import distant

    t = time.monotonic()
    with _verrou:
        ailleurs = [x for _, (a, l) in sorted(_autres.items()) if t - a < OUBLI for x in l]
    return [p] + distant.travaux() + ailleurs


def pour_les_autres() -> list[dict]:
    p = principal()
    if not p or p["lieu"] != "ecran":
        return []
    return [{"cle": "p", "lieu": "ecran", "ia": p["ia"][:40], "texte": p["texte"], "etat": p["etat"]}]


def recevoir(p: dict) -> None:
    a = p.get("appareil") or {}
    i = str(a.get("id") or "")
    if not i:
        return
    l = [{"cle": f"{i}/{x.get('cle')}", "lieu": "pc" if a.get("genre") == "pc" else "telephone", "nom": str(a.get("nom") or "")[:40],
          "ia": str(x.get("ia") or "")[:40], "texte": str(x.get("texte") or "")[:220], "etat": x["etat"], "principal": False}
         for x in (p.get("travaux") or [])[:4] if isinstance(x, dict) and x.get("etat") in ETATS]
    with _verrou:
        if l:
            _autres[i] = (time.monotonic(), l)
        else:
            _autres.pop(i, None)


def oublier_les_autres() -> None:
    with _verrou:
        _autres.clear()


def ordre_recu(p: dict) -> None:
    """Un geste venu d'un autre appareil du compte : seulement pour ralentir l'IA d'ici."""
    s = _pg.seance
    if p.get("cle") != "p" or s.distant:
        return
    quoi = p.get("quoi")
    if quoi == "non" and s.demande_en_cours():
        s.refuser()
    elif quoi == "non" and s.demande_droit:   # une autorisation demandée en cours de séance
        s.repondre_droit("non")
    elif quoi == "arret" and s.active():
        s.arreter()
    elif quoi == "pause" and s.active() and s.pause is None:
        s.mettre_en_pause("manuelle")


def agir(t: dict, geste: str) -> None:
    """Un bouton de la liste, pour une IA qui n'est pas celle de la bulle."""
    global question_ouverte
    from windows_mcp.pocketgeist import connecteur, distant, fenetre

    if t["lieu"] in ("telephone", "pc"):
        appareil, _, cle = t["cle"].partition("/")
        if geste == "voir":
            threading.Thread(target=connecteur.compte_ouvrir, args=(appareil,), daemon=True).start()
        else:
            connecteur.envoyer({"ordre": {"appareil": appareil, "cle": cle, "quoi": {"pause": "pause", "refuser": "non"}.get(geste, "arret")}})
    elif geste == "voir":
        distant.montrer(t["cle"])
        threading.Thread(target=fenetre.ouvrir, args=("ecran",), daemon=True).start()
    elif geste == "repondre":
        question_ouverte = t["cle"]
        threading.Thread(target=fenetre.ouvrir, args=("question",), daemon=True).start()
    else:
        distant.repondre({"valider": "oui", "refuser": "non", "pause": "pause", "lecture": "reprendre", "fini": "reprendre"}.get(geste, "arret"),
                         base=distant.base_de(t["cle"]))


# ---- le dessin de la liste (Pillow) --------------------------------------------------------------------------------
LARGEUR, LIGNE = 384, 62


def dessiner(l: list[dict], survol: str = ""):
    """L'image de la liste et ses zones : [(gauche, haut, droite, bas, clé, geste)] ; geste « ouvrir » : l'IA de la bulle."""
    from PIL import Image, ImageDraw, ImageFont

    from windows_mcp.pocketgeist.panneau import _image_bouton

    def police(nom, n):
        try:
            return ImageFont.truetype(nom, n)
        except OSError:
            return ImageFont.load_default(n)

    petit, normal = police("seguisb.ttf", 12), police("segoeui.ttf", 14)
    l = sorted(l, key=lambda t: 0 if attend(t) else 1)[:5]
    h = LIGNE * len(l) + 12
    im = Image.new("RGBA", (LARGEUR * 3, h * 3), (0, 0, 0, 0))   # dessiné en grand puis réduit : bords lisses
    ImageDraw.Draw(im).rounded_rectangle((1, 1, LARGEUR * 3 - 2, h * 3 - 2), radius=54, fill=(20, 17, 32, 245), outline=(124, 92, 250, 245), width=4)
    im = im.resize((LARGEUR, h), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    t = _pg.texte
    mots = {"demande": t("demande ton accord", "asks to start", "pide tu permiso"), "a_toi": t("à toi", "your turn", "te toca"),
            "question": t("a une question", "has a question", "tiene una pregunta"), "pause": t("en pause", "paused", "en pausa")}
    fonds = {"valider": "#22a06b", "fini": "#22a06b", "lecture": "#22a06b", "refuser": "#e5484d", "arret": "#e5484d", "repondre": "#7c5cfa"}

    def couper(texte, f, large):
        if d.textlength(texte, font=f) <= large:
            return texte
        while texte and d.textlength(texte + "…", font=f) > large:
            texte = texte[:-1]
        return texte.rstrip() + "…"

    zones = []
    for i, x in enumerate(l):
        y = 6 + i * LIGNE
        if i:
            d.line((14, y, LARGEUR - 14, y), fill=(52, 48, 66, 245))
        couleur = (255, 196, 64, 255) if attend(x) else (185, 168, 255, 255)
        _icone(d, x["lieu"], 26, y + LIGNE // 2, couleur)
        g = () if x["principal"] else gestes(x)
        droite = LARGEUR - 12
        for nom in reversed(g):
            cle = f"{x['cle']}|{nom}"
            b = 40 if survol == cle else 36
            bouton = _image_bouton("valider" if nom == "fini" else nom, fonds.get(nom, "#3a3154"), taille=b)
            im.alpha_composite(bouton, (droite - 18 - b // 2, y + (LIGNE - b) // 2))
            zones.append((droite - 38, y + 8, droite + 2, y + LIGNE - 8, x["cle"], nom))
            droite -= 42
        if x["principal"]:
            if survol == x["cle"] + "|ouvrir":
                d.rounded_rectangle((6, y + 4, LARGEUR - 7, y + LIGNE - 4), radius=12, outline=(90, 84, 110, 245))
            d.line([(droite - 12, y + 25), (droite - 6, y + 31), (droite - 12, y + 37)], fill=(255, 255, 255, 200), width=2)
            zones.append((0, y, LARGEUR, y + LIGNE, x["cle"], "ouvrir"))
            droite -= 20
        large = droite - 52
        d.text((46, y + 12), couper(" · ".join(m for m in (x["nom"], mots.get(x["etat"], x["ia"])) if m), petit, large), font=petit, fill=couleur)
        if x["texte"]:
            d.text((46, y + 30), couper(x["texte"].replace("\n", " "), normal, large), font=normal, fill=(255, 255, 255, 255))
    return im, zones


def _icone(d, lieu, cx, cy, c) -> None:
    if lieu == "cloud":
        d.ellipse((cx - 10, cy - 2, cx, cy + 7), fill=c)
        d.ellipse((cx - 6, cy - 8, cx + 5, cy + 4), fill=c)
        d.ellipse((cx, cy - 4, cx + 10, cy + 7), fill=c)
        d.rectangle((cx - 5, cy + 2, cx + 5, cy + 7), fill=c)
    elif lieu == "telephone":
        d.rounded_rectangle((cx - 6, cy - 10, cx + 6, cy + 10), radius=3, outline=c, width=2)
        d.line((cx - 2, cy + 6, cx + 2, cy + 6), fill=c, width=2)
    else:
        d.rounded_rectangle((cx - 10, cy - 8, cx + 10, cy + 5), radius=2, outline=c, width=2)
        d.line((cx - 5, cy + 9, cx + 5, cy + 9), fill=c, width=2)
