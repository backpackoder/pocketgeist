"""Pocketgeist Desktop : la table de tous les outils du serveur MCP, et la porte qui refuse tout le reste (lot 2 de la
relecture de sécurité, 01/12/2026).

Refus par défaut : un outil absent de cette table (ajouté par une mise à jour de fastmcp, par un module oublié, ou un
nom inventé par l'IA) n'est jamais exécuté (INCONNU). Pour l'outil Page, son argument « action » a sa propre table.
Chaque liste utilisée ailleurs (protections.ACTIONS, LECTURES, SORTIES ; SANS_ECRAN et SANS_SOURIS de la séance ; les
outils sans prise de main de control_notifications) est tirée d'ici : un outil ne peut pas être classé nulle part.

Ce module n'importe rien de Windows (testable sous Linux) ; Refus est importé au moment du refus (pas de boucle
d'import avec windows_mcp.pocketgeist, qui se sert de cette table pendant son propre chargement).
"""

from __future__ import annotations

# ---- les catégories --------------------------------------------------------------------------------------------------
TECHNIQUE = "technique"  # la séance elle-même : état, fin, accord, question, demande d'un geste, notification
LECTURE = "lecture"      # regarde ou attend, sans souris ni clavier
ACTION = "action"        # souris, clavier, fenêtres : prise de main, protections avant et juste avant le geste
COMMANDE = "commande"    # PowerShell : affichée en entier, attend ▶ (pocketgeist/actions.py)
PAGE = "page"            # la page web par l'extension du navigateur (sous-table PAGE_ACTIONS)
CATEGORIES = frozenset({TECHNIQUE, LECTURE, ACTION, COMMANDE, PAGE})

# ---- chaque outil enregistré (tools/*.py, @mcp.tool(name=...)) et sa catégorie -----------------------------------
OUTILS: dict[str, str] = {
    # tools/control_status.py
    "ControlStatus": TECHNIQUE,
    "EndSession": TECHNIQUE,
    "AToi": TECHNIQUE,
    "Question": TECHNIQUE,
    "Autoriser": TECHNIQUE,
    "Commande": COMMANDE,
    "NavigateurCloud": TECHNIQUE,  # le navigateur du cloud, pour l'assistant de l'appli seulement ; l'accord est demandé là-bas
    "Navigateur": ACTION,  # ouvre une séance du navigateur de ce PC (navigateur.py) : comme lancer une appli
    # tools/notification.py
    "Notification": TECHNIQUE,
    # tools/snapshot.py, tools/scrape.py, tools/display.py
    "Snapshot": LECTURE,
    "Screenshot": LECTURE,
    "Scrape": LECTURE,
    "DisplayInventory": LECTURE,
    # tools/input.py
    "Wait": LECTURE,
    "WaitFor": LECTURE,
    "Click": ACTION,
    "Type": ACTION,
    "Scroll": ACTION,
    "Move": ACTION,
    "Shortcut": ACTION,
    # tools/multi.py
    "MultiSelect": ACTION,
    "MultiEdit": ACTION,
    # tools/app.py (lancer, changer de fenêtre, redimensionner)
    "App": ACTION,
    # tools/page.py
    "Page": PAGE,
}

# ---- l'argument « action » de l'outil Page (tools/page.py, ACTIONS) ------------------------------------------------
PAGE_ACTIONS: dict[str, str] = {
    "onglets": LECTURE,
    "lire": LECTURE,
    "texte": LECTURE,
    "attendre": LECTURE,
    "telechargements": LECTURE,
    "onglet": ACTION,
    "ouvrir": ACTION,
    "fermer_onglet": ACTION,
    "retour": ACTION,
    "cliquer": ACTION,
    "ecrire": ACTION,
    "defiler": ACTION,
    "script": COMMANDE,  # du code dans la page : réglage console_ia (vérifié dans tools/page.py)
}

# ---- précisions, chacune limitée aux outils de la table ------------------------------------------------------------
# ni accord, ni annonce, ni prise de main : on peut toujours demander l'état ou finir sa séance ; NavigateurCloud ne touche
# pas à ce PC (il refuse hors d'une demande écrite dans l'appli, et le navigateur du cloud demande son propre accord)
HORS_SEANCE = frozenset({"ControlStatus", "EndSession", "NavigateurCloud"})
# lisent ce que montre l'écran : refusées dans une appli interdite (WaitFor aussi : son texte attendu sert de sonde)
LECTURES_DE_CONTENU = frozenset({"Snapshot", "Screenshot", "Scrape", "WaitFor"})
# outils d'action qui ont leurs propres règles dans protections.verifier (App : lancer ou changer de fenêtre)
ACTIONS_A_PART = frozenset({"App", "Navigateur"})  # lancent un programme : leurs propres règles (protections.py)
# permis même quand une appli interdite est au premier plan : pour en sortir (App, Shortcut avec TOUCHES_SORTIE) ou
# sans rien lire de l'écran (Wait, DisplayInventory)
SORTIES = frozenset({"App", "Navigateur", "Shortcut", "Wait", "DisplayInventory"})


def outils(*categories: str) -> frozenset[str]:
    """Les outils de ces catégories."""
    return frozenset(n for n, c in OUTILS.items() if c in categories)


def _controler_la_table() -> None:
    """Au chargement : la table est cohérente, sinon le serveur ne démarre pas (mieux qu'un outil mal protégé)."""
    for nom, cat in list(OUTILS.items()) + list(PAGE_ACTIONS.items()):
        if cat not in CATEGORIES:
            raise RuntimeError(f"politique : catégorie inconnue {cat!r} pour {nom!r}")
    if PAGE_ACTIONS.get("script") != COMMANDE or OUTILS.get("Page") != PAGE:
        raise RuntimeError("politique : Page et son action script doivent rester à part")
    for nom, ens in (("HORS_SEANCE", HORS_SEANCE), ("LECTURES_DE_CONTENU", LECTURES_DE_CONTENU),
                     ("ACTIONS_A_PART", ACTIONS_A_PART), ("SORTIES", SORTIES)):
        if not ens <= set(OUTILS):
            raise RuntimeError(f"politique : {nom} contient des outils absents de la table : {sorted(ens - set(OUTILS))}")
    if not HORS_SEANCE <= outils(TECHNIQUE) or not LECTURES_DE_CONTENU <= outils(LECTURE):
        raise RuntimeError("politique : HORS_SEANCE ou LECTURES_DE_CONTENU mal classés")
    if not ACTIONS_A_PART <= outils(ACTION) or not SORTIES <= outils(ACTION, LECTURE):
        raise RuntimeError("politique : ACTIONS_A_PART ou SORTIES mal classés")
    if SORTIES & LECTURES_DE_CONTENU:
        raise RuntimeError("politique : une lecture de l'écran ne peut pas être permise dans une appli interdite")


_controler_la_table()

# ---- les listes tirées de la table (utilisées par protections, la séance et control_notifications) ----------------
# protections.verifier : gestes vérifiés (premier plan, terminaux, mots de passe, envois…)
ACTIONS_PROTEGEES = outils(ACTION) - ACTIONS_A_PART
# outils qui n'utilisent pas l'écran : avec eux, la personne garde son PC (pas de pause à ses gestes)
SANS_ECRAN = outils(TECHNIQUE, COMMANDE)
# ni souris ni clavier : la personne garde son PC pendant qu'ils tournent (la page passe par l'extension)
SANS_SOURIS = outils(TECHNIQUE, COMMANDE, PAGE, LECTURE)
# control_notifications : pas de prise de main ni de protections de l'écran (Commande et Page ont leurs propres règles)
SANS_PRISE_DE_MAIN = outils(TECHNIQUE, COMMANDE, PAGE)


def _refus(message: str) -> Exception:
    from windows_mcp.pocketgeist import Refus

    return Refus(message)


def categorie(nom: str) -> str:
    """La catégorie de l'outil ; Refus INCONNU s'il n'est pas dans la table (refus par défaut)."""
    cat = OUTILS.get(nom) if isinstance(nom, str) else None
    if cat is None:
        raise _refus(f"INCONNU: l'outil {str(nom)[:60]!r} n'existe pas dans Pocketgeist Desktop (refusé). "
                     f"Outils : {', '.join(sorted(OUTILS))}.")
    return cat


def verifier_appel(nom: str, args: dict | None) -> str:
    """La porte avant tout le reste : l'outil, et pour Page son action, doivent être dans la table. Rend la catégorie
    (pour Page : celle de l'action)."""
    cat = categorie(nom)
    if cat != PAGE:
        return cat
    action = (args or {}).get("action")
    sous = PAGE_ACTIONS.get(action) if isinstance(action, str) else None
    if sous is None:
        raise _refus(f"INCONNU: l'action {str(action)[:40]!r} de l'outil Page n'existe pas (refusée). "
                     f"Actions : {', '.join(sorted(PAGE_ACTIONS))}.")
    return sous
