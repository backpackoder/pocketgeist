#!/usr/bin/env python3
"""Relais Pocketgeist : l'assistant de l'appli envoie un ordre à TON ordinateur ou serveur, qui le fait exécuter
par TON IA en ligne de commande (Claude Code par défaut, avec ton abonnement), laquelle pilote le téléphone par
l'outil MCP « telephone ». Aucune clé d'API dans le téléphone.

Sans dépendance (Python 3.9+). Mode d'emploi : serveur/README.md du dépôt Pocketgeist.

  pocketgeist_relais.py --ecoute 100.64.0.1:8790 --telephones ~/.config/pocketgeist-mcp/telephones.json

Par défaut, le relais prépare lui-même Claude Code pour cette seule tâche : seul l'outil du téléphone, sans tes
instructions CLAUDE.md, ta mémoire ni tes autres outils (environ 10 000 tokens par étape au lieu de 120 000).
Le comportement de l'IA est donc le même pour tout le monde, quel que soit le compte utilisé.

Accès : seulement depuis les téléphones déclarés dans telephones.json (leur adresse IP) et, si --jeton-fichier est
donné, avec ce jeton (en-tête « Authorization: Bearer … »). Une tâche à la fois.
  POST /tache    {"but": "…", "mode": "auto|rapide|equilibre|intelligent", "modele": "<facultatif : sonnet, claude-opus-5-5…>",
                  "escalade": true, "budget_usd": 0, "limite_minutes": 10,
                  "session": "<id renvoyé la fois d'avant>", "contexte": "<sessions précédentes>"}
                 -> {"resultat": "…", "statut": "OK|ECHEC|QUESTION", "session": "<id>", "modele": "sonnet", …}
                  "lieu": où travailler ("" = l'IA choisit, "telephone", "nav:<navigateur du cloud>", "pc:<nom>"),
                  "navigateur": true si le téléphone est relié au navigateur du cloud, "reponse": true si c'est la réponse à une question
  POST /arreter  -> arrête la tâche en cours
Les PC (Pocketgeist Desktop) déclarés dans --ordinateurs peuvent aussi envoyer des ordres : la tâche est alors faite
sur ce PC par pc_faire.py (Claude Code avec seulement les outils de Pocketgeist Desktop, --pc-faire).
  GET  /etat     -> {"libre": true|false, "ia": "Claude", "lieu": "pc:<nom>" pendant une tâche faite sur un PC,
                  "lieux": [{"id": "pc:<nom>", "nom": "…", "en_ligne": true}]}   (les PC de --ordinateurs, pour un téléphone)
"""
import argparse
import datetime
import re
import hmac
import json
import os
import shlex
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONSIGNE = (
    "{contexte}"
    "The owner of the phone \"{telephone}\" sent you this request from the Pocketgeist app on that phone:\n\n"
    "{but}\n\n"
    "{ou}Use the telephone_* tools (parameter telephone=\"{telephone}\"). Be quick: read the screen "
    "(telephone_ecran) rather than taking screenshots; prefer telephone_raccourci (alarm, timer, web page, settings "
    "page…) and telephone_appuyer with the element's text; chain several sure actions with telephone_sequence; check "
    "the screen after anything uncertain. Fill the annonce parameter of each tool with one short sentence, in the owner's "
    "language, saying what you are doing and why (it is shown to the owner on the phone). When the owner pauses or touches the phone, the tools wait by themselves; "
    "if a tool answers that the owner stopped the control (PAUSE … arrêté), stop at once. If a tool answers REGLAGES, the owner has not allowed you to change phone settings: "
    "do not look for a workaround; explain what they need to do themselves. Do not buy anything, send messages or payments, delete anything or change security settings "
    "unless the request says so; never type a password or code. If you are stuck (the same attempt fails twice, or the "
    "request is impossible), stop instead of trying again and again. "
    "If the owner must do a gesture you cannot do (Play Protect « Install », a password, a fingerprint), use telephone_a_toi. "
    "If you need a decision or information that only the owner has (a choice between several options, something "
    "risky or ambiguous), do not guess: ask your question briefly; they will answer in the same conversation. "
    "When finished, answer in one or two sentences, in the language of the request, with what you did (or your "
    "question) and call telephone_terminer so the owner sees you are done, then add a last line that is exactly STATUT: OK if the request is done, STATUT: QUESTION if you are "
    "waiting for the owner's answer, or STATUT: ECHEC if it failed."
)
# Où travailler : l'endroit choisi par la personne, ou à l'IA d'en juger.
OU_ICI = "Do it on the phone itself.\n"
OU_NAVIGATEUR = ("Do it only in the owner's cloud browser, with telephone_cloud (navigateur=\"{navigateur}\"), not on the phone's screen; "
                 "call telephone_cloud with action terminer when you are done.\n")
OU_LIBRE = "Choose where to work from the request. By default, the phone itself (its apps, its settings).{navigateur}{ordinateurs}\n"
OU_LIBRE_NAVIGATEUR = (" If the whole request can be done on a website (search, compare, a form, an online account) and needs neither an app nor "
                       "a setting of this phone, do it with telephone_cloud (the owner's browser on their server, with their accounts) and do not "
                       "touch the phone's screen; call it with action terminer when you are done.")
OU_LIBRE_ORDINATEURS = (" If the request is about the owner's computer (its files, its programs), use no tool at all and answer with this single line: "
                        "LIEU: <computer>, where <computer> is one of: {noms}.")
# Suite d'une session (l'IA a déjà les règles et tout ce qui s'est passé) : réponse du propriétaire ou nouvelle demande.
SUITE = (
    "The owner of the phone \"{telephone}\" answers in the Pocketgeist app (same conversation, same rules):\n\n"
    "{but}\n\n"
    "{ou}Read the screen (or the page) again before acting. End with the STATUT line as before (OK, QUESTION or ECHEC)."
)
SESSION_VALIDE = re.compile(r"^[0-9a-fA-F-]{8,64}$")
LIEU_VALIDE = re.compile(r"^(telephone|nav:navigateur(-[0-9]{1,2})?|pc:[\w.-]{1,40})$")
SESSION_PC = re.compile(r"^pc:([\w.-]{1,40}):([0-9a-fA-F-]{0,64})$")
MODELE_VALIDE = re.compile(r"^[a-z0-9][a-z0-9.\-]{1,63}$")

# Modes choisis dans l'appli (Réglages → Ton IA). Automatique : équilibré, puis le plus intelligent s'il échoue.
MODELES = {"rapide": "haiku", "equilibre": "sonnet", "intelligent": "opus", "auto": "sonnet"}
MODELE_RELANCE = "opus"

DOSSIER_ETAT = os.path.expanduser("~/.config/pocketgeist-relais")
MCP_PAR_DEFAUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp", "pocketgeist_mcp.py")

occupe = threading.Lock()
en_cours = {"proc": None, "arrete": False, "lieu": ""}


def lire_telephones(chemin):
    try:
        with open(os.path.expanduser(chemin)) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def preparer_claude(args):
    """Écrit la configuration minimale de Claude Code (outil téléphone seul, contexte réduit) et renvoie la commande."""
    os.makedirs(os.path.join(DOSSIER_ETAT, "travail"), exist_ok=True)
    env = {"POCKETGEIST_CLOUD": "1", "POCKETGEIST_TELEPHONES": os.path.abspath(os.path.expanduser(args.telephones))}
    if args.mcp_dossier:
        env["POCKETGEIST_DOSSIER"] = os.path.abspath(os.path.expanduser(args.mcp_dossier))
    mcp = {"mcpServers": {"telephone": {"type": "stdio", "command": "python3",
                                        "args": [os.path.abspath(os.path.expanduser(args.mcp))], "env": env}}}
    reglages = {
        # tes instructions personnelles (CLAUDE.md) et ta mémoire ne servent à rien ici et coûtent cher à chaque étape
        "claudeMdExcludes": [os.path.expanduser("~/.claude/CLAUDE.md"), "**/CLAUDE.md", "**/CLAUDE.local.md"],
        "autoMemoryEnabled": False,
        "disableClaudeAiConnectors": True,
    }
    chemin_mcp = os.path.join(DOSSIER_ETAT, "mcp.json")
    chemin_reglages = os.path.join(DOSSIER_ETAT, "reglages.json")
    for chemin, contenu in ((chemin_mcp, mcp), (chemin_reglages, reglages)):
        with open(chemin, "w") as f:
            json.dump(contenu, f, indent=2)
    if not args.dossier:
        args.dossier = os.path.join(DOSSIER_ETAT, "travail")
    commande = (f'{shlex.quote(args.claude)} -p {{consigne}} {{reprise}} --model {{modele}} --output-format json --tools "" '
                f'--allowedTools "mcp__telephone__*" --strict-mcp-config --mcp-config {shlex.quote(chemin_mcp)} '
                f'--settings {shlex.quote(chemin_reglages)}')
    if args.budget_usd:
        commande += f" --max-budget-usd {args.budget_usd}"
    return commande


def noter(journal, but, duree, res, modele):
    if not journal:
        return
    u = (res or {}).get("usage", {}) or {}
    ligne = "| {} | Pocketgeist : {} | {} | {} min | {} / {} / {} | {} | {} |\n".format(
        datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), but.replace("|", "/").replace("\n", " ")[:120],
        ",".join((res or {}).get("modelUsage", {}).keys()) or modele or "?", round(duree / 60, 1),
        u.get("input_tokens", "?"), u.get("output_tokens", "?"),
        (u.get("cache_read_input_tokens", 0) or 0) + (u.get("cache_creation_input_tokens", 0) or 0),
        f"{(res or {}).get('total_cost_usd', 0):.2f} $" if res else "?",
        ((res or {}).get("result") or "échec").replace("\n", " ").replace("|", "/")[:300])
    with open(os.path.expanduser(journal), "a", encoding="utf-8") as f:
        f.write(ligne)


def lancer_une_fois(args, consigne, modele, delai, session="", budget=0.0):
    """Lance l'IA une fois ; renvoie (res json ou None, texte, statut 'OK'|'ECHEC'|'QUESTION'|None, arrêtée?).
    session : reprend cette conversation de Claude Code ({reprise} devient --resume <session>)."""
    if en_cours["arrete"]:   # ■ touché avant le lancement, ou entre deux essais
        return None, None, None, True
    morceaux = []
    for m in shlex.split(args.commande):
        if m == "{reprise}":
            morceaux += ["--resume", session] if session else []
        else:
            morceaux.append(m.replace("{consigne}", consigne).replace("{modele}", modele))
    if budget and budget > 0 and args.commande_par_defaut:
        morceaux += ["--max-budget-usd", f"{budget:.2f}"]  # limite de dépense réglée dans l'appli
    try:
        proc = subprocess.Popen(morceaux, cwd=os.path.expanduser(args.dossier), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, start_new_session=True)
    except OSError as e:   # programme absent ou déplacé : l'appli reçoit la raison, pas une coupure
        return None, f"Le programme de l'IA ne se lance pas sur ton serveur : {e.strerror or e} ({morceaux[0]}).", "ECHEC", False
    en_cours["proc"] = proc
    if en_cours["arrete"]:   # touché pendant le lancement : /arreter n'avait encore rien à arrêter
        tuer(proc)
    try:
        sortie, erreurs = proc.communicate(timeout=delai)
    except subprocess.TimeoutExpired:
        tuer(proc)
        proc.communicate()
        return None, None, "DELAI", False
    finally:
        en_cours["proc"] = None
    if en_cours["arrete"]:
        return None, None, None, True
    try:
        res = json.loads(sortie.strip())
        texte = res.get("result") or ""
    except ValueError:
        res, texte = None, sortie.strip()[-2000:] or erreurs.strip()[-500:]
    if proc.returncode != 0 and not texte:
        texte = f"erreur (code {proc.returncode}) : {erreurs.strip()[-300:]}"
    statut = None
    lignes = texte.rstrip().splitlines()
    if lignes and lignes[-1].strip().upper().startswith("STATUT:"):
        fin = lignes[-1].upper()
        statut = "QUESTION" if "QUESTION" in fin else "OK" if "OK" in fin else "ECHEC"
        texte = "\n".join(lignes[:-1]).strip()
    return res, texte, statut, False


def tuer(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)  # l'IA et l'outil du téléphone qu'elle a lancé
    except ProcessLookupError:
        pass


def ordinateurs_en_ligne(args, garde={"quand": 0.0, "liste": []}):
    """Les PC que ce relais sait piloter, avec « en ligne » (leur serveur MCP répond) ; gardé 15 s."""
    if not args.ordinateurs or not args.pc_faire:
        return []
    if time.time() - garde["quand"] < 15:
        return garde["liste"]

    def essayer(nom, o, sortie):
        try:
            urllib.request.urlopen(o["mcp"], timeout=4).close()
            ok = True
        except urllib.error.HTTPError:
            ok = True    # il répond (il demande un jeton) : allumé
        except Exception:
            ok = False
        sortie[nom] = {"id": "pc:" + nom, "nom": str(o.get("nom") or nom)[:40], "en_ligne": ok}

    pcs = {n: o for n, o in lire_telephones(args.ordinateurs).items() if o.get("mcp")}
    sortie = {}
    fils = [threading.Thread(target=essayer, args=(n, o, sortie), daemon=True) for n, o in pcs.items()]
    for f in fils:
        f.start()
    for f in fils:
        f.join(5)
    garde.update(quand=time.time(), liste=[sortie.get(n) or {"id": "pc:" + n, "nom": n, "en_ligne": False} for n in pcs])
    return garde["liste"]


def ou_travailler(args, lieu, navigateur):
    """La phrase qui dit à l'IA où travailler."""
    if lieu == "telephone":
        return OU_ICI
    if lieu.startswith("nav:"):
        return OU_NAVIGATEUR.format(navigateur=lieu[4:])
    pcs = [o["id"][3:] for o in ordinateurs_en_ligne(args) if o["en_ligne"]]
    return OU_LIBRE.format(navigateur=OU_LIBRE_NAVIGATEUR if navigateur else "",
                           ordinateurs=OU_LIBRE_ORDINATEURS.format(noms=", ".join(pcs)) if pcs else "")


def tache_telephone(args, telephone, but, d, limite, budget):
    """Une demande écrite sur un téléphone : faite sur lui, dans le navigateur du cloud, ou sur un PC de la personne."""
    lieu, session = str(d.get("lieu") or ""), str(d.get("session") or "")
    if not LIEU_VALIDE.match(lieu):
        lieu = ""
    modele = str(d.get("modele") or "").strip().lower()
    contexte = str(d.get("contexte") or "")

    def sur_pc(nom, s=""):
        en_cours["lieu"] = "pc:" + nom
        demande = but if s or not contexte else "Context (earlier in this conversation):\n" + contexte[:4000] + "\n\nRequest: " + but
        r = executer_pc(args, nom, demande, limite, s, modele)
        r.update(session=f"pc:{nom}:{r.get('session') or ''}", lieu="pc:" + nom)
        return r

    # une session faite sur un PC : elle continue si c'est toujours là, ou si la personne répond à sa question
    ancien = SESSION_PC.match(session)
    if ancien:
        if lieu == "pc:" + ancien[1] or (not lieu and d.get("reponse") is True):
            return sur_pc(ancien[1], ancien[2])
        session = ""
    if lieu.startswith("pc:"):
        return sur_pc(lieu[3:])
    r = executer(args, telephone, but, str(d.get("mode") or "auto"), limite, session, contexte, modele,
                 d.get("escalade", True) is not False, budget, ou_travailler(args, lieu, d.get("navigateur") is True))
    m = re.fullmatch(r"\s*LIEU:\s*(\S+)\s*", r["resultat"]) if not lieu else None
    if m and any(o["id"] == "pc:" + m[1] and o["en_ligne"] for o in ordinateurs_en_ligne(args)) and not en_cours["arrete"]:
        return sur_pc(m[1])
    return r


def executer(args, telephone, but, mode, limite_minutes, session="", contexte="", modele_choisi="", escalade=True, budget=0.0, ou=OU_ICI):
    session = session if SESSION_VALIDE.match(session or "") else ""
    if contexte:
        contexte = "Context from the Pocketgeist app (earlier in this session and previous sessions):\n" + contexte[:6000] + "\n\n"
    consigne = CONSIGNE.format(telephone=telephone, but=but, contexte=contexte, ou=ou)
    suite = SUITE.format(telephone=telephone, but=but, ou=ou)
    mode = mode if mode in MODELES else "auto"
    delai = min(args.delai, limite_minutes * 60) if limite_minutes > 0 else args.delai
    debut = time.time()
    if modele_choisi and MODELE_VALIDE.match(modele_choisi):
        essais = [modele_choisi]  # modèle précis choisi dans l'appli : jamais d'autre
    else:
        essais = [MODELES[mode]] + ([MODELE_RELANCE] if mode == "auto" and escalade else [])
    texte, modele, cout, statut, id_session = "", essais[0], 0.0, None, session
    jetons = {"input_tokens": 0, "output_tokens": 0, "cache": 0}
    for i, modele in enumerate(essais):
        reste = delai - (time.time() - debut)
        if reste < 30:
            break
        if i == 0 and id_session:
            res, t, statut, arrete = lancer_une_fois(args, suite, modele, reste, id_session, budget - cout if budget else 0)
            if res is None and not arrete and statut != "DELAI":  # conversation introuvable : on repart de zéro
                id_session = ""
                res, t, statut, arrete = lancer_une_fois(args, consigne, modele, delai - (time.time() - debut), "", budget - cout if budget else 0)
        else:
            c = consigne if i == 0 else consigne + "\n\nA first attempt failed with this report: " + texte + \
                "\nLook at the current screen and finish the request."
            if budget and cout >= budget:
                break  # plus de budget pour une relance
            res, t, statut, arrete = lancer_une_fois(args, c, modele, reste, "", budget - cout if budget else 0)
        u = (res or {}).get("usage") or {}
        jetons["input_tokens"] += u.get("input_tokens") or 0
        jetons["output_tokens"] += u.get("output_tokens") or 0
        jetons["cache"] += (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
        if res and res.get("session_id"):
            id_session = res["session_id"]
        cout += (res or {}).get("total_cost_usd") or 0
        noter(args.journal, but, time.time() - debut, res, modele)
        if arrete:
            texte = "arrêté depuis le téléphone"
            break
        if statut == "DELAI":
            texte = f"durée maximum atteinte ({round(delai / 60)} min)"
            break
        texte = t
        if statut != "ECHEC":
            break
    return {"resultat": texte, "statut": statut if statut in ("OK", "ECHEC", "QUESTION") else "OK", "session": id_session,
            "modele": modele, "duree_s": round(time.time() - debut), "cout_usd": round(cout, 4),
            "tokens_entree": jetons["input_tokens"], "tokens_sortie": jetons["output_tokens"], "tokens_cache": jetons["cache"]}


def demande_du_pc(but, d):
    """Une demande écrite sur un PC : l'endroit choisi (ce PC, le navigateur du cloud par son outil NavigateurCloud, ou au choix)
    et le début de la conversation, devant la demande."""
    lieu = str(d.get("lieu") or "")
    ou = ""
    if LIEU_VALIDE.match(lieu) and lieu.startswith("nav:"):
        ou = "Work only with the NavigateurCloud tool (the user's cloud browser), not on this PC; finish with its action terminer."
    elif d.get("navigateur") is True and lieu != "pc":
        ou = ("If the whole request can be done on a website and needs neither the files nor the programs of this PC, do it with the "
              "NavigateurCloud tool (the user's cloud browser) without touching this PC, and finish with its action terminer.")
    contexte = str(d.get("contexte") or "")[:4000]
    avant = "\n\n".join(x for x in (ou, "Earlier in this conversation:\n" + contexte if contexte else "") if x)
    return avant + "\n\nRequest: " + but if avant else but


def executer_pc(args, nom, but, limite_minutes, session="", modele=""):
    """Tâche envoyée par l'assistant de Pocketgeist Desktop : faite sur ce PC par pc_faire.py (Claude Code avec
    seulement les outils de Pocketgeist Desktop). Même réponse que pour un téléphone."""
    pc = lire_telephones(args.ordinateurs).get(nom, {})
    if not args.pc_faire or not pc.get("mcp"):
        return {"resultat": "Ce relais ne sait pas piloter ce PC (--pc-faire, ou adresse mcp dans --ordinateurs).",
                "statut": "ECHEC", "session": session}
    modele = modele if MODELE_VALIDE.match(modele or "") else "sonnet"
    cmd = ["python3", os.path.expanduser(args.pc_faire), "--mcp", pc["mcp"],
           "--limite", str(limite_minutes or 10), "--modele", modele]
    if args.journal:
        cmd += ["--journal", os.path.expanduser(args.journal)]
    if SESSION_VALIDE.match(session or ""):
        cmd += ["--session", session]
    if en_cours["arrete"]:
        return {"resultat": "Arrêté.", "statut": "ECHEC", "session": session}
    debut = time.time()
    try:
        # son propre groupe : ■ arrête aussi l'IA que pc_faire.py a lancée ; « -- » : une demande peut commencer par un tiret
        proc = subprocess.Popen(cmd + ["--", but], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        en_cours["proc"] = proc
        if en_cours["arrete"]:
            tuer(proc)
        sortie, _ = proc.communicate(timeout=min(args.delai, (limite_minutes or 10) * 60 + 120))
    except OSError as e:
        return {"resultat": f"pc_faire.py ne se lance pas : {e.strerror or e}.", "statut": "ECHEC", "session": session}
    except subprocess.TimeoutExpired:
        tuer(proc)
        proc.communicate()
        return {"resultat": "Délai dépassé.", "statut": "ECHEC", "session": session}
    finally:
        en_cours["proc"] = None
    if en_cours.get("arrete"):
        return {"resultat": "Arrêté.", "statut": "ECHEC", "session": session}
    lignes = [x for x in (sortie or "").strip().splitlines()]
    statut, id_session, texte = "OK", session, []
    for x in lignes:
        if x.upper().startswith("STATUT:"):
            statut = x.split(":", 1)[1].strip().upper()
        elif x.startswith("SESSION:"):
            id_session = x.split(":", 1)[1].strip()
        elif not x.startswith(("COUT:", "COÛT:", "Coût")):
            texte.append(x)
    return {"resultat": "\n".join(texte).strip() or "✓", "statut": statut if statut in ("OK", "ECHEC", "QUESTION") else "OK",
            "session": id_session, "modele": modele or "sonnet", "duree_s": round(time.time() - debut)}


def nom_ia(commande):
    """L'IA que lance ce relais, d'après sa commande : le téléphone l'affiche (la personne n'a pas à la choisir)."""
    c = os.path.basename((shlex.split(str(commande or "")) or [""])[0]).lower()   # le programme, pas ses chemins
    for mot, nom in (("claude", "Claude"), ("codex", "ChatGPT"), ("gemini", "Gemini"), ("mistral", "Mistral")):
        if mot in c:
            return nom
    return ""


def creer_gestionnaire(args):
    jeton = open(os.path.expanduser(args.jeton_fichier)).read().strip() if args.jeton_fichier else ""

    class Gestionnaire(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def repondre(self, code, obj):
            corps = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def telephone_appelant(self):
            ip = self.client_address[0].removeprefix("::ffff:")
            for nom, t in lire_telephones(args.telephones).items():
                if t.get("ip") == ip:
                    return nom
            for nom, o in lire_telephones(args.ordinateurs).items() if args.ordinateurs else []:
                if o.get("ip") == ip:
                    return "pc:" + nom
            return None

        def autorise(self):
            nom = self.telephone_appelant()
            if nom is None:
                self.repondre(403, {"erreur": "appareil inconnu"}); return None
            if jeton:
                recu = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
                if not hmac.compare_digest(recu.encode(), jeton.encode()):
                    self.repondre(401, {"erreur": "jeton invalide"}); return None
            return nom

        def do_GET(self):
            if self.path != "/etat":
                self.repondre(404, {"erreur": "inconnu"}); return
            nom = self.autorise()
            if nom:
                r = {"libre": not occupe.locked(), "ia": nom_ia(args.commande)}
                if not nom.startswith("pc:"):
                    r.update(lieu=en_cours["lieu"], lieux=ordinateurs_en_ligne(args))
                self.repondre(200, r)

        def do_POST(self):
            if self.path not in ("/tache", "/arreter"):
                self.repondre(404, {"erreur": "inconnu"}); return
            nom = self.autorise()
            if not nom:
                return
            if self.path == "/arreter":
                proc = en_cours["proc"]
                en_cours["arrete"] = True
                if proc:
                    tuer(proc)
                self.repondre(200, {"arrete": bool(proc)}); return
            longueur = min(int(self.headers.get("Content-Length", 0)), 200_000)   # avec le contexte de la conversation
            try:
                demande = json.loads(self.rfile.read(longueur) or b"{}")
            except ValueError:
                demande = {}
            but = (demande.get("but") or "").strip()
            if not but:
                self.repondre(400, {"erreur": "but manquant"}); return
            try:
                limite = max(0, int(demande.get("limite_minutes") or 0))
            except (TypeError, ValueError):
                limite = 0
            if not occupe.acquire(blocking=False):
                self.repondre(409, {"erreur": "une tâche est déjà en cours"}); return
            en_cours["arrete"] = False   # une seule fois par demande : un ■ touché ensuite n'est jamais oublié
            try:
                try:
                    budget = max(0.0, float(demande.get("budget_usd") or 0))
                except (TypeError, ValueError):
                    budget = 0.0
                if nom.startswith("pc:"):
                    self.repondre(200, executer_pc(args, nom[3:], demande_du_pc(but, demande), limite, str(demande.get("session") or ""),
                                                   str(demande.get("modele") or "").strip().lower()))
                    return
                self.repondre(200, tache_telephone(args, nom, but, demande, limite, budget))
            finally:
                en_cours["lieu"] = ""
                occupe.release()

    return Gestionnaire


def main():
    p = argparse.ArgumentParser(description="Relais Pocketgeist : l'assistant de l'appli confie l'ordre à ton IA en ligne de commande.")
    p.add_argument("--ecoute", required=True, help="adresse:port d'écoute, ex. 100.64.0.1:8790 (adresse privée, Tailscale conseillé)")
    p.add_argument("--telephones", default=os.environ.get("POCKETGEIST_TELEPHONES", "~/.config/pocketgeist-mcp/telephones.json"),
                   help="liste des téléphones (la même que celle de l'outil MCP) : seuls eux peuvent envoyer des ordres")
    p.add_argument("--mcp-dossier", default=os.environ.get("POCKETGEIST_DOSSIER"),
                   help="dossier des jetons de l'outil MCP, s'il n'est pas celui par défaut")
    p.add_argument("--mcp", default=MCP_PAR_DEFAUT, help="chemin de pocketgeist_mcp.py (par défaut : celui du dépôt)")
    p.add_argument("--claude", default="claude", help="chemin de Claude Code (par défaut : claude)")
    p.add_argument("--budget-usd", help="coût maximum par tâche, en dollars (passé à Claude Code ; utile avec une clé d'API)")
    p.add_argument("--jeton-fichier", help="fichier contenant un jeton exigé en plus (facultatif)")
    p.add_argument("--commande", help="autre IA en ligne de commande ; {consigne} est remplacé par la demande, "
                                      "{modele} par haiku|sonnet|opus selon le mode choisi dans l'appli, "
                                      "{reprise} par --resume <session> pour continuer une conversation")
    p.add_argument("--dossier", help="dossier de travail de l'IA (par défaut : un dossier vide)")
    p.add_argument("--delai", type=int, default=3600, help="durée maximale d'une tâche, en secondes (plafond)")
    p.add_argument("--journal", help="fichier markdown où noter chaque tâche (date, durée, tokens, coût)")
    p.add_argument("--ordinateurs", help="PC (Pocketgeist Desktop) qui peuvent envoyer des ordres : fichier JSON "
                                         "{\"nom\": {\"ip\": \"…\", \"mcp\": \"http://…/mcp\", \"nom\": \"nom affiché\"}}")
    p.add_argument("--pc-faire", help="chemin de pc_faire.py (dépôt Pocketgeist Desktop, outils/pc_faire.py)")
    args = p.parse_args()
    args.commande_par_defaut = not args.commande
    if not args.commande:
        args.commande = preparer_claude(args)
    elif not args.dossier:
        args.dossier = "~"
    hote, _, port = args.ecoute.rpartition(":")
    serveur = ThreadingHTTPServer((hote.strip("[]"), int(port)), creer_gestionnaire(args))
    print(f"Relais Pocketgeist à l'écoute sur {args.ecoute}", flush=True)
    serveur.serve_forever()


if __name__ == "__main__":
    main()
