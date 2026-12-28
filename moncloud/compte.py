"""Pocketgeist pour Linux : le compte Pocketgeist de ce cloud (16/12/2026).

Comme sur le téléphone et le PC : un e-mail et un code reçu par mail rattachent ce cloud au compte de la personne ;
ses autres appareils le voient alors (et pourront se servir de son navigateur et de son téléphone). Ce cloud s'inscrit
auprès du connecteur commun comme un appareil de genre « cloud » ; son identité (identifiant + secret) reste dans
le dossier des données, lisible par ce seul serveur. Seule l'adresse masquée du compte est gardée (« t•••@gmail.com »).
"""
import json
import os
import socket
import threading
import urllib.error
import urllib.request

CONNECTEUR = os.environ.get("CONNECTEUR", "https://pocketgeist-connector.backpackoder.workers.dev").rstrip("/")
NAVIGATEUR = "Pocketgeist-Linux/1.0"   # Cloudflare refuse « Python-urllib »
_verrou = threading.Lock()


class SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection n'est jamais suivie : elle emporterait le jeton vers une autre adresse."""

    def redirect_request(self, *a, **k):
        return None


OUVREUR = urllib.request.build_opener(SansRedirection)


class Compte:
    def __init__(self, dossier, nom=""):
        self.fichier = os.path.join(dossier, "compte.json")
        self.nom = (nom or "Cloud " + socket.gethostname())[:40]

    def _lire(self):
        try:
            with open(self.fichier) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _ecrire(self, d):
        tmp = self.fichier + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(d, f)
        os.replace(tmp, self.fichier)

    @property
    def connecteur(self):
        return CONNECTEUR

    def identite(self):
        """Identifiant, secret et compte (masqué) de ce cloud ; vide tant qu'il n'est inscrit nulle part."""
        return self._lire()

    def masque(self):
        return self._lire().get("compte", "")

    def _appel(self, chemin, corps, auth=True):
        i = self._lire()
        entetes = {"Content-Type": "application/json", "User-Agent": NAVIGATEUR}
        if auth:
            entetes["Authorization"] = f"Bearer {i.get('id', '')}:{i.get('secret', '')}"
        req = urllib.request.Request(CONNECTEUR + chemin, data=json.dumps(corps).encode(), headers=entetes, method="POST")
        try:
            with OUVREUR.open(req, timeout=30) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read() or b"{}") or {"erreur": f"http {e.code}"}
            except ValueError:
                return {"erreur": f"http {e.code}"}
        except (OSError, ValueError):
            return {"erreur": "reseau"}

    def _inscrire(self):
        with _verrou:
            if self._lire().get("id"):
                return True
            r = self._appel("/appareil/inscription", {"genre": "cloud", "nom": self.nom}, auth=False)
            if not r.get("appareil_id"):
                return False
            self._ecrire({"id": r["appareil_id"], "secret": r["secret"]})
            return True

    def _avec_compte(self, chemin, corps):
        if not self._inscrire():
            return {"erreur": "reseau"}
        r = self._appel(chemin, corps)
        if r.get("erreur") == "inconnu":   # fiche effacée du connecteur (jamais reliée pendant 30 jours) : inscription à neuf
            self._ecrire({})
            if not self._inscrire():
                return {"erreur": "reseau"}
            r = self._appel(chemin, corps)
        return r

    def code(self, email, langue=""):
        return self._avec_compte("/compte/code", {"email": str(email).strip()[:254], "langue": str(langue)[:2]})

    def connexion(self, email, code):
        r = self._avec_compte("/compte/connexion", {"email": str(email).strip()[:254], "code": str(code).strip()[:12]})
        if r.get("ok"):
            d = self._lire(); d["compte"] = str(r.get("compte", ""))[:120]; self._ecrire(d)
        return r

    def appareils(self):
        if not self._lire().get("id"):
            return {"compte": "", "appareils": []}
        r = self._appel("/compte/appareils", {})
        if "erreur" not in r:
            d = self._lire()
            if d.get("compte", "") != r.get("compte", ""):   # retiré du compte depuis un autre appareil
                d["compte"] = str(r.get("compte", ""))[:120]; self._ecrire(d)
        return r

    def ouvrir(self, appareil):
        """L'adresse de la page d'un autre cloud du compte, par le tunnel du connecteur (billet de 60 s, une fois)."""
        return self._avec_compte("/compte/ouvrir", {"appareil": str(appareil)[:64]})

    def retirer(self, appareil=None):
        r = self._avec_compte("/compte/retirer", {"appareil": appareil} if appareil else {})
        if not appareil and r.get("ok"):
            d = self._lire(); d.pop("compte", None); self._ecrire(d)
        return r
