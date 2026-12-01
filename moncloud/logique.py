"""Mon cloud : la logique pure (sans réseau ni Docker), testée par tests/.

- les mains : une seule main à la fois par appareil ; les autres regardent ; demander, céder, refuser, lâcher ;
  main oubliée libérée seule (page quittée, page fermée, IA silencieuse) ;
- l'allumage et l'arrêt automatiques (toujours allumé, ou éteint après un délai sans usage) ;
- le jeton (en-tête Authorization) et la session du navigateur (cookie signé avec le jeton) ;
- l'appairage par code à 6 chiffres (10 minutes, essais limités par adresse et pour tout le serveur) ;
- le filtre des conteneurs : Mon cloud ne touche qu'aux conteneurs de son propre kit.
"""
import hashlib, hmac, json, os, secrets, time
from urllib.parse import urlparse

# ---------- réglages ----------

REGLAGES_DEFAUT = {
    "toujours": True,      # navigateur toujours allumé (l'IA s'en sert sans prévenir) ; sinon éteint après delai_min sans usage
    "delai_min": 60,       # minutes sans usage avant l'arrêt automatique
    "main_page_min": 1,    # main prise depuis la page, lâchée après avoir quitté la page
    "main_ia_min": 15,     # main d'une IA (ou d'une appli) lâchée sans activité
}
# bornes des réglages en minutes (une semaine au plus pour les délais longs)
BORNES = {"delai_min": (5, 10080), "main_page_min": (1, 1440), "main_ia_min": (5, 10080)}
PAGE_SILENCE = 120          # main prise depuis la page : libérée après 2 min sans signe de vie (appli tuée sans prévenir)
ABSENT_DEMANDE_PAGE = 60    # une demande est accordée d'office si celui qui a la main ne donne plus signe de vie
ABSENT_DEMANDE_IA = 3 * 60
SPECTATEUR_VU = 150         # un spectateur sans signe de vie depuis 2 min 30 ne regarde plus


def appliquer_reglages(reglages, demande):
    """Change les réglages permis par une demande de la page ; ignore les valeurs hors bornes. Renvoie les clés changées."""
    changes = []
    if isinstance(demande.get("toujours"), bool):
        reglages["toujours"] = demande["toujours"]
        changes.append("toujours")
    for cle, (bas, haut) in BORNES.items():
        v = demande.get(cle)
        if isinstance(v, int) and not isinstance(v, bool) and bas <= v <= haut:
            reglages[cle] = v
            changes.append(cle)
    return changes


def nom_valide(q):
    """Le nom de celui qui agit (vu par les autres) : 60 caractères au plus, jamais vide."""
    q = " ".join(str(q or "").split())[:60]
    return q or None


# ---------- les mains ----------

class Appareils:
    """L'état partagé des appareils (pour l'instant le navigateur ; le téléphone viendra) : qui a la main, qui la demande,
    qui regarde. `noter(appareil, qui, quoi, detail)` écrit l'historique ; `horloge` est remplaçable pour les essais.
    Les « quoi » de l'historique sont des codes, traduits par la page."""

    def __init__(self, etat, noter=None, horloge=time.time):
        self.e = etat
        self.e.setdefault("appareils", {})
        self.e.setdefault("reglages", dict(REGLAGES_DEFAUT))
        for k, v in REGLAGES_DEFAUT.items():
            self.e["reglages"].setdefault(k, v)
        self.e.setdefault("dernier_usage", 0)
        self.noter = noter or (lambda *a: None)
        self.horloge = horloge

    def maintenant(self):
        return int(self.horloge())

    def info(self, appareil):
        return self.e["appareils"].setdefault(appareil, {})

    def activite(self, appareil, qui=None, page=False):
        a = self.info(appareil)
        t = self.maintenant()
        a["activite"] = t
        self.e["dernier_usage"] = t
        m = a.get("main")
        if qui and m and m["qui"] == qui:
            m["vu"] = t
            m.pop("parti", None)
            if page:
                m["page"] = True

    def partir(self, appareil, qui):
        """La page de celui qui a la main est quittée (onglet caché, appli fermée) : la main se lâchera bientôt."""
        m = self.info(appareil).get("main")
        if m and m["qui"] == qui:
            m["parti"] = self.maintenant()

    def prendre(self, appareil, qui, tache="", page=False):
        a = self.info(appareil)
        m = a.get("main")
        if m and m["qui"] != qui:
            return False, "occupe"
        t = self.maintenant()
        if not m:
            a["main"] = {"qui": qui, "tache": tache, "depuis": t, "vu": t, "page": page}
            a.pop("demande", None)
            self.noter(appareil, qui, "main_prise", tache)
        else:
            m["vu"] = t
            if tache and tache != m.get("tache"):
                m["tache"] = tache
        self.activite(appareil, qui, page)
        return True, ""

    def lacher(self, appareil, qui, raison="main_lachee", detail=""):
        """qui=None : lâchée par le serveur (main oubliée). Celui qui attendait l'a tout de suite."""
        a = self.info(appareil)
        m = a.get("main")
        if m and (qui is None or m["qui"] == qui):
            a["main"] = None
            self.noter(appareil, m["qui"], raison, detail)
            d = a.pop("demande", None)
            if d:
                self.prendre(appareil, d["qui"], d.get("tache", ""), d.get("page", False))
            return True
        return False

    def demander(self, appareil, qui, tache="", page=False):
        a = self.info(appareil)
        m = a.get("main")
        if not m or m["qui"] == qui:
            return self.prendre(appareil, qui, tache, page)
        a["demande"] = {"qui": qui, "tache": tache, "depuis": self.maintenant(), "page": page}
        self.noter(appareil, qui, "main_demandee", m["qui"])
        return True, "demandee"

    def repondre(self, appareil, qui, accepter):
        a = self.info(appareil)
        m, d = a.get("main"), a.get("demande")
        if not d or not m or m["qui"] != qui:
            return False
        a.pop("demande", None)
        if accepter:
            self.noter(appareil, qui, "main_cedee", d["qui"])
            a["main"] = None
            self.prendre(appareil, d["qui"], d.get("tache", ""), d.get("page", False))
        else:
            self.noter(appareil, qui, "demande_refusee", d["qui"])
        return True

    def annuler_demande(self, appareil, qui):
        a = self.info(appareil)
        d = a.get("demande")
        if d and d["qui"] == qui:
            a.pop("demande", None)
            self.noter(appareil, qui, "demande_annulee", "")
            return True
        return False

    def regarder(self, appareil, qui, page=True):
        """La page ouverte sur cet appareil : spectateur (ou celui qui a la main). Compte comme un usage."""
        a = self.info(appareil)
        t = self.maintenant()
        a.setdefault("spectateurs", {})[qui] = t
        a["spectateurs"] = {k: v for k, v in a["spectateurs"].items() if t - v < SPECTATEUR_VU}
        self.activite(appareil, qui, page)

    def eteint(self, appareil):
        """L'appareil s'arrête : la main et la demande tombent."""
        a = self.info(appareil)
        if a.get("main"):
            self.noter(appareil, a["main"]["qui"], "main_liberee_eteint", "")
        a["main"] = None
        a.pop("demande", None)

    def surveiller_mains(self):
        """Libère les mains oubliées et oublie les spectateurs partis. À appeler régulièrement."""
        t = self.maintenant()
        r = self.e["reglages"]
        partie = r.get("main_page_min", 1) * 60
        inactive = r.get("main_ia_min", 15) * 60
        for app, a in list(self.e["appareils"].items()):
            m = a.get("main")
            if m:
                silence = t - m.get("vu", m["depuis"])
                if m.get("page") and m.get("parti") and t - m["parti"] > partie:
                    self.lacher(app, None, "main_liberee_page_quittee")
                elif m.get("page") and silence > max(PAGE_SILENCE, partie):
                    self.lacher(app, None, "main_liberee_page_fermee")
                elif not m.get("page") and silence > inactive:
                    self.lacher(app, None, "main_liberee_inactivite", str(inactive // 60))
                elif a.get("demande") and silence > (ABSENT_DEMANDE_PAGE if m.get("page") else ABSENT_DEMANDE_IA):
                    d = a["demande"]
                    self.noter(app, m["qui"], "main_cedee_office", d["qui"])
                    self.lacher(app, None, "main_lachee")
            if a.get("spectateurs"):
                a["spectateurs"] = {k: v for k, v in a["spectateurs"].items() if t - v < SPECTATEUR_VU}

    def eteint_dans_min(self, marche, usage=0):
        """Minutes avant l'arrêt automatique (None : toujours allumé ou déjà éteint ; une main prise le retarde)."""
        r = self.e["reglages"]
        if r["toujours"] or marche == "eteint":
            return None
        dernier = max(self.e.get("dernier_usage", 0), usage or 0)
        return max(0, int((dernier + r["delai_min"] * 60 - self.maintenant()) / 60))


def decider(etat, appareil, marche, usage=0, maintenant=None):
    """Ce que la surveillance doit faire de l'appareil : 'allumer', 'eteindre' ou None.
    usage : dernier usage vu ailleurs (journal de Pocketgeist Distant), en secondes depuis 1970."""
    maintenant = time.time() if maintenant is None else maintenant
    r = etat["reglages"]
    a = etat["appareils"].get(appareil, {})
    if marche == "absent":
        return None
    if r["toujours"]:
        return "allumer" if marche == "eteint" else None
    dernier = max(etat.get("dernier_usage", 0), usage or 0)
    if marche != "eteint" and not a.get("main") and maintenant - dernier > r["delai_min"] * 60:
        return "eteindre"
    return None


# ---------- jeton et session ----------

def jeton_ok(entete, jeton):
    """En-tête « Authorization: Bearer <jeton> », comparé en temps constant. Un jeton vide n'ouvre jamais rien."""
    if not jeton or not entete:
        return False
    return hmac.compare_digest(entete.encode(), ("Bearer " + jeton).encode())


SESSION_DUREE = 30 * 86400   # une session du navigateur dure 30 jours


def _signature(jeton, corps):
    return hmac.new(hashlib.sha256(("moncloud-session|" + jeton).encode()).digest(), corps.encode(), hashlib.sha256).hexdigest()


def nouvelle_session(jeton, maintenant=None, duree=SESSION_DUREE):
    """Valeur du cookie de session : expiration, hasard, signature (HMAC tiré du jeton). Changer le jeton les annule toutes."""
    maintenant = time.time() if maintenant is None else maintenant
    corps = f"1.{int(maintenant + duree)}.{secrets.token_hex(12)}"
    return corps + "." + _signature(jeton, corps)


def session_ok(valeur, jeton, maintenant=None):
    maintenant = time.time() if maintenant is None else maintenant
    if not jeton or not valeur or valeur.count(".") != 3:
        return False
    corps, _, sig = valeur.rpartition(".")
    if not hmac.compare_digest(sig.encode(), _signature(jeton, corps).encode()):
        return False
    try:
        return int(corps.split(".")[1]) > maintenant
    except ValueError:
        return False


def origine_ok(origine, hote):
    """Une requête du navigateur qui change quelque chose (ou un WebSocket) doit venir de cette page même :
    en-tête Origin absent (pas un navigateur) ou du même hôte. Protège contre un autre site ouvert dans le même navigateur."""
    if not origine:
        return True
    if origine == "null" or not hote:
        return False
    return urlparse(origine).netloc.lower() == hote.lower()


# ---------- appairage par code ----------

class Appairage:
    """Code à 6 chiffres valable `duree` secondes, à usage unique. Le code n'est jamais écrit : seulement son empreinte,
    dans `fichier` (partagé entre le serveur et la commande « code »). Essais faux limités : `max_ip` par adresse et
    `max_total` pour tout le serveur sur `fenetre` secondes ; au-delà, même le bon code est refusé."""

    def __init__(self, fichier, secret, horloge=time.time, duree=600, max_ip=5, max_total=20, fenetre=600):
        self.fichier, self.secret, self.horloge = fichier, secret, horloge
        self.duree, self.max_ip, self.max_total, self.fenetre = duree, max_ip, max_total, fenetre
        self.faux = {}      # adresse → heures des essais faux
        self.faux_total = []

    def _empreinte(self, code):
        return hmac.new(("moncloud-code|" + self.secret).encode(), code.encode(), hashlib.sha256).hexdigest()

    def nouveau_code(self):
        code = f"{secrets.randbelow(10**6):06d}"
        tmp = self.fichier + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"empreinte": self._empreinte(code), "expire": int(self.horloge() + self.duree)}, f)
        os.replace(tmp, self.fichier)
        return code

    def code_valide(self):
        """Un code est-il en cours ? (sans le révéler)"""
        c = self._lire()
        return bool(c and c.get("expire", 0) > self.horloge())

    def _lire(self):
        try:
            with open(self.fichier) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _oublier(self):
        try:
            os.remove(self.fichier)
        except OSError:
            pass

    def bloque(self, ip):
        t = self.horloge()
        self.faux_total = [x for x in self.faux_total if t - x < self.fenetre]
        for k in list(self.faux):
            self.faux[k] = [x for x in self.faux[k] if t - x < self.fenetre]
            if not self.faux[k]:
                del self.faux[k]
        return len(self.faux.get(ip, [])) >= self.max_ip or len(self.faux_total) >= self.max_total

    def essayer(self, code, ip):
        """'ok' (le code est consommé), 'faux', 'limite' (trop d'essais faux) ou 'aucun' (pas de code en cours)."""
        if self.bloque(ip):
            return "limite"
        code = str(code or "").strip().replace(" ", "")
        c = self._lire()
        juste = (c is not None and c.get("expire", 0) > self.horloge() and len(code) == 6 and code.isdigit()
                 and hmac.compare_digest(self._empreinte(code), str(c.get("empreinte", ""))))
        if juste:
            self._oublier()
            return "ok"
        t = self.horloge()
        self.faux.setdefault(ip, []).append(t)
        self.faux_total.append(t)
        return "faux" if c and c.get("expire", 0) > t else "aucun"


# ---------- conteneurs ----------

ETIQUETTE = "pocketgeist.cloud"
ETIQUETTE_PROJET = "com.docker.compose.project"
ETIQUETTE_SERVICE = "com.docker.compose.service"
SERVICES = {"navigateur", "distant"}   # les seuls conteneurs que Mon cloud démarre, arrête ou redémarre


def etiquettes(c):
    """Les étiquettes d'un conteneur, qu'il vienne de la liste (Labels) ou de l'inspection (Config.Labels)."""
    return (c.get("Labels") if "Labels" in c else (c.get("Config") or {}).get("Labels")) or {}


def autorise(c, projet):
    """Mon cloud ne touche qu'à un conteneur de son propre kit : étiquette pocketgeist.cloud=1, même projet compose
    que lui, et un des services connus. Tout autre conteneur de la machine est laissé tel quel."""
    e = etiquettes(c)
    return (bool(projet) and e.get(ETIQUETTE) == "1" and e.get(ETIQUETTE_PROJET) == projet
            and e.get(ETIQUETTE_SERVICE) in SERVICES)
