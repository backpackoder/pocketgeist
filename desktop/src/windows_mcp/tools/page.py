"""Outil Page : la page web du navigateur par son code, grâce à l'extension Pocketgeist Desktop (24/11/2026).

Plus rapide et plus sûr que l'écran : liens avec leur adresse, boutons et champs par numéro ou sélecteur, onglets en
texte, téléchargements suivis. Mêmes règles que les autres outils : séance et accord dans la bulle, applis interdites,
mots de passe, pages de connexion, scripts (réglage « L'IA peut lancer du code dans une page web »).
"""
from __future__ import annotations

import json
import time
from typing import Literal

from mcp.types import ToolAnnotations

ACTIONS = Literal["onglets", "onglet", "ouvrir", "fermer_onglet", "retour", "lire", "texte", "cliquer", "ecrire",
                  "defiler", "attendre", "telechargements", "script"]

DESCRIPTION = (
    "Pocketgeist Desktop: use the web page in Chrome/Edge through its code (Pocketgeist browser extension), not the "
    "screen. Faster and more reliable than clicking: prefer it for any web page on this PC. Actions: "
    "onglets (list tabs: id, title, address, which one is shown); onglet {onglet} (show that tab); "
    "ouvrir {adresse, nouvel_onglet?} (open an address, waits for the page); retour; fermer_onglet {onglet?}; "
    "lire {cherche?, zone?, max?} (links WITH their href, buttons, fields, lists, checkboxes, each with a number n and a "
    "CSS selector, on-screen first; hidden menu links are listed too: go to their href with ouvrir instead of opening "
    "menus); texte {selecteur?, depuis?, max?} (the readable text of the page or of one part); "
    "cliquer {n | selecteur | texte}; ecrire {n | selecteur | champ, texte, entree?, ajouter?} (also lists and "
    "checkboxes); defiler {vers: haut|bas (one screen)|debut|fin | dy | n}; attendre {jusqu_a, secondes?} (until the address or the page "
    "shows this text); telechargements {depuis?: unix time, attendre?: seconds} (recent downloads, file path, state; "
    "with attendre it waits until they are finished); script {code} (JavaScript in the page, body of an async function, "
    "`return` a value; needs the setting console_ia). onglet = tab id (default: the tab shown). n numbers come from the "
    "last lire of that tab. Never write in a password field; a login page is validated by the person unless allowed."
)


def _ligne(e: dict) -> str:
    morceaux = [f"[{e.get('n')}] {e.get('sorte')}"]
    if e.get("texte"):
        morceaux.append(f"« {e['texte']} »")
    if e.get("href"):
        morceaux.append(f"→ {e['href']}")
    if e.get("type") and e.get("sorte") == "champ":
        morceaux.append(f"({e['type']})")
    if e.get("mot_de_passe"):
        morceaux.append("[mot de passe]")
    if e.get("sensible"):
        morceaux.append("[valeur sensible, non lue]")
    if "valeur" in e:
        morceaux.append(f"= « {e['valeur']} »")
    if "coche" in e:
        morceaux.append("[coché]" if e["coche"] else "[pas coché]")
    if e.get("options"):
        morceaux.append("options : " + " | ".join(e["options"]))
    if e.get("inactif"):
        morceaux.append("[inactif]")
    if e.get("cache"):
        morceaux.append("[caché]")
    elif e.get("hors_ecran"):
        morceaux.append("[hors écran]")
    morceaux.append(f"  sel: {e.get('selecteur')}")
    return " ".join(morceaux)


def _mise_en_forme(action: str, r) -> str:
    if action == "onglets" and isinstance(r, list):
        return "Onglets du navigateur :\n" + "\n".join(
            f"- onglet {t['onglet']}{' (affiché)' if t.get('affiche') else ''} : « {t.get('titre', '')} » {t.get('adresse', '')}"
            for t in r)
    if action == "lire" and isinstance(r, dict):
        tete = (f"Page « {r.get('titre', '')} » {r.get('adresse', '')} (onglet {r.get('onglet')}, défilée à "
                f"{r.get('defilement', 0)} %) : {len(r.get('elements') or [])} éléments sur {r.get('total', 0)}")
        if r.get("page_de_connexion"):
            tete += " ; page avec un champ mot de passe"
        return tete + "\n" + "\n".join(_ligne(e) for e in r.get("elements") or [])
    if action == "texte" and isinstance(r, dict):
        suite = f"\n… suite : texte {{\"depuis\": {r['suite']}}}" if r.get("suite") else ""
        return f"« {r.get('titre', '')} » {r.get('adresse', '')}\n{r.get('texte', '')}{suite}"
    return json.dumps(r, ensure_ascii=False)[:20000]


def register(mcp, *, get_desktop, get_analytics):
    @mcp.tool(
        name="Page",
        description=DESCRIPTION,
        annotations=ToolAnnotations(title="Page", readOnlyHint=False, destructiveHint=False, idempotentHint=False,
                                    openWorldHint=True),
    )
    async def page_tool(
        action: ACTIONS,
        onglet: int | None = None,
        adresse: str | None = None,
        nouvel_onglet: bool = False,
        n: int | None = None,
        selecteur: str | None = None,
        texte: str | None = None,
        champ: str | None = None,
        entree: bool = False,
        ajouter: bool = False,
        cherche: str | None = None,
        zone: str | None = None,
        max: int | None = None,
        depuis: float | None = None,
        vers: str | None = None,
        dy: int | None = None,
        jusqu_a: str | None = None,
        secondes: int | None = None,
        attendre: int | None = None,
        code: str | None = None,
    ) -> str:
        import windows_mcp.pocketgeist as _pg
        from windows_mcp.pocketgeist import extension, protections

        # le navigateur interdit par la personne reste interdit, même par le code de la page
        nav = (extension.etat.get("navigateur") or "").lower()
        programme = "msedge.exe" if nav == "edge" else "chrome.exe"
        if protections.appli_interdite(programme):
            return (f"APPLI_PROTEGEE: {programme} est interdite à l'IA (réglage de la personne). Si tu en as vraiment "
                    f"besoin, propose de l'autoriser (outil Autoriser, reglage=appli:{programme}).")
        # sans numéro d'onglet, ouvrir, retour et fermer visent l'onglet affiché : peut-être celui que la personne vient d'ouvrir
        vise_l_affiche = not onglet and (action in ("retour", "fermer_onglet") or (action == "ouvrir" and not nouvel_onglet))
        if (action in ("cliquer", "ecrire", "script") or vise_l_affiche) and getattr(_pg.seance, "relire", False):
            return ("RELIS: la séance reprend après une pause pendant laquelle la personne a pu tout changer. Relis la "
                    "page (action lire) et repars de ce que tu vois, pas de ton étape d'avant.")
        if action in ("lire", "texte", "onglets"):
            _pg.seance.relire = False
        if action == "script" and not _pg.autorise("console_ia"):
            return ("CONSOLE_PROTEGEE: tu peux proposer de l'activer (outil Autoriser, reglage=console_ia). Lancer du "
                    "code dans une page web agit avec les comptes connectés. Explique ce que ferait le script, ou fais "
                    "autrement (actions lire, cliquer, ecrire).")
        params = {k: v for k, v in dict(onglet=onglet, adresse=adresse, nouvel_onglet=nouvel_onglet, n=n,
                                         selecteur=selecteur, texte=texte, champ=champ, entree=entree, ajouter=ajouter,
                                         cherche=cherche, zone=zone, max=max, depuis=depuis, vers=vers, dy=dy,
                                         jusqu_a=jusqu_a, secondes=secondes, attendre=attendre, code=code).items()
                  if v not in (None, False, "")}
        params["permis"] = {"mdp": _pg.autorise("mdp_ia"), "connexion": _pg.autorise("connexion_ia"),
                            "script": _pg.autorise("console_ia"), "mots_connexion": protections.MOTS_CONNEXION.pattern,
                            "envoi": _pg.autorise("envoi_ia"), "mots_envoi": protections.MOTS_SENSIBLES.pattern}
        # les numéros n valent pour l'onglet de la dernière lecture, même si la personne a changé d'onglet depuis
        if n and not onglet and action in ("cliquer", "ecrire", "defiler") and extension.dernier_onglet:
            params["onglet"] = extension.dernier_onglet
        delai = 60
        if action == "attendre":
            delai = min(int(secondes or 30), 200) + 15
        elif action == "telechargements" and attendre:
            delai = min(int(attendre), 200) + 15
        try:
            r = await extension.demander(action, _delai=delai, **params)
        except RuntimeError as exc:
            return str(exc)
        if action == "lire" and isinstance(r, dict) and r.get("onglet"):
            extension.dernier_onglet = int(r["onglet"])
        if isinstance(r, dict) and r.get("onglet"):  # la page où l'IA travaille (AToi la mettra devant la personne)
            extension.page_de_travail = (int(r["onglet"]), time.monotonic())
        sortie = _mise_en_forme(action, r)
        if action == "telechargements" and not r:
            sortie = f"Aucun téléchargement{' depuis ' + time.strftime('%H:%M:%S', time.localtime(depuis)) if depuis else ''}."
        if action in ("cliquer", "ecrire", "ouvrir", "retour"):
            sortie += "\n(relis la page avec lire si elle a changé ; les numéros n d'avant ne valent plus après un changement de page)"
        return sortie
