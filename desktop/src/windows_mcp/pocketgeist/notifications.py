"""Pocketgeist Desktop : une notification de Windows quand l'IA a besoin de la personne (01/12/2026).

Demande d'accord (début de séance), « À toi » (AToi), question (Question), commande ou programme qui attend ▶,
autorisation demandée (Autoriser), pause qui fait attendre l'IA : une notification dit ce qu'il faut faire ; un clic
dessus ouvre la fenêtre Pocketgeist à la bonne page (ou remet devant la page web du geste) ; elle est retirée dès que la
demande n'attend plus (accord donné ou refusé, ▶, réponse envoyée, fin de séance). Une seule à la fois, une par demande :
jamais une suite de notifications. Réglage « notif_demandes » (activé par défaut), Réglages → Pendant le pilotage.

Mécanisme : les notifications de Windows (WinRT ToastNotificationManager, par Windows PowerShell 5.1, comme l'outil
Notification de Windows-MCP), sous l'identité d'appli « Pocketgeist.Desktop » (nom et icône inscrits dans
HKCU\\Software\\Classes\\AppUserModelId\\Pocketgeist.Desktop). Chaque notification a une étiquette (Tag) et un groupe :
ToastNotificationManager.History.Remove la retire de l'écran et du centre de notifications. Le clic ouvre un lien
pocketgeist://demande/<page> (protocole déjà inscrit par l'installateur), traité par fenetre.lien.

La logique (quoi montrer, quand retirer) est pure et testée sous Linux : demande_actuelle() et Suivi.
"""
from __future__ import annotations

import queue
import re
import threading
import time
from windows_mcp.pocketgeist.erreurs import ignoree

APPLI = "Pocketgeist.Desktop"
GROUPE = "demandes"
PAUSE_AVANT_NOTIF = 15.0  # une pause ne prévient que si l'IA attend ▶ depuis 15 s (pas quand je viens de cliquer moi-même)
CIBLES = {"accueil", "question", "commande", "a_toi"}  # pages qu'un clic peut ouvrir (le lien vient de Windows)


def _t(fr: str, en: str, es: str) -> str:
    from windows_mcp.pocketgeist import texte

    return texte(fr, en, es)


def demande_actuelle(s, maintenant: float | None = None) -> dict | None:
    """Ce que l'IA attend de la personne en ce moment, ou None. {cle, titre, texte, cible} ; « cle » change à chaque
    nouvelle demande (deux demandes différentes = deux notifications, la même = une seule)."""
    maintenant = time.monotonic() if maintenant is None else maintenant
    qui = s.qui()
    if s.demande_en_cours():
        raison = (s.raison_demande or "").strip()
        titre = (_t(f"{qui} veut utiliser son navigateur dans le cloud", f"{qui} wants to use its browser in the cloud",
                    f"{qui} quiere usar su navegador en la nube") if s.distant else
                 _t(f"{qui} demande à piloter ce PC", f"{qui} asks to control this PC", f"{qui} pide controlar este PC"))
        texte_ = (raison + "\n" if raison else "") + _t("Autorise ou refuse dans la bulle.", "Allow or decline in the bubble.",
                                                       "Permite o rechaza en la burbuja.")
        return {"cle": ("accord", s.numero, s.distant), "titre": titre, "texte": texte_, "cible": "accueil"}
    if not s.active():
        return None
    if s.pause == "question" and s.question_etat == "attente":
        return {"cle": ("question", s.question_num), "titre": _t(f"{qui} te pose une question", f"{qui} has a question",
                                                                f"{qui} te hace una pregunta"),
                "texte": s.question_texte, "cible": "question"}
    if s.pause == "a_toi" and s.commande_a_autoriser:
        return {"cle": ("commande", s.commande_id), "titre": _t(f"{qui} attend ton ▶", f"{qui} is waiting for your ▶",
                                                               f"{qui} espera tu ▶"),
                "texte": _t("Lis la commande dans la fenêtre Pocketgeist, puis ▶ pour la lancer.",
                            "Read the command in the Pocketgeist window, then ▶ to run it.",
                            "Lee el comando en la ventana de Pocketgeist, luego ▶ para ejecutarlo."), "cible": "commande"}
    if s.pause == "a_toi":
        return {"cle": ("a_toi", s.numero, s.a_toi_texte), "titre": _t(f"{qui} attend ton ▶", f"{qui} is waiting for your ▶",
                                                                      f"{qui} espera tu ▶"),
                "texte": _t(f"À toi : {s.a_toi_texte}", f"Your turn: {s.a_toi_texte}", f"Te toca: {s.a_toi_texte}"),
                "cible": "a_toi"}
    d = s.demande_droit
    if d and not d.get("reponse"):
        from windows_mcp.pocketgeist import nom_droit

        fr, en, es = nom_droit(d["cle"])
        return {"cle": ("droit", s.numero, d["cle"]),
                "titre": _t(f"{qui} demande une autorisation", f"{qui} asks for a permission", f"{qui} pide un permiso"),
                "texte": _t(f"Pour {fr}. Réponds dans la bulle.", f"To {en}. Answer in the bubble.", f"Para {es}. Responde en la burbuja."),
                "cible": "accueil"}
    if (s.pause in ("utilisateur", "ecran", "manuelle") and s.attentes > 0 and not s.pause_pour_ecrire
            and maintenant - (s.pause_depuis or maintenant) >= PAUSE_AVANT_NOTIF):
        return {"cle": ("pause", s.numero, s.pause_depuis), "titre": _t(f"{qui} attend ton ▶", f"{qui} is waiting for your ▶",
                                                                       f"{qui} espera tu ▶"),
                "texte": _t("Le pilotage est en pause. ▶ dans la bulle pour qu'elle reprenne.",
                            "Control is paused. ▶ in the bubble to let it resume.",
                            "El control está en pausa. ▶ en la burbuja para que siga."), "cible": "accueil"}
    return None


class Suivi:
    """Une notification par demande : montrer la nouvelle, retirer celle qui n'attend plus. « montrer » et « retirer »
    reçoivent la demande (dict) ; ils sont appelés depuis un seul fil, dans l'ordre."""

    def __init__(self, montrer, retirer) -> None:
        self._montrer, self._retirer = montrer, retirer
        self.affichee: dict | None = None

    def tic(self, demande: dict | None, active: bool = True) -> None:
        if not active:
            demande = None
        if (self.affichee and demande and self.affichee["cle"] == demande["cle"]) or (not self.affichee and not demande):
            return
        if self.affichee:
            self._retirer(self.affichee)
            self.affichee = None
        if demande:
            self._montrer(demande)
            self.affichee = demande


# ---- Windows ------------------------------------------------------------------------------------------------------
def etiquette(demande: dict) -> str:
    """Tag de la notification (16 caractères au plus pour Windows) : tiré de la clé de la demande."""
    import hashlib

    return "pg" + hashlib.sha256(repr(demande["cle"]).encode()).hexdigest()[:12]


def _inscrire_appli() -> None:
    """Le nom et l'icône des notifications : sans inscription, Windows ne montre pas la notification d'une appli de bureau."""
    import winreg

    from windows_mcp.pocketgeist import DOSSIER

    icone = DOSSIER / "pocketgeist-notification.png"
    if not icone.exists():
        import base64

        from windows_mcp.pocketgeist.icone import APPLI_PNG

        DOSSIER.mkdir(exist_ok=True)
        icone.write_bytes(base64.b64decode(APPLI_PNG))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APPLI}") as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Pocketgeist Desktop")
        winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(icone))


_APOSTROPHES = re.compile("(['\u2018\u2019\u201a\u201b])")


def ps_quote(valeur: str) -> str:
    """Chaîne PowerShell entre apostrophes (comme windows_mcp.powershell.utils, sans importer ce module Windows).
    PowerShell ferme la chaîne sur l'apostrophe droite et sur les quatre courbes (‘ ’ ‚ ‛) : toutes sont doublées. Sinon un
    texte de l'IA avec « ’ » sortait de la chaîne et la suite s'exécutait, avant tout accord (audit du 28/12/2026)."""
    return "'" + _APOSTROPHES.sub(r"\1\1", valeur) + "'"


def ps_quote_for_xml(valeur: str) -> str:
    from xml.sax.saxutils import escape

    return ps_quote(escape(valeur, {'"': "&quot;", "'": "&apos;"}))


def script_montrer(demande: dict) -> str:
    """Le script PowerShell qui affiche la notification (textes échappés pour le XML et pour PowerShell)."""
    cible = demande["cible"] if demande["cible"] in CIBLES else "accueil"
    return (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null\n"
        f"$titre = {ps_quote_for_xml(demande['titre'][:120])}\n"
        f"$texte = {ps_quote_for_xml(demande['texte'][:300])}\n"
        '$xml = New-Object Windows.Data.Xml.Dom.XmlDocument\n'
        f'$xml.LoadXml("<toast activationType=`"protocol`" launch=`"pocketgeist://demande/{cible}`"><visual><binding '
        'template=`"ToastGeneric`"><text>$titre</text><text>$texte</text></binding></visual><audio silent=`"true`"/></toast>")\n'
        "$n = New-Object Windows.UI.Notifications.ToastNotification $xml\n"
        f"$n.Tag = {ps_quote(etiquette(demande))}; $n.Group = {ps_quote(GROUPE)}\n"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier({ps_quote(APPLI)}).Show($n)\n")


def script_retirer(demande: dict) -> str:
    return (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\n"
        f"[Windows.UI.Notifications.ToastNotificationManager]::History.Remove({ps_quote(etiquette(demande))}, "
        f"{ps_quote(GROUPE)}, {ps_quote(APPLI)})\n")


_file: queue.Queue = queue.Queue()


def _powershell(script: str) -> None:
    from windows_mcp.powershell import PowerShellExecutor

    PowerShellExecutor.execute_command(script, shell="powershell")  # WinRT : Windows PowerShell 5.1, pas pwsh


def _ouvrier() -> None:
    """Un seul fil exécute les scripts, dans l'ordre (retirer l'ancienne avant de montrer la nouvelle)."""
    try:
        _inscrire_appli()
    except Exception as e:
        ignoree("notifications._ouvrier", e)
    while True:
        script = _file.get()
        try:
            _powershell(script)
        except Exception as e:
            from windows_mcp.pocketgeist import journal as _j

            _j.note("notification_erreur", erreur=str(e)[:160])


def ouvrir_cible(cible: str) -> None:
    """Clic sur la notification : la fenêtre à la bonne page ; pour « À toi », la page web du geste passe devant."""
    from windows_mcp.pocketgeist import fenetre

    if cible == "a_toi":
        try:
            from windows_mcp.pocketgeist import extension

            if extension.montrer_page_de_travail():
                return
        except Exception as e:
            ignoree("notifications.ouvrir_cible", e)
        return  # le geste est à faire sur l'écran : la fenêtre Pocketgeist le cacherait ; la bulle dit quoi faire
    fenetre.ouvrir(cible if cible in CIBLES else "accueil")


def demarrer() -> None:
    """Le fil qui suit la séance (toutes les 0,5 s) et celui qui parle à Windows."""
    import windows_mcp.pocketgeist as pg

    suivi = Suivi(lambda d: _file.put(script_montrer(d)), lambda d: _file.put(script_retirer(d)))

    def boucle() -> None:
        while True:
            try:
                suivi.tic(demande_actuelle(pg.seance), active=bool(pg.R.get("notif_demandes", True)))
            except Exception as e:
                ignoree("notifications.boucle", e)
            time.sleep(0.5)

    threading.Thread(target=_ouvrier, daemon=True, name="pg-notifications").start()
    threading.Thread(target=boucle, daemon=True, name="pg-demandes").start()
