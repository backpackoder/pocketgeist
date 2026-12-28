#!/usr/bin/env python3
"""Connecteur Pocketgeist : piloter son téléphone depuis l'appli Claude (téléphone, claude.ai, Claude Desktop).

On l'ajoute dans l'appli Claude comme « connecteur personnalisé » (adresse HTTPS). L'IA de l'appli, avec l'abonnement
de l'utilisateur, utilise alors les outils du téléphone : aucune clé d'API dans Pocketgeist.

Sécurité :
- Connexion OAuth (ce que l'appli Claude sait faire) : pour connecter un compte, le connecteur envoie une demande au
  téléphone et Pocketgeist affiche « Autoriser ? » (5 minutes) ; la page attend la réponse. Sans le téléphone en main, rien.
- Seules les adresses de retour de Claude sont acceptées (on ne peut pas s'en servir depuis un autre site).
- Seulement les outils du téléphone (ceux de l'outil MCP), avec toutes les protections de Pocketgeist (halo, bulle,
  pause au toucher, réglages protégés).
- Jetons d'accès (1 h) et de renouvellement gardés en empreinte seulement (SHA-256), dans un fichier privé ;
  `--revoquer` les supprime tous.
- Chaque connexion et chaque outil sont notés dans le journal (--journal).

Sans dépendance (Python 3.9+). Mode d'emploi : serveur/README.md (section « Connecteur pour l'appli Claude »).

  pocketgeist_connecteur.py --ecoute 127.0.0.1:8791 --adresse-publique https://mon-serveur.exemple \\
      --telephones ~/.config/pocketgeist-mcp/telephones.json --telephone mon-telephone
"""
import argparse
import base64
import datetime
import hashlib
import hmac
import html
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RETOURS_CLAUDE = ("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback")
DEMANDES_MAX = 5     # demandes de connexion en attente à la fois
CLIENTS_MAX = 200    # inscriptions sans connexion gardées
DUREE_DEMANDE = 300  # la page attend la réponse du téléphone 5 minutes
DUREE_AUTORISATION = 300  # code OAuth renvoyé à Claude
DUREE_ACCES = 3600        # jeton d'accès

etat_verrou = threading.Lock()


def empreinte(valeur):
    return hashlib.sha256(valeur.encode()).hexdigest()


class Etat:
    """Clients enregistrés et jetons (empreintes), dans un fichier privé (droits 600)."""

    def __init__(self, chemin):
        self.chemin = os.path.expanduser(chemin)
        os.makedirs(os.path.dirname(self.chemin), mode=0o700, exist_ok=True)
        try:
            with open(self.chemin) as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("clients", {})
        self.d.setdefault("acces", {})
        self.d.setdefault("renouvellement", {})

    def enregistrer(self):
        tmp = self.chemin + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self.d, f)
        os.replace(tmp, self.chemin)

    def nettoyer(self):
        maintenant = time.time()
        for cle in ("acces", "renouvellement"):
            self.d[cle] = {k: v for k, v in self.d[cle].items() if v.get("expire", 0) > maintenant}


def noter(journal, texte):
    if not journal:
        return
    ligne = "| {} | Connecteur Pocketgeist : {} |\n".format(datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                                          texte.replace("|", "/").replace("\n", " ")[:300])
    with open(os.path.expanduser(journal), "a", encoding="utf-8") as f:
        f.write(ligne)


PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pocketgeist</title><style>
body{{background:#14111f;color:#f2eeff;font-family:system-ui,sans-serif;display:flex;justify-content:center;padding:40px 16px}}
.c{{max-width:420px;background:#1e1a2e;border:1px solid #3a3360;border-radius:20px;padding:28px}}
h1{{font-size:22px;margin:0 0 12px}} p{{color:#c9c2e6;line-height:1.5}} .e{{color:#ff8a8a}}
</style></head><body><div class="c"><h1>👻 Pocketgeist</h1>
<p>{nom} demande à piloter le téléphone <b>{telephone}</b>. Une demande vient d'arriver sur ce téléphone : appuie sur « Autoriser » dans Pocketgeist.</p>
<p>{nom} asks to control the phone <b>{telephone}</b>. A request just appeared on it: tap « Allow » in Pocketgeist.</p>
<p class="e" id="e">{erreur}</p>
<script>setInterval(async()=>{{try{{const r=await (await fetch("/authorize/etat?d={demande}")).json();
if(r.pret)location.href=r.url;if(r.refuse)document.getElementById("e").textContent="Refusé sur le téléphone. / Refused on the phone.";}}catch(e){{}}}},2000)</script>
</div></body></html>"""


def creer_gestionnaire(args, mcp, etat):
    base = args.adresse_publique.rstrip("/")
    demandes = {}   # identifiant de demande → {expire, params} (réponse lue sur le téléphone)
    autorisations = {}  # code OAuth → {client_id, redirect_uri, challenge, expire}

    class G(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        # ---- réponses ----------------------------------------------------------------------------------------
        def envoyer(self, code, corps=b"", type_="application/json", entetes=None):
            if isinstance(corps, (dict, list)):
                corps = json.dumps(corps, ensure_ascii=False).encode()
            elif isinstance(corps, str):
                corps = corps.encode()
            self.send_response(code)
            self.send_header("Content-Type", type_ + ("; charset=utf-8" if type_.startswith(("text", "application/json")) else ""))
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (entetes or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corps)

        def corps(self):
            n = min(int(self.headers.get("Content-Length", 0) or 0), 200_000)
            return self.rfile.read(n) if n else b""

        def formulaire(self):
            return {k: v[0] for k, v in urllib.parse.parse_qs(self.corps().decode(), keep_blank_values=True).items()}

        # ---- GET ---------------------------------------------------------------------------------------------
        def do_GET(self):
            chemin = urllib.parse.urlsplit(self.path)
            if chemin.path.startswith("/.well-known/oauth-protected-resource"):
                return self.envoyer(200, {"resource": base + "/mcp", "authorization_servers": [base],
                                          "bearer_methods_supported": ["header"]})
            if chemin.path.startswith("/.well-known/oauth-authorization-server"):
                return self.envoyer(200, {
                    "issuer": base, "authorization_endpoint": base + "/authorize", "token_endpoint": base + "/token",
                    "registration_endpoint": base + "/register", "response_types_supported": ["code"],
                    "grant_types_supported": ["authorization_code", "refresh_token"],
                    "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"]})
            if chemin.path == "/authorize":
                return self.autoriser_page(dict(urllib.parse.parse_qsl(chemin.query)))
            if chemin.path == "/authorize/etat":
                return self.etat_demande(dict(urllib.parse.parse_qsl(chemin.query)).get("d", ""))
            if chemin.path == "/mcp":
                return self.envoyer(405, {"erreur": "POST seulement"}, entetes={"Allow": "POST"})
            return self.envoyer(404, {"erreur": "inconnu"})

        def autoriser_page(self, p, erreur=""):
            if p.get("response_type") != "code" or p.get("redirect_uri") not in RETOURS_CLAUDE:
                return self.envoyer(400, "Demande refusée : seule l'appli Claude peut se connecter.", "text/plain")
            client = etat.d["clients"].get(p.get("client_id", ""))
            if not client or p["redirect_uri"] not in client["redirect_uris"] or p.get("code_challenge_method") != "S256" \
                    or not p.get("code_challenge"):
                return self.envoyer(400, "Demande incomplète (client inconnu ou PKCE manquant).", "text/plain")
            maintenant = time.time()
            for t in (demandes, autorisations):   # les anciennes ne s'accumulent pas
                for k in [k for k, v in list(t.items()) if v["expire"] < maintenant]:
                    t.pop(k, None)
            if len(demandes) >= DEMANDES_MAX:   # l'adresse est publique : le téléphone ne sonne pas sans fin
                return self.envoyer(429, "Trop de demandes en attente : réessaie dans quelques minutes.", "text/plain")
            ident = secrets.token_urlsafe(16)
            nom = (client.get("client_name") or "").strip()[:40] or "Ton IA"
            demandes[ident] = {"expire": time.time() + DUREE_DEMANDE, "params": p}
            try:
                mcp.appel_simple(args.telephone, "POST", "/connecteur/demander", {"d": ident, "nom": nom})
            except Exception as e:
                noter(args.journal, f"demande non envoyée au téléphone ({e})")
                return self.envoyer(503, "Le téléphone ne répond pas : Pocketgeist est-il allumé et joignable ?", "text/plain")
            noter(args.journal, f"demande de connexion de « {nom} », envoyée au téléphone")
            page = PAGE.format(telephone=html.escape(args.telephone), nom=html.escape(nom), demande=ident,
                               erreur=html.escape(erreur))
            return self.envoyer(200, page, "text/html")

        def etat_demande(self, ident):
            """La page attend : le téléphone a-t-il autorisé ? Si oui, code OAuth et retour vers l'appli de l'IA."""
            dem = demandes.get(ident)
            if not dem or time.time() > dem["expire"]:
                demandes.pop(ident, None)
                return self.envoyer(200, {"fin": True})
            try:
                r = mcp.appel_simple(args.telephone, "POST", "/connecteur/resultat", {"d": ident})
            except Exception:
                return self.envoyer(200, {"pret": False})
            accepte = r.get("accepte") if isinstance(r, dict) else None
            if accepte is False:
                demandes.pop(ident, None)
                noter(args.journal, "connexion refusée sur le téléphone")
                return self.envoyer(200, {"refuse": True})
            if not accepte:
                return self.envoyer(200, {"pret": False})
            demandes.pop(ident, None)
            p = dem["params"]
            code = secrets.token_urlsafe(32)
            autorisations[code] = {"client_id": p["client_id"], "redirect_uri": p["redirect_uri"],
                                   "challenge": p["code_challenge"], "expire": time.time() + DUREE_AUTORISATION}
            retour = p["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, **({"state": p["state"]} if p.get("state") else {})})
            noter(args.journal, "compte connecté au téléphone (autorisé sur le téléphone)")
            return self.envoyer(200, {"pret": True, "url": retour})

        # ---- POST --------------------------------------------------------------------------------------------
        def do_POST(self):
            chemin = urllib.parse.urlsplit(self.path).path
            if chemin == "/register":
                return self.inscrire()
            if chemin == "/token":
                return self.jeton()
            if chemin == "/mcp":
                return self.mcp()
            return self.envoyer(404, {"erreur": "inconnu"})

        def inscrire(self):
            try:
                d = json.loads(self.corps() or b"{}")
            except ValueError:
                return self.envoyer(400, {"error": "invalid_client_metadata"})
            retours = [r for r in d.get("redirect_uris") or [] if r in RETOURS_CLAUDE]
            if not retours:
                return self.envoyer(400, {"error": "invalid_redirect_uri", "error_description": "Claude seulement"})
            ident = secrets.token_urlsafe(18)
            with etat_verrou:
                # l'adresse est publique : les plus anciens inscrits sans connexion laissent leur place
                lies = {v.get("client") for c in ("acces", "renouvellement") for v in etat.d[c].values()}
                libres = sorted((k for k in etat.d["clients"] if k not in lies), key=lambda k: etat.d["clients"][k].get("cree", 0))
                for k in libres[:max(0, len(libres) - CLIENTS_MAX + 1)]:
                    del etat.d["clients"][k]
                etat.d["clients"][ident] = {"redirect_uris": retours, "client_name": str(d.get("client_name", ""))[:80],
                                           "cree": time.time()}
                etat.enregistrer()
            return self.envoyer(201, {"client_id": ident, "redirect_uris": retours, "token_endpoint_auth_method": "none",
                                      "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                                      "client_name": d.get("client_name", "")})

        def jeton(self):
            f = self.formulaire()
            if f.get("grant_type") == "authorization_code":
                a = autorisations.pop(f.get("code", ""), None)
                if not a or time.time() > a["expire"] or a["client_id"] != f.get("client_id") or a["redirect_uri"] != f.get("redirect_uri"):
                    return self.envoyer(400, {"error": "invalid_grant"})
                verif = base64.urlsafe_b64encode(hashlib.sha256(f.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
                if not hmac.compare_digest(verif, a["challenge"]):
                    return self.envoyer(400, {"error": "invalid_grant", "error_description": "PKCE"})
                client = a["client_id"]
            elif f.get("grant_type") == "refresh_token":
                with etat_verrou:
                    r = etat.d["renouvellement"].pop(empreinte(f.get("refresh_token", "")), None)
                    etat.enregistrer()
                if not r or time.time() > r["expire"]:
                    return self.envoyer(400, {"error": "invalid_grant"})
                client = r["client"]
            else:
                return self.envoyer(400, {"error": "unsupported_grant_type"})
            acces, renouv = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            with etat_verrou:
                etat.nettoyer()
                etat.d["acces"][empreinte(acces)] = {"client": client, "expire": time.time() + DUREE_ACCES}
                etat.d["renouvellement"][empreinte(renouv)] = {"client": client, "expire": time.time() + 90 * 86400}
                etat.enregistrer()
            return self.envoyer(200, {"access_token": acces, "token_type": "Bearer", "expires_in": DUREE_ACCES,
                                      "refresh_token": renouv})

        # ---- MCP (HTTP « streamable », réponses JSON simples) ------------------------------------------------
        def autorise(self):
            recu = (self.headers.get("Authorization") or "")
            if not recu.startswith("Bearer "):
                return False
            with etat_verrou:
                a = etat.d["acces"].get(empreinte(recu[7:].strip()))
            return bool(a and a["expire"] > time.time())

        def mcp(self):
            if not self.autorise():
                return self.envoyer(401, {"error": "invalid_token"}, entetes={
                    "WWW-Authenticate": f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource"'})
            try:
                msg = json.loads(self.corps() or b"{}")
            except ValueError:
                return self.envoyer(400, {"jsonrpc": "2.0", "error": {"code": -32700, "message": "JSON invalide"}})
            lot = msg if isinstance(msg, list) else [msg]
            reponses = [r for r in (self.traiter(m) for m in lot) if r is not None]
            if not reponses:
                return self.envoyer(202, b"", "application/json")
            return self.envoyer(200, reponses if isinstance(msg, list) else reponses[0])

        def traiter(self, m):
            if not isinstance(m, dict):
                return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Demande invalide"}}
            mid, methode, p = m.get("id"), m.get("method"), m.get("params") or {}
            if mid is None:
                return None  # notification
            if methode == "initialize":
                mcp.CLIENT_IA = str((p.get("clientInfo") or {}).get("name", "claude"))[:60] or "claude"
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                    "serverInfo": {"name": "pocketgeist", "version": "1.0"},
                    "instructions": "Outils pour piloter le téléphone de la personne (Pocketgeist). Lis l'écran avant d'agir, "
                                    "un geste à la fois, remplis « annonce » ; action « terminer » à la fin. Un seul outil, "
                                    "« pocketgeist », avec le paramètre « action »."}}
            if methode == "tools/list":
                # un seul outil (paramètre action) : l'appli Claude demande la permission par outil ; un seul
                # « Toujours autoriser » suffit (décision du 04/11/2026)
                return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [outil_unique(mcp)]}}
            if methode == "tools/call":
                nom = p.get("name")
                if nom == "pocketgeist":
                    nom = "telephone_" + str((p.get("arguments") or {}).get("action", "")).replace("telephone_", "")
                if nom not in mcp.OUTILS or nom == "telephone_appairer":
                    return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": "Outil inconnu"}], "isError": True}}
                args_outil = dict(p.get("arguments") or {}, telephone=args.telephone)
                noter(args.journal, f"{nom} {str(args_outil.get('annonce', ''))[:120]}")
                try:
                    return {"jsonrpc": "2.0", "id": mid, "result": {"content": mcp.executer(nom, args_outil)}}
                except Exception as e:
                    return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"Erreur : {e}"}], "isError": True}}
            if methode == "ping":
                return {"jsonrpc": "2.0", "id": mid, "result": {}}
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}}

    return G


def outil_unique(mcp) -> dict:
    """Les outils du MCP réunis en un seul « pocketgeist » (paramètre action)."""
    outils = [o for o in mcp.definitions() if o["name"] != "telephone_appairer"]
    proprietes = {"action": {"type": "string", "enum": [o["name"].replace("telephone_", "") for o in outils],
                             "description": "Ce que tu fais (voir la liste dans la description de l'outil)."}}
    lignes = []
    for o in outils:
        props = {k: v for k, v in o["inputSchema"]["properties"].items() if k != "telephone"}  # un seul téléphone
        lignes.append(f"- {o['name'].replace('telephone_', '')} : {o['description']}"
                      + (f" Paramètres : {', '.join(k for k in props if k not in ('annonce', 'web'))}." if len(props) > 1 else ""))
        for k, v in props.items():
            proprietes.setdefault(k, v)
    return {"name": "pocketgeist", "description": "Pilote le téléphone de la personne (Pocketgeist). Choisis l'action avec "
            "« action », et ses paramètres à côté. Actions :\n" + "\n".join(lignes),
            "inputSchema": {"type": "object", "properties": proprietes, "required": ["action"]}}


def main():
    ici = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Connecteur Pocketgeist pour l'appli Claude.")
    p.add_argument("--ecoute", default="127.0.0.1:8791", help="adresse:port local (derrière un HTTPS public : Tailscale Funnel, Caddy…)")
    p.add_argument("--adresse-publique", required=False, help="adresse HTTPS publique du connecteur, ex. https://mon-serveur.exemple")
    p.add_argument("--telephones", default=os.environ.get("POCKETGEIST_TELEPHONES", "~/.config/pocketgeist-mcp/telephones.json"))
    p.add_argument("--mcp-dossier", default=os.environ.get("POCKETGEIST_DOSSIER"), help="dossier des jetons de l'outil MCP")
    p.add_argument("--telephone", help="nom du téléphone piloté (défaut : le premier de telephones.json)")
    p.add_argument("--etat", default="~/.config/pocketgeist-connecteur/etat.json", help="clients et jetons (empreintes)")
    p.add_argument("--journal", help="fichier markdown où noter connexions et outils")
    p.add_argument("--revoquer", action="store_true", help="supprime tous les comptes connectés puis quitte")
    args = p.parse_args()
    if args.revoquer:
        e = Etat(args.etat); e.d = {"clients": {}, "acces": {}, "renouvellement": {}}; e.enregistrer()
        print("Tous les comptes connectés ont été déconnectés."); return
    if not args.adresse_publique:
        p.error("--adresse-publique est obligatoire")
    os.environ["POCKETGEIST_TELEPHONES"] = os.path.expanduser(args.telephones)
    if args.mcp_dossier:
        os.environ["POCKETGEIST_DOSSIER"] = os.path.expanduser(args.mcp_dossier)
    sys.path.insert(0, os.path.join(ici, "..", "mcp"))
    import pocketgeist_mcp as mcp  # noqa: E402  (après les variables d'environnement)
    args.telephone = args.telephone or mcp.defaut()
    hote, _, port = args.ecoute.rpartition(":")
    serveur = ThreadingHTTPServer((hote.strip("[]"), int(port)), creer_gestionnaire(args, mcp, Etat(args.etat)))
    print(f"Connecteur Pocketgeist sur {args.ecoute} ({args.adresse_publique}), téléphone {args.telephone}", flush=True)
    serveur.serve_forever()


if __name__ == "__main__":
    main()
