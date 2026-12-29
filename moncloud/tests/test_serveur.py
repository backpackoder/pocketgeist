"""Tests du serveur Mon cloud, sans Docker ni navigateur : un faux moteur Docker (socket Unix), un faux écran du
navigateur et un faux écran du téléphone (HTTP et WebSocket), un faux /proc. Vérifie le jeton et la session, l'origine,
le passage vers chaque écran (rien sans jeton, ni jeton ni cookie transmis, chaque préfixe vers son écran), l'appairage
et ses limites, que seuls les conteneurs du kit sont touchés, et le téléphone (allumer, éteindre, binder absent,
téléphone impossible sur ce serveur)."""
import http.client, json, os, socket, socketserver, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
JETON = "e" * 64
TMP = tempfile.TemporaryDirectory()

# ---------- faux moteur Docker ----------
ACTIONS = []
CONTENEURS = {
    "id-nav": {"Id": "id-nav", "State": "running", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.project": "essai",
                                                               "com.docker.compose.service": "navigateur"}},
    "id-dist": {"Id": "id-dist", "State": "running", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.project": "essai",
                                                                 "com.docker.compose.service": "distant"}},
    "id-tel": {"Id": "id-tel", "State": "created", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.project": "essai",
                                                               "com.docker.compose.service": "telephone"}},
    "id-ecran-tel": {"Id": "id-ecran-tel", "State": "created", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.project": "essai",
                                                                           "com.docker.compose.service": "ecran-telephone"}},
    # le téléphone d'un autre projet (un autre Android de la machine) : jamais touché
    "id-tel-autre": {"Id": "id-tel-autre", "State": "running", "Labels": {"com.docker.compose.project": "telephone-virtuel",
                                                                           "com.docker.compose.service": "telephone"}},
    # même étiquette, autre projet : ne doit jamais être touché
    "id-autre": {"Id": "id-autre", "State": "running", "Labels": {"pocketgeist.cloud": "1", "com.docker.compose.project": "autre",
                                                                   "com.docker.compose.service": "navigateur"}},
}


class FauxDocker(BaseHTTPRequestHandler):
    def address_string(self):
        return "unix"

    def log_message(self, *a):
        pass

    def envoyer(self, code, corps=None):
        b = json.dumps(corps).encode() if corps is not None else b""
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/containers/json":   # le vrai moteur filtre ; ici Mon cloud doit filtrer lui-même
            # le contrôle de santé du téléphone : Android a fini de démarrer dès qu'il tourne
            return self.envoyer(200, [dict(c, Status="Up 1 minute (healthy)" if c["State"] == "running" else "Exited (0)")
                                      for c in CONTENEURS.values()])
        parts = p.split("/")
        if len(parts) == 4 and parts[3] == "json":
            c = CONTENEURS.get(parts[2])
            if c:
                return self.envoyer(200, {"Id": c["Id"], "State": {"Status": c["State"]}, "Config": {"Labels": c["Labels"]}})
            # le conteneur de Mon cloud lui-même (son nom d'hôte)
            return self.envoyer(200, {"Config": {"Labels": {"com.docker.compose.project": "essai"}}})
        self.envoyer(404, {"message": "?"})

    def do_POST(self):
        _, _, cid, action = self.path.split("?")[0].split("/")
        ACTIONS.append((cid, action))
        CONTENEURS[cid]["State"] = "exited" if action == "stop" else "running"
        self.envoyer(204)


class ServeurUnix(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


SOCK = os.path.join(TMP.name, "docker.sock")
docker_srv = ServeurUnix(SOCK, FauxDocker)
threading.Thread(target=docker_srv.serve_forever, daemon=True).start()

# ---------- faux écran (Selkies) ----------
VU = []


class FauxEcran(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        VU.append((self.path, dict(self.headers)))
        if self.headers.get("Upgrade", "").lower() == "websocket":
            self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
            self.wfile.flush()
            while True:   # écho
                b = self.connection.recv(4096)
                if not b:
                    break
                self.connection.sendall(b)
            self.close_connection = True
            return
        if self.path == "/decoupe":   # comme nginx avec gzip : sans longueur, en morceaux
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n"
                             b"5\r\nbonjo\r\n2\r\nur\r\n0\r\n\r\n")
            self.close_connection = True
            return
        if self.path == "/redirige":
            self.send_response(302)
            self.send_header("Location", "/ailleurs")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        b = b"<html>SELKIES " + self.path.encode() + b"</html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


MAINS = []


def _post(self):
    n = int(self.headers.get("Content-Length") or 0)
    recu = self.rfile.read(n)
    if self.path == "/main":
        MAINS.append((json.loads(recu)["depuis"], self.headers.get("Authorization") == "Bearer " + JETON))
    b = b"recu:" + recu + b":" + str(len(self.headers.get_all("Content-Length") or [])).encode()
    self.send_response(200)
    self.send_header("Content-Length", str(len(b)))
    self.end_headers()
    self.wfile.write(b)


FauxEcran.do_POST = _post
ecran_srv = ThreadingHTTPServer(("127.0.0.1", 0), FauxEcran)
ecran_srv.daemon_threads = True
threading.Thread(target=ecran_srv.serve_forever, daemon=True).start()


class FauxEcranTel(FauxEcran):   # ws-scrcpy : se présente autrement, pour vérifier que chaque préfixe va à son écran
    def do_GET(self):
        if self.headers.get("Upgrade", "").lower() == "websocket" or self.path in ("/decoupe", "/redirige"):
            return FauxEcran.do_GET(self)
        VU.append((self.path, dict(self.headers)))
        b = b"<html>WS-SCRCPY " + self.path.encode() + b"</html>"
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


ecran_tel_srv = ThreadingHTTPServer(("127.0.0.1", 0), FauxEcranTel)
ecran_tel_srv.daemon_threads = True
threading.Thread(target=ecran_tel_srv.serve_forever, daemon=True).start()

# faux /proc : binder_linux chargé avec ses trois accès
PROC = os.path.join(TMP.name, "proc")
os.makedirs(PROC, exist_ok=True)


def binder(present):
    with open(os.path.join(PROC, "misc"), "w") as f:
        f.write("260 binder\n261 hwbinder\n262 vndbinder\n" if present else "58 memory_bandwidth\n")
    with open(os.path.join(PROC, "filesystems"), "w") as f:
        f.write("nodev\tproc\n")


binder(True)

os.makedirs(os.path.join(TMP.name, "distant"), exist_ok=True)
os.environ.update(JETON=JETON, DOSSIER=os.path.join(TMP.name, "donnees"), DOSSIER_DISTANT=os.path.join(TMP.name, "distant"),
                  ECRAN_HOTE="127.0.0.1", ECRAN_PORT=str(ecran_srv.server_address[1]), SOCKET_DOCKER=SOCK,
                  ADRESSE_MONCLOUD="http://100.1.2.3:8045", ADRESSE_DISTANT="http://100.1.2.3:8043", NOM="Essai",
                  ECRAN_TEL_HOTE="127.0.0.1", ECRAN_TEL_PORT=str(ecran_tel_srv.server_address[1]), PROC=PROC,
                  DISTANT_PORT=str(ecran_srv.server_address[1]), TELEPHONE="oui", TELEPHONE_RAISON="binder", TELEPHONE_BINDER="")
import serveur as S  # noqa: E402
import logique as L  # noqa: E402

S.preparer()
mc = S.Serveur(("127.0.0.1", 0), S.Requete)
threading.Thread(target=mc.serve_forever, daemon=True).start()
HOTE = f"127.0.0.1:{mc.server_address[1]}"


def appel(methode, chemin, corps=None, entetes=None):
    c = http.client.HTTPConnection(HOTE, timeout=20)
    h = dict(entetes or {})
    b = None
    if corps is not None:
        b = json.dumps(corps).encode()
        h["Content-Type"] = "application/json"
    c.request(methode, chemin, b, h)
    r = c.getresponse()
    d = r.read()
    c.close()
    try:
        d = json.loads(d)
    except ValueError:
        d = d.decode(errors="replace")
    return r.status, d, r


def cookie():
    code, _, r = appel("POST", "/api/connexion", {"jeton": JETON})
    assert code == 200
    return r.getheader("Set-Cookie").split(";")[0]


BEARER = {"Authorization": "Bearer " + JETON}


class Jeton(unittest.TestCase):
    def test_sans_jeton_rien(self):
        self.assertEqual(appel("GET", "/api/etat")[0], 401)
        self.assertEqual(appel("POST", "/api/main/prendre", {"qui": "x"})[0], 401)
        self.assertEqual(appel("GET", "/api/etat", entetes={"Authorization": "Bearer " + "f" * 64})[0], 401)

    def test_un_second_jeton_ouvre_aussi(self):
        autre = "second-jeton-pour-les-essais-0123456789"
        self.assertEqual(appel("POST", "/api/connexion", {"jeton": autre})[0], 401)
        S.JETONS.append(autre)
        try:
            self.assertEqual(appel("POST", "/api/connexion", {"jeton": autre})[0], 200)
            self.assertEqual(appel("POST", "/api/connexion", {"jeton": JETON})[0], 200)
        finally:
            S.JETONS.remove(autre)

    def test_avec_jeton(self):
        code, d, _ = appel("GET", "/api/etat", entetes=BEARER)
        self.assertEqual(code, 200)
        self.assertIn(d["navigateur"]["etat"], ("allume", "eteint", "demarrage"))
        self.assertTrue(d["telephone"]["disponible"])
        self.assertEqual((d["telephone"]["udid"], d["telephone"]["raison"]), ("telephone:5555", "binder"))

    def test_page_sans_secret(self):
        code, d, _ = appel("GET", "/")
        self.assertEqual(code, 200)
        self.assertNotIn(JETON, d)

    def test_session_et_origine(self):
        with mock.patch("time.sleep"):
            self.assertEqual(appel("POST", "/api/connexion", {"jeton": "faux"})[0], 401)
        c = cookie()
        self.assertEqual(appel("GET", "/api/etat", entetes={"Cookie": c})[0], 200)
        # une requête qui change quelque chose, venue d'un autre site avec le cookie : refusée
        self.assertEqual(appel("POST", "/api/main/prendre", {"qui": "Anne"}, {"Cookie": c, "Origin": "https://mechant.example"})[0], 401)
        code, d, _ = appel("POST", "/api/main/prendre", {"qui": "Anne", "page": True}, {"Cookie": c, "Origin": "http://" + HOTE})
        self.assertEqual(code, 200)
        self.assertEqual(d["navigateur"]["main"]["qui"], "Anne")
        code, d, _ = appel("POST", "/api/main/prendre", {"qui": "Bob"}, BEARER)   # Bob demande
        self.assertEqual(d["navigateur"]["demande"]["qui"], "Bob")
        code, d, _ = appel("POST", "/api/main/lacher", {"qui": "Anne"}, BEARER)
        self.assertEqual(d["navigateur"]["main"]["qui"], "Bob")
        appel("POST", "/api/main/lacher", {"qui": "Bob"}, BEARER)


class Ecran(unittest.TestCase):
    def test_ecran_ferme_sans_jeton(self):
        code, _, r = appel("GET", "/ecran/?v=main", entetes={"Accept": "text/html"})
        self.assertEqual(code, 302)
        self.assertEqual(r.getheader("Location"), "/?suite=%2Fecran%2F%3Fv%3Dmain")
        self.assertEqual(appel("GET", "/ecran/assets/x.js")[0], 401)
        n = len(VU)
        self.assertEqual(self.ws({})[:12], b"HTTP/1.0 401")
        self.assertEqual(len(VU), n)   # rien n'est allé jusqu'à l'écran

    def test_ecran_avec_jeton(self):
        c = cookie()
        code, d, _ = appel("GET", "/ecran/?v=main", entetes={"Cookie": c + "; selkies=1"})
        self.assertEqual(code, 200)
        self.assertIn("SELKIES /?v=main", d)
        chemin, h = VU[-1]
        self.assertNotIn("pg_moncloud", h.get("Cookie", ""))   # notre cookie ne part pas vers l'écran
        self.assertIn("selkies=1", h.get("Cookie", ""))
        code, d, _ = appel("GET", "/ecran/x", entetes=BEARER)
        self.assertEqual(code, 200)
        self.assertNotIn("Authorization", VU[-1][1])          # ni le jeton
        code, _, r = appel("GET", "/ecran/redirige", entetes=BEARER)
        self.assertEqual((code, r.getheader("Location")), (302, "/ecran/ailleurs"))
        code, d, _ = appel("POST", "/ecran/envoi", {"a": 1}, BEARER)
        self.assertEqual((code, d), (200, 'recu:{"a": 1}:1'))   # corps transmis, une seule longueur
        code, d, r = appel("GET", "/ecran/decoupe", entetes=BEARER)
        self.assertEqual((code, d, r.getheader("Content-Length"), r.getheader("Transfer-Encoding")), (200, "bonjour", "7", None))
        code, _, r = appel("GET", "/ecran?v=main", entetes=BEARER)
        self.assertEqual((code, r.getheader("Location")), (301, "/ecran/?v=main"))

    @staticmethod
    def trame(texte, opcode=1):
        b, m = texte if isinstance(texte, bytes) else texte.encode(), b"\x01\x02\x03\x04"
        n = bytes([0x80 | len(b)]) if len(b) < 126 else bytes([0x80 | 126]) + len(b).to_bytes(2, "big")
        return bytes([0x80 | opcode]) + n + m + bytes(x ^ m[i % 4] for i, x in enumerate(b))

    BONJOUR = None

    def ws(self, entetes, chemin="/ecran/api/websockets", avant=b""):
        """[avant] : des trames envoyées avant le « bonjour » (qui n'est pas un geste) ; l'écran d'essai renvoie tout."""
        bonjour = self.BONJOUR or self.trame("bonjour")
        s = socket.create_connection(("127.0.0.1", mc.server_address[1]), timeout=10)
        h = {"Host": HOTE, "Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "x", "Sec-WebSocket-Version": "13", **entetes}
        s.sendall((f"GET {chemin} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items()) + "\r\n").encode())
        r = s.recv(4096)
        if r.startswith(b"HTTP/1.1 101"):
            s.sendall(avant + bonjour)
            fin = time.time() + 5
            recu = b""
            while bonjour not in recu and time.time() < fin:
                recu += s.recv(100)
            r += b"|" + recu
        s.close()
        return r

    def test_websocket(self):
        c = cookie()
        r = self.ws({"Cookie": c, "Origin": "http://" + HOTE})
        self.assertTrue(r.startswith(b"HTTP/1.1 101"), r)
        self.assertTrue(r.endswith(b"|" + self.trame("bonjour")), r)
        self.assertEqual(VU[-1][0], "/api/websockets")
        self.assertNotIn("pg_moncloud", VU[-1][1].get("Cookie", ""))
        # depuis un autre site, même avec le cookie : refusé
        self.assertEqual(self.ws({"Cookie": c, "Origin": "https://mechant.example"})[:12], b"HTTP/1.0 401")


    def test_celui_qui_regarde_ne_touche_pas(self):
        a, b, geste = "a" * 16, "b" * 16, self.trame("kd,65")
        def fait(cle, **d):
            return appel("POST", "/api/main/prendre" if not d else "/api/session", {"qui": "Android", "cle": cle, "page": True, "appareil": self.APP, **d}, BEARER)
        def passe(cle):
            chemin = self.CHEMIN.replace("~", "/~" + cle if cle else "")
            r = self.ws(BEARER, chemin, self.GESTE)
            self.assertTrue(r.startswith(b"HTTP/1.1 101"), r)
            return self.GESTE in r
        self.assertTrue(passe(""), "sans clé, personne n'a la main")
        d = fait(a)[1]
        self.assertEqual((d["toi"], self.vue(d)["main"]["qui"]), ("Android", "Android"))
        d = fait(b)[1]   # le même genre d'appareil : un autre nom, donc une demande, pas la main
        self.assertEqual((d["toi"], self.vue(d)["main"]["qui"], self.vue(d)["demande"]["qui"]), ("Android 2", "Android", "Android 2"))
        self.assertEqual([passe(a), passe(b), passe("")], [True, False, False])
        self.assertNotIn("~", VU[-2][0], "la clé ne va pas jusqu'à l'écran")
        self.assertEqual(fait(b, ensemble=True)[0], 409, "seul celui qui a la main change la règle")
        d = fait(a, ensemble=True)[1]
        self.assertEqual((self.vue(d)["ensemble"], self.vue(d)["main"]), (True, None))
        self.assertEqual([passe(a), passe(b)], [True, True])
        d = fait(b, ensemble=False)[1]
        self.assertEqual(self.vue(d)["main"]["qui"], "Android 2")
        self.assertEqual([passe(a), passe(b)], [False, True])
        appel("POST", "/api/main/lacher", {"cle": b, "appareil": self.APP, "qui": "Android"}, BEARER)

    APP, CHEMIN = "navigateur", "/ecran~/api/websockets"
    GESTE = property(lambda self: self.trame("kd,65"))

    @staticmethod
    def vue(d):
        return d["navigateur"]


class EcranTelephone(Ecran):
    """L'écran du téléphone (ws-scrcpy) : mêmes règles que celui du navigateur, sous /ecran-telephone/."""
    WS = "/ecran-telephone/?action=proxy-adb&remote=tcp%3A8886&udid=telephone%3A5555"
    APP, CHEMIN = "telephone", "/ecran-telephone~/?action=proxy-adb&remote=tcp%3A8886&udid=telephone%3A5555"
    GESTE = property(lambda self: self.trame(b"\x02toucher", 2))
    BONJOUR = Ecran.trame(b"\x65bonjour", 2)   # 101 : le réglage de la vidéo, permis à tous

    @staticmethod
    def vue(d):
        return d["telephone"]

    def test_ecran_ferme_sans_jeton(self):
        code, _, r = appel("GET", "/ecran-telephone/", entetes={"Accept": "text/html"})
        self.assertEqual((code, r.getheader("Location")), (302, "/?suite=%2Fecran-telephone%2F"))
        self.assertEqual(appel("GET", "/ecran-telephone/bundle.js")[0], 401)
        self.assertEqual(appel("GET", "/ecran-telephone/x", entetes={"Authorization": "Bearer " + "f" * 64})[0], 401)
        n = len(VU)
        self.assertEqual(self.ws({}, self.WS)[:12], b"HTTP/1.0 401")
        self.assertEqual(len(VU), n)

    def test_ecran_avec_jeton(self):
        c = cookie()
        code, d, _ = appel("GET", "/ecran-telephone/", entetes={"Cookie": c})
        self.assertEqual((code, d), (200, "<html>WS-SCRCPY /</html>"))          # le bon écran, préfixe retiré
        self.assertNotIn("pg_moncloud", VU[-1][1].get("Cookie", ""))
        code, d, _ = appel("GET", "/ecran-telephone/bundle.js", entetes=BEARER)
        self.assertEqual((code, d), (200, "<html>WS-SCRCPY /bundle.js</html>"))
        self.assertNotIn("Authorization", VU[-1][1])
        code, _, r = appel("GET", "/ecran-telephone/redirige", entetes=BEARER)
        self.assertEqual((code, r.getheader("Location")), (302, "/ecran-telephone/ailleurs"))
        code, _, r = appel("GET", "/ecran-telephone", entetes=BEARER)
        self.assertEqual((code, r.getheader("Location")), (301, "/ecran-telephone/"))
        code, d, _ = appel("GET", "/ecran/x", entetes=BEARER)               # et /ecran/ reste celui du navigateur
        self.assertIn("SELKIES", d)

    def test_websocket(self):
        c = cookie()
        r = self.ws({"Cookie": c, "Origin": "http://" + HOTE}, self.WS)
        self.assertTrue(r.startswith(b"HTTP/1.1 101") and r.endswith(b"|" + self.BONJOUR), r)
        self.assertEqual(VU[-1][0], "/?action=proxy-adb&remote=tcp%3A8886&udid=telephone%3A5555")
        self.assertEqual(self.ws({"Cookie": c, "Origin": "https://mechant.example"}, self.WS)[:12], b"HTTP/1.0 401")


class Appairer(unittest.TestCase):
    def setUp(self):
        S.APPAIRAGE = L.Appairage(S.FICHIER_CODE, JETON)

    def test_code_juste(self):
        code = S.APPAIRAGE.nouveau_code()
        st, d, r = appel("POST", "/appairer", {"code": code})
        self.assertEqual(st, 200)
        self.assertEqual((d["jeton"], d["adresse"], d["distant"], d["nom"]), (JETON, "http://100.1.2.3:8045", "http://100.1.2.3:8043", "Essai"))
        self.assertIn("pg_moncloud=", r.getheader("Set-Cookie"))
        with mock.patch("time.sleep"):
            self.assertEqual(appel("POST", "/appairer", {"code": code})[0], 401)   # une seule fois

    def test_limite(self):
        code = S.APPAIRAGE.nouveau_code()
        faux = "000000" if code != "000000" else "111111"
        with mock.patch("time.sleep"):
            for _ in range(5):
                self.assertEqual(appel("POST", "/appairer", {"code": faux})[1]["erreur"], "code_faux")
            st, d, _ = appel("POST", "/appairer", {"code": code})
        self.assertEqual((st, d["erreur"]), (429, "trop_d_essais"))

    def test_autre_site_refuse(self):
        code = S.APPAIRAGE.nouveau_code()
        self.assertEqual(appel("POST", "/appairer", {"code": code}, {"Origin": "https://mechant.example"})[0], 403)


class Docker(unittest.TestCase):
    def test_eteindre_allumer_seulement_notre_kit(self):
        ACTIONS.clear()
        st, d, _ = appel("POST", "/api/eteindre", {"qui": "Anne"}, BEARER)
        self.assertEqual(st, 200, d)
        self.assertEqual(ACTIONS, [("id-dist", "stop"), ("id-nav", "stop")])
        self.assertEqual(d["navigateur"]["etat"], "eteint")
        self.assertFalse(d["reglages"]["toujours"])   # éteindre à la main retire « toujours allumé »
        st, d, _ = appel("POST", "/api/allumer", {"qui": "Anne"}, BEARER)
        self.assertEqual(st, 200, d)
        self.assertEqual(ACTIONS[2:], [("id-nav", "start"), ("id-dist", "restart")])
        self.assertEqual(d["navigateur"]["etat"], "allume")
        self.assertNotIn("id-autre", [a[0] for a in ACTIONS])
        lignes = appel("GET", "/api/historique", entetes=BEARER)[1]["lignes"]
        self.assertEqual([l["quoi"] for l in lignes[:2]], ["allume", "main_prise"])
        appel("POST", "/api/main/lacher", {"qui": "Anne"}, BEARER)

    def test_une_session_en_plus_ne_touche_ni_au_reglage_du_principal_ni_a_la_main_d_un_autre(self):
        x = {"id": "navigateur-2", "genre": "navigateur", "nom": "", "mode": "vierge", "cree": 1, "donnees": "essai_navigateur-2"}
        S.A.e["extras"].append(x); S.OCCUPE["navigateur-2"] = None; S.MARCHE["navigateur-2"] = "eteint"; avant = S.A.e["reglages"]["toujours"]
        try:
            S.A.e["reglages"]["toujours"] = True
            with mock.patch.object(S, "eteindre", return_value=(True, "")):
                self.assertEqual(appel("POST", "/api/eteindre", {"qui": "Anne", "appareil": "navigateur-2"}, BEARER)[0], 200)
            self.assertTrue(S.A.e["reglages"]["toujours"])
            appel("POST", "/api/main/prendre", {"qui": "Anne", "appareil": "navigateur-2"}, BEARER)
            st, d, _ = appel("POST", "/api/copies/supprimer", {"qui": "Bob", "id": "navigateur-2"}, BEARER)
            self.assertEqual((st, d["erreur"]), (409, "occupe"))
            self.assertIn(x, S.A.e["extras"])
        finally:
            S.A.e["reglages"]["toujours"] = avant
            S.A.e["extras"][:] = [e for e in S.A.e["extras"] if e is not x]; S.oublier("navigateur-2"); S.A.e["appareils"].pop("navigateur-2", None)

    def test_rien_ne_rallume_l_appareil_pendant_sa_copie(self):
        vu = []

        class Fausses:
            def ids(self): return []

            def ajouter(self, *a):
                vu.append((S.MARCHE["navigateur"], S.allumer("navigateur", "Bob")))
                raise RuntimeError("fin de l'essai")
        with mock.patch.object(S, "COPIES", Fausses()):
            S.MARCHE["navigateur"] = "allume"
            S.creer_copie("navigateur", "copie", "x", True, "Anne")
        self.assertEqual(vu, [("eteint", (False, "action_en_cours"))])
        self.assertFalse(S.ACTION["navigateur"].locked())
        self.assertIn(S.MARCHE["navigateur"], ("allume", "demarrage"), "rallumé après la copie")
        S.CREATION.clear()

    def test_un_etat_abime_est_garde_a_cote(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "FICHIER_ETAT", t + "/e.json"):
            self.assertEqual(S.charger(), {})
            for mal in ('{"extras": [1', "[]"):
                with open(t + "/e.json", "w") as f:
                    f.write(mal)
                self.assertEqual(S.charger(), {})
                self.assertEqual(open(t + "/e.json.abime").read(), mal)

    def test_une_taille_negative_ne_bloque_pas(self):
        for n in ("-1", "abc"):
            s = socket.create_connection(mc.server_address, timeout=5)
            s.sendall(f"POST /appairer HTTP/1.1\r\nHost: x\r\nContent-Length: {n}\r\n\r\n".encode())
            with mock.patch("time.sleep"):
                self.assertTrue(s.recv(100).startswith(b"HTTP/1."))
            s.close()

    def test_l_historique_s_elague_malgre_une_ligne_abimee(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "HISTORIQUE", t + "/h"):
            neuf = json.dumps({"t": int(time.time())}) + "\n"
            with open(t + "/h", "w") as f:
                f.write('{"t": 1}\n{"t": 17\n5\n' + neuf)
            S.elaguer_historique()
            self.assertEqual(open(t + "/h").read(), neuf)

    def test_une_fiche_effacee_du_connecteur_se_refait(self):
        import compte
        with tempfile.TemporaryDirectory() as t:
            c = compte.Compte(t); c._ecrire({"id": "vieux", "secret": "s"}); vus = []
            def appel_(chemin, corps, auth=True):
                vus.append((chemin, c._lire().get("id")))
                if chemin == "/appareil/inscription": return {"appareil_id": "neuf", "secret": "s2"}
                return {"ok": True} if c._lire()["id"] == "neuf" else {"erreur": "inconnu"}
            c._appel = appel_
            self.assertTrue(c.code("a@exemple.fr")["ok"])
            self.assertEqual([v[1] for v in vus], ["vieux", None, "neuf"])

    def test_eteindre_refuse_si_un_autre_a_la_main(self):
        appel("POST", "/api/main/prendre", {"qui": "Anne"}, BEARER)
        ACTIONS.clear()
        st, d, _ = appel("POST", "/api/eteindre", {"qui": "Bob"}, BEARER)
        self.assertEqual((st, d["erreur"], d["qui"]), (409, "occupe", "Anne"))
        self.assertEqual(ACTIONS, [])
        appel("POST", "/api/main/lacher", {"qui": "Anne"}, BEARER)

    def test_l_ia_est_prevenue_quand_la_personne_a_la_main(self):
        MAINS.clear()
        appel("POST", "/api/main/prendre", {"qui": "IA"}, BEARER)
        appel("POST", "/api/main/lacher", {"qui": "IA"}, BEARER)
        self.assertEqual(MAINS, [], "la main d'une IA ne met rien en pause")
        appel("POST", "/api/main/prendre", {"qui": "Anne", "page": True}, BEARER)
        self.assertTrue(MAINS[-1][0]); self.assertTrue(MAINS[-1][1])
        appel("POST", "/api/main/lacher", {"qui": "Anne"}, BEARER)
        self.assertEqual(MAINS[-1], (None, True))
        n = len(MAINS)
        S.dire_la_main("navigateur")
        self.assertEqual(len(MAINS), n, "rien à redire")

    def test_telephone_allumer_eteindre(self):
        ACTIONS.clear()
        nav_toujours = appel("GET", "/api/etat", entetes=BEARER)[1]["reglages"]["toujours"]
        st, d, _ = appel("POST", "/api/allumer", {"qui": "Anne", "appareil": "telephone"}, BEARER)
        self.assertEqual(st, 200, d)
        self.assertEqual(ACTIONS, [("id-tel", "start"), ("id-ecran-tel", "start")])   # l'écran repart avec lui
        self.assertEqual(d["telephone"]["etat"], "allume")
        self.assertEqual(d["telephone"]["main"]["qui"], "Anne")
        self.assertIsNone(d["navigateur"]["main"])                                     # mains séparées
        st, d, _ = appel("POST", "/api/redemarrer", {"qui": "Anne", "appareil": "telephone"}, BEARER)
        self.assertEqual(ACTIONS[2:], [("id-tel", "restart"), ("id-ecran-tel", "restart")])
        st, d, _ = appel("POST", "/api/eteindre", {"qui": "Bob", "appareil": "telephone"}, BEARER)
        self.assertEqual((st, d["erreur"]), (409, "occupe"))                           # Anne a la main
        appel("POST", "/api/reglages", {"qui": "Anne", "appareil": "telephone", "tel_toujours": True}, BEARER)
        st, d, _ = appel("POST", "/api/eteindre", {"qui": "Anne", "appareil": "telephone"}, BEARER)
        self.assertEqual(st, 200, d)
        self.assertEqual(ACTIONS[4:], [("id-ecran-tel", "stop"), ("id-tel", "stop")])
        self.assertEqual(d["telephone"]["etat"], "eteint")
        self.assertIsNone(d["telephone"]["main"])
        self.assertFalse(d["reglages"]["tel_toujours"])     # éteindre à la main retire « toujours allumé » du téléphone
        self.assertEqual(d["reglages"]["toujours"], nav_toujours)   # et pas celui du navigateur
        self.assertNotIn("id-tel-autre", [a[0] for a in ACTIONS])
        lignes = appel("GET", "/api/historique?appareil=telephone", entetes=BEARER)[1]["lignes"]
        self.assertTrue(lignes and all(l["appareil"] == "telephone" for l in lignes))
        self.assertEqual(lignes[0]["quoi"], "eteint")

    def test_telephone_sans_binder(self):
        binder(False)   # le serveur a redémarré sans recharger binder
        try:
            ACTIONS.clear()
            st, d, _ = appel("POST", "/api/allumer", {"qui": "Anne", "appareil": "telephone"}, BEARER)
            self.assertEqual((st, d["erreur"]), (409, "binder_disparu"))
            self.assertEqual(ACTIONS, [])
            self.assertEqual(appel("GET", "/api/etat", entetes=BEARER)[1]["telephone"]["raison"], "binder_disparu")
        finally:
            binder(True)
            appel("POST", "/api/main/lacher", {"qui": "Anne", "appareil": "telephone"}, BEARER)

    def test_telephone_impossible_sur_ce_serveur(self):
        with mock.patch.object(S, "TEL_POSSIBLE", False), mock.patch.object(S, "TEL_RAISON", "pas_de_binder"):
            d = appel("GET", "/api/etat", entetes=BEARER)[1]
            self.assertEqual(d["telephone"], {"disponible": False, "raison": "pas_de_binder"})
            ACTIONS.clear()
            st, d, _ = appel("POST", "/api/allumer", {"qui": "Anne", "appareil": "telephone"}, BEARER)
            self.assertEqual((st, d["erreur"], d["raison"]), (409, "telephone_indisponible", "pas_de_binder"))
            self.assertEqual(ACTIONS, [])
            self.assertEqual(appel("GET", "/ecran-telephone/", entetes=BEARER)[0], 404)
            self.assertEqual(appel("GET", "/ecran-telephone/")[0], 401)   # sans jeton : rien n'est dit

    def test_appareil_inconnu(self):
        self.assertEqual(appel("POST", "/api/allumer", {"qui": "Anne", "appareil": "grille-pain"}, BEARER)[0], 400)

    def test_service_inconnu_refuse(self):
        with self.assertRaises(ValueError):
            S.D.agir("navigateur", "kill")
        with self.assertRaises(RuntimeError):
            S.D.agir("moncloud", "stop")
        self.assertEqual(sorted(S.D.conteneurs()), ["distant", "ecran-telephone", "navigateur", "telephone"])


if __name__ == "__main__":
    unittest.main()
