#!/usr/bin/env python3
"""Mon cloud : la page et l'API qui gèrent les appareils du kit cloud de Pocketgeist (pour l'instant le navigateur),
sur un seul port, derrière le jeton du kit.

- Le navigateur : allumer, éteindre, redémarrer, arrêt automatique après un délai sans usage (ou toujours allumé),
  une seule main à la fois (prendre, demander, céder ou refuser, lâcher ; les autres regardent), historique.
- L'écran du navigateur (Selkies, port 3000 dans le réseau Docker du kit, jamais publié) passe par ici, sous /ecran/,
  seulement avec le jeton ou une session ouverte avec lui (HTTP et WebSocket).
- Appairage par code à 6 chiffres : POST /appairer donne l'adresse et le jeton à une appli.

Docker : Mon cloud parle au moteur Docker par sa socket (/var/run/docker.sock), ce qui donne le contrôle de Docker sur
cette machine. Il ne touche qu'aux conteneurs de son propre kit (étiquette pocketgeist.cloud=1, même projet compose,
services connus : voir logique.autorise) et seulement pour les démarrer, les arrêter, les redémarrer et lire leur état.

Python 3.12 sans dépendance. Commande : `python serveur.py` (le serveur) ou `python serveur.py code` (nouveau code d'appairage).
"""
import http.client, json, os, re, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs, quote

import logique as L

ICI = os.path.dirname(os.path.abspath(__file__))
JETON = os.environ.get("JETON", "")
PORT = int(os.environ.get("PORT", "8045"))
DOSSIER = os.environ.get("DOSSIER", "/donnees")
DOSSIER_DISTANT = os.environ.get("DOSSIER_DISTANT", "/distant")    # les données de Pocketgeist Distant, en lecture seule
ECRAN_HOTE = os.environ.get("ECRAN_HOTE", "navigateur")
ECRAN_PORT = int(os.environ.get("ECRAN_PORT", "3000"))
SOCKET_DOCKER = os.environ.get("SOCKET_DOCKER", "/var/run/docker.sock")
ADRESSE = os.environ.get("ADRESSE_MONCLOUD", "")       # l'adresse de cette page, donnée aux applis à l'appairage
ADRESSE_DISTANT = os.environ.get("ADRESSE_DISTANT", "")  # l'adresse de Pocketgeist Distant (l'IA)
NOM = os.environ.get("NOM", "")
FICHIER_ETAT = os.path.join(DOSSIER, "etat.json")
HISTORIQUE = os.path.join(DOSSIER, "historique.jsonl")
FICHIER_CODE = os.path.join(DOSSIER, "code.json")
HISTORIQUE_JOURS = 90
COOKIE = "pg_moncloud"
NAV = "navigateur"   # identifiant de l'appareil (le téléphone viendra à côté)
VERROU = threading.RLock()


def journal(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ---------- état enregistré et historique ----------

def charger():
    try:
        with open(FICHIER_ETAT) as f:
            return json.load(f)
    except (OSError, ValueError):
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
    try:
        with open(HISTORIQUE, encoding="utf-8") as f:
            garde = [l for l in f if json.loads(l).get("t", 0) >= limite]
    except (OSError, ValueError):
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

    def requete(self, methode, chemin, delai=60):
        c = ConnexionUnix(self.socket, delai)
        try:
            c.request(methode, chemin, headers={"Content-Type": "application/json"})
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

# ---------- marche / arrêt du navigateur ----------

MARCHE = {"etat": "eteint", "lu": 0}   # 'absent' | 'eteint' | 'demarrage' | 'allume'
OCCUPE = {"quoi": None}                 # 'allumer' | 'eteindre' | 'redemarrer' pendant une action
ACTION = threading.Lock()               # une seule marche / arrêt à la fois


def une_a_la_fois(f):
    def g(*a, **k):
        if not ACTION.acquire(blocking=False):
            return False, "action_en_cours"
        try:
            return f(*a, **k)
        finally:
            ACTION.release()
    return g


def ecran_repond():
    try:
        c = http.client.HTTPConnection(ECRAN_HOTE, ECRAN_PORT, timeout=3)
        c.request("HEAD", "/")
        ok = c.getresponse().status < 500
        c.close()
        return ok
    except OSError:
        return False


def relire_marche():
    try:
        c = D.conteneurs().get("navigateur")
    except Exception as ex:
        journal("Docker :", repr(ex))
        return MARCHE["etat"]
    if not c:
        etat = "absent"
    elif c.get("State") != "running":
        etat = "eteint"
    else:
        etat = "allume" if ecran_repond() else "demarrage"
    MARCHE.update(etat=etat, lu=time.time())
    return etat


@une_a_la_fois
def allumer(qui):
    OCCUPE["quoi"] = "allumer"
    try:
        D.agir("navigateur", "start")
        # Pocketgeist Distant partage le réseau du navigateur : il doit repartir après lui (sinon son réseau est mort)
        for _ in range(20):
            if (D.conteneurs().get("navigateur") or {}).get("State") == "running":
                break
            time.sleep(1)
        D.agir("distant", "restart", 5)
        with VERROU:
            A.activite(NAV)
            noter(NAV, qui, "allume")
            sauver()
        MARCHE["etat"] = "demarrage"
        return True, ""
    except Exception as ex:
        journal("allumer :", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE["quoi"] = None
        relire_marche()


@une_a_la_fois
def eteindre(qui, raison="eteint"):
    OCCUPE["quoi"] = "eteindre"
    try:
        try:
            D.agir("distant", "stop", 10)
        except RuntimeError as ex:   # Distant déjà arrêté ou absent : le navigateur s'arrête quand même
            journal("éteindre Distant :", ex)
        D.agir("navigateur", "stop", 15)   # arrêt propre (sinon Brave dit ensuite « a cessé de fonctionner »)
        with VERROU:
            A.eteint(NAV)
            noter(NAV, qui, raison)
            sauver()
        MARCHE["etat"] = "eteint"
        return True, ""
    except Exception as ex:
        journal("éteindre :", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE["quoi"] = None
        relire_marche()


@une_a_la_fois
def redemarrer(qui):
    OCCUPE["quoi"] = "redemarrer"
    try:
        D.agir("navigateur", "restart", 15)
        D.agir("distant", "restart", 5)
        with VERROU:
            noter(NAV, qui, "redemarre")
            sauver()
        MARCHE["etat"] = "demarrage"
        return True, ""
    except Exception as ex:
        journal("redémarrer :", repr(ex))
        return False, str(ex)[:300]
    finally:
        OCCUPE["quoi"] = None
        relire_marche()


def usage_distant():
    """Le dernier usage par l'IA : le journal de Pocketgeist Distant change à chaque action (sans contenu des pages)."""
    try:
        return int(os.path.getmtime(os.path.join(DOSSIER_DISTANT, "journal.jsonl")))
    except OSError:
        return 0


def surveiller():
    dernier_elagage = 0
    while True:
        try:
            marche = relire_marche()
            with VERROU:
                A.surveiller_mains()
                sauver()
                quoi = None if OCCUPE["quoi"] else L.decider(A.e, NAV, marche, usage_distant())
            if quoi == "allumer":
                allumer("auto")
            elif quoi == "eteindre":
                eteindre("auto", "eteint_sans_usage")
            if time.time() - dernier_elagage > 86400:
                elaguer_historique()
                dernier_elagage = time.time()
        except Exception as ex:   # la boucle ne doit jamais s'arrêter
            journal("surveillance :", repr(ex))
        time.sleep(15)


# ---------- page et API ----------

def resume():
    e = A.e
    r = e["reglages"]
    a = A.info(NAV)
    marche = OCCUPE["quoi"] == "allumer" and "demarrage" or MARCHE["etat"]
    return {"nom": NOM, "occupe": OCCUPE["quoi"],
            "navigateur": {"id": NAV, "etat": marche, "main": a.get("main"), "demande": a.get("demande"),
                           "spectateurs": sorted(a.get("spectateurs", {})),
                           "eteint_dans_min": A.eteint_dans_min(marche, usage_distant())},
            "telephone": {"disponible": False},   # étape suivante : Mon cloud dira si cette machine peut le faire tourner
            "reglages": dict(r),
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
            return L.jeton_ok(self.headers["Authorization"], JETON)
        if not L.session_ok(self.session(), JETON):
            return False
        return not changement or L.origine_ok(self.headers.get("Origin"), self.headers.get("Host"))

    def corps(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 65536:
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
        if chemin == "/ecran" or chemin.startswith("/ecran/"):
            return self.ecran()
        if chemin in ("/", "/index.html"):
            with open(os.path.join(ICI, "page.html"), encoding="utf-8") as f:
                return self.repondre(200, f.read(), "text/html; charset=utf-8")
        if chemin == "/sante":   # pour vérifier que le serveur répond (rien d'autre)
            return self.repondre(200, {"ok": True})
        if not chemin.startswith("/api/"):
            return self.repondre(404, {"erreur": "introuvable"})
        if not self.autorise(False):
            return self.repondre(401, {"erreur": "jeton"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if chemin == "/api/etat":
            with VERROU:
                return self.repondre(200, resume())
        if chemin == "/api/historique":
            try:
                jours = max(1, min(int(q.get("jours", 14)), HISTORIQUE_JOURS))
            except ValueError:
                jours = 14
            return self.repondre(200, {"lignes": lire_historique(jours)})
        self.repondre(404, {"erreur": "introuvable"})

    # --- POST ---
    def do_POST(self):
        chemin = urlparse(self.path).path
        if chemin.startswith("/ecran/"):
            return self.ecran()
        if chemin == "/appairer":
            return self.appairer()
        if chemin == "/api/connexion":     # le jeton tapé dans la page (ou envoyé par une appli) ouvre une session
            d = self.corps()
            jeton = str(d.get("jeton") or "").strip()
            if not jeton and self.headers.get("Authorization", "").startswith("Bearer "):
                jeton = self.headers["Authorization"][7:]
            if not (L.jeton_ok("Bearer " + jeton, JETON) and L.origine_ok(self.headers.get("Origin"), self.headers.get("Host"))):
                time.sleep(1)   # ralentit les essais au hasard (le jeton fait 64 caractères)
                return self.repondre(401, {"erreur": "jeton"})
            return self.repondre(200, {"ok": True}, entetes=[self.cookie_session()])
        if chemin == "/api/deconnexion":
            return self.repondre(200, {"ok": True}, entetes=[("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")])
        if not chemin.startswith("/api/"):
            return self.repondre(404, {"erreur": "introuvable"})
        if not self.autorise(True):
            return self.repondre(401, {"erreur": "jeton"})
        d = self.corps()
        qui = L.nom_valide(d.get("qui")) or "?"
        page = d.get("page") is True
        tache = str(d.get("tache") or "")[:200]
        ok, msg = True, ""
        if chemin == "/api/allumer":
            with VERROU:
                if not A.info(NAV).get("main"):
                    A.prendre(NAV, qui, tache, page)
                    sauver()
            ok, msg = allumer(qui)
        elif chemin in ("/api/eteindre", "/api/redemarrer"):
            with VERROU:
                m = A.info(NAV).get("main")
                if m and m["qui"] != qui:
                    return self.repondre(409, {"erreur": "occupe", "qui": m["qui"], **resume()})
                if chemin == "/api/eteindre" and A.e["reglages"]["toujours"]:
                    A.e["reglages"]["toujours"] = False   # éteindre à la main retire « toujours allumé »
            ok, msg = eteindre(qui) if chemin == "/api/eteindre" else redemarrer(qui)
        elif chemin == "/api/main/essayer":   # prendre seulement si elle est libre (jamais une demande) : pour les IA
            with VERROU:
                ok, msg = A.prendre(NAV, qui, tache, page)
                sauver()
        elif chemin in ("/api/main/prendre", "/api/main/demander"):
            with VERROU:
                ok, msg = A.demander(NAV, qui, tache, page)
                sauver()
        elif chemin == "/api/main/repondre":
            with VERROU:
                ok = A.repondre(NAV, qui, bool(d.get("accepter")))
                sauver()
        elif chemin == "/api/main/annuler":
            with VERROU:
                A.annuler_demande(NAV, qui)
                sauver()
        elif chemin == "/api/main/lacher":
            with VERROU:
                ok = A.lacher(NAV, qui)
                sauver()
        elif chemin == "/api/vivant":         # la page est ouverte : je regarde (et c'est un usage)
            with VERROU:
                A.regarder(NAV, qui, page)
                sauver()
        elif chemin == "/api/absent":         # la page est quittée : la main se lâche bientôt si on ne revient pas
            with VERROU:
                A.partir(NAV, qui)
                sauver()
        elif chemin == "/api/reglages":
            with VERROU:
                L.appliquer_reglages(A.e["reglages"], d)
                A.e["dernier_usage"] = int(time.time())
                sauver()
        else:
            return self.repondre(404, {"erreur": "introuvable"})
        with VERROU:
            rep = resume()
        if not ok:
            rep["erreur"] = msg or "refuse"
        self.repondre(200 if ok else 409, rep)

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

    # --- l'écran du navigateur, par ici seulement ---
    def ecran(self):
        ws = self.headers.get("Upgrade", "").lower() == "websocket"
        if not self.autorise(ws or self.command not in ("GET", "HEAD")):
            # une page ouverte directement (appli, onglet) : la page de connexion, puis retour ici
            if self.command == "GET" and not ws and "text/html" in self.headers.get("Accept", ""):
                return self.repondre(302, "", entetes=[("Location", "/?suite=" + quote(self.path, safe=""))])
            return self.repondre(401, {"erreur": "jeton"})
        url = urlparse(self.path)
        if url.path == "/ecran":   # les adresses relatives de Selkies veulent la barre finale
            return self.repondre(301, "", entetes=[("Location", "/ecran/" + ("?" + url.query if url.query else ""))])
        chemin = self.path[len("/ecran"):]
        entetes = [(k, v) for k, v in self.headers.items() if k.lower() not in SAUT and k.lower() not in ("authorization", "content-length")]
        entetes = [(k, sans_notre_cookie(v) if k.lower() == "cookie" else v) for k, v in entetes]
        entetes = [(k, v) for k, v in entetes if v]
        if ws:
            return self.ecran_ws(chemin, entetes)
        n = int(self.headers.get("Content-Length") or 0)
        corps = self.rfile.read(n) if n else None
        try:
            c = http.client.HTTPConnection(ECRAN_HOTE, ECRAN_PORT, timeout=30)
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
                    v = "/ecran" + v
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

    def ecran_ws(self, chemin, entetes):
        """WebSocket : la demande de passage est renvoyée telle quelle à Selkies, puis les octets passent dans les deux sens."""
        try:
            amont = socket.create_connection((ECRAN_HOTE, ECRAN_PORT), timeout=10)
        except OSError:
            return self.repondre(502, {"erreur": "ecran_eteint"})
        amont.settimeout(None)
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
    """Le cookie de Mon cloud ne part jamais vers le navigateur ; les autres cookies (ceux de Selkies) passent."""
    return "; ".join(p.strip() for p in valeur.split(";") if p.strip() and not p.strip().startswith(COOKIE + "="))


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


def preparer():
    global A, APPAIRAGE
    os.makedirs(DOSSIER, exist_ok=True)
    A = L.Appareils(charger(), noter)
    APPAIRAGE = L.Appairage(FICHIER_CODE, JETON)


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
    journal(f"Mon cloud écoute sur le port {PORT} (projet Docker : {D.trouver_projet() or 'introuvable'})")
    Serveur(("0.0.0.0", PORT), Requete).serve_forever()


if __name__ == "__main__":
    main()
