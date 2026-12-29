"""Pocketgeist Desktop : les règles de Pocketgeist (l'appli Android) par-dessus Windows-MCP.

Comme sur le téléphone :
- **Accord** : au premier outil d'une IA, la bulle apparaît (sans halo) : « Claude demande à piloter ce PC », avec
  ✓ Autoriser / ✕ Refuser. Pas de limite de temps : l'outil attend la réponse. Réglage « Avant que l'IA commence » :
  demander (par défaut), compte à rebours de 3 s, ou tout de suite. Une nouvelle demande dans les 5 s d'un refus est
  refusée d'office (boucle automatique) ; ensuite la question est reposée.
- **Une seule IA à la fois** : la session qui a eu l'accord pilote ; les autres attendent qu'elle ait fini, sans
  rien afficher (la bulle demandera leur accord ensuite).
- **Pause** : un clic (hors bulle) ou une touche de la personne met en pause, à tout moment ; un vrai mouvement de
  souris seulement pendant un geste de l'IA (il faut bien pouvoir aller jusqu'à la bulle). Jusqu'à ▶ dans la
  bulle (réglage « Quand je touche » : pause, à deux, ou rien). Un outil attend 4 minutes au plus d'affilée, puis
  répond « PAUSE: … rappelle le même outil » (la bulle garde la demande ou la pause). ⏸ dans la bulle ou Ctrl+Alt+P : pause ; ■ ou
  Ctrl+Alt+S : arrêter ; Échap : pause pendant un geste de l'IA.
- **À toi** : l'IA demande un geste qu'elle ne peut pas faire (outil AToi) ; ce qu'il faut toucher est entouré en
  orange ; pause jusqu'à ▶, puis l'IA vérifie à l'écran.
- **Texte sous la bulle** : ce que fait l'IA (champ « annonce » des outils, sinon une description automatique) ;
  chaque texte est numéroté pour la séance.
- **Protections** (pocketgeist/protections.py), **sons** (sons.py), **tutoriel** (tutoriel.py), **appli** : fenêtre
  (fenetre.py), icône près de l'horloge (plateau.py), menu Démarrer (lanceur.py).
Réglages : %USERPROFILE%\\.windows-mcp\\pocketgeist-reglages.json (écrits par la fenêtre Réglages).
"""

from __future__ import annotations

import collections
import contextvars
import ctypes
import json
import re
import threading
import time
import tomllib
import os as _os

# Certificats : sur un Windows neuf, la liste de Windows n'a pas encore toutes les racines et Python ne sait pas aller
# les chercher (CERTIFICATE_VERIFY_FAILED vers le connecteur, la page des mises à jour : essai du 28/11/2026). Python
# lit alors aussi la liste de certifi, en plus de celle de Windows (load_default_certs lit les deux).
if not _os.environ.get("SSL_CERT_FILE"):
    try:
        import certifi as _certifi

        _os.environ["SSL_CERT_FILE"] = _certifi.where()
    except Exception:  # certifi absent : la liste de Windows suffit
        pass
from pathlib import Path

DOSSIER = Path.home() / ".windows-mcp"
FICHIER_REGLAGES = DOSSIER / "pocketgeist-reglages.json"
ANCIEN_FICHIER = DOSSIER / "pocketgeist.toml"
ECHEANCE: contextvars.ContextVar[float] = contextvars.ContextVar("pg_echeance", default=0.0)  # fin d'attente de l'outil


def _trop_long(debut: float) -> bool:
    """Une seule échéance pour tout l'outil (accord, tour, pause), sinon la durée d'une seule attente."""
    fin = ECHEANCE.get()
    return time.monotonic() > fin if fin else time.monotonic() - debut > ATTENTE_OUTIL


ATTENTE_OUTIL = 240.0  # un outil n'attend jamais plus de 4 min d'affilée (Claude Code coupe un outil muet 5 min) :
                       # il répond « PAUSE: … rappelle le même outil », et l'IA attend encore en le rappelant
# tirés de la table des outils (politique.py), pour qu'aucun outil ne soit classé nulle part
from windows_mcp.pocketgeist import politique as _politique  # noqa: E402
from windows_mcp.pocketgeist.erreurs import ignoree  # noqa: E402

# outils qui n'utilisent pas l'écran : avec eux, la personne garde son PC (pas de pause à ses gestes)
SANS_ECRAN = _politique.SANS_ECRAN
# Outils qui ne prennent ni la souris ni le clavier : lire l'écran, attendre, la page web par l'extension (dans un
# onglet, même caché). Pendant qu'ils tournent, la personne garde son PC : ses clics ne mettent pas en pause (30/11/2026 :
# « il pouvait fonctionner sans montrer Chrome, mais dès que je touchais ma souris il se mettait en pause »).
SANS_SOURIS = _politique.SANS_SOURIS
EXPIRATION_DEMANDE = 60.0  # demande d'accord oubliée si l'IA ne revient pas dans la minute

DEFAUTS = {
    "quand_je_touche": "pause",   # "pause", "a_deux", "rien"
    "accord": "demander",         # "demander", "rebours", "rien"
    "sons": True,
    "notif_demandes": True,       # une notification de Windows quand l'IA a besoin de moi (accord, À toi, question, ▶)
    "maj_auto": True,             # mises à jour installées seules, hors séance (site de Pocketgeist)
    "duree_seance_minutes": 10,
    "mdp_ia": False,              # l'IA peut écrire dans un champ mot de passe
    "reglages_ia": False,         # l'IA peut agir dans les réglages de Windows
    "install_ia": False,          # l'IA peut agir dans un programme d'installation
    "connexion_ia": False,        # l'IA peut cliquer « Se connecter » sur une page de connexion
    "envoi_ia": False,            # l'IA peut cliquer Envoyer, Payer, Supprimer, Publier (01/12/2026)
    "fichiers_lire": False,       # l'IA peut lire le contenu des fichiers par Commande sans ▶ (01/12/2026)
    "console_ia": False,          # l'IA peut ouvrir la console d'un navigateur et y lancer du code
    "applis_mode": "sauf",        # "sauf" (toutes sauf la liste) ou "seulement" (seulement la liste)
    "applis_liste": [],           # noms de programmes (ex. "keepass.exe")
    "distant_adresse": "",        # Pocketgeist Distant (appareil de travail ailleurs) : la bulle suit ses séances
    "distant_jeton": "",
    "moncloud_adresse": "",       # Mon cloud (la page du kit cloud), relié par son code à 6 chiffres (moncloud.py)
    "moncloud_nom": "",           # le nom qu'il donne (« Cloud », « NAS »…)
    "navigateur": "",             # navigateur des séances : "brave", "edge", "chrome" ; vide = le premier installé (navigateur.py)
    "theme": "systeme",           # "systeme" (clair ou sombre comme Windows), "clair", "sombre" (page.py)
    "applis_calmes": [],          # programmes où aucune demande d'accord n'apparaît (un jeu) : elle attend qu'on en sorte
    "langue": "auto",             # "auto", "fr", "en", "es"
    "texte_visible": True,
    "texte_detail": False,
    "aide_visible": True,         # les raccourcis sous le texte (Ctrl+Alt+H)
    "cacher_des_captures": True,  # bulle, texte et halo absents des captures de l'IA
    "tuto_propose": False,
    "assistant_modele": "claude-sonnet-5-5",
    "assistant_cle_adresse": "",  # l'API de la clé quand ce n'est pas celle de Claude (assistant.py, SERVICES)
    "assistant_cle_nom": "",      # le nom de ce service, reconnu au début de la clé
    "assistant_modeles": [],      # les modèles qu'il a donnés à la connexion
    "assistant_moteur": "cle",    # "cle" (clé d'API) ou "serveur" (le relais Pocketgeist : son abonnement)
    "assistant_serveur": "",      # adresse du relais, ex. http://100.64.0.1:8790
    "assistant_nom": "",          # l'IA que ce relais fait tourner, telle qu'il la nomme (27/12/2026)
    "partage_actif": False,       # les autres appareils du compte peuvent voir et piloter ce PC (partage.py, 16/12/2026)
    "partage_sans_demander": False,  # … sans accord à chaque fois (PC sans personne devant)
    "compte": "",                 # compte Pocketgeist : l'adresse masquée (« t•••@gmail.com »), vide sans compte (16/12/2026)
    "compte_nom": "",             # le nom de ce PC dans le compte (27/12/2026)
    "ordre_appareils": [],        # l'ordre des cartes « Autres appareils » choisi sur ce PC ; les autres viennent après
    "connecteur_adresse": "",     # vide : le connecteur commun ; sinon celui que la personne héberge (https://…)
    "connecteur_actif": False,    # connexion au connecteur de l'appli Claude (Réglages → Connecteur)
    "actions_directes": True,     # cliquer par l'accessibilité de Windows (sans bouger la souris) quand c'est possible  # Sonnet : bon et peu coûteux pour piloter le PC (Opus au choix)
}
R: dict = dict(DEFAUTS)

# Lus sans verrou par les crochets clavier et souris : de simples valeurs, remplacées d'un bloc.
QUAND_JE_TOUCHE = "pause"
REPRISE_AUTO = True  # quand_je_touche == "pause" : un geste pendant que l'IA agit lui reprend la main
A_DEUX = False
DUREE_SEANCE = 180.0  # sans signe de vie de l'IA pendant 3 min, la séance se termine (15/11/2026)
ZONE_PANNEAU: tuple[tuple[int, int, int, int], ...] | None = None  # bulle, boutons, texte : leurs clics ne comptent pas
ETAT_CONTROLE = "ready"


def _appliquer() -> None:
    global QUAND_JE_TOUCHE, REPRISE_AUTO, A_DEUX
    choix = R.get("quand_je_touche", "pause")
    if choix not in ("pause", "a_deux"):  # « rien » retiré le 22/11/2026 (trop flou) : devient « je reprends la main »
        choix = "pause"
    QUAND_JE_TOUCHE, REPRISE_AUTO, A_DEUX = choix, choix == "pause", choix == "a_deux"
    # (l'ancien réglage caché « duree_seance_minutes », 10 min, remplaçait la règle des 3 minutes : retiré le 16/11/2026)


_verrou_reglages = threading.Lock()
_deja_lus = False
_a_relire = False   # fichier tenu au démarrage : réglages d'origine en attendant, jamais écrits à la place des vrais


def relire_reglages() -> None:
    """Relit les réglages (au démarrage, au début de chaque séance, après la fenêtre Réglages)."""
    with _verrou_reglages:
        _relire_reglages()


def _relire_reglages() -> None:
    global R, _deja_lus, _a_relire
    d = dict(DEFAUTS)
    tenu = False
    try:
        for essai in range(5):
            try:
                d.update(json.loads(FICHIER_REGLAGES.read_text(encoding="utf-8")))
                break
            except FileNotFoundError:
                raise
            except (OSError, ValueError) as e:  # tenu un instant par un autre programme (antivirus, sauvegarde)
                if essai < 4:
                    time.sleep(0.05)
                elif _deja_lus:
                    # les réglages en mémoire restent : revenir à ceux d'origine les faisait ensuite écrire à la place des
                    # vrais (compte, cloud, protections : tout était perdu ; audit du 28/12/2026)
                    ignoree("pocketgeist.relire_reglages", e)
                    return
                elif isinstance(e, ValueError):  # abîmé : gardé à côté avant d'être remplacé
                    ignoree("pocketgeist.relire_reglages", e)
                    FICHIER_REGLAGES.replace(FICHIER_REGLAGES.with_name(FICHIER_REGLAGES.name + ".abime"))
                    raise
                else:
                    ignoree("pocketgeist.relire_reglages", e)
                    tenu = True
    except (OSError, ValueError):
        # ancien fichier pocketgeist.toml (versions .7 et avant) : repris une fois
        try:
            ancien = tomllib.loads(ANCIEN_FICHIER.read_text(encoding="utf-8"))
            choix = str(ancien.get("quand_je_touche", "")).strip().lower().replace("à", "a").replace(" ", "_")
            d["quand_je_touche"] = {"reprendre": "pause", "rien": "rien", "a_deux": "a_deux"}.get(choix, "pause")
            d["duree_seance_minutes"] = ancien.get("duree_seance_minutes", 10)
        except (OSError, tomllib.TOMLDecodeError) as e:
            ignoree("pocketgeist.relire_reglages", e)
    if d.get("quand_je_touche") not in ("pause", "a_deux"):  # « rien » (retiré le 22/11/2026) devient « je reprends la main »
        d["quand_je_touche"] = "pause"
    R = d
    _deja_lus, _a_relire = True, tenu
    _appliquer()


def regler(**valeurs) -> None:
    """Change des réglages et les enregistre (fenêtre Réglages, bulle). Un seul à la fois, et le fichier est écrit d'un coup
    (fichier temporaire puis remplacement) : jamais un réglage à moitié écrit (lot 6 de l'évaluation, 16/11/2026)."""
    with _verrou_reglages:
        if _a_relire:
            _relire_reglages()
        R.update(valeurs)
        _appliquer()
        if _a_relire:   # toujours tenu : le changement vaut maintenant, mais rien n'écrase le fichier
            return
        try:
            DOSSIER.mkdir(exist_ok=True)
            tmp = FICHIER_REGLAGES.with_suffix(".tmp")
            tmp.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
            for essai in range(5):
                try:
                    tmp.replace(FICHIER_REGLAGES)
                    break
                except PermissionError:  # Windows : le fichier est lu au même instant
                    if essai == 4:
                        raise
                    time.sleep(0.05)
        except OSError as e:
            ignoree("pocketgeist.regler", e)


relire_reglages()


DROITS = {"mdp_ia": ("taper des mots de passe", "type passwords", "escribir contraseñas"),
          "connexion_ia": ("se connecter à tes comptes", "sign in to your accounts", "iniciar sesión en tus cuentas"),
          "reglages_ia": ("agir dans les réglages de Windows", "act in Windows settings", "actuar en los ajustes de Windows"),
          "install_ia": ("agir dans les installations", "act in installers", "actuar en las instalaciones"),
          "console_ia": ("lancer du code dans une page web", "run code in a web page", "ejecutar código en una página web"),
          "envoi_ia": ("envoyer, payer, supprimer ou publier", "send, pay, delete or publish", "enviar, pagar, borrar o publicar"),
          "fichiers_lire": ("lire le contenu de tes fichiers", "read the content of your files", "leer el contenido de tus archivos")}


def nom_droit(cle: str) -> tuple:
    """Ce que la bulle dit de ce droit (français, anglais, espagnol)."""
    if cle.startswith("appli:"):
        nom = cle[6:].removesuffix(".exe")
        return f"utiliser {nom}", f"use {nom}", f"usar {nom}"
    return DROITS[cle]


def _cle_droit(cle: str) -> str | None:
    """La clé propre d'un droit, ou None : un nom d'appli passe seul, l'IA ne fait pas écrire ce qu'elle veut à la bulle."""
    cle = (cle or "").strip()
    if cle in DROITS:
        return cle
    if cle.lower().startswith("appli:"):
        nom = cle[6:].strip().lower().replace("\\", "/").rsplit("/", 1)[-1]
        nom = nom if nom.endswith(".exe") else nom + ".exe"
        if re.fullmatch(r"[\w .+()-]{1,60}\.exe", nom):
            return "appli:" + nom
    return None


def _droit_acquis(cle: str) -> bool:
    if cle.startswith("appli:"):
        from windows_mcp.pocketgeist import protections

        return not protections.appli_interdite(cle[6:])
    return autorise(cle)


def autorise(cle: str) -> bool:
    """Le réglage est activé, ou autorisé pour cette séance."""
    return bool(R.get(cle, False)) or cle in seance.permis


BULLE_TRAVERSABLE = False  # un outil tourne : les clics de l'IA traversent la bulle
CLIC_PHYSIQUE = 0.0  # dernier vrai clic de la personne sur la bulle ou la barre (crochet de la souris)


def dans_panneau(x: int, y: int) -> bool:
    zones = ZONE_PANNEAU
    return bool(zones) and any(z[0] <= x < z[2] and z[1] <= y < z[3] for z in zones)


def langue() -> str:
    """Langue choisie, sinon celle de Windows : « fr », « es » ou « en »."""
    choisie = R.get("langue", "auto")
    if choisie in ("fr", "en", "es"):
        return choisie
    try:
        principale = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except Exception:
        return "en"
    return {0x0C: "fr", 0x0A: "es"}.get(principale, "en")


def texte(fr: str, en: str, es: str | None = None) -> str:
    """Texte dans la langue de Pocketgeist (français, espagnol, sinon anglais)."""
    return {"fr": fr, "es": es or en}.get(langue(), en)


class Refus(Exception):
    """L'outil ne doit pas s'exécuter ; le message est renvoyé à l'IA."""


COMMANDE_MAX = 8000  # au-delà, une commande ne s'affiche plus en entier : refusée (l'IA la coupe en plusieurs)
# invisibles ou trompeurs à l'affichage (retour chariot seul, contrôle, sens d'écriture, largeur nulle) : ce qui s'affiche
# doit être exactement ce qui part (relecture du 01/12/2026)
_ILLISIBLES = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\x85\u200b-\u200f\u202a-\u202e\u2028\u2029\u2060-\u2069\ufeff]")


ARRET = "STOPPED: l'utilisateur a arrêté le pilotage / the user stopped the control. Ne réessaie pas sans lui demander."


class Seance:
    """La séance de pilotage : accord, pause, textes, une seule IA à la fois. Lue par la bulle (fil Tk)."""

    def __init__(self) -> None:
        self._verrou = threading.RLock()
        self._demande_en_cours = threading.Lock()
        self._accord = False
        self._derniere = 0.0
        self._reponse: bool | None = None
        self.pause: str | None = None  # None, "manuelle", "utilisateur", "a_toi"
        self.demande = False            # la bulle demande l'accord
        self.derniere_demande = 0.0
        self.rebours_fin = 0.0
        self.refus_a = 0.0
        self.accepte_a = 0.0
        self.accepte_distant_a = 0.0    # ✓ donné à une demande du navigateur du cloud
        self._accord_pour: str | None = None  # session de l'IA à qui ✓ a été donné
        self.raison_demande = ""        # pourquoi l'IA demande à piloter (affiché avec ✓ / ✕)
        self.pilote: str | None = None  # session de l'IA qui pilote
        self.nom_ia = ""
        self.fin = ""                   # "fini" (EndSession), "arrete" (la personne) ; vide = fin sans nouvelles
        self.numero = 0                 # change à chaque nouvelle séance
        self.annonces: list[str] = []   # les 30 derniers textes
        self.total = 0                  # nombre de textes depuis le début de la séance (numéros)
        self.consigne = False           # le dernier texte est une consigne (« À toi », tutoriel) : il reste
        self.non_lus = 0
        self.a_toi_texte = ""
        self.a_toi_element = ""
        # question de l'IA (16/11/2026) : la séance attend ma réponse, donnée dans la page « Question » de la fenêtre
        self.humain_depuis = False      # la personne a cliqué, tapé ou repris depuis le dernier outil de l'IA
        self.redemander = False         # la prochaine séance attend ✓, même en « commencer tout de suite »
        self.relire = False             # reprise après une pause : l'IA relit l'écran avant son prochain geste (26/11/2026)
        self.messages_a_donner: list[str] = []  # ce que la personne écrit à l'IA, pas encore remis (prendre_messages)
        self.attentes = 0               # outils de l'IA qui attendent la personne en ce moment (accord, ▶, réponse) :
                                        # un message écrit maintenant leur arrive tout de suite (fenêtre : « remis »)
        self.pause_depuis = 0.0         # début de la pause en cours (notifications des demandes)
        self.pause_pour_ecrire = False  # la page des échanges ouverte depuis la bulle a mis en pause : l'envoi fait reprendre
        self.premier_plan_vu: tuple[str, str] = ("", "")  # la fenêtre au premier plan à la fin du dernier outil de l'IA
        self.question_texte = ""
        self.question_choix: list[str] = []
        self.question_num = 0
        self.question_etat = ""          # "", "attente", "repondue", "retiree"
        self.question_reponse = ""
        self.echanges: list[tuple[str, str]] = []
        self.derniere_activite = 0.0
        self.reprise_a = 0.0
        self.attente_outil = 0.0        # attente de la personne pendant l'outil en cours (secondes)
        self.gestes: collections.deque = collections.deque(maxlen=20)
        self.permis: set = set()        # réglages autorisés pour cette séance seulement
        self.flash: tuple | None = None  # (texte, jusqu'à quand) : écrit quelques secondes près de la bulle
        self.demande_droit: dict | None = None  # une méthode désactivée que l'IA propose d'activer
        self.retrait = False            # la main quitte la bulle après ✓ ou ▶ (mouvements ignorés un instant)
        self.dernier_mouvement = 0.0
        self.outil_en_cours = False     # un outil tourne : la bulle ne dit pas « réfléchit »
        self.arret_a = 0.0              # ■ : plus de demande d'accord pendant 5 s
        self.sur_reprise = None         # ▶ : l'IA reprend tout de suite (coordinateur.ceder)
        self.distant = False            # la séance se passe sur un autre appareil : la bulle suit, mes gestes ici ne comptent pas
        self.a_toi_ouvert = False       # pendant mon tour sur le navigateur de l'IA : j'y suis entré (▶ → « J'ai fini »)
        self.choix_appareil = False     # après ✓ : la bulle demande où faire la tâche (« Cet appareil » ou « Via l'appli »)
        self.derniere_action_ecran = 0.0  # dernière action de l'IA à l'écran (0 : elle ne le tient pas)
        self.commande_a_autoriser = ""  # une commande qui attend ▶ : affichée en entier dans la fenêtre Pocketgeist
        self.commande_vue_a = 0.0       # quand la fenêtre l'a montrée (▶ refusé avant : retour du 09/11/2026, ▶ pressé sans l'avoir lue)
        self.commande_vue_id = ""       # l'empreinte de la commande que la fenêtre a montrée (▶ vaut pour celle-là seulement)
        self._commande_verrou = threading.Lock()  # une seule commande attend ▶ à la fois (01/12/2026)
        self.commande_ok: tuple | None = None  # (empreinte, quand) : le vrai ▶ donné à une commande affichée
        self.lancement_autorise: tuple | None = None  # App(launch_executable) autorisé par ▶ : (programme, args, dossier)
        self.web_possible = False       # l'IA a dit que la tâche peut aussi se faire sur le web : alors seulement, le choix de l'appareil
        self.autre_appareil = ""        # dans la demande, j'ai choisi un autre appareil : message pour l'IA

    # ---- état -------------------------------------------------------------------------------------------------
    def active(self) -> bool:
        # Sans verrou : appelé depuis les crochets clavier et souris, qui ne doivent jamais attendre.
        # une pause « a_toi » ou manuelle attend la personne ; une pause « la personne a touché » s'éteint avec la séance
        # si l'IA ne revient plus (conversation fermée sans EndSession : sinon pause sans fin, audit du 05/11/2026)
        return self._accord and (self.pause in ("a_toi", "manuelle", "ecran", "question") or time.monotonic() - self._derniere < DUREE_SEANCE)

    def en_pause(self) -> bool:
        return self.pause is not None

    # ---- messages de la personne à l'IA (fenêtre « Parler à Claude ») --------------------------------------------
    # 01/12/2026 : un message écrit pendant un « À toi » restait dans la file, l'outil continuait d'attendre ▶ et l'IA ne
    # le voyait jamais. Maintenant, toute attente (accord, ▶ d'une pause, « À toi », commande, question, autorisation)
    # s'arrête dès qu'un message arrive, et l'outil rend le message à l'IA avec ce qui attend encore ; un outil qui allait
    # agir ne le fait pas avant que l'IA ait lu le message (avant_outil).
    def prendre_messages(self) -> list[str]:
        """Les messages pas encore remis à l'IA (vidés) ; dans l'historique, ils passent à « remis »."""
        with self._verrou:
            ms, self.messages_a_donner = self.messages_a_donner, []
            if ms:
                self.echanges = [(e[0], e[1], "remis") if len(e) > 2 and e[2] == "attente" else e for e in self.echanges]
        if ms:
            from windows_mcp.pocketgeist import journal as _j

            _j.note("message_remis", nombre=len(ms))
        return ms

    @staticmethod
    def texte_messages(ms: list[str]) -> str:
        """Ce que l'IA lit : chaque message, puis la consigne d'en tenir compte."""
        if not ms:
            return ""
        lignes = [f"MESSAGE de la personne (écrit dans la fenêtre Pocketgeist) : « {m} »" for m in ms]
        lignes.append("Lis-le avant tout : s'il te pose une question, réponds-lui (outil Question si tu as besoin de sa "
                      "réponse pour continuer, sinon dans ta réponse finale) ; s'il change la tâche, adapte-toi.")
        return "\n".join(lignes)

    def ce_qui_attend(self) -> str:
        """Ce qui attend encore la personne, pour l'IA qui vient de recevoir un message pendant une attente."""
        d = self.demande_droit
        if self.pause == "a_toi" and self.commande_a_autoriser:
            return ("Toujours en attente : la commande attend le ▶ de la personne (rien n'a été lancé). Rappelle le même "
                    "outil pour attendre encore, ou renonce selon son message.")
        if self.pause == "a_toi":
            return (f"Toujours en attente : le geste demandé (« {self.a_toi_texte} ») attend son ▶ (la consigne reste "
                    "affichée). Rappelle AToi avec le même geste pour attendre encore, ou demande autre chose selon son message.")
        if self.pause == "question":
            return ("Toujours en attente : ta question attend sa réponse (toujours affichée). Rappelle Question avec la même "
                    "question pour attendre encore, ou avec retirer=true si son message y répond.")
        if self.pause:
            return "Toujours en attente : le pilotage est en pause ; ton prochain outil attendra son ▶."
        if d and not d.get("reponse"):
            return ("Toujours en attente : ta demande d'autorisation attend sa réponse dans la bulle. Rappelle Autoriser "
                    "avec le même réglage pour attendre encore.")
        if not self._accord:
            return ("Toujours en attente : ta demande d'accord est affichée dans la bulle (pas encore de réponse) ; rien "
                    "n'a été fait sur le PC. Rappelle le même outil pour attendre encore.")
        return "Plus rien n'attend la personne : continue en tenant compte de son message."

    def _message_recu(self, outil_non_fait: bool = False) -> str:
        """Un message attend : le texte qui termine l'attente (message + ce qui attend encore) ; "" sinon."""
        if not self.messages_a_donner:
            return ""
        ms = self.prendre_messages()
        if not ms:
            return ""
        fin = "Ton outil n'a PAS été exécuté : rappelle-le si c'est toujours ce qu'il faut faire.\n" if outil_non_fait else ""
        return self.texte_messages(ms) + "\n" + fin + self.ce_qui_attend()

    def _attendre(self):
        """Compte les outils qui attendent la personne (with self._attendre(): …)."""
        seance = self

        class _Compte:
            def __enter__(self_):
                with seance._verrou:
                    seance.attentes += 1

            def __exit__(self_, *exc):
                with seance._verrou:
                    seance.attentes = max(0, seance.attentes - 1)
                return False

        return _Compte()

    def qui(self) -> str:
        return self.nom_ia or texte("Une IA", "An AI", "Una IA")

    # ---- textes -----------------------------------------------------------------------------------------------
    def _ajouter(self, t: str, consigne: bool) -> None:
        t = (t or "").strip().replace("\n", " ")[:220]
        if not t:
            return
        with self._verrou:
            self.consigne = consigne
            if self.annonces and self.annonces[-1] == t:
                return
            self.annonces.append(t)
            if self.annonces[0].startswith(("Demande :", "Request:", "Petición:")) and len(self.annonces) > 30:
                del self.annonces[1:-29]  # la raison de la demande reste en tête
            self.total += 1
            del self.annonces[:-30]
            if not R.get("texte_visible", True):
                self.non_lus += 1

    def annoncer(self, texte_action: str) -> None:
        # l'annonce du premier outil est la raison déjà affichée en tête (« Demande : … ») : pas deux fois
        if getattr(self, "_raison_ouverte", "") and (texte_action or "").strip().rstrip(". ") == self._raison_ouverte:
            self._raison_ouverte = ""
            return
        self._raison_ouverte = ""
        self._ajouter(texte_action, False)

    def consigner(self, texte_consigne: str) -> None:
        """Consigne (tutoriel, « À toi ») : reste affichée jusqu'au texte suivant, même en pause."""
        self._ajouter(texte_consigne, True)

    # ---- avant chaque outil -----------------------------------------------------------------------------------
    def avant_outil(self, nom: str, nom_ia: str = "", session: str = "", confiance: bool = False, raison: str = "") -> None:
        """Attend son tour (une IA à la fois), l'accord, puis la fin d'une pause."""
        sid = session or "?"
        debut = time.monotonic()
        prevenu = False
        while True:
            with self._verrou:
                pilote = self.pilote
                # une séance sur l'appareil distant n'est pas un accord pour ce PC : une IA locale attend sa fin (audit du 14/11/2026)
                maintenant = time.monotonic()
                # celle du cloud continue, à côté (29/12/2026) ; jamais pendant sa demande : un ✓ irait à la mauvaise IA
                if self.distant and self.active() and not self.demande_en_cours():
                    self._mettre_a_cote()
                    pilote = self.pilote
                distante = self.distant and (self.active() or self.demande_en_cours() or maintenant - self.accepte_distant_a < 15)
                # ✓ vient d'être touché pour l'IA qui demandait : une autre ne prend pas sa place avant qu'elle ait ouvert sa séance
                accordee = self._reponse is True and maintenant - self.accepte_a < EXPIRATION_DEMANDE
                if not distante and (pilote is None or pilote == sid or not (self.active() or self.demande_en_cours() or accordee)):
                    if self.distant:  # l'ancienne séance du cloud est finie : mes gestes comptent de nouveau pour ce PC
                        self.distant = False
                    self.pilote = sid
                    break
            if not prevenu:
                # 24/11/2026 : une deuxième conversation attendait sans que rien ne se voie (retour d'un utilisateur : « ça fait rien »)
                prevenu = True
                self.annoncer(texte(f"{nom_ia or 'Une autre IA'} attend que l'IA actuelle ait fini. Tu peux arrêter l'IA actuelle avec ■",
                                    f"{nom_ia or 'Another AI'} is waiting for the current AI to finish. You can stop the current AI with ■",
                                    f"{nom_ia or 'Otra IA'} espera a que la IA actual termine. Puedes detener la IA actual con ■"))
            if _trop_long(debut):
                raise Refus("PAUSE: BUSY: une autre IA pilote ce PC / another AI is controlling this PC. Rappelle le "
                            "même outil pour attendre ton tour.")
            time.sleep(1.0)
        if nom_ia:
            self.nom_ia = nom_ia
        if not self.active():
            if confiance:  # l'assistant de l'appli : c'est la personne qui vient de donner l'ordre
                self._ouvrir()
            else:
                if raison.strip():  # la bulle dit pourquoi l'IA demande (l'annonce de son premier outil)
                    self.raison_demande = raison.strip().replace("\n", " ")[:220]
                self._demander_accord()
        if nom not in SANS_SOURIS or nom in _politique.LECTURES_DE_CONTENU:  # regarder l'écran aussi : j'y tape peut-être (29/12/2026)
            # l'IA reprend l'écran : si je m'en sers à l'instant, elle me redemande la main (▶) au lieu de me l'arracher
            # le clic qui vient de donner l'accord ou d'appuyer sur ▶ (et la souris qui y allait) ne compte pas : il remettait en
            # pause aussitôt, plusieurs fois d'affilée (journaux du 17-18/11/2026)
            if not self.ecran_pris() and self.pause is None and self.geste_recent(8, souris=False, depuis=max(self.accepte_a, self.reprise_a) + 0.5):
                self.mettre_en_pause("ecran")
            # ma souris bouge : l'IA attend qu'elle s'arrête (1 s d'immobilité, 8 s au plus) au lieu de me la prendre en plein geste
            debut_attente = time.monotonic()
            while (nom not in SANS_SOURIS and self.pause is None and not self.distant and time.monotonic() - self.dernier_mouvement < 1.0
                   and time.monotonic() - debut_attente < 8):
                time.sleep(0.1)
            self.derniere_action_ecran = time.monotonic()
        else:
            self.derniere_action_ecran = 0.0  # un outil sans souris ni clavier : l'écran m'est rendu tout de suite
        # une commande attend ▶ : « À toi » ne prend pas sa place dans la bulle, sinon un ▶ donné à une consigne anodine
        # lançait la commande (audit du 28/12/2026). Commande laissée par l'IA (message, 4 min) : elle est retirée.
        commande_attend = bool(self.commande_a_autoriser) and self._commande_verrou.locked()
        if nom == "AToi" and self.commande_a_autoriser and not commande_attend:
            self.commande_a_autoriser, self.commande_vue_a, self.commande_vue_id, self.commande_ok = "", 0.0, "", None
        # une autorisation demandée puis laissée par l'IA (elle a reçu un message et fait autre chose) quitte la bulle
        d = self.demande_droit
        if nom != "Autoriser" and d and d.get("garder"):
            self.demande_droit = None
        # rappeler AToi ou Question pour attendre encore ne doit pas attendre la fin de sa propre pause (sinon, après ▶ ou la
        # réponse, l'outil reposait la même demande)
        if not ((nom == "AToi" and self.pause == "a_toi" and not commande_attend) or (nom == "Question" and self.pause == "question")):
            self.attendre_reprise()
        # un message de la personne attend : l'IA le lit avant d'agir (« arrête », « pas celui-là »…)
        message = self._message_recu(outil_non_fait=nom not in ("AToi", "Question", "Autoriser"))
        if message:
            raise Refus(message)
        if nom not in SANS_SOURIS:
            self.derniere_action_ecran = time.monotonic()
        with self._verrou:
            self._derniere = self.derniere_activite = time.monotonic()

    def _mettre_a_cote(self) -> None:
        """L'IA de la bulle travaille dans le cloud et une autre demande ce PC : la bulle passe à celle-ci, rien n'est envoyé au
        cloud. La première reste dans la liste, et reprend la bulle quand le PC est libre."""
        from windows_mcp.pocketgeist import distant, journal as _j

        _j.note("a_cote")
        self.distant = self._accord = self.demande = self.a_toi_ouvert = False
        self.pause = self.pilote = None
        self.fin, self.raison_demande, self.annonces, self.total, self.accepte_distant_a = "a_cote", "", [], 0, -1000.0
        if self.question_etat == "attente":
            self.question_etat = "retiree"
        distant.mettre_a_cote()

    def demande_en_cours(self) -> bool:
        """La bulle demande l'accord (oubliée si l'IA n'est pas revenue depuis une minute)."""
        if self.demande and time.monotonic() - self.derniere_demande > EXPIRATION_DEMANDE:
            self.demande = False
            self.pilote = None
        return self.demande

    def _attendre_hors_appli_calme(self) -> None:
        """Dans une appli où la personne ne veut pas être dérangée (un jeu), rien ne s'affiche : on attend qu'elle en sorte."""
        calmes = {str(x).strip().lower() for x in R.get("applis_calmes", [])}
        calmes |= {x + ".exe" for x in calmes if not x.endswith(".exe")}
        if not calmes:
            return
        from windows_mcp.pocketgeist.protections import premier_plan

        debut = time.monotonic()
        while premier_plan()[0] in calmes:
            self.demande = False
            if _trop_long(debut):
                raise Refus("PAUSE: la personne est dans une appli où elle ne veut pas être dérangée : ta demande d'accord "
                            "partira quand elle en sortira. Rappelle le même outil, ou dis-lui dans la conversation que tu attends.")
            time.sleep(1.0)

    def _demander_accord(self) -> None:
        with self._demande_en_cours:  # une seule demande à la fois, même si plusieurs outils arrivent ensemble
            if self.active():
                return
            if self._reponse is True and self._accord_pour == self.pilote and time.monotonic() - self.accepte_a < EXPIRATION_DEMANDE:
                return self._ouvrir()  # ✓ touché pendant que l'IA rappelait l'outil
            # ■ : on coupe une boucle automatique, mais la personne peut redemander tout de suite dans la conversation
            # (120 s bloquaient toute nouvelle demande, sans rien afficher : journal du 05/11/2026)
            if time.monotonic() - self.arret_a < 5:
                self.pilote = None
                raise Refus(ARRET)
            relire_reglages()
            self._attendre_hors_appli_calme()
            if not self.demande_en_cours():
                if time.monotonic() - self.refus_a < 5:
                    self.pilote = None
                    raise Refus("REFUSED: l'utilisateur vient de refuser / the user declined. Ne réessaie pas tout "
                                "seul : parle-lui dans la conversation.")
                mode = "demander" if self.redemander else R.get("accord", "demander")
                if mode == "rien":
                    return self._ouvrir()
                self._reponse = None
                self.derniere_demande = time.monotonic()  # sinon la demande passe pour oubliée tout de suite
                if not self.raison_demande:
                    self.raison_demande = ""
                # la demande : bulle repliée, texte simple (pas la boîte, qui polluait l'écran) : on sait tout de suite de quoi
                # il s'agit
                regler(texte_visible=True, texte_detail=False)
                self.demande = True
                self.rebours_fin = time.monotonic() + 3 if mode == "rebours" else 0.0
                from windows_mcp.pocketgeist import sons

                sons.demande()
            debut = time.monotonic()
            with self._attendre():
                self._attendre_accord(debut)
            self.demande = False
            self.rebours_fin = 0.0
            self._ouvrir()

    def _attendre_accord(self, debut: float) -> None:
        """L'attente de ✓ / ✕ dans la bulle (un message de la personne l'arrête : la demande reste affichée)."""
        while True:
            self.derniere_demande = time.monotonic()
            if self._reponse is True or (self.rebours_fin and time.monotonic() >= self.rebours_fin):
                break
            message = self._message_recu(outil_non_fait=True)
            if message:  # la demande reste affichée ; l'IA lit le message et rappelle l'outil
                raise Refus(message)
            self._attendre_hors_appli_calme()  # elle ouvre son jeu pendant la demande : la demande se cache
            if self._reponse is None and not self.demande:
                self.demande, self.derniere_demande = True, time.monotonic()
            if self._reponse is False:
                self.demande = False
                if self.autre_appareil:
                    m, self.autre_appareil = self.autre_appareil, ""
                    raise Refus(m)
                raise Refus("REFUSED: l'utilisateur a refusé dans la bulle / the user declined. Ne réessaie "
                            "pas tout seul : parle-lui dans la conversation.")
            if _trop_long(debut):
                # la demande reste dans la bulle ; l'IA rappelle l'outil pour attendre encore
                raise Refus("PAUSE: la personne n'a pas encore répondu dans la bulle / no answer yet. Rappelle le "
                            "même outil pour attendre encore (la demande reste affichée).")
            time.sleep(0.2)

    def choisir_autre_appareil(self) -> None:
        """Dans la demande, c'est moi qui choisis où l'IA travaille : ce PC, ou le navigateur du NAS."""
        self.web_possible = False
        from windows_mcp.pocketgeist import distant, journal as _j

        _j.note("appareil", choix="pc" if self.distant else "distant")
        if self.distant:
            distant.repondre("pc")
            self.demande = False
            return
        nom = f" ({distant.nom})" if distant.nom else ""
        self.autre_appareil = (f"APPAREIL: la personne veut que tu fasses cette tâche sur son navigateur distant{nom} (Pocketgeist "
                               "Distant), pas sur ce PC. Utilise les outils de ce navigateur ; ne réessaie pas ici.")
        self._reponse = False
        self.demande = False
        self.refus_a = time.monotonic()
        self.pilote = None

    def accepter(self) -> None:
        self.web_possible = False
        from windows_mcp.pocketgeist import journal as _j

        _j.note("accord", accepte=True, ia=self.nom_ia or None)
        if self.distant:
            from windows_mcp.pocketgeist import distant

            distant.repondre("oui")
            self.accepte_distant_a = time.monotonic()
        self.reprise_a = self.dernier_mouvement = time.monotonic()
        self.retrait = True
        self._reponse = None if self.distant else True  # un ✓ pour le navigateur du cloud n'ouvre rien sur ce PC
        self._accord_pour = self.pilote                 # et un ✓ ne vaut que pour l'IA qui a demandé
        self.accepte_a = time.monotonic()
        self.demande = False

    def refuser(self) -> None:
        self.web_possible = False
        from windows_mcp.pocketgeist import journal as _j

        _j.note("accord", accepte=False, ia=self.nom_ia or None)
        if self.distant:
            from windows_mcp.pocketgeist import distant

            distant.repondre("non")
            self.distant = False
        self.raison_demande = ""
        self._reponse = False
        self.demande = False
        self.refus_a = time.monotonic()
        self.pilote = None

    def _ouvrir(self) -> None:
        with self._verrou:
            raison = (self.raison_demande or "").strip().rstrip(". ")
            self._reponse = None
            self.raison_demande = ""
            self._accord = True
            self.redemander = False
            self.pause = None
            self.fin = ""
            self.annonces = []
            self.total = 0
        if not R.get("texte_visible", True):
            regler(texte_visible=True)  # une nouvelle séance montre toujours le texte
        if R.get("texte_detail", False):
            regler(texte_detail=False)  # et repart du texte simple : la boîte reste pour la séance où on l'a ouverte
        self._raison_ouverte = raison
        self.permis = set()  # une autorisation « pour cette séance » s'arrête avec elle
        if raison:  # la raison de la demande reste en tête de l'historique (sinon elle disparaît dès qu'on accepte)
            self._ajouter(texte(f"Demande : « {raison} »", f"Request: “{raison}”", f"Petición: «{raison}»"), False)
        with self._verrou:
            self.consigne = False
            self.non_lus = 0
            self.numero += 1
            self._derniere = self.derniere_activite = time.monotonic()
        from windows_mcp.pocketgeist import sons

        sons.debut()

    def toucher(self) -> None:
        """Le tutoriel est toujours là : la séance ne s'éteint pas et ne « réfléchit » pas."""
        self._derniere = self.derniere_activite = time.monotonic()

    # ---- pause ------------------------------------------------------------------------------------------------
    def note_personne(self, depuis: float) -> str:
        """Ce que la personne a fait pendant l'outil (depuis = son début) : l'IA doit le savoir, sinon elle croit à un
        geste raté. Attente de ▶, clic ou touche de la personne, pause en cours."""
        notes = []
        attente, self.attente_outil = self.attente_outil, 0.0
        if attente > 3:
            notes.append(f"⏸ Il a fallu attendre {int(attente)} s que la personne appuie sur ▶ (elle avait la main) : "
                         "relis l'écran avant de continuer, il a pu changer.")
        recents = [t for sorte, t in list(self.gestes) if t >= max(depuis - 1, self.reprise_a)]  # pendant l'outil
        if recents and attente <= 3:
            il_y_a = max(1, int(time.monotonic() - recents[-1]))
            notes.append(f"⚠ La personne a cliqué ou tapé il y a {il_y_a} s : ton geste a pu être gêné. Relis l'écran ; "
                         "si ça se répète, demande-lui de ne pas toucher pendant que tu agis.")
        if self.pause:
            notes.append("⏸ Le pilotage est en pause en ce moment : ton prochain outil attendra qu'elle appuie sur ▶.")
        # les messages de la personne ne passent plus par ici : control_notifications les ajoute au résultat de chaque
        # outil (Page, Commande et AToi compris), et une attente s'arrête dès qu'un message arrive (_message_recu)
        return "\n".join(notes)

    def attendre_reprise(self) -> None:
        debut = time.monotonic()
        try:
            self._attendre_reprise()
        finally:
            self.attente_outil += time.monotonic() - debut

    def _attendre_reprise(self) -> None:
        debut = time.monotonic()
        with self._attendre():
            self._attendre_reprise_boucle(debut)
        if not self._accord:
            raise Refus(ARRET)

    def _attendre_reprise_boucle(self, debut: float) -> None:
        while self.pause is not None:
            if not self._accord:
                raise Refus(ARRET)
            message = self._message_recu(outil_non_fait=True)
            if message:
                raise Refus(message)
            if _trop_long(debut):
                raise Refus("PAUSE: la personne a mis en pause (elle a touché le PC) et n'a pas encore appuyé sur ▶ / "
                            "still paused. Rappelle le même outil pour attendre encore ; si ça dure, demande-lui dans "
                            "la conversation.")
            # l'IA attend ▶ : elle est là, la séance ne s'éteint pas (sinon, au bout de 3 min de pause « la personne a
            # touché », la séance s'éteignait à moitié : bulle grisée et sans boutons, accord redemandé ; 30/11/2026)
            with self._verrou:
                self._derniere = time.monotonic()
            time.sleep(0.3)

    def mettre_en_pause(self, raison: str = "manuelle") -> None:
        with self._verrou:
            if self._accord:
                if self.pause is None:
                    from windows_mcp.pocketgeist import journal as _j

                    _j.note("pause", raison=raison)
                    self.pause_depuis = time.monotonic()
                self.pause = raison
        if self.distant and raison == "manuelle":
            from windows_mcp.pocketgeist import distant

            distant.repondre("pause")
        try:  # c'est à moi : ma souris et mon clavier sont libres tout de suite (sinon retenus encore quelques secondes)
            from windows_mcp.desktop.control import get_controller

            get_controller().fin_seance()
        except Exception as e:
            ignoree("pocketgeist.mettre_en_pause", e)

    @property
    def commande_id(self) -> str:
        """Empreinte de la commande qui attend ▶ ("" sans commande) : la fenêtre dit laquelle elle montre."""
        import hashlib

        c = self.commande_a_autoriser
        return hashlib.sha256(c.encode("utf-8", "surrogatepass")).hexdigest()[:16] if c else ""

    def commande_montree(self, ident: str) -> None:
        """La fenêtre affiche la commande d'empreinte « ident » : ▶ possible 1,5 s plus tard, pour celle-là seulement."""
        if self.commande_a_autoriser and ident and ident == self.commande_id and self.commande_vue_id != ident:
            self.commande_vue_id, self.commande_vue_a = ident, time.monotonic()

    def commande_lisible(self) -> bool:
        """Une commande attend ▶ : CETTE commande doit être affichée dans la fenêtre depuis au moins 1,5 s."""
        return not self.commande_a_autoriser or (
            self.commande_vue_id == self.commande_id and bool(self.commande_vue_a)
            and time.monotonic() - self.commande_vue_a >= 1.5)

    def autoriser_commande(self, c: str, programme: bool = False) -> str | None:
        """Montre « c » en entier dans la fenêtre Pocketgeist et attend ▶. None : la personne a autorisé exactement
        « c » ; sinon le texte à rendre à l'IA (PAUSE : rappeler le même outil). Refus si c'est trop long, illisible,
        ou si une autre commande attend déjà ▶ (un ▶ n'en autorisait plusieurs à la fois : relecture du 01/12/2026)."""
        if len(c) > COMMANDE_MAX:
            raise Refus(f"COMMANDE_TROP_LONGUE: {len(c)} caractères, au plus {COMMANDE_MAX} (au-delà, la personne ne "
                        "pourrait pas la lire en entier) : coupe-la en plusieurs commandes plus courtes.")
        if _ILLISIBLES.search(c):
            raise Refus("COMMANDE_ILLISIBLE: la commande contient des caractères invisibles ou de contrôle (retour chariot "
                        "seul, tabulation verticale, séparateur Unicode, sens d'écriture…) : la personne ne verrait pas ce "
                        "qui part vraiment. Écris-la en texte simple, une instruction par ligne (\\n) ou séparées par « ; ».")
        if not self._commande_verrou.acquire(blocking=False):
            raise Refus("COMMANDE_EN_ATTENTE: une autre commande attend déjà le ▶ de la personne : attends sa réponse "
                        "(une seule commande à la fois), puis rappelle cet outil.")
        try:
            if self.commande_a_autoriser != c:
                self.commande_a_autoriser, self.commande_vue_a, self.commande_vue_id = c, 0.0, ""
            ident = self.commande_id
            ok, self.commande_ok = self.commande_ok, None
            if ok and ok[0] == ident and time.monotonic() - ok[1] < 120:
                # ▶ donné pendant que l'IA rappelait l'outil : il compte (il fallait appuyer deux fois ; 28/12/2026)
                self.commande_a_autoriser, self.commande_vue_a, self.commande_vue_id = "", 0.0, ""
                return None
            from windows_mcp.pocketgeist import fenetre as _fen

            threading.Thread(target=_fen.ouvrir, args=("commande",), daemon=True).start()
            v = c if len(c) <= 120 else c[:120] + "…"
            if programme:
                geste = texte(f"autorise le programme affiché dans la fenêtre Pocketgeist : « {v} » (▶ pour le lancer, ■ pour arrêter)",
                              f"allow the program shown in the Pocketgeist window: “{v}” (▶ to start it, ■ to stop)",
                              f"autoriza el programa que muestra la ventana de Pocketgeist: «{v}» (▶ para iniciarlo, ■ para detener)")
            else:
                geste = texte(f"autorise la commande affichée dans la fenêtre Pocketgeist : « {v} » (▶ pour l'exécuter, ■ pour arrêter)",
                              f"allow the command shown in the Pocketgeist window: “{v}” (▶ to run it, ■ to stop)",
                              f"autoriza el comando que muestra la ventana de Pocketgeist: «{v}» (▶ para ejecutarlo, ■ para detener)")
            try:
                r = self.a_toi(geste, limite=400)
            except Refus:
                self.commande_a_autoriser = ""
                raise
            if r.startswith("PAUSE"):
                return ("PAUSE: la personne n'a pas encore autorisé " + ("le programme" if programme else "la commande") +
                        " : rappelle le même outil pour attendre encore.")
            if r.startswith("MESSAGE"):  # la commande reste affichée, rien n'est lancé : l'IA lit le message
                return r
            vue = self.commande_a_autoriser == c and self.commande_vue_id == ident
            vue = vue and bool(self.commande_ok) and self.commande_ok[0] == ident
            self.commande_ok = None
            self.commande_a_autoriser, self.commande_vue_a, self.commande_vue_id = "", 0.0, ""
            if not vue:
                return ("REFUSED: le ▶ ne portait pas sur cette commande (elle n'était pas affichée). Rien n'a été lancé : "
                        "rappelle le même outil, la personne la verra et décidera.")
            return None
        finally:
            self._commande_verrou.release()

    def reprendre(self) -> None:
        from windows_mcp.pocketgeist import journal as _j

        if self.pause == "question":  # une question attend ma réponse, pas un ▶ : ▶ ouvre la page de la question
            from windows_mcp.pocketgeist import fenetre

            threading.Thread(target=fenetre.ouvrir, args=("question",), daemon=True).start()
            return

        if self.pause == "a_toi" and not self.commande_lisible():  # pas de ▶ sur une commande qu'on n'a pas vue
            self.flash = (texte("Lis d'abord la commande dans la fenêtre Pocketgeist", "Read the command in the Pocketgeist window first",
                                "Lee primero el comando en la ventana de Pocketgeist"), time.monotonic() + 4)
            _j.note("reprise_refusee", raison="commande pas encore affichée")
            from windows_mcp.pocketgeist import fenetre

            threading.Thread(target=fenetre.ouvrir, args=("commande",), daemon=True).start()
            return

        import traceback

        origine = " < ".join(f"{f.name}:{f.lineno}" for f in traceback.extract_stack()[-5:-1][::-1])  # qui a repris (diagnostic)
        _j.note("reprise", apres=self.pause, origine=origine)
        self.humain_depuis = True  # pendant la pause, j'ai pu changer de fenêtre : l'IA relira avant d'agir
        if self.pause in ("utilisateur", "ecran", "manuelle", "a_toi"):
            self.relire = True  # j'ai pu tout changer pendant la pause : son étape d'avant n'est peut-être plus la bonne
        if self.distant:
            from windows_mcp.pocketgeist import distant

            distant.repondre("reprendre")
        with self._verrou:
            if self.pause == "a_toi" and self.commande_a_autoriser:
                self.commande_ok = (self.commande_id, time.monotonic())
            self.pause = None
            self.reprise_a = time.monotonic()
            self.retrait = True
            self.dernier_mouvement = time.monotonic()
            self._derniere = time.monotonic()
        if self.sur_reprise:
            try:
                self.sur_reprise()
            except Exception as e:
                ignoree("pocketgeist.reprendre", e)

    def basculer_pause(self) -> bool:
        """Ctrl+Alt+P, ⏸ / ▶ : vrai si c'est maintenant en pause."""
        if self.pause is not None:
            self.reprendre()
            return False
        self.mettre_en_pause("manuelle")
        return True

    def geste_recent(self, secondes: float = 15, souris: bool = False, depuis: float = 0.0) -> bool:
        """La personne a cliqué ou tapé il y a peu (avec souris=True, bouger la souris compte aussi) ; « depuis » : les gestes
        d'avant ne comptent pas (le clic sur ✓ ou ▶ et la main qui y allait)."""
        limite = max(time.monotonic() - secondes, depuis)
        return any(t >= limite and (souris or sorte != "souris") for sorte, t in list(self.gestes))

    def ecran_pris(self) -> bool:
        """L'IA tient l'écran : elle s'en est servie il y a moins de 5 s (elle enchaîne souvent geste, lecture, geste).
        Le tutoriel le tient pendant les étapes de la bulle et de la pause : sans ça, un clic n'y mettait jamais en pause et il restait bloqué."""
        from windows_mcp.pocketgeist import tutoriel

        if tutoriel.tient_ecran:
            return True
        return bool(self.derniere_action_ecran) and time.monotonic() - self.derniere_action_ecran < 5

    def geste_utilisateur(self, sorte: str = "geste") -> None:
        """Un geste de la personne (clic, touche, souris). Mode « je reprends la main » : un clic ou une touche met en pause ;
        bouger la souris ne fait rien. Mode « à deux » : rien ne met en pause."""
        maintenant = time.monotonic()
        self.gestes.append((sorte, maintenant))
        if self.distant:  # l'IA travaille ailleurs : je suis libre sur mon PC
            return
        if self.demande_droit:  # la personne vient répondre dans la bulle : pas une pause
            return
        # 0,3 s de grâce après ▶ (seulement le clic sur ▶ lui-même ; un double clic juste après remet en pause) ; mais prendre la souris PENDANT un geste de
        # l'IA met toujours en pause (sinon le geste s'arrête sans pause ni ▶ : leçon du 04/11/2026)
        if sorte == "souris":
            # bouger la souris ne met jamais en pause et ne bloque rien (22/11/2026) : seuls un clic ou une touche reprennent
            # la main ; l'IA attend seulement que la souris soit immobile avant d'agir (avant_outil)
            self.dernier_mouvement = maintenant
            return
        # « je reprends la main » : un clic ou une touche met en pause quand l'IA tient la souris ou le clavier (geste en
        # cours, ou geste il y a moins de 5 s). Quand elle travaille sans (page web par l'extension, commande, lecture), je
        # garde mon PC ; si elle veut reprendre la souris juste après que j'ai cliqué ou tapé, elle me demande la main avec
        # ▶ (avant_outil) au lieu de me l'arracher (30/11/2026).
        self.humain_depuis = True  # la fenêtre a pu changer : l'IA relira l'écran avant d'y agir
        if (self.active() and self.pause is None and QUAND_JE_TOUCHE == "pause"
                and (sorte == "pendant" or (self.ecran_pris() and maintenant - self.reprise_a > 0.3))):
            self.mettre_en_pause("utilisateur")

    def changer_mode(self) -> str:
        """Ctrl+Alt+D ou bouton de la bulle : « pause » (un geste met en pause) ou « à deux » (souris et clavier libres)."""
        nouveau = "a_deux" if QUAND_JE_TOUCHE == "pause" else "pause"
        regler(quand_je_touche=nouveau)
        from windows_mcp.pocketgeist import journal as _j

        _j.note("mode", mode=nouveau)
        # le mode choisi s'écrit quelques secondes au-dessus de la bulle
        self.flash = (texte("Mode à deux : souris et clavier libres, l'IA continue",
                            "Together: mouse and keyboard free, the AI carries on",
                            "A dos: ratón y teclado libres, la IA sigue") if nouveau == "a_deux" else
                      texte("Mode « je reprends la main » : un clic ou une touche met l'IA en pause",
                            "« I take over »: a click or a key pauses the AI",
                            "« Retomo el control »: un clic o una tecla pausa la IA"), time.monotonic() + 3)
        return nouveau

    # ---- une méthode désactivée : l'IA propose de l'activer, la personne répond dans la bulle ------------------------
    def demander_droit(self, cle: str, raison: str = "") -> str:
        """Attend ✓ (cette séance), ✓✓ (toujours) ou ✕ ; seuls les vrais clics et touches répondent, jamais l'IA."""
        cle = _cle_droit(cle)
        if not cle:
            return "Réglage inconnu. Réglages possibles : " + ", ".join(DROITS) + ", ou appli:<programme.exe>"
        from windows_mcp.pocketgeist import journal as _j, sons

        d = self.demande_droit
        if d and d["cle"] != cle and not d.get("garder") and not d["reponse"]:
            # une seule à la fois : la deuxième prenait la place de la première, qui recevait sa réponse (28/12/2026)
            return "PAUSE: une autre autorisation attend déjà la réponse de la personne. Attends-la, puis rappelle cet outil."
        # rappel après un message de la personne, ou deux fois la même : la demande reste affichée, rien n'est reposé
        if not (d and d["cle"] == cle and (d.get("garder") or not d["reponse"])):
            if _droit_acquis(cle):
                return "Déjà autorisé."
            _j.note("droit_demande", reglage=cle, raison=(raison or "")[:200])
            if not R.get("texte_visible", True):
                regler(texte_visible=True)  # la question doit se lire
            d = self.demande_droit = {"cle": cle, "raison": (raison or "").strip().replace("\n", " ")[:200], "reponse": None}
            sons.a_toi()
        else:
            d["garder"] = False
        debut = time.monotonic()
        garder = False
        try:
            with self._attendre():
                while True:
                    if d["reponse"]:
                        _j.note("droit_reponse", reglage=cle, reponse=d["reponse"])
                        return {"seance": "Autorisé pour cette séance : réessaie.", "toujours": "Autorisé pour toujours : réessaie.",
                                "non": "REFUSED: la personne a refusé d'activer ce réglage. Fais autrement, ou parle-lui."}[d["reponse"]]
                    if not self._accord:
                        raise Refus(ARRET)
                    message = self._message_recu()
                    if message:  # la demande reste dans la bulle ; l'IA la rappelle pour attendre encore
                        garder = d["garder"] = True
                        return message
                    if _trop_long(debut):
                        return "PAUSE: la personne n'a pas encore répondu. Rappelle le même outil pour attendre encore."
                    self._derniere = self.derniere_activite = time.monotonic()
                    time.sleep(0.2)
        finally:
            if not garder and self.demande_droit is d:
                self.demande_droit = None

    def repondre_droit(self, reponse: str) -> None:
        d = self.demande_droit
        if not d or d["reponse"]:
            return
        if reponse == "toujours":
            if d["cle"].startswith("appli:"):
                # pour toujours : elle sort de la liste des interdites, ou entre dans celle des permises
                nom = d["cle"][6:]
                liste = {x for x in R.get("applis_liste", []) if str(x).strip()}
                sans = {x for x in liste if (x.lower() if x.lower().endswith(".exe") else x.lower() + ".exe") != nom}
                regler(applis_liste=sorted(sans | {nom} if R.get("applis_mode", "sauf") == "seulement" else sans))
            else:
                regler(**{d["cle"]: True})
        elif reponse == "seance":
            self.permis.add(d["cle"])
        d["reponse"] = reponse

    # ---- « À toi » --------------------------------------------------------------------------------------------
    def a_toi(self, geste: str, element: str = "", limite: int = 200) -> str:
        from windows_mcp.pocketgeist import journal as _j

        nouveau = (geste or "").strip().rstrip(".")[:limite]
        if not (self.pause == "a_toi" and nouveau == self.a_toi_texte):  # rappel pour attendre encore : rien de reposé
            _j.note("a_toi", texte=(geste or "")[:200], element=(element or "")[:160] or None)
            from windows_mcp.pocketgeist import sons

            sons.a_toi()  # c'est à la personne d'agir : elle doit l'entendre
            try:  # le geste porte sur la page web où l'IA vient de travailler : elle passe devant la personne
                from windows_mcp.pocketgeist import extension as _ext

                _ext.montrer_page_de_travail()
            except Exception as e:
                ignoree("pocketgeist.a_toi", e)
            if not R.get("texte_visible", True):
                regler(texte_visible=True)  # la demande doit se lire
            self.a_toi_texte = nouveau
            self.a_toi_element = (element or "").strip().strip("«»\"“” ")[:160]
            self.consigner(texte(f"À toi : {self.a_toi_texte}", f"Your turn: {self.a_toi_texte}",
                                 f"Te toca: {self.a_toi_texte}"))
            self.mettre_en_pause("a_toi")
        debut = time.monotonic()
        with self._attendre():
            while self.pause == "a_toi":
                if not self._accord:
                    raise Refus(ARRET)
                message = self._message_recu()
                if message:  # la consigne reste affichée, la pause aussi : l'IA lit le message et décide
                    return message
                if _trop_long(debut):
                    return ("PAUSE: pas encore de ▶ : rappelle AToi avec le même geste pour attendre encore (la consigne "
                            "reste affichée), ou demande-lui dans la conversation.")
                time.sleep(0.3)
        self.a_toi_element = ""
        if not self._accord:
            raise Refus(ARRET)
        return ("La personne a appuyé sur ▶. Regarde l'écran pour vérifier qu'elle a bien fait le geste demandé : si "
                "ce n'est pas fait, redemande-le avec AToi en disant ce qui manque ; sinon continue.")

    def apres_outil(self) -> None:
        """Fin d'un outil de l'IA (lecture ou geste) : elle sait ce qui est au premier plan."""
        try:
            from windows_mcp.pocketgeist.protections import premier_plan

            self.premier_plan_vu = premier_plan()
        except Exception:
            self.premier_plan_vu = ("", "")
        self.humain_depuis = False

    # ---- question de l'IA ----------------------------------------------------------------------------------------
    def poser_question(self, question: str, choix=None) -> int:
        """La question s'affiche (bulle, son, page « Question ») ; la séance attend. Même question = même numéro."""
        from windows_mcp.pocketgeist import journal as _j, sons

        q = (question or "").strip()[:600]
        if self.question_etat == "attente" and q == self.question_texte:
            return self.question_num
        if isinstance(choix, str):
            choix = choix.split("|")
        self.question_texte = q
        self.question_choix = list(dict.fromkeys(str(c).strip()[:80] for c in (choix or []) if str(c).strip()))[:6]
        self.question_num += 1
        self.question_etat, self.question_reponse = "attente", ""
        _j.note("question", choix=len(self.question_choix))
        sons.demande()
        if not R.get("texte_visible", True):
            regler(texte_visible=True)
        self.non_lus += 1
        self.mettre_en_pause("question")
        if not self.distant:  # l'IA a la main sur ce PC : la question s'ouvre d'elle-même ; séance ailleurs (NAS) : la bulle suffit
            from windows_mcp.pocketgeist import fenetre

            threading.Thread(target=fenetre.ouvrir, args=("question",), daemon=True).start()
        return self.question_num

    def ecrire_a_l_ia(self, texte_: str) -> bool:
        """La personne écrit à l'IA (une question, une précision) sans attendre qu'elle demande (26/11/2026). L'IA le
        reçoit avec la réponse de son prochain outil ; si la page avait mis en pause, la séance reprend."""
        from windows_mcp.pocketgeist import journal as _j

        t = (texte_ or "").strip()[:2000]
        if not t or not (self.active() or self.demande_en_cours()):
            return False
        _j.note("message_personne", ia_attend=self.attentes > 0)
        if self.distant:  # la séance est sur l'appareil distant : le message part à son IA, pas à un outil d'ici
            from windows_mcp.pocketgeist import distant

            distant.repondre("message", t)
            self.echanges.append(("", t, "remis"))
            return True
        with self._verrou:
            # dans l'historique : un message de la personne (sans question avant), « attente » jusqu'à ce que l'IA le reçoive
            self.echanges.append(("", t, "attente"))
            self.messages_a_donner.append(t)
        if self.pause_pour_ecrire and self.pause == "manuelle":
            # la page ouverte depuis la bulle avait mis en pause : la pause finit, et l'outil qui attendait rend le message
            # à l'IA avant d'agir (avant_outil)
            self.pause_pour_ecrire = False
            self.reprendre()
        return True

    def ouvrir_les_echanges(self) -> None:
        """Bouton Questions de la bulle : la page des échanges, et l'IA attend pendant que j'écris (quel que soit le mode)."""
        if self.active() and self.pause is None:
            self.pause_pour_ecrire = True
            self.mettre_en_pause("manuelle")

    def repondre_question(self, reponse: str) -> bool:
        from windows_mcp.pocketgeist import journal as _j

        if self.question_etat != "attente":
            return False
        r = (reponse or "").strip()[:2000]
        self.echanges.append((self.question_texte, r))
        self.question_reponse, self.question_etat = r, "repondue"
        _j.note("question_repondue")
        if self.distant:
            from windows_mcp.pocketgeist import distant

            distant.repondre("reponse_question", r)
        with self._verrou:
            if self.pause == "question":
                self.pause = None
            self.reprise_a = self._derniere = time.monotonic()
        return True

    def retirer_question(self) -> None:
        if self.question_etat == "attente":
            from windows_mcp.pocketgeist import journal as _j

            self.question_etat = "retiree"
            _j.note("question_retiree")
            if self.pause == "question":
                self.pause = None

    def question(self, question: str, choix=None, retirer: bool = False) -> str:
        if retirer:
            self.retirer_question()
            return "Question retirée de la bulle. Continue avec la réponse que la personne t'a donnée dans la conversation."
        if not (question or "").strip():
            return "Question vide."
        num = self.poser_question(question, choix)
        debut = time.monotonic()
        with self._attendre():
            while self.question_etat == "attente" and self.question_num == num:
                if not self._accord:
                    raise Refus(ARRET)
                message = self._message_recu()
                if message:
                    return message
                if _trop_long(debut):
                    return ("PAUSE: pas encore de réponse. Rappelle Question avec la même question pour attendre encore (elle n'est "
                            "pas reposée) ; si la personne t'a répondu dans la conversation, rappelle-la avec retirer=true.")
                with self._verrou:
                    self._derniere = time.monotonic()  # l'IA attend : la séance ne s'éteint pas
                time.sleep(0.3)
        if not self._accord:
            raise Refus(ARRET)
        if self.question_etat == "repondue" and self.question_num == num:
            return "Réponse de la personne : " + self.question_reponse + "\nContinue la tâche avec cette réponse (regarde l'écran d'abord)."
        return "La question n'attend plus (séance terminée ou question retirée). Parle-lui dans la conversation."

    # ---- fin --------------------------------------------------------------------------------------------------
    def arreter(self, raison: str = "arrete") -> None:
        if self.distant and raison == "arrete":
            from windows_mcp.pocketgeist import distant

            distant.repondre("arret")
            self.distant = False
        with self._verrou:
            avait = self._accord
            if raison == "arrete":
                self.arret_a = time.monotonic()
            # après ■, ou une séance finie pendant une pause de la personne : la suivante redemande son accord, quel que soit le
            # réglage (l'IA repartait seule au bout de 5 s, ou en finissant puis en recommençant ; 29/12/2026)
            if raison == "arrete" or (avait and self.pause in ("utilisateur", "ecran", "manuelle", "a_toi")):
                self.redemander = True
            if avait:
                self.fin = raison
                self.relire = self.pause_pour_ecrire = False  # une nouvelle séance repart de zéro
                from windows_mcp.pocketgeist import journal as _j

                _j.note("fin_seance", raison=raison)
            self._accord = False
            self.pause = None
            if self.question_etat == "attente":
                self.question_etat = "retiree"
            self.echanges = []
            self.messages_a_donner = []  # une nouvelle séance ne reçoit pas les messages de la précédente
            self.pilote = None
            self.demande = False
            self._reponse = False  # même un ✓ pas encore pris par l'IA : ■ l'annule
            self.commande_a_autoriser, self.commande_vue_a, self.commande_vue_id, self.commande_ok = "", 0.0, "", None
            self.demande_droit = None
        if avait:
            from windows_mcp.pocketgeist import sons

            sons.fin()

    def terminer(self, session: str = "") -> bool:
        """Fin de séance demandée par l'IA (outil EndSession) : halo vert, « a fini ». Seulement par l'IA qui pilote."""
        if session and self.pilote and session != self.pilote:
            return False
        actif = self.active()
        self.arreter("fini")
        return actif


seance = Seance()
