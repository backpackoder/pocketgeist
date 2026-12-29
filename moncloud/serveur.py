#!/usr/bin/env python3
"""Mon cloud : la page et l'API qui gèrent les appareils du kit cloud de Pocketgeist (le navigateur et, si ce serveur
le permet, le téléphone virtuel), sur un seul port, derrière le jeton du kit.

- Chaque appareil : allumer, éteindre, redémarrer, arrêt automatique après un délai sans usage (ou toujours allumé),
  une seule main à la fois (prendre, demander, céder ou refuser, lâcher ; les autres regardent), historique.
  Le corps JSON dit lequel : "appareil": "navigateur" (par défaut) ou "telephone".
- Les écrans (dans le réseau Docker du kit, jamais publiés) passent par ici, seulement avec le jeton ou une session
  ouverte avec lui (HTTP et WebSocket) : celui du navigateur (Selkies, port 3000) sous /ecran/, celui du téléphone
  (ws-scrcpy, port 8000) sous /ecran-telephone/.
- Le téléphone (redroid) n'existe que si installer.sh a trouvé binder dans le noyau (TELEPHONE=oui dans .env) ; sinon
  l'API dit pourquoi (TELEPHONE_RAISON) et la page l'explique.
- Appairage par code à 6 chiffres : POST /appairer donne l'adresse et le jeton à une appli.

Docker : Mon cloud parle au moteur Docker par sa socket (/var/run/docker.sock), ce qui donne le contrôle de Docker sur
cette machine. Il ne touche qu'aux conteneurs de son propre kit (étiquette pocketgeist.cloud=1, même projet compose,
services connus : voir logique.autorise) et seulement pour les démarrer, les arrêter, les redémarrer et lire leur état
(pour le téléphone, son contrôle de santé dit quand Android a fini de démarrer : Mon cloud n'entre jamais dans un
conteneur).

Python 3.12 sans dépendance. Commande : `python serveur.py` (le serveur) ou `python serveur.py code` (nouveau code d'appairage).
"""
import http.client, json, os, re, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, quote, unquote

import logique as L
import compte as C
import tunnel as TU
import copies as CP

ICI = os.path.dirname(os.path.abspath(__file__))
JETON = os.environ.get("JETON", "")
JETONS = [j for j in (JETON, os.environ.get("JETON_EN_PLUS", "")) if j]   # un second jeton accepté, facultatif, comme Pocketgeist Distant
PORT = int(os.environ.get("PORT", "8045"))
DOSSIER = os.environ.get("DOSSIER", "/donnees")
DOSSIER_DISTANT = os.environ.get("DOSSIER_DISTANT", "/distant")    # les données de Pocketgeist Distant, en lecture seule
ECRAN_HOTE = os.environ.get("ECRAN_HOTE", "navigateur")
ECRAN_PORT = int(os.environ.get("ECRAN_PORT", "3000"))
ECRAN_TEL_HOTE = os.environ.get("ECRAN_TEL_HOTE", "ecran-telephone")   # ws-scrcpy, l'écran du téléphone
ECRAN_TEL_PORT = int(os.environ.get("ECRAN_TEL_PORT", "8000"))
PROC = os.environ.get("PROC", "/proc")   # /proc/misc et /proc/filesystems : ceux du noyau, vus aussi d'ici
SOCKET_DOCKER = os.environ.get("SOCKET_DOCKER", "/var/run/docker.sock")
ADRESSE = os.environ.get("ADRESSE_MONCLOUD", "")       # l'adresse de cette page, donnée aux applis à l'appairage
DISTANT_PORT = int(os.environ.get("DISTANT_PORT", "8043"))   # dans le réseau du kit, à côté du navigateur
ADRESSE_DISTANT = os.environ.get("ADRESSE_DISTANT", "")  # l'adresse de Pocketgeist Distant (l'IA)
NOM = os.environ.get("NOM", "")
FICHIER_ETAT = os.path.join(DOSSIER, "etat.json")
HISTORIQUE = os.path.join(DOSSIER, "historique.jsonl")
FICHIER_CODE = os.path.join(DOSSIER, "code.json")
HISTORIQUE_JOURS = 90
COOKIE = "pg_moncloud"
NAV, TEL = "navigateur", "telephone"   # les appareils
# le téléphone : installer.sh a vérifié que le noyau a binder (TELEPHONE=oui) ; jeu d'accès binder choisi (ou "")
TEL_POSSIBLE, TEL_RAISON = L.telephone_possible(os.environ)
TEL_BINDER = L.suffixe_binder(os.environ.get("TELEPHONE_BINDER"))
UDID_TEL = "telephone:5555"           # le téléphone tel qu'adb le voit depuis son écran (réseau du kit)
COMPTE = C.Compte(DOSSIER, NOM)


def verifier_tunnel():
    """Un peu après : la réponse à « quitter le compte » peut passer elle-même par ce tunnel."""
    if TUNNEL:
        m = threading.Timer(3, TUNNEL.verifier)
        m.daemon = True
        m.start()


TUNNEL = None   # tunnel.Tunnel, créé au démarrage   # le compte Pocketgeist de ce cloud (16/12/2026)
LIENS = {}  # liens de connexion à usage unique (en mémoire : un redémarrage les annule)
VERROU = threading.RLock()


def journal(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ---------- état enregistré et historique ----------

def charger():
    try:
        with open(FICHIER_ETAT) as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
        raise ValueError("pas un objet")
    except FileNotFoundError:
        return {}
    except ValueError as ex:   # abîmé : gardé à côté, jamais écrasé en silence (la liste des sessions y est)
        journal("état illisible, mis de côté :", repr(ex))
        os.replace(FICHIER_ETAT, FICHIER_ETAT + ".abime")
        return {}


def sauver():
    tmp = FICHIER_ETAT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(A.e, f, ensure_ascii=False, indent=1)
    os.replace(tmp, FICHIER_ETAT)


def noter(appareil, qui, quoi, detail=""):
    with open(HISTORIQUE, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "appareil": appareil, "qui": qui, "quoi": quoi,
                            "detail": str(detail or "")[:200]}, ensure_ascii=False) + "\n")


def lire_historique(jours=14):
    limite = time.time() - jours * 86400
    lignes = []
    try:
        with open(HISTORIQUE, encoding="utf-8") as f:
            for l in f:
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                if d.get("t", 0) >= limite:
                    lignes.append(d)
    except OSError:
        pass
    return lignes[::-1][:400]


def elaguer_historique():
    limite = time.time() - HISTORIQUE_JOURS * 86400
    garde = []
    try:
        with open(HISTORIQUE, encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    if json.loads(l).get("t", 0) >= limite:
                        garde.append(l)
                except (ValueError, AttributeError, TypeError):   # une ligne abîmée (coupure de courant) s'en va
                    continue
    except OSError:
        return
    tmp = HISTORIQUE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(garde)
    os.replace(tmp, HISTORIQUE)


A = None   # logique.Appareils, créé au démarrage


# ---------- Docker (API du moteur, par la socket) ----------

class ConnexionUnix(http.client.HTTPConnection):
    def __init__(self, chemin, timeout=60):
        super().__init__("localhost", timeout=timeout)
        self.chemin = chemin

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.chemin)


class Docker:
    """Le strict nécessaire : lister et inspecter les conteneurs du kit, les démarrer, les arrêter, les redémarrer.
    Chaque action revérifie juste avant que le conteneur est bien à nous (logique.autorise)."""

    def __init__(self, socket_):
        self.socket = socket_
        self.projet = None

    def requete(self, methode, chemin, corps=None, delai=60):
        c = ConnexionUnix(self.socket, delai)
        try:
            c.request(methode, chemin, body=json.dumps(corps).encode() if corps is not None else None,
                      headers={"Content-Type": "application/json"})
            r = c.getresponse()
            corps = r.read()
            try:
                return r.status, json.loads(corps) if corps else None
            except ValueError:
                return r.status, corps.decode(errors="replace")
        finally:
            c.close()

    def trouver_projet(self):
        """Le projet compose de Mon cloud lui-même (son conteneur porte l'étiquette) : il ne gère que celui-là."""
        if self.projet:
            return self.projet
        code, d = self.requete("GET", "/containers/" + quote(socket.gethostname()) + "/json")
        if code == 200 and isinstance(d, dict):
            self.projet = L.etiquettes(d).get(L.ETIQUETTE_PROJET)
        return self.projet

    def conteneurs(self):
        """service → conteneur (liste de l'API), seulement ceux du kit."""
        projet = self.trouver_projet()
        if not projet:
            return {}
        filtres = json.dumps({"label": [f"{L.ETIQUETTE}=1", f"{L.ETIQUETTE_PROJET}={projet}"]})
        code, d = self.requete("GET", "/containers/json?all=1&filters=" + quote(filtres))
        if code != 200 or not isinstance(d, list):
            raise RuntimeError(f"Docker : liste refusée ({code})")
        return {L.etiquettes(c).get(L.ETIQUETTE_SERVICE): c for c in d if L.autorise(c, projet)}

    def agir(self, service, action, t=15):
        if action not in ("start", "stop", "restart"):
            raise ValueError(action)
        c = self.conteneurs().get(service)
        if not c:
            raise RuntimeError(f"conteneur « {service} » introuvable : relance installer.sh")
        code, d = self.requete("GET", f"/containers/{c['Id']}/json")
        if code != 200 or not L.autorise(d, self.projet):   # revérifié juste avant d'agir
            raise RuntimeError("conteneur refusé")
        suite = "" if action == "start" else f"?t={int(t)}"
        code, d = self.requete("POST", f"/containers/{c['Id']}/{action}{suite}", delai=t + 60)
        if code not in (204, 304):
            raise RuntimeError(f"Docker : {action} {service} refusé ({code}) {d if isinstance(d, str) else (d or {}).get('message', '')}")


D = Docker(SOCKET_DOCKER)

# ---------- marche / arrêt du navigateur et du téléphone ----------

# l'écran de chaque appareil (dans le réseau Docker du kit, jamais publié) et le préfixe sous lequel Mon cloud le relaie
ECRANS = {NAV: ("/ecran", ECRAN_HOTE, ECRAN_PORT), TEL: ("/ecran-telephone", ECRAN_TEL_HOTE, ECRAN_TEL_PORT)}
DISTANTS = {}   # navigateur en plus → (préfixe, hôte, port) de son Pocketgeist Distant, relayé avec le jeton (16/12/2026)
MARCHE = {NAV: "eteint", TEL: "eteint"}                  # 'absent' | 'eteint' | 'demarrage' | 'allume'
OCCUPE = {NAV: None, TEL: None}                          # 'allumer' | 'eteindre' | 'redemarrer' pendant une action
ACTION = {NAV: threading.Lock(), TEL: threading.Lock()}  # une seule marche / arrêt à la fois, par appareil
COPIES = None    # copies.Copies : les navigateurs et téléphones en plus
CREATION = {}    # la création en cours d'un appareil en plus (elle peut durer : recopie d'un volume)


def genre(app):
    return CP.genre_de(app)


def connaitre(app):
    """Un appareil (de base ou en plus) a son état, son verrou, et, pour un navigateur en plus, son écran et son Distant."""
    MARCHE.setdefault(app, "eteint"); OCCUPE.setdefault(app, None); ACTION.setdefault(app, threading.Lock())
    if genre(app) == "navigateur" and app != NAV:
        ECRANS[app] = ("/ecran-" + app, app, ECRAN_PORT)
        DISTANTS[app] = ("/distant-" + app, app, 8043)


def oublier(app):
    for d in (MARCHE, OCCUPE, ACTION, ECRANS, DISTANTS):
        d.pop(app, None)


def telephone_multiple():
    """Plusieurs téléphones à la fois : seulement si le noyau donne un binder à chaque Android (binderfs), sans jeu fixe."""
    return TEL_POSSIBLE and TEL_RAISON == "binderfs" and not TEL_BINDER
BINDER = {"present": None}                               # binder vu dans le noyau à la dernière lecture


def une_a_la_fois(f):
    def g(appareil, *a, **k):
        if not ACTION[appareil].acquire(blocking=False):
            return False, "action_en_cours"
        try:
            return f(appareil, *a, **k)
        finally:
            ACTION[appareil].release()
    g.sans_verrou = f   # pour qui tient déjà le verrou (la copie)
    return g


def appareils_geres():
    extras = COPIES.ids() if COPIES else []
    navs = [NAV] + [a for a in extras if genre(a) == "navigateur"]
    tels = ([TEL] + [a for a in extras if genre(a) == "telephone"]) if TEL_POSSIBLE else []
    return navs + tels


def ecran_repond(appareil):
    _, hote, port = ECRANS[appareil if genre(appareil) == "navigateur" else TEL]   # l'écran des téléphones est partagé
    try:
        c = http.client.HTTPConnection(hote, port, timeout=3)
        c.request("HEAD", "/")
        ok = c.getresponse().status < 500
        c.close()
        return ok
    except OSError:
        return False


def binder_ici():
    """binder est-il chargé en ce moment ? (après un redémarrage du serveur, le module peut manquer)"""
    def lire(n):
        try:
            with open(os.path.join(PROC, n)) as f:
                return f.read()
        except OSError:
            return ""
    BINDER["present"] = L.binder_present(lire("misc"), lire("filesystems"), TEL_BINDER)
    return BINDER["present"]


def relire_marche():
    """L'état de tous les appareils, en une seule lecture de Docker."""
    try:
        cs = D.conteneurs()
    except Exception as ex:
        journal("Docker :", repr(ex))
        return dict(MARCHE)
    for app in appareils_geres():
        c = cs.get(app)
        if genre(app) == "navigateur":
            MARCHE[app] = "absent" if not c else "eteint" if c.get("State") != "running" else "allume" if ecran_repond(app) else "demarrage"
        else:
            pret = bool(c) and c.get("State") == "running" and "(healthy)" in str(c.get("Status", ""))
            MARCHE[app] = L.marche_telephone(c, pret and ecran_repond(app))   # l'écran n'est interrogé qu'Android prêt
    if TEL_POSSIBLE:
        binder_ici()
    return dict(MARCHE)


def _attendre_en_marche(service):
    for _ in range(20):
        if (D.conteneurs().get(service) or {}).get("State") == "running":
            return
        time.sleep(1)


def _demarrer_ou_redemarrer(service, t=5):
    c = D.conteneurs().get(service) or {}
    D.agir(service, "restart" if c.get("State") == "running" else "start", t)


@une_a_la_fois
def allumer(appareil, qui):
    OCCUPE[appareil] = "allumer"
    try:
        if genre(appareil) == "navigateur":
            D.agir(appareil, "start")
            # Pocketgeist Distant partage le réseau du navigateur : il doit repartir après lui (sinon son réseau est mort)
            _attendre_en_marche(appareil)
            D.agir(CP.compagnon(appareil), "restart", 5)   # « restart » démarre aussi un Distant arrêté ou jamais lancé
        else:
            if not binder_ici():
                return False, "binder_disparu"
            D.agir(appareil, "start")
            _attendre_en_marche(appareil)
            if appareil == TEL:
                # l'écran repart avec le téléphone : sa liaison adb et son serveur vidéo dans Android sont neufs
                _demarrer_ou_redemarrer("ecran-telephone")
            else:
                relier_ecran(appareil)
        with VERROU:
            A.activite(appareil)
            noter(appareil, qui, "allume")
            sauver()
        MARCHE[appareil] = "demarrage"
        return True, ""
    except Exception as ex:
        journal("allumer", appareil, ":", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE[appareil] = None
        relire_marche()


@une_a_la_fois
def eteindre(appareil, qui, raison="eteint"):
    OCCUPE[appareil] = "eteindre"
    try:
        nav = genre(appareil) == "navigateur"
        compagnon, principal, t = CP.compagnon(appareil), appareil, (15 if nav else 10)
        # l'écran des téléphones est partagé : il ne s'arrête qu'avec le dernier téléphone allumé
        if not nav and any(MARCHE.get(a) in ("allume", "demarrage") for a in appareils_geres() if genre(a) == "telephone" and a != appareil):
            compagnon = None
        if compagnon:
            try:
                D.agir(compagnon, "stop", 10 if nav else 5)
            except RuntimeError as ex:   # Distant (ou l'écran) déjà arrêté ou absent : l'appareil s'arrête quand même
                journal("éteindre", compagnon, ":", ex)
        D.agir(principal, "stop", t)   # arrêt propre (sinon Brave dit ensuite « a cessé de fonctionner »)
        with VERROU:
            A.eteint(appareil)
            noter(appareil, qui, raison)
            sauver()
        MARCHE[appareil] = "eteint"
        return True, ""
    except Exception as ex:
        journal("éteindre", appareil, ":", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE[appareil] = None
        relire_marche()


@une_a_la_fois
def redemarrer(appareil, qui):
    OCCUPE[appareil] = "redemarrer"
    try:
        if genre(appareil) == "navigateur":
            D.agir(appareil, "restart", 15)
            D.agir(CP.compagnon(appareil), "restart", 5)
        else:
            D.agir(appareil, "restart", 10)
            if appareil == TEL:
                _demarrer_ou_redemarrer("ecran-telephone")
            else:
                relier_ecran(appareil)
        with VERROU:
            noter(appareil, qui, "redemarre")
            sauver()
        MARCHE[appareil] = "demarrage"
        return True, ""
    except Exception as ex:
        journal("redémarrer", appareil, ":", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE[appareil] = None
        relire_marche()


def changer_format(appareil, fmt, qui):
    """Ordinateur ou téléphone : rangé avec les données de la session, qui redémarre si elle est allumée."""
    allume = MARCHE.get(appareil) in ("allume", "demarrage")
    try:
        COPIES.regler_format(appareil, fmt)
    except Exception as ex:
        journal("format", appareil, ":", repr(ex))
        return False, str(ex)[:120]
    with VERROU:
        A.info(appareil)["format"] = fmt
        noter(appareil, qui, "format_" + fmt)
        sauver()
    return redemarrer(appareil, qui) if allume else (True, "")


def relier_ecran(appareil):
    """L'écran des téléphones (ws-scrcpy) est partagé : un téléphone en plus y est relié par adb, écran allumé s'il le faut."""
    if (D.conteneurs().get("ecran-telephone") or {}).get("State") != "running":
        D.agir("ecran-telephone", "start")
        time.sleep(3)
    c = D.conteneurs().get("ecran-telephone")
    if not c:
        return
    for _ in range(24):   # Android met un moment à ouvrir adb : on retente 2 minutes
        code, d = D.requete("POST", f"/containers/{c['Id']}/exec", {"Cmd": ["adb", "connect", f"{appareil}:5555"], "AttachStdout": False, "AttachStderr": False})
        if code == 201:
            D.requete("POST", f"/exec/{d['Id']}/start", {"Detach": True})
        time.sleep(5)
        if MARCHE.get(appareil) == "allume" or (D.conteneurs().get(appareil) or {}).get("State") != "running":
            return
        relire_marche()


def creer_copie(g, mode, nom, base_allumee, qui="", fmt="ordinateur"):
    """[g] : navigateur ou telephone. Une copie se fait appareil éteint : allumé et libre, il s'éteint le temps de la
    copie puis se rallume tout seul (27/12/2026 : la personne n'a pas à y penser) ; quelqu'un d'autre s'en sert : refus."""
    arrete = tenu = False
    try:
        if mode == "copie":   # le verrou pendant toute la copie : personne ne peut l'allumer au milieu
            if not ACTION[g].acquire(blocking=False):
                raise RuntimeError("action_en_cours")
            tenu = True
            base_allumee = MARCHE.get(g) in ("allume", "demarrage")
        if mode == "copie" and base_allumee:
            with VERROU:
                m = A.info(g).get("main")
            if m and m["qui"] != qui:
                raise RuntimeError("base_allumee")
            ok, msg = eteindre.sans_verrou(g, qui or "copie", "eteint_copie")
            if not ok:
                raise RuntimeError(msg or "base_allumee")
            arrete, base_allumee = True, False
            OCCUPE[g] = "copie"   # « toujours allumé » ne le rallume pas pendant la copie
        app = COPIES.ajouter(g, mode, nom, telephone_multiple(), base_allumee, fmt)
        with VERROU:
            connaitre(app)
            A.info(app)["format"] = fmt
            sauver()
        CREATION.clear()
    except Exception as ex:
        journal("copies :", repr(ex))
        CREATION.update({"en_cours": False, "erreur": str(ex)[:120]})
    finally:
        if tenu:
            ACTION[g].release()
        if arrete:
            OCCUPE[g] = None
            allumer(g, qui or "copie")
    relire_marche()


def usage_distant():
    """Le dernier usage par l'IA : le journal de Pocketgeist Distant change à chaque action (sans contenu des pages)."""
    try:
        return int(os.path.getmtime(os.path.join(DOSSIER_DISTANT, "journal.jsonl")))
    except OSError:
        return 0


def usage_ailleurs(appareil):
    """Un usage vu hors de Mon cloud : pour le navigateur, l'IA par Pocketgeist Distant ; le téléphone n'en a pas encore."""
    return usage_distant() if appareil == NAV else 0   # les Distant des navigateurs en plus gardent leur journal en mémoire


MAIN_DITE = {}   # navigateur → la prise de main déjà dite à son Pocketgeist Distant


def dire_la_main(app):
    """La personne a la main sur ce navigateur (elle y tape peut-être un mot de passe) : l'IA qui y travaille est mise en pause,
    et reprend quand la main est rendue (29/12/2026). Redit régulièrement : Distant a pu redémarrer."""
    if genre(app) != "navigateur":
        return
    with VERROU:
        m = A.info(app).get("main") or {}
        depuis = m.get("depuis") if m.get("page") else None
    if not depuis and MAIN_DITE.get(app) is None:
        return
    hote, port = DISTANTS[app][1:] if app in DISTANTS else (ECRAN_HOTE, DISTANT_PORT)
    try:
        c = http.client.HTTPConnection(hote, port, timeout=3)
        c.request("POST", "/main", json.dumps({"depuis": depuis}), {"Authorization": "Bearer " + JETON, "Content-Type": "application/json",
                                                                      "X-Pocketgeist-Main": "prise" if depuis else "rendue"})
        if c.getresponse().status == 200:
            MAIN_DITE[app] = depuis
        c.close()
    except OSError:
        pass   # éteint, ou un Distant d'avant : la boucle réessaie


def surveiller():
    dernier_elagage = 0
    while True:
        try:
            marche = relire_marche()
            with VERROU:
                A.surveiller_mains()
                sauver()
                a_faire = [(app, None if OCCUPE[app] else L.decider(A.e, app, marche[app], usage_ailleurs(app)))
                           for app in appareils_geres()]
            for app, _ in a_faire:
                if marche[app] == "allume":
                    dire_la_main(app)
            for app, quoi in a_faire:
                if quoi == "allumer":
                    ok, msg = allumer(app, "auto")
                    if not ok and msg == "binder_disparu":
                        with VERROU:   # « toujours allumé » ne peut rien sans binder : on ne réessaie pas sans fin
                            A.e["reglages"][L.REGLAGES_MARCHE[genre(app)][0]] = False
                            noter(app, "auto", "binder_disparu")
                            sauver()
                elif quoi == "eteindre":
                    eteindre(app, "auto", "eteint_sans_usage")
            if time.time() - dernier_elagage > 86400:
                with VERROU:   # une ligne notée pendant ce temps serait perdue
                    elaguer_historique()
                dernier_elagage = time.time()
        except Exception as ex:   # la boucle ne doit jamais s'arrêter
            journal("surveillance :", repr(ex))
        time.sleep(15)


# ---------- page et API ----------

def vue_appareil(appareil):
    a = A.info(appareil)
    marche = "demarrage" if OCCUPE[appareil] in ("allumer", "redemarrer") else MARCHE[appareil]
    return {"id": appareil, "genre": genre(appareil), "nom": COPIES.nom(appareil) if COPIES else "", "etat": marche, "occupe": OCCUPE[appareil], "main": a.get("main"),
            "ensemble": bool(a.get("ensemble")), "format": a.get("format") or "ordinateur", "demande": a.get("demande"),
            "spectateurs": sorted(a.get("spectateurs", {})),
            "eteint_dans_min": A.eteint_dans_min(appareil, marche, usage_ailleurs(appareil))}


def resume():
    tel = {"disponible": TEL_POSSIBLE, "raison": TEL_RAISON}
    if TEL_POSSIBLE:
        tel.update(vue_appareil(TEL), udid=UDID_TEL)
        if MARCHE[TEL] == "eteint" and not binder_ici():   # deux petits fichiers du noyau, relus à chaque fois
            tel["raison"] = "binder_disparu"   # le serveur a redémarré sans recharger binder : l'allumer échouera
    extras = []
    for app in appareils_geres():
        if app not in (NAV, TEL):
            v = vue_appareil(app)
            if genre(app) == "telephone":
                v["udid"] = f"{app}:5555"
            extras.append(v)
    return {"nom": NOM, "occupe": OCCUPE[NAV], "navigateur": vue_appareil(NAV), "telephone": tel, "extras": extras,
            "copies": {"telephone_multiple": telephone_multiple(), "creation": dict(CREATION)},
            "reglages": dict(A.e["reglages"]),
            "version": int(os.path.getmtime(os.path.join(ICI, "page.html")))}


def adresse_client(h):
    return h.client_address[0]


APPAIRAGE = None   # logique.Appairage


class Requete(BaseHTTPRequestHandler):
    server_version = "MonCloud"
    sys_version = ""

    def log_message(self, *a):
        pass

    # --- réponses ---
    def repondre(self, code, corps, type_="application/json; charset=utf-8", entetes=()):
        if isinstance(corps, (dict, list)):
            corps = json.dumps(corps, ensure_ascii=False)
        corps = corps.encode() if isinstance(corps, str) else corps
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        for k, v in entetes:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def cookie_session(self):
        # pas de « Secure » : derrière Tailscale, la page est souvent en http ; HttpOnly : invisible pour les scripts
        v = L.nouvelle_session(JETON)
        return ("Set-Cookie", f"{COOKIE}={v}; Path=/; Max-Age={L.SESSION_DUREE}; HttpOnly; SameSite=Lax")

    # --- qui parle ---
    def session(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        m = c.get(COOKIE)
        return m.value if m else None

    def autorise(self, changement):
        """Jeton en en-tête (applis), ou session du navigateur ; pour une session, une requête qui change quelque chose
        (ou un WebSocket) doit venir de cette page même (Origin)."""
        if self.headers.get("Authorization"):
            return any(L.jeton_ok(self.headers["Authorization"], j) for j in JETONS)
        if not any(L.session_ok(self.session(), j) for j in JETONS):
            return False
        return not changement or L.origine_ok(self.headers.get("Origin"), self.headers.get("Host"))

    def corps(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= 65536:   # négatif : la lecture ne finirait jamais
            self.close_connection = True
            return {}
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    # --- GET ---
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        chemin = url.path
        app_ecran = self.appareil_ecran(chemin)
        if app_ecran:
            return self.ecran(app_ecran)
        if chemin in ("/", "/index.html"):
            with open(os.path.join(ICI, "page.html"), encoding="utf-8") as f:
                return self.repondre(200, f.read(), "text/html; charset=utf-8")
        if chemin == "/sante":   # pour vérifier que le serveur répond (rien d'autre)
            return self.repondre(200, {"ok": True})
        if chemin == "/connexion":  # lien à usage unique donné à une appli (POST /api/lien-connexion) : ouvre la session
            code = (parse_qs(url.query).get("c") or [""])[0]
            with VERROU:
                suite = L.utiliser_lien(LIENS, code, time.time())
            if suite is None:
                return self.repondre(303, b"", "text/plain", entetes=[("Location", "/")])
            return self.repondre(303, b"", "text/plain", entetes=[("Location", suite), self.cookie_session()])
        if not chemin.startswith("/api/"):
            return self.repondre(404, {"erreur": "introuvable"})
        if not self.autorise(False):
            return self.repondre(401, {"erreur": "jeton"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if chemin == "/api/etat":
            with VERROU:
                qui = A.e.get("clients", {}).get(L.cle_valide(self.headers.get("X-Pg-Cle")), {}).get("nom")
                return self.repondre(200, {**resume(), **({"toi": qui} if qui else {})})
        if chemin == "/api/compte":   # le compte Pocketgeist de ce cloud, ses appareils, et l'état du tunnel
            avant, r = COMPTE.masque(), COMPTE.appareils()
            if avant and not COMPTE.masque():   # retiré du compte depuis un autre appareil
                verifier_tunnel()
            return self.repondre(200, {**r, "tunnel": TUNNEL.etat if TUNNEL else "arrete"})
        if chemin == "/api/historique":
            try:
                jours = max(1, min(int(q.get("jours", 14)), HISTORIQUE_JOURS))
            except ValueError:
                jours = 14
            lignes = lire_historique(jours)
            if q.get("appareil"):
                lignes = [l for l in lignes if l.get("appareil") == q["appareil"]]
            return self.repondre(200, {"lignes": lignes})
        self.repondre(404, {"erreur": "introuvable"})

    def client(self, d):
        """Le nom de l'appareil qui parle. Avec sa clé : un nom à lui seul, choisi dans la page, sinon celui du compte
        (donné par le connecteur, pour qui passe par le tunnel), sinon son type. Sans clé (IA, appli) : le nom donné."""
        donne, cle = L.nom_valide(d.get("qui")), L.cle_valide(d.get("cle"))
        if not cle:
            return donne
        compte = L.nom_valide(unquote(self.headers.get("X-Pg-Appareil") or ""))
        return A.nom_pour(cle, (donne if d.get("choisi") is True else compte) or donne or "?")

    # --- POST ---
    def do_POST(self):
        chemin = urlparse(self.path).path
        app_ecran = self.appareil_ecran(chemin)
        if app_ecran:
            return self.ecran(app_ecran)
        if chemin == "/appairer":
            return self.appairer()
        if chemin == "/api/connexion":     # le jeton tapé dans la page (ou envoyé par une appli) ouvre une session
            d = self.corps()
            jeton = str(d.get("jeton") or "").strip()
            if not jeton and self.headers.get("Authorization", "").startswith("Bearer "):
                jeton = self.headers["Authorization"][7:]
            if not (any(L.jeton_ok("Bearer " + jeton, j) for j in JETONS) and L.origine_ok(self.headers.get("Origin"), self.headers.get("Host"))):
                time.sleep(1)   # ralentit les essais au hasard (le jeton fait 64 caractères)
                return self.repondre(401, {"erreur": "jeton"})
            return self.repondre(200, {"ok": True}, entetes=[self.cookie_session()])
        if chemin == "/api/lien-connexion":  # seulement avec le jeton (une appli), jamais avec une session de navigateur
            if not any(L.jeton_ok(self.headers.get("Authorization", ""), j) for j in JETONS):
                return self.repondre(401, {"erreur": "jeton"})
            d = self.corps()
            with VERROU:
                code = L.nouveau_lien(LIENS, time.time(), d.get("suite"))
            return self.repondre(200, {"lien": "/connexion?c=" + code, "expire_s": L.LIEN_DUREE})
        if chemin == "/api/deconnexion":
            return self.repondre(200, {"ok": True}, entetes=[("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")])
        if not chemin.startswith("/api/"):
            return self.repondre(404, {"erreur": "introuvable"})
        if not self.autorise(True):
            return self.repondre(401, {"erreur": "jeton"})
        d = self.corps()
        if chemin.startswith("/api/compte/"):   # compte Pocketgeist : e-mail + code, se déconnecter, retirer un appareil
            r = {"/api/compte/code": lambda: COMPTE.code(d.get("email", ""), d.get("langue", "")),
                 "/api/compte/connexion": lambda: COMPTE.connexion(d.get("email", ""), d.get("code", "")),
                 "/api/compte/ouvrir": lambda: COMPTE.ouvrir(d.get("appareil", "")),
                 "/api/compte/retirer": lambda: COMPTE.retirer(str(d.get("appareil") or "") or None)}.get(chemin)
            if not r:
                return self.repondre(404, {"erreur": "introuvable"})
            fait = r()
            if chemin != "/api/compte/ouvrir":
                verifier_tunnel()
            return self.repondre(200, fait)
        if chemin.startswith("/api/copies/"):   # navigateurs et téléphones en plus (16/12/2026)
            return self.copies(chemin, d)
        with VERROU:
            qui = self.client(d) or "?"
        page = d.get("page") is True
        tache = str(d.get("tache") or "")[:200]
        app = d.get("appareil") or NAV   # l'appareil visé : un navigateur (par défaut le principal) ou un téléphone
        if app not in appareils_geres() and app != TEL:
            return self.repondre(400, {"erreur": "appareil_inconnu"})
        if app == TEL and not TEL_POSSIBLE and chemin != "/api/reglages":
            with VERROU:
                return self.repondre(409, {"erreur": "telephone_indisponible", "raison": TEL_RAISON, **resume()})
        ok, msg = True, ""
        if chemin == "/api/allumer":
            with VERROU:
                if not A.info(app).get("main"):
                    A.prendre(app, qui, tache, page)
                    sauver()
            ok, msg = allumer(app, qui)
        elif chemin in ("/api/eteindre", "/api/redemarrer"):
            with VERROU:
                m = A.info(app).get("main")
                if m and m["qui"] != qui:
                    return self.repondre(409, {"erreur": "occupe", "qui": m["qui"], **resume()})
                cle = L.REGLAGES_MARCHE[genre(app)][0]
                if chemin == "/api/eteindre" and app in (NAV, TEL) and A.e["reglages"].get(cle):   # pas pour une session en plus
                    A.e["reglages"][cle] = False   # éteindre à la main retire « toujours allumé »
            ok, msg = eteindre(app, qui) if chemin == "/api/eteindre" else redemarrer(app, qui)
        elif chemin == "/api/main/essayer":   # prendre seulement si elle est libre (jamais une demande) : pour les IA
            with VERROU:
                ok, msg = A.prendre(app, qui, tache, page)
                sauver()
        elif chemin in ("/api/main/prendre", "/api/main/demander"):
            with VERROU:
                ok, msg = A.demander(app, qui, tache, page)
                sauver()
        elif chemin == "/api/main/repondre":
            with VERROU:
                ok = A.repondre(app, qui, bool(d.get("accepter")))
                sauver()
        elif chemin == "/api/main/annuler":
            with VERROU:
                A.annuler_demande(app, qui)
                sauver()
        elif chemin == "/api/main/lacher":
            with VERROU:
                ok = A.lacher(app, qui)
                sauver()
        elif chemin == "/api/moi":            # la page s'ouvre : seulement connaître son nom (« toi »)
            with VERROU:
                sauver()
        elif chemin == "/api/vivant":         # la page est ouverte : je regarde (et c'est un usage)
            with VERROU:
                A.regarder(app, qui, page)
                sauver()
        elif chemin == "/api/absent":         # la page est quittée : la main se lâche bientôt si on ne revient pas
            with VERROU:
                A.partir(app, qui)
                sauver()
        elif chemin == "/api/session":        # une session : un appareil à la fois ou plusieurs ensemble ; son format
            fmt = d.get("format")
            if fmt is not None and (fmt not in CP.FORMATS or genre(app) != "navigateur"):
                return self.repondre(400, {"erreur": "demande"})
            with VERROU:
                m = A.info(app).get("main")
                if m and m["qui"] != qui:
                    return self.repondre(409, {"erreur": "occupe", "qui": m["qui"], **resume()})
                if isinstance(d.get("ensemble"), bool):
                    A.regler_ensemble(app, qui, d["ensemble"])
                    if not d["ensemble"] and page:   # celui qui revient à un seul garde la main
                        A.prendre(app, qui, "", True)
                    sauver()
            if fmt and fmt != (A.info(app).get("format") or "ordinateur"):
                ok, msg = changer_format(app, fmt, qui)
        elif chemin == "/api/reglages":
            with VERROU:
                L.appliquer_reglages(A.e["reglages"], d)
                A.info(app)["dernier_usage"] = int(time.time())   # un délai raccourci n'éteint pas l'appareil à l'instant
                sauver()
        else:
            return self.repondre(404, {"erreur": "introuvable"})
        if chemin.startswith("/api/main/") or chemin in ("/api/session", "/api/allumer"):
            dire_la_main(app)
        with VERROU:
            rep = {**resume(), "toi": qui}
        if not ok:
            rep["erreur"] = msg or "refuse"
        self.repondre(200 if ok else 409, rep)

    def copies(self, chemin, d):
        """Ajouter (vierge ou copie), renommer ou supprimer un navigateur ou un téléphone en plus."""
        if chemin == "/api/copies/ajouter":
            g, mode = str(d.get("genre") or ""), str(d.get("mode") or "vierge")
            fmt = d.get("format") if d.get("format") in CP.FORMATS and g == NAV else "ordinateur"
            with VERROU:
                qui = self.client(d) or ""
            with VERROU:
                if CREATION.get("en_cours"):
                    return self.repondre(409, {"erreur": "creation_en_cours", **resume()})
                if g == "telephone" and not telephone_multiple():
                    return self.repondre(409, {"erreur": "telephone_unique", **resume()})
                CREATION.clear(); CREATION.update({"en_cours": True, "genre": g, "mode": mode, "depuis": int(time.time())})
            base_allumee = MARCHE.get(g) in ("allume", "demarrage")
            threading.Thread(target=creer_copie, args=(g, mode, d.get("nom", ""), base_allumee, qui, fmt), daemon=True).start()
            with VERROU:
                return self.repondre(202, resume())
        app = str(d.get("id") or "")
        if not CP.id_valide(app) or app not in COPIES.ids():
            return self.repondre(400, {"erreur": "appareil_inconnu"})
        if chemin == "/api/copies/renommer":
            with VERROU:
                COPIES.renommer(app, L.nom_valide(d.get("nom")) or "")
                sauver()
                return self.repondre(200, resume())
        if chemin == "/api/copies/supprimer":
            qui = self.client(d) or "?"
            with VERROU:   # comme pour éteindre : jamais sous les mains de quelqu'un d'autre
                m = A.info(app).get("main")
                if m and m["qui"] != qui:
                    return self.repondre(409, {"erreur": "occupe", "qui": m["qui"], **resume()})
            if MARCHE.get(app) in ("allume", "demarrage"):
                ok, msg = eteindre(app, qui)
                if not ok:
                    return self.repondre(500, {"erreur": msg})
            try:
                COPIES.supprimer(app)
            except Exception as ex:
                return self.repondre(500, {"erreur": str(ex)[:200]})
            with VERROU:
                oublier(app); A.e["appareils"].pop(app, None)
                sauver()
                return self.repondre(200, resume())
        return self.repondre(404, {"erreur": "introuvable"})

    def appairer(self):
        d = self.corps()
        if not L.origine_ok(self.headers.get("Origin"), self.headers.get("Host")):
            return self.repondre(403, {"erreur": "origine"})
        with VERROU:
            r = APPAIRAGE.essayer(d.get("code"), adresse_client(self))
        if r == "ok":
            journal("appairage réussi depuis", adresse_client(self))
            with VERROU:
                A.e["appaire_une_fois"] = True
                sauver()
            return self.repondre(200, {"adresse": ADRESSE, "distant": ADRESSE_DISTANT, "jeton": JETON, "nom": NOM},
                                 entetes=[self.cookie_session()])
        time.sleep(1)
        if r == "limite":
            return self.repondre(429, {"erreur": "trop_d_essais"})
        return self.repondre(401, {"erreur": "code_faux" if r == "faux" else "pas_de_code"})

    # --- l'écran du navigateur (/ecran/) et celui du téléphone (/ecran-telephone/), par ici seulement ---
    @staticmethod
    def appareil_ecran(chemin):
        for app, (prefixe, _, _) in list(DISTANTS.items()):
            if chemin == prefixe or chemin.startswith(prefixe + "/"):
                return "distant:" + app
        # le plus long préfixe d'abord (/ecran-navigateur-2 avant /ecran)
        for app, (prefixe, _, _) in sorted(ECRANS.items(), key=lambda x: -len(x[1][0])):
            if chemin == prefixe or chemin.startswith(prefixe + "/"):
                return app
        return None

    def ecran(self, appareil):
        distant = appareil.startswith("distant:")
        prefixe, hote, port = DISTANTS[appareil[8:]] if distant else ECRANS[appareil]
        cle = ""
        if not distant:
            self.path, cle = L.sans_cle(self.path, prefixe)
        ws = self.headers.get("Upgrade", "").lower() == "websocket"
        if not self.autorise(ws or self.command not in ("GET", "HEAD")):
            # une page ouverte directement (appli, onglet) : la page de connexion, puis retour ici
            if self.command == "GET" and not ws and "text/html" in self.headers.get("Accept", ""):
                return self.repondre(302, "", entetes=[("Location", "/?suite=" + quote(self.path, safe=""))])
            return self.repondre(401, {"erreur": "jeton"})
        if appareil == TEL and not TEL_POSSIBLE:
            return self.repondre(404, {"erreur": "telephone_indisponible"})
        url = urlparse(self.path)
        if url.path == prefixe:   # les adresses relatives (Selkies, ws-scrcpy) veulent la barre finale
            return self.repondre(301, "", entetes=[("Location", prefixe + ("/~" + cle if cle else "") + "/" + ("?" + url.query if url.query else ""))])
        chemin = self.path[len(prefixe):]
        # vers un Distant, le jeton passe (c'est le sien, le même que celui du kit) ; vers un écran, jamais
        retires = ("content-length",) if distant else ("authorization", "content-length")
        entetes = [(k, v) for k, v in self.headers.items() if k.lower() not in SAUT and k.lower() not in retires]
        entetes = [(k, sans_notre_cookie(v) if k.lower() == "cookie" else v) for k, v in entetes]
        entetes = [(k, v) for k, v in entetes if v]
        # celui qui regarde ne touche pas : ses gestes, et ses envois de fichiers, s'arrêtent ici
        filtre = None if distant else L.FiltreGestes(genre(appareil), lambda: A.peut_toucher(self.regarde(appareil), cle))
        if ws:
            return self.ecran_ws(chemin, entetes, hote, port, filtre)
        if filtre and self.command not in ("GET", "HEAD") and not filtre.peut():
            return self.repondre(409, {"erreur": "occupe"})
        n = int(self.headers.get("Content-Length") or 0)
        corps = self.rfile.read(n) if n > 0 else None
        try:
            # un Distant fait attendre l'IA (accord, « attendre », question) jusqu'à 4 min 30 : pas l'écran
            c = http.client.HTTPConnection(hote, port, timeout=290 if distant else 30)
            c.putrequest(self.command, chemin, skip_host=True, skip_accept_encoding=True)
            for k, v in entetes:
                c.putheader(k, v)
            if corps is not None:
                c.putheader("Content-Length", str(len(corps)))
            c.endheaders(corps)
            r = c.getresponse()
        except OSError:
            return self.repondre(502, {"erreur": "ecran_eteint"})
        try:
            longueur = r.getheader("Content-Length")
            corps_rep = None
            if longueur is None and self.command != "HEAD":
                # réponse découpée (gzip de nginx) : lue en entier pour donner sa longueur (sinon le client attend la
                # fermeture, que certains relais ne transmettent pas) ; au-delà de 64 Mo, envoyée au fil de l'eau
                corps_rep = r.read(64 * 1024 * 1024 + 1)
                if len(corps_rep) <= 64 * 1024 * 1024:
                    longueur = str(len(corps_rep))
            self.send_response(r.status, r.reason)
            for k, v in r.getheaders():
                kl = k.lower()
                if kl in SAUT or kl in ("content-length", "server", "date"):
                    continue
                if kl == "location" and v.startswith("/"):
                    v = prefixe + ("/~" + cle if cle else "") + v
                self.send_header(k, v)
            if not any(k.lower() == "content-security-policy" for k, _ in r.getheaders()):
                self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
            if longueur is not None:
                self.send_header("Content-Length", longueur)
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                if corps_rep:
                    self.wfile.write(corps_rep)
                while True:
                    morceau = r.read(65536)
                    if not morceau:
                        break
                    self.wfile.write(morceau)
        except OSError:
            pass
        finally:
            c.close()
            self.close_connection = True

    def regarde(self, appareil):
        """L'écran des téléphones est partagé : le téléphone visé est dans l'adresse (udid=telephone-2:5555)."""
        if appareil != TEL:
            return appareil
        app = (parse_qs(urlparse(self.path).query).get("udid") or [""])[0].partition(":")[0]
        return app if app in appareils_geres() and genre(app) == "telephone" else TEL

    def ecran_ws(self, chemin, entetes, hote, port, filtre=None):
        """WebSocket : la demande de passage est renvoyée telle quelle à l'écran, puis les octets passent dans les deux sens."""
        try:
            amont = socket.create_connection((hote, port), timeout=10)
        except OSError:
            return self.repondre(502, {"erreur": "ecran_eteint"})
        amont.settimeout(None)
        if filtre:   # sans compression, les messages se lisent au passage (l'image est déjà compressée)
            entetes = [(k, v) for k, v in entetes if k.lower() != "sec-websocket-extensions"]
        tete = f"{self.command} {chemin} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in entetes)
        tete += "Connection: Upgrade\r\nUpgrade: websocket\r\n\r\n"
        self.close_connection = True
        client = self.connection
        client.settimeout(None)

        def vers_client():
            try:
                while True:
                    b = amont.recv(65536)
                    if not b:
                        break
                    client.sendall(b)
            except OSError:
                pass
            finally:
                for s in (client, amont):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

        t = threading.Thread(target=vers_client, daemon=True)
        try:
            amont.sendall(tete.encode("latin-1"))
            t.start()
            while True:   # rfile : ce que le client a peut-être déjà envoyé est dans son tampon
                b = self.rfile.read1(65536)
                if not b:
                    break
                b = filtre.lire(b) if filtre else b
                if b:
                    amont.sendall(b)
        except (OSError, ValueError):
            pass
        finally:
            try:
                amont.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            if t.is_alive():
                t.join(5)
            amont.close()


# en-têtes propres à une connexion : jamais transmis tels quels (le passage WebSocket remet les siens)
SAUT = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "trailers",
        "transfer-encoding", "upgrade", "proxy-connection"}


def sans_notre_cookie(valeur):
    """Le cookie de Mon cloud ne part jamais vers l'écran ; les autres cookies (ceux de Selkies) passent."""
    return "; ".join(p.strip() for p in valeur.split(";") if p.strip() and not p.strip().startswith(COOKIE + "="))


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


def preparer():
    global A, APPAIRAGE
    os.makedirs(DOSSIER, exist_ok=True)
    A = L.Appareils(charger(), noter)
    APPAIRAGE = L.Appairage(FICHIER_CODE, JETON)
    global COPIES
    COPIES = CP.Copies(D, A.e, journal)   # les navigateurs et téléphones en plus, retenus dans l'état
    for app in COPIES.ids():
        connaitre(app)


def main():
    if len(JETON) < 32:
        sys.exit("JETON manquant ou trop court dans .env : relance installer.sh")
    preparer()
    if len(sys.argv) > 1 and sys.argv[1] == "code":
        code = APPAIRAGE.nouveau_code()
        print(f"Code d'appairage : {code} (valable 10 minutes, une seule fois)")
        print(f"Pairing code: {code} (valid 10 minutes, once) · Código de emparejamiento: {code} (válido 10 minutos, una vez)")
        return
    if len(sys.argv) > 1:
        sys.exit("usage : serveur.py [code]")
    if not A.e.get("appaire_une_fois") and not APPAIRAGE.code_valide():
        journal(f"Code d'appairage : {APPAIRAGE.nouveau_code()} (10 minutes ; un autre : docker compose exec moncloud python serveur.py code)")
    with VERROU:
        sauver()
    relire_marche()
    threading.Thread(target=surveiller, daemon=True).start()
    global TUNNEL
    TUNNEL = TU.Tunnel(COMPTE, PORT, JETON, journal)   # ouvert seulement quand ce cloud est dans un compte (16/12/2026)
    journal(f"Mon cloud écoute sur le port {PORT} (projet Docker : {D.trouver_projet() or 'introuvable'})")
    Serveur(("0.0.0.0", PORT), Requete).serve_forever()


if __name__ == "__main__":
    main()
