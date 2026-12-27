"""Mon cloud : la logique pure (sans réseau ni Docker), testée par tests/.

- les mains : une seule main à la fois par appareil ; les autres regardent ; demander, céder, refuser, lâcher ;
  main oubliée libérée seule (page quittée, page fermée, IA silencieuse) ;
- l'allumage et l'arrêt automatiques (toujours allumé, ou éteint après un délai sans usage) ;
- le jeton (en-tête Authorization) et la session du navigateur (cookie signé avec le jeton) ;
- l'appairage par code à 6 chiffres (10 minutes, essais limités par adresse et pour tout le serveur) ;
- le filtre des conteneurs : Mon cloud ne touche qu'aux conteneurs de son propre kit ;
- le téléphone virtuel : ce serveur peut-il le faire tourner (binder du noyau), est-il démarré (Android prêt).
"""
import hashlib, hmac, json, os, secrets, time
from urllib.parse import urlparse

# ---------- réglages ----------

REGLAGES_DEFAUT = {
    "toujours": True,      # navigateur toujours allumé (l'IA s'en sert sans prévenir) ; sinon éteint après delai_min sans usage
    "delai_min": 60,       # minutes sans usage avant l'arrêt automatique du navigateur
    "tel_toujours": False, # téléphone : allumé à la demande (il prend de 1 à 4 Go de mémoire), éteint après tel_delai_min sans usage
    "tel_delai_min": 60,
    "main_page_min": 1,    # main prise depuis la page, lâchée après avoir quitté la page
    "main_ia_min": 15,     # main d'une IA (ou d'une appli) lâchée sans activité
}
# bornes des réglages en minutes (une semaine au plus pour les délais longs)
BORNES = {"delai_min": (5, 10080), "tel_delai_min": (5, 10080), "main_page_min": (1, 1440), "main_ia_min": (5, 10080)}
# les réglages de marche propres à chaque appareil : (toujours allumé, délai sans usage) ; les délais des mains sont communs
REGLAGES_MARCHE = {"navigateur": ("toujours", "delai_min"), "telephone": ("tel_toujours", "tel_delai_min")}


def marche_reglages(reglages, appareil):
    """(toujours allumé, délai en minutes) de cet appareil."""
    genre = "telephone" if str(appareil).startswith("telephone") else "navigateur"
    t, d = REGLAGES_MARCHE[genre]
    # un appareil en plus (navigateur-2, telephone-2…) n'est jamais « toujours allumé » : il s'éteint après le délai de son genre
    toujours = bool(reglages.get(t, REGLAGES_DEFAUT[t])) and "-" not in str(appareil)
    return toujours, int(reglages.get(d, REGLAGES_DEFAUT[d]))
PAGE_SILENCE = 120          # main prise depuis la page : libérée après 2 min sans signe de vie (appli tuée sans prévenir)
ABSENT_DEMANDE_PAGE = 60    # une demande est accordée d'office si celui qui a la main ne donne plus signe de vie
ABSENT_DEMANDE_IA = 3 * 60
SPECTATEUR_VU = 150         # un spectateur sans signe de vie depuis 2 min 30 ne regarde plus


def appliquer_reglages(reglages, demande):
    """Change les réglages permis par une demande de la page ; ignore les valeurs hors bornes. Renvoie les clés changées."""
    changes = []
    for cle in ("toujours", "tel_toujours"):
        if isinstance(demande.get(cle), bool):
            reglages[cle] = demande[cle]
            changes.append(cle)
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
    """L'état partagé des appareils (le navigateur, le téléphone) : qui a la main, qui la demande, qui regarde, le
    dernier usage de chacun (regarder le navigateur n'empêche pas le téléphone de s'éteindre). `noter(appareil, qui, quoi, detail)` écrit l'historique ; `horloge` est remplaçable pour les essais.
    Les « quoi » de l'historique sont des codes, traduits par la page."""

    def __init__(self, etat, noter=None, horloge=time.time):
        self.e = etat
        self.e.setdefault("appareils", {})
        self.e.setdefault("reglages", dict(REGLAGES_DEFAUT))
        for k, v in REGLAGES_DEFAUT.items():
            self.e["reglages"].setdefault(k, v)
        ancien = self.e.pop("dernier_usage", None)   # étape 1 : un seul dernier usage, celui du navigateur
        if ancien:
            self.info("navigateur").setdefault("dernier_usage", ancien)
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
        a["dernier_usage"] = t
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

    def eteint_dans_min(self, appareil, marche, usage=0):
        """Minutes avant l'arrêt automatique (None : toujours allumé, éteint ou absent ; une main prise le retarde)."""
        toujours, delai = marche_reglages(self.e["reglages"], appareil)
        if toujours or marche in ("eteint", "absent"):
            return None
        dernier = max(self.info(appareil).get("dernier_usage", 0), usage or 0)
        return max(0, int((dernier + delai * 60 - self.maintenant()) / 60))


def decider(etat, appareil, marche, usage=0, maintenant=None):
    """Ce que la surveillance doit faire de l'appareil : 'allumer', 'eteindre' ou None.
    usage : dernier usage vu ailleurs (journal de Pocketgeist Distant), en secondes depuis 1970."""
    maintenant = time.time() if maintenant is None else maintenant
    toujours, delai = marche_reglages(etat["reglages"], appareil)
    a = etat["appareils"].get(appareil, {})
    if marche == "absent":
        return None
    if toujours:
        return "allumer" if marche == "eteint" else None
    dernier = max(a.get("dernier_usage", 0), usage or 0)
    if marche != "eteint" and not a.get("main") and maintenant - dernier > delai * 60:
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
# les seuls conteneurs que Mon cloud démarre, arrête ou redémarre (le navigateur et son Pocketgeist Distant, le
# téléphone et son écran)
SERVICES = {"navigateur", "distant", "telephone", "ecran-telephone"}


def service_connu(s):
    """Un service du kit, ou un appareil en plus créé par Mon cloud (navigateur-2, son distant-navigateur-2, telephone-2…)."""
    import re
    return s in SERVICES or bool(re.fullmatch(r"(distant-)?navigateur-([2-9]|[1-9][0-9])|telephone-([2-9]|[1-9][0-9])", s or ""))


def etiquettes(c):
    """Les étiquettes d'un conteneur, qu'il vienne de la liste (Labels) ou de l'inspection (Config.Labels)."""
    return (c.get("Labels") if "Labels" in c else (c.get("Config") or {}).get("Labels")) or {}


def autorise(c, projet):
    """Mon cloud ne touche qu'à un conteneur de son propre kit : étiquette pocketgeist.cloud=1, même projet compose
    que lui, et un des services connus. Tout autre conteneur de la machine est laissé tel quel."""
    e = etiquettes(c)
    return (bool(projet) and e.get(ETIQUETTE) == "1" and e.get(ETIQUETTE_PROJET) == projet
            and service_connu(e.get(ETIQUETTE_SERVICE)))


# ---------- le téléphone virtuel ----------

# Raisons écrites par installer.sh (detecter-telephone.sh) dans .env, et celles vues ici en marche ; la page les traduit.
RAISONS_OUI = {"binder", "binderfs", "module_charge", "binder_choisi"}
RAISONS_NON = {"desactive", "architecture", "memoire", "binder_incomplet", "binder_choisi_absent", "sans_root",
               "conteneur", "pas_de_binder", "binder_disparu", "inconnu"}


def telephone_possible(env):
    """(possible, raison) d'après les variables écrites par installer.sh. Sans elles (kit d'avant), « inconnu »."""
    v = str(env.get("TELEPHONE", "")).strip().lower()
    raison = str(env.get("TELEPHONE_RAISON", "")).strip()
    if v == "oui":
        return True, raison if raison in RAISONS_OUI else "binder"
    if v == "non":
        return False, raison if raison in RAISONS_NON else "pas_de_binder"
    return False, "inconnu"


def suffixe_binder(v):
    """Le jeu d'accès binder choisi (TELEPHONE_BINDER : un nombre de 1 à 99, pour un serveur où un autre Android
    tourne déjà), ou "" (les noms habituels). Toute autre valeur est ignorée."""
    v = str(v or "").strip()
    return v if v.isdigit() and 1 <= int(v) <= 99 and not v.startswith("0") else ""


def binder_present(misc, filesystems, suffixe=""):
    """binder est-il là, en ce moment, dans le noyau ? misc : le texte de /proc/misc (les pilotes binder, binder_linux
    chargé avec devices=…) ; filesystems : celui de /proc/filesystems (binderfs : chaque Android monte le sien).
    Avec un suffixe (jeu choisi), il faut ses trois accès. Les deux fichiers sont ceux du noyau, vus pareils depuis
    un conteneur."""
    noms = {l.split()[1] for l in (misc or "").splitlines() if len(l.split()) == 2}
    jeu = {"binder" + suffixe, "hwbinder" + suffixe, "vndbinder" + suffixe}
    if jeu <= noms:
        return True
    if suffixe:
        return False
    return any(l.split()[-1] == "binder" for l in (filesystems or "").splitlines() if l.split())


def marche_telephone(conteneur, ecran_repond):
    """L'état du téléphone d'après son conteneur (liste de l'API Docker) : 'absent', 'eteint', 'demarrage' ou 'allume'.
    Allumé = Android a fini de démarrer (contrôle de santé du compose : sys.boot_completed = 1) et son écran répond."""
    if not conteneur:
        return "absent"
    if conteneur.get("State") != "running":
        return "eteint"
    sante = str(conteneur.get("Status", ""))
    return "allume" if "(healthy)" in sante and ecran_repond else "demarrage"


# --- Liens de connexion à usage unique (01/12/2026) : une appli qui a le jeton (Pocketgeist Desktop) ouvre la page dans
# un navigateur sans lui donner le jeton ; le lien vaut 60 s et une seule fois, et ne mène qu'à une page de Mon cloud.
LIEN_DUREE = 60
LIENS_MAX = 5
SUITES_PERMISES = ("/", "/?vue=navigateur", "/?vue=telephone")


def suite_permise(suite):
    import re
    s = str(suite or "/")
    # la page, avec au plus la vue (seule ou non) et le thème choisis dans l'appli
    if re.fullmatch(r"/(\?(vue=(navigateur|telephone)(-[0-9]{1,2})?(&seul=1)?)?(&?theme=(clair|sombre|nuit|systeme))?)?", s):
        return s
    return s if s in SUITES_PERMISES or (s.startswith("/ecran") and "//" not in s and "\\" not in s and ".." not in s) else "/"


def nouveau_lien(liens, maintenant, suite="/"):
    """Ajoute un lien dans `liens` (dict code → (expire, suite)) et rend son code ; les vieux liens sont retirés."""
    import secrets
    for c in [c for c, (e, _) in liens.items() if e < maintenant]:
        del liens[c]
    while len(liens) >= LIENS_MAX:
        del liens[min(liens, key=lambda c: liens[c][0])]
    code = secrets.token_urlsafe(32)
    liens[code] = (maintenant + LIEN_DUREE, suite_permise(suite))
    return code


def utiliser_lien(liens, code, maintenant):
    """La suite si le code est bon (il est consommé), sinon None."""
    v = liens.pop(str(code or ""), None)
    if not v or v[0] < maintenant:
        return None
    return v[1]
