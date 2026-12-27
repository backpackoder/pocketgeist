"""Pocketgeist Desktop : le tutoriel « Découvrir Pocketgeist » (comme sur le téléphone, adapté au PC).

Une vraie séance menée par Pocketgeist lui-même, sans IA : l'accord, la bulle, la boîte des étapes, le texte caché,
la pause (un seul essai : cliquer ailleurs ; le clavier et la souris font pareil, c'est seulement dit), « À toi »,
les réglages, l'arrêt. Chaque étape est vérifiée ; un mauvais geste est signalé et redemandé ; ce qu'il faut toucher
est entouré en orange. Proposé au premier lancement de la fenêtre, rejouable depuis l'accueil. Les autres IA attendent
pendant ce temps. Si une fonction est ajoutée à la bulle, ajouter son étape ici.
"""

from __future__ import annotations

import threading
import time

from windows_mcp import pocketgeist as _pg

SESSION = "tutoriel"
en_cours = False
tient_ecran = False  # pendant les étapes de la bulle et de la pause, un clic à côté met en pause
_fil: threading.Thread | None = None


def _t(fr: str, en: str, es: str) -> str:
    return _pg.texte(fr, en, es)


def demarrer() -> None:
    global _fil, en_cours
    if en_cours:
        return
    if _pg.seance.active() and _pg.seance.pilote not in (None, SESSION):
        from windows_mcp.pocketgeist import panneau

        panneau.noter("tutoriel : une IA pilote déjà ce PC")
        return
    en_cours = True
    _pg.seance.refus_a = 0.0  # c'est la personne qui le lance : la règle des 5 s après un refus ne s'applique pas
    _fil = threading.Thread(target=_derouler, name="pocketgeist-tutoriel", daemon=True)
    _fil.start()


def _cible(nom: str):
    from windows_mcp.pocketgeist import panneau

    return lambda: panneau.cibles.get(nom)


def _derouler() -> None:
    global en_cours, tient_ecran
    from windows_mcp.pocketgeist import panneau

    s = _pg.seance
    try:
        s.avant_outil("Tutoriel", "Pocketgeist", SESSION)  # l'accord, comme pour une vraie IA
    except _pg.Refus:
        en_cours = False
        return
    _pg.regler(texte_visible=True, texte_detail=False)
    s.non_lus = 0
    try:
        _etapes(s, panneau)
    except _Arret:
        pass
    except Exception:
        import traceback

        panneau.noter("tutoriel : " + traceback.format_exc())
    finally:
        panneau.cible_tuto = None
        en_cours = tient_ecran = False
        if s.active() and s.pilote == SESSION:
            s.arreter("fini")


class _Arret(Exception):
    pass


def _attendre(condition, s, delai: float = 600.0) -> None:
    debut = time.monotonic()
    while not condition():
        if not s.active():
            raise _Arret
        if time.monotonic() - debut > delai:
            raise _Arret
        s.toucher()
        time.sleep(0.25)


def _bravo(s, texte_b: str | None = None, pause: float = 1.4) -> None:
    from windows_mcp.pocketgeist import panneau

    panneau.cible_tuto = None
    s.consigner(texte_b or _t("✓ Bravo !", "✓ Well done!", "✓ ¡Bien hecho!"))
    fin = time.monotonic() + pause
    while time.monotonic() < fin:
        if not s.active():
            raise _Arret
        s.toucher()
        time.sleep(0.2)


def _reussi_en_pause(s, panneau) -> None:
    """Étape faite pendant une pause (la personne a cliqué ailleurs) : ▶ d'abord, entouré."""
    if s.pause:
        s.consigner(_t("✓ Bravo ! Appuie sur ▶ (entouré en orange) pour reprendre",
                       "✓ Well done! Press ▶ (circled in orange) to resume",
                       "✓ ¡Bien hecho! Pulsa ▶ (rodeado en naranja) para reanudar"))
        panneau.cible_tuto = _cible("lecture")
        _attendre(lambda: not s.pause, s)
        panneau.cible_tuto = None
        _bravo(s, pause=0.6)
    else:
        _bravo(s)


def _etape_bulle(s, panneau, consigne: str, cible, fait) -> None:
    """Un geste sur la bulle ou son texte, vérifié par l'état de la bulle ; une pause entre-temps est signalée."""
    while True:
        s.consigner(consigne)
        panneau.cible_tuto = cible
        while True:
            if fait():
                return _reussi_en_pause(s, panneau)
            if s.pause == "utilisateur":
                break
            if not s.active():
                raise _Arret
            s.toucher()
            time.sleep(0.25)
        s.consigner(_t("C'est en pause parce que tu as cliqué ailleurs ou tapé au clavier. Appuie sur ▶, puis "
                       "réessaie", "It's paused because you clicked elsewhere or typed. Press ▶, then try again",
                       "Está en pausa porque has hecho clic en otro sitio o has tecleado. Pulsa ▶ y vuelve a intentarlo"))
        panneau.cible_tuto = _cible("lecture")
        _attendre(lambda: not s.pause, s)


def _etapes(s, panneau) -> None:
    global tient_ecran
    tient_ecran = True
    R = _pg.R
    # 1) déplacer la bulle
    d0 = panneau.deplacements
    _etape_bulle(s, panneau, _t("Fais glisser la bulle (le fantôme) où tu veux sur l'écran",
                                "Drag the bubble (the ghost) anywhere on the screen",
                                "Arrastra la burbuja (el fantasma) a donde quieras de la pantalla"),
                 _cible("bulle"), lambda: panneau.deplacements > d0)
    # 2) ouvrir la boîte
    _etape_bulle(s, panneau, _t("Clique sur ce texte : il s'ouvre en boîte, avec toutes les étapes numérotées",
                                "Click this text: it opens into a box with every numbered step",
                                "Haz clic en este texto: se abre en un cuadro con todos los pasos numerados"),
                 _cible("texte"), lambda: R.get("texte_detail"))
    # 3) revenir au texte court
    _etape_bulle(s, panneau, _t("Dans la boîte, la molette fait défiler. Clique sur le bouton en haut à droite "
                                "(entouré en orange) pour revenir au texte court",
                                "In the box, the mouse wheel scrolls. Click the button at its top right (circled in "
                                "orange) to go back to the short text",
                                "En el cuadro, la rueda desplaza. Haz clic en el botón de arriba a la derecha (rodeado "
                                "en naranja) para volver al texto corto"),
                 _cible("replier"), lambda: not R.get("texte_detail"))
    # 4) cacher puis remettre le texte
    vu = {"cache": False}

    def cache_puis_remis():
        if not R.get("texte_visible", True):
            vu["cache"] = True
        return vu["cache"] and R.get("texte_visible", True)

    _etape_bulle(s, panneau, _t("Clique sur le petit bouton de la bulle pour cacher le texte, puis clique encore pour le remettre",
                                "Click the small button on the bubble to hide the text, then click it again to bring it back",
                                "Haz clic en el botoncito de la burbuja para ocultar el texto y otra vez para mostrarlo"),
                 lambda: panneau.cibles.get("infos") or panneau.cibles.get("bulle"), cache_puis_remis)
    # 5) la pause : un seul essai
    if _pg.QUAND_JE_TOUCHE == "pause":
        s.consigner(_t("Clique n'importe où sur l'écran (pas sur la bulle), ou appuie sur une touche : dès que tu "
                       "cliques ou tapes, l'IA se met en pause", "Click anywhere on the screen (not the bubble), or "
                       "press a key: as soon as you click or type, the AI pauses", "Haz clic en cualquier sitio de la "
                       "pantalla (no en la burbuja), o pulsa una tecla: en cuanto haces clic o tecleas, la IA se pausa"))
        panneau.cible_tuto = None
        _attendre(lambda: s.pause == "utilisateur", s)
        s.consigner(_t("✓ Bien vu : c'est en pause. Une touche fait pareil. Appuie sur ▶ (entouré en orange) pour reprendre",
                       "✓ Well spotted: it's paused. A key does the same. Press ▶ (circled in orange) to resume",
                       "✓ Bien visto: está en pausa. Una tecla hace lo mismo. Pulsa ▶ (rodeado en naranja) para reanudar"))
        panneau.cible_tuto = _cible("lecture")
        _attendre(lambda: not s.pause, s)
        _bravo(s, pause=0.6)
    tient_ecran = False  # la suite se clique dans Pocketgeist
    # 6) « À toi »
    panneau.cible_tuto = _cible("lecture")
    s.a_toi_texte = _t("quand l'IA a besoin d'un geste de toi (un mot de passe, par exemple), le texte commence par « À toi » "
                       "et l'endroit à cliquer est entouré en orange. Ici, il n'y a rien à faire",
                       "when the AI needs you to do something (a password, for example), the text starts with “Your turn” "
                       "and the place to click is circled in orange. Nothing to do here",
                       "cuando la IA necesita un gesto tuyo (una contraseña, por ejemplo), el texto empieza por «Te toca» "
                       "y el sitio donde hacer clic se rodea en naranja. Aquí no hay nada que hacer")
    s.consigner(_t(f"À toi : {s.a_toi_texte}", f"Your turn: {s.a_toi_texte}", f"Te toca: {s.a_toi_texte}"))
    s.mettre_en_pause("a_toi")
    _attendre(lambda: s.pause != "a_toi", s)
    _bravo(s)
    # 7) la fenêtre de Pocketgeist et ses réglages
    panneau.ouvrir_fenetre("accueil")
    s.consigner(_t("Voici la fenêtre de Pocketgeist. Clique sur Réglages (entouré en orange) : tu y choisis ce que l'IA peut "
                   "faire, et quand elle doit te demander",
                   "Here is the Pocketgeist window. Click Settings (circled in orange): that is where you choose what the AI "
                   "can do, and when it must ask you",
                   "Esta es la ventana de Pocketgeist. Haz clic en Ajustes (rodeado en naranja): ahí eliges qué puede hacer "
                   "la IA y cuándo debe preguntarte"))
    time.sleep(0.6)
    from windows_mcp.pocketgeist import fenetre

    panneau.cible_tuto = lambda: fenetre.cible("reglages")
    _attendre(lambda: panneau.page_fenetre == "reglages", s)
    _reussi_en_pause(s, panneau)
    # 8) fin : arrêter avec ■
    s.consigner(_t("Fin du tutoriel ! Pour arrêter l'IA à tout moment : clique sur la bulle, puis sur ■ (entouré en "
                   "orange), ou Ctrl+Alt+S", "End of the tutorial! To stop the AI at any time: click the bubble, then ■ "
                   "(circled in orange), or Ctrl+Alt+S", "¡Fin del tutorial! Para detener la IA en cualquier momento: "
                   "haz clic en la burbuja y luego en ■ (rodeado en naranja), o Ctrl+Alt+S"))
    panneau.cible_tuto = lambda: panneau.cibles.get("arret") or panneau.cibles.get("bulle")
    fin = time.monotonic() + 60
    while s.active() and time.monotonic() < fin:
        s.toucher()
        time.sleep(0.3)
