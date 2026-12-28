"""Pocketgeist pour Linux : plusieurs navigateurs et plusieurs téléphones dans le même cloud (16/12/2026).

Le kit installe un navigateur (avec son Pocketgeist Distant, par où l'IA passe) et, si le serveur le permet, un
téléphone. Chaque appareil en plus est une copie de ces conteneurs, créée ici par l'API de Docker :
  - « vierge » : un volume neuf (aucune connexion aux sites, Android neuf) ;
  - « copie » : le volume de l'appareil principal recopié (connexions, applis, comptes) ; l'appareil principal doit
    être éteint pendant la copie (des fichiers en cours d'écriture ne se recopient pas bien).
Un navigateur en plus a son propre Pocketgeist Distant (mêmes règles, même jeton), joignable par Mon cloud
(/distant-<appareil>/…), et son écran (/ecran-<appareil>/…). Un téléphone en plus a besoin d'un noyau qui donne un
binder à chaque Android (binderfs) : avec un jeu binder fixe (un seul Android à la fois), Mon cloud le dit et refuse.
Tout ce qui est créé porte les étiquettes du kit (pocketgeist.cloud=1, même projet) : Mon cloud ne touche qu'à ça.
Rien n'est publié sur la machine (aucun port) : tout passe par Mon cloud, avec le jeton.
"""
import json
import os
import re
import shlex
import time

import logique as L

GENRES = ("navigateur", "telephone")
DONNEES = {"navigateur": "/config", "telephone": "/data"}   # où chaque appareil garde ses données
MAX_PAR_GENRE = 8


def nouvel_id(genre, existants):
    """navigateur-2, navigateur-3… : le premier numéro libre."""
    n = 2
    while f"{genre}-{n}" in existants:
        n += 1
    return f"{genre}-{n}"


def id_valide(app):
    return bool(re.fullmatch(r"(navigateur|telephone)-[2-9]|(navigateur|telephone)-[1-9][0-9]", app or ""))


def genre_de(app):
    return "telephone" if app == "telephone" or str(app).startswith("telephone-") else "navigateur"


def compagnon(app):
    """Le conteneur qui va avec l'appareil : Distant pour un navigateur ; l'écran (partagé) pour un téléphone."""
    if app == "navigateur":
        return "distant"
    if app == "telephone":
        return "ecran-telephone"
    return "distant-" + app if genre_de(app) == "navigateur" else None


def _source_donnees(inspect, cible):
    """Ce qui est monté sur `cible` dans le conteneur inspecté : le nom du volume Docker, ou le dossier de la machine
    (chez qui garde le profil dans un dossier à lui, 27/12/2026) ; None s'il n'y a rien."""
    for m in inspect.get("Mounts") or []:
        if m.get("Destination") == cible:
            return m.get("Name") if m.get("Type") == "volume" else m.get("Source")
    return None


def proprietaire(user):
    """« 1001:100 » → « uid=1001,gid=100 » : l'utilisateur du programme, pour son dossier en mémoire (1000 par défaut)."""
    m = re.fullmatch(r"(\d+)(?::(\d+))?", user or "")
    return f"uid={m[1]},gid={m[2] or m[1]}" if m else "uid=1000,gid=1000"


def env_remplace(env, valeurs):
    """La liste Env de Docker (« CLE=valeur ») avec certaines clés remplacées (ou ajoutées)."""
    reste = [e for e in env or [] if e.split("=", 1)[0] not in valeurs]
    return reste + [f"{k}={v}" for k, v in valeurs.items()]


def env_distant(env, app, nom):
    """Le Pocketgeist Distant d'un navigateur en plus annonce son propre écran et son nom (sinon les applis qui le suivent
    montreraient l'écran du navigateur principal)."""
    d = dict(e.split("=", 1) for e in env or [] if "=" in e)
    valeurs = {"NOM": (d.get("NOM") or "Cloud") + " · " + (nom or app)}
    voir = d.get("VOIR", "").rstrip("/")
    if voir.endswith("/ecran"):
        valeurs["VOIR"] = voir + "-" + app
    return env_remplace(env, valeurs)


def corps_creation(inspect, projet, service, remplacements, reseau_alias=None, mode_reseau=None, sans_binds=(), tmpfs=None,
                   env=None):
    """Le corps de POST /containers/create d'une copie, tiré de l'inspection du conteneur de base.

    remplacements : {volume ou dossier de base : volume neuf} ; sans_binds : dossiers de la machine à ne pas remonter (par cible) ;
    tmpfs : {cible : options} à ajouter ; mode_reseau : « container:<id> » (Distant partage le réseau de son navigateur).
    """
    cfg, hc = inspect.get("Config") or {}, dict(inspect.get("HostConfig") or {})
    etiquettes = {k: v for k, v in (cfg.get("Labels") or {}).items() if not k.startswith("com.docker.compose.")}
    etiquettes.update({L.ETIQUETTE: "1", L.ETIQUETTE_PROJET: projet, L.ETIQUETTE_SERVICE: service,
                       "com.docker.compose.oneoff": "False", "pocketgeist.copie": "1"})
    binds = []
    for b in hc.get("Binds") or []:
        source, _, reste = b.partition(":")
        cible = reste.split(":")[0]
        if cible in sans_binds:
            continue
        binds.append(remplacements.get(source, source) + ":" + reste)
    mounts = []
    for m in hc.get("Mounts") or []:
        if m.get("Target") in sans_binds:
            continue
        m = dict(m)
        if m.get("Source") in remplacements:   # un volume neuf, ou un dossier neuf
            m["Source"] = remplacements[m["Source"]]
            m["Type"] = "bind" if m["Source"].startswith("/") else "volume"
            m.pop("BindOptions", None)
        mounts.append(m)
    # les volumes de compose apparaissent aussi (souvent seulement) dans « Mounts » de l'inspection : on les reprend
    deja = {m.get("Target") for m in mounts} | {b.split(":")[1] for b in binds if b.count(":") >= 1}
    for m in inspect.get("Mounts") or []:
        if m.get("Type") == "volume" and m.get("Destination") not in deja and m.get("Destination") not in sans_binds:
            mounts.append({"Type": "volume", "Source": remplacements.get(m.get("Name"), m.get("Name")),
                           "Target": m.get("Destination"), "ReadOnly": not m.get("RW", True)})
    hc.update({"Binds": binds or None, "Mounts": mounts or None, "PortBindings": {}, "PublishAllPorts": False,
               "RestartPolicy": {"Name": "no"}, "Links": None, "VolumesFrom": None})
    if tmpfs:
        hc["Tmpfs"] = {**(hc.get("Tmpfs") or {}), **tmpfs}
    if mode_reseau:
        hc["NetworkMode"] = mode_reseau
    corps = {k: cfg.get(k) for k in ("Image", "Env", "Cmd", "Entrypoint", "User", "WorkingDir", "Healthcheck",
                                      "StopSignal", "StopTimeout", "Tty", "OpenStdin") if cfg.get(k) is not None}
    corps.update({"Labels": etiquettes, "HostConfig": hc})
    if env is not None:
        corps["Env"] = env
    if not mode_reseau:   # un conteneur qui partage le réseau d'un autre n'a ni nom d'hôte ni ports à lui
        corps["Hostname"] = service
        corps["ExposedPorts"] = cfg.get("ExposedPorts") or {}
    if reseau_alias:
        nom_reseau, alias = reseau_alias
        corps["NetworkingConfig"] = {"EndpointsConfig": {nom_reseau: {"Aliases": [alias]}}}
    return corps


# ----- le format d'une session du navigateur (27/12/2026) : un écran d'ordinateur, ou un écran de téléphone -----
# L'image du navigateur (linuxserver) relit au démarrage les variables « FILE__X » dans un fichier : le format est donc
# rangé avec les données de la session, et changer de format est un simple redémarrage. Sans ces fichiers : l'ordinateur,
# comme dans docker-compose.yaml. Téléphone : 824 × 1648 points à l'échelle 1,6 (515 de large pour les sites, qui
# passent alors en présentation mobile ; Brave refuse une fenêtre plus étroite que 500).
FORMATS = {"ordinateur": None, "telephone": (824, 1648, 1.6)}
DOSSIER_FORMAT = ".pocketgeist"
FICHIERS_FORMAT = {"SELKIES_MANUAL_WIDTH": "largeur", "SELKIES_MANUAL_HEIGHT": "hauteur", "BRAVE_CLI": "options"}


def env_format(env):
    """L'environnement d'un navigateur, avec les fichiers où il relira son format (les kits d'avant ne les ont pas)."""
    return env_remplace(env, {"FILE__" + v: f"/config/{DOSSIER_FORMAT}/{f}" for v, f in FICHIERS_FORMAT.items()})


def format_possible(env):
    noms = {str(x).partition("=")[0] for x in env or []}
    return all("FILE__" + v in noms for v in FICHIERS_FORMAT)


def commande_format(fmt, env):
    """La commande (sh) qui range le format dans les données de la session, montées sur /session."""
    d = f"/session/{DOSSIER_FORMAT}"
    if FORMATS[fmt] is None:
        return "rm -f " + " ".join(f"{d}/{f}" for f in FICHIERS_FORMAT.values())
    largeur, hauteur, echelle = FORMATS[fmt]
    options = next((str(x).partition("=")[2] for x in env or [] if str(x).startswith("BRAVE_CLI=")), "")
    valeurs = {"largeur": str(largeur), "hauteur": str(hauteur), "options": f"{options} --force-device-scale-factor={echelle}".strip()}
    return f"mkdir -p {d} && " + " && ".join(f"printf %s {shlex.quote(v)} > {d}/{f}" for f, v in valeurs.items()) + \
        f" && chown -R $(stat -c %u:%g /session) {d}"


class Copies:
    """Les appareils en plus : la liste (dans l'état de Mon cloud), leur création et leur suppression."""

    def __init__(self, docker, etat, journal=print):
        self.d, self.e, self.journal = docker, etat, journal
        self.e.setdefault("extras", [])

    def liste(self):
        return list(self.e["extras"])

    def ids(self):
        return [x["id"] for x in self.e["extras"]]

    def nom(self, app):
        return next((x.get("nom", "") for x in self.e["extras"] if x["id"] == app), "")

    def _inspect(self, service):
        c = self.d.conteneurs().get(service)
        if not c:
            raise RuntimeError(f"conteneur « {service} » introuvable")
        code, d = self.d.requete("GET", f"/containers/{c['Id']}/json")
        if code != 200 or not L.autorise(d, self.d.trouver_projet()):
            raise RuntimeError("conteneur refusé")
        return d

    def _volume(self, nom, projet):
        code, d = self.d.requete("POST", "/volumes/create", {"Name": nom, "Labels": {L.ETIQUETTE: "1", L.ETIQUETTE_PROJET: projet}})
        if code not in (200, 201):
            raise RuntimeError(f"volume refusé ({code})")

    def _creer(self, corps, nom):
        code, d = self.d.requete("POST", "/containers/create?name=" + nom, corps, delai=120)
        if code != 201:
            raise RuntimeError(f"création refusée ({code}) {d if isinstance(d, str) else (d or {}).get('message', '')}")
        return d["Id"]

    def _executer(self, commande, binds, projet, quoi):
        """Une commande sur des dossiers ou volumes, par un conteneur éphémère fait de l'image de Mon cloud."""
        moi = self.d.requete("GET", "/containers/" + __import__("socket").gethostname() + "/json")[1] or {}
        image = (moi.get("Config") or {}).get("Image")
        corps = {"Image": image, "User": "0", "Cmd": ["sh", "-c", commande],
                 "Labels": {L.ETIQUETTE: "1", L.ETIQUETTE_PROJET: projet, L.ETIQUETTE_SERVICE: "copie-temporaire"},
                 "HostConfig": {"Binds": binds, "NetworkMode": "none", "AutoRemove": False}}
        cid = self._creer(corps, f"{projet}-copie-{int(time.time() * 1000)}")
        try:
            self.d.requete("POST", f"/containers/{cid}/start")
            code, r = self.d.requete("POST", f"/containers/{cid}/wait", delai=1800)
            if code != 200 or (r or {}).get("StatusCode") != 0:
                raise RuntimeError(quoi)
        finally:
            self.d.requete("DELETE", f"/containers/{cid}?force=1")

    def _recopier(self, source, cible, projet):
        """Recopie les données d'un appareil (cp -a, puis les verrous de profil du navigateur effacés : sinon la copie
        se croirait déjà ouverte ailleurs)."""
        self._executer("cp -a /de/. /vers/ && { find /vers -name 'Singleton*' -delete || true; }",
                       [f"{source}:/de:ro", f"{cible}:/vers"], projet, "la copie a échoué")

    def _effacer_donnees(self, donnees, projet, app):
        """Les données d'une copie : son volume, ou son dossier « seances/<appareil> » et jamais un autre."""
        if not donnees.startswith("/"):
            code, _ = self.d.requete("DELETE", f"/volumes/{donnees}")   # refusé par Docker tant qu'un appareil s'en sert
            if code not in (200, 204, 404):
                raise RuntimeError(f"effacement refusé ({code})")
            return
        parent, nom = os.path.split(donnees)
        if id_valide(app) and nom == app and os.path.basename(parent) == "seances":
            self._executer(f"rm -rf /seances/{app}", [f"{parent}:/seances"], projet, "effacement refusé")

    def donnees(self, app):
        """Où sont les données d'un appareil : son volume ou son dossier."""
        x = next((x for x in self.e["extras"] if x["id"] == app), None)
        return (x or {}).get("donnees") or _source_donnees(self._inspect(app), DONNEES[genre_de(app)])

    def regler_format(self, app, fmt):
        """Range le format d'une session ; il compte à son prochain démarrage."""
        env = (self._inspect(app).get("Config") or {}).get("Env")
        if fmt not in FORMATS or genre_de(app) != "navigateur":
            raise ValueError("demande")
        if not format_possible(env):
            raise RuntimeError("format_ancien_kit")
        self._executer(commande_format(fmt, env), [f"{self.donnees(app)}:/session"], self.d.trouver_projet(), "format refusé")

    def ajouter(self, genre, mode, nom, telephone_multiple, base_allumee, fmt="ordinateur"):
        """Crée un navigateur ou un téléphone en plus (éteint). Renvoie son identifiant."""
        if genre not in GENRES or mode not in ("vierge", "copie"):
            raise ValueError("demande")
        if genre == "telephone" and not telephone_multiple:
            raise RuntimeError("telephone_unique")
        if sum(1 for x in self.e["extras"] if x["genre"] == genre) >= MAX_PAR_GENRE:
            raise RuntimeError("trop")
        if mode == "copie" and base_allumee:
            raise RuntimeError("base_allumee")
        projet = self.d.trouver_projet()
        base = self._inspect(genre)
        app = nouvel_id(genre, set(self.ids()))
        vol_base = _source_donnees(base, DONNEES[genre])
        if not vol_base:
            raise RuntimeError("volume introuvable")
        # données dans un dossier de la machine : la copie va dans un dossier voisin, sur le même disque (chiffré s'il
        # l'est), jamais dans un volume Docker rangé ailleurs
        vol = os.path.join(os.path.dirname(vol_base), "seances", app) if vol_base.startswith("/") else f"{projet}_{app}"
        crees = []
        try:
            self._effacer_donnees(vol, projet, app)   # restes d'un essai raté : une session vierge doit l'être
            if vol.startswith("/"):
                self._executer("true", [f"{vol}:/neuf"], projet, "dossier refusé")   # Docker crée le dossier
            else:
                self._volume(vol, projet)
            if mode == "copie":
                self._recopier(vol_base, vol, projet)
            reseau = next(iter((base.get("NetworkSettings") or {}).get("Networks") or {}), None)
            env = env_format((base.get("Config") or {}).get("Env")) if genre == "navigateur" else None
            if genre == "navigateur" and (mode == "copie" or fmt != "ordinateur"):   # une copie emporte le format du principal
                self._executer(commande_format(fmt, env), [f"{vol}:/session"], projet, "format refusé")
            cid = self._creer(corps_creation(base, projet, app, {vol_base: vol}, (reseau, app) if reseau else None, env=env), f"{projet}-{app}-1")
            crees.append(cid)
            if genre == "navigateur":
                # son Pocketgeist Distant : dans le réseau de ce navigateur, données de travail en mémoire seulement
                d = self._inspect("distant")
                crees.append(self._creer(corps_creation(d, projet, compagnon(app), {}, mode_reseau=f"container:{cid}",
                                                        sans_binds=("/donnees",), tmpfs={"/donnees": "rw,size=64m," + proprietaire((d.get("Config") or {}).get("User"))},
                                                        env=env_distant((d.get("Config") or {}).get("Env"), app, str(nom or "")[:40])),
                                         f"{projet}-{compagnon(app)}-1"))
        except Exception:
            # rien à moitié : ce qui a été créé pour cet appareil est retiré
            for c in crees:
                self.d.requete("DELETE", f"/containers/{c}?force=1")
            try:
                self._effacer_donnees(vol, projet, app)
            except Exception as ex:   # la première erreur compte ; ces restes s'effacent au prochain essai
                self.journal("copies : restes de", app, ":", ex)
            raise
        self.e["extras"].append({"id": app, "genre": genre, "nom": str(nom or "")[:40], "mode": mode, "cree": int(time.time()), "donnees": vol})
        self.journal("copies : créé", app, mode)
        return app

    def renommer(self, app, nom):
        for x in self.e["extras"]:
            if x["id"] == app:
                x["nom"] = str(nom or "")[:40]
                return True
        return False

    def supprimer(self, app):
        """Supprime l'appareil en plus, son compagnon et son volume (ses données : connexions, applis)."""
        if app not in self.ids():
            return False
        projet = self.d.trouver_projet()
        cs = self.d.conteneurs()
        for service in (compagnon(app), app):
            c = service and cs.get(service)
            if c:
                code, d = self.d.requete("GET", f"/containers/{c['Id']}/json")
                if code == 200 and L.autorise(d, projet) and L.etiquettes(d).get("pocketgeist.copie") == "1":
                    code, _ = self.d.requete("DELETE", f"/containers/{c['Id']}?force=1", delai=60)
                    if code not in (200, 204, 404):
                        raise RuntimeError(f"suppression refusée ({code})")
        self._effacer_donnees(next((x.get("donnees") for x in self.e["extras"] if x["id"] == app), None) or f"{projet}_{app}", projet, app)
        self.e["extras"] = [x for x in self.e["extras"] if x["id"] != app]
        self.journal("copies : supprimé", app)
        return True
