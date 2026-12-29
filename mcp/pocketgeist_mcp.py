#!/usr/bin/env python3
"""Serveur MCP « telephone » : pilote un ou plusieurs téléphones Android qui font tourner Pocketgeist.

Protocole MCP en stdio (JSON-RPC, une ligne par message), sans dépendance (Python 3.8+).
Configuration (dossier POCKETGEIST_DOSSIER, par défaut ~/.config/pocketgeist-mcp) :
  - telephones.json : {"nom": {"ip": "100.x.y.z", "port": 8080}, ...}
    (chemin modifiable avec POCKETGEIST_TELEPHONES) ;
  - <nom>.jeton : le jeton de chaque téléphone (droits 600, jamais affiché).
Le plus simple : l'outil telephone_appairer (code à 6 chiffres affiché par l'appli) remplit les deux.
Mode d'emploi : mcp/README.md du dépôt Pocketgeist.
"""
import base64
import fcntl
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DOSSIER_JETONS = os.path.expanduser(os.environ.get("POCKETGEIST_DOSSIER", "~/.config/pocketgeist-mcp"))
FICHIER_TELEPHONES = os.path.expanduser(os.environ.get("POCKETGEIST_TELEPHONES", os.path.join(DOSSIER_JETONS, "telephones.json")))
VERROU = os.path.join(DOSSIER_JETONS, ".verrou")


class SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection n'est jamais suivie : elle emporterait le jeton vers une autre adresse."""

    def redirect_request(self, *a, **k):
        return None


OUVREUR = urllib.request.build_opener(SansRedirection)


def telephones():
    """Relu à chaque appel : un appairage ajoute un téléphone sans redémarrer le serveur."""
    try:
        with open(FICHIER_TELEPHONES) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def defaut():
    tels = telephones()
    return os.environ.get("POCKETGEIST_DEFAUT") or (next(iter(tels)) if tels else "")
TOUCHES = {"retour": 1, "accueil": 2, "recentes": 3, "notifications": 4,
           "reglages_rapides": 5, "alimentation": 6, "verrouiller": 8}


class Erreur(Exception):
    pass


def appel(tel, methode, chemin, donnees=None, delai=45):
    """Pendant une pause (l'utilisateur touche l'écran ou a appuyé sur Pause), attend qu'il reprenne la main
    (10 minutes au plus) au lieu d'échouer ; s'il a appuyé sur Arrêter, l'erreur remonte tout de suite."""
    debut = time.time()
    while True:
        try:
            r = appel_simple(tel, methode, chemin, donnees, delai)
            attente = time.time() - debut
            if attente > 3:  # dit à l'IA qu'il a fallu attendre la personne (sinon elle croit à un geste raté)
                ATTENTES.append(attente)
            return r
        except Erreur as e:
            texte = str(e)
            if "PAUSE" not in texte or "arrêté" in texte or time.time() - debut > 600:
                raise
            time.sleep(2)


ATTENTES: list = []  # attentes de la personne pendant l'outil en cours (secondes)


def note_personne(tel) -> str:
    """Ce que la personne a fait pendant l'outil : l'IA doit le savoir (geste gêné, attente de ▶)."""
    notes = []
    if ATTENTES:
        notes.append(f"⏸ Il a fallu attendre {int(sum(ATTENTES))} s que la personne appuie sur ▶ (elle avait la main) : "
                     "relis l'écran avant de continuer, il a pu changer.")
    try:
        etat = appel_simple(tel, "POST", "/session/etat", {}, 8)
        ms = int(etat.get("geste_ms", -1)) if isinstance(etat, dict) else -1
        if 0 <= ms < 15000 and not ATTENTES:
            notes.append(f"⚠ La personne a touché le téléphone il y a {max(1, ms // 1000)} s : ton geste a pu être gêné "
                         "ou interrompu. Relis l'écran ; si ça se répète, demande-lui de ne pas toucher pendant que tu agis.")
        if isinstance(etat, dict) and etat.get("pause"):
            notes.append("⏸ Le pilotage est en pause en ce moment (la personne a la main) : tes prochains gestes "
                         "attendront qu'elle appuie sur ▶.")
    except Erreur:
        pass
    try:  # ce que la personne t'a écrit dans Pocketgeist (bouton des échanges) depuis ton dernier outil
        for m in (appel_simple(tel, "POST", "/session/messages", {}, 8) or {}).get("messages") or []:
            notes.append(f"💬 La personne t'écrit depuis sa bulle : « {m} ». Tiens-en compte avant de continuer. Si elle te pose "
                         "une question ou attend un mot de toi, réponds-lui avec telephone_repondre (ta réponse s'affiche dans sa "
                         "bulle : elle ne voit pas forcément cette conversation) ; telephone_question seulement pour une décision d'elle.")
    except (Erreur, AttributeError):
        pass
    ATTENTES.clear()
    return "\n".join(notes)


def _session_de_la_conversation():
    """L'identifiant de séance donné au téléphone : celui de la conversation d'IA (le processus parent, avec sa date de
    démarrage pour qu'un numéro réutilisé ne compte pas), pas celui de ce serveur. Une même conversation qui relance
    son serveur MCP (sous-agent, reconnexion) reste la même IA pour le téléphone : avant, elle se retrouvait derrière
    elle-même (« une autre IA attend ») et tout s'arrêtait (09/12/2026)."""
    import hashlib
    try:
        with open(f"/proc/{os.getppid()}/stat") as f:
            debut = f.read().rsplit(")", 1)[1].split()[19]
        return hashlib.sha256(f"{os.uname().nodename}|{os.getppid()}|{debut}".encode()).hexdigest()[:16]
    except (OSError, IndexError):
        return __import__("secrets").token_hex(8)


SESSION_ID = _session_de_la_conversation()  # cette conversation d'IA (une seule pilote le téléphone à la fois)
# où en est la séance de cette conversation (Claude Code : le processus parent) : le crochet « pocketgeist-presence »
# s'en sert pour dire dans la bulle ce que fait l'IA entre deux outils du téléphone (24/11/2026)
ETAT_SEANCE = os.path.join(os.path.expanduser("~/.local/state/pocketgeist"), f"seance-{os.getppid()}.json")


def noter_seance(tel, finie=False):
    try:
        if finie:
            os.remove(ETAT_SEANCE)
            return
        os.makedirs(os.path.dirname(ETAT_SEANCE), exist_ok=True)
        with open(ETAT_SEANCE, "w") as f:
            json.dump({"telephone": tel, "session": SESSION_ID, "t": time.time()}, f)
    except OSError:
        pass


def appel_simple(tel, methode, chemin, donnees=None, delai=45):  # 45 s : la première demande attend l'accord de la personne (30 s)
    tels = telephones()
    noter_seance(tel)
    if tel not in tels:
        if not tels:
            raise Erreur("Aucun téléphone configuré. Dans Pocketgeist : Réglages → Appairer un appareil, "
                         "puis l'outil telephone_appairer avec le nom choisi, l'IP du téléphone et le code.")
        raise Erreur(f"Téléphone inconnu : {tel}. Connus : {', '.join(tels)}")
    with open(os.path.join(DOSSIER_JETONS, f"{tel}.jeton")) as f:
        jeton = f.read().strip()
    url = f"http://{tels[tel]['ip']}:{tels[tel].get('port', 8080)}{chemin}"
    corps = urllib.parse.urlencode(donnees).encode() if donnees is not None else None
    req = urllib.request.Request(url, data=corps, method=methode,
                                 headers={"Authorization": f"Bearer {jeton}", "X-Pocketgeist-Session": SESSION_ID})
    try:
        with OUVREUR.open(req, timeout=delai) as r:
            reponse = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Erreur(f"Pocketgeist a répondu HTTP {e.code} sur {chemin}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Erreur(f"{tel} injoignable ({e}). Réseau ou Tailscale du téléphone allumé ? Pocketgeist actif ?")
    if reponse.get("status") not in (None, "success"):
        # ex. « PAUSE: l'utilisateur utilise le téléphone… » : la personne a repris la main
        raise Erreur(f"Pocketgeist : {reponse.get('error') or reponse}")
    res = reponse.get("result", reponse)
    if isinstance(res, str) and res[:1] in "{[":
        try:
            res = json.loads(res)
        except ValueError:
            pass
    return res


def elements(tel):
    """Arbre d'accessibilité réduit aux éléments utiles, avec leur centre."""
    etat = appel(tel, "GET", "/state_full?filter=true")
    out = []

    def walk(n):
        if isinstance(n, list):
            for c in n:
                walk(c)
            return
        if not isinstance(n, dict):
            return
        texte = (n.get("text") or n.get("contentDescription") or n.get("hint") or "").strip()
        b = n.get("boundsInScreen") or {}
        utile = texte or n.get("isClickable") or n.get("isCheckable") or n.get("isEditable")
        if utile and n.get("isVisibleToUser", True) and b:
            e = {"texte": texte[:120], "x": (b["left"] + b["right"]) // 2, "y": (b["top"] + b["bottom"]) // 2}
            rid = (n.get("resourceId") or "").split("/")[-1]
            if rid:
                e["id"] = rid
            classe = (n.get("className") or "").split(".")[-1]
            if classe in ("Switch", "CheckBox", "RadioButton", "EditText", "Button", "ImageButton"):
                e["type"] = classe
            if n.get("isCheckable"):
                e["coche"] = bool(n.get("isChecked"))
            if n.get("isEditable"):
                e["modifiable"] = True
            if n.get("isClickable"):
                e["cliquable"] = True
            out.append(e)
        for c in n.get("children") or []:
            walk(c)

    walk(etat.get("a11y_tree"))
    ps = etat.get("phone_state") or {}
    return ps, out


def resume_ecran(tel):
    ps, els = elements(tel)
    lignes = [f"Téléphone : {tel} | appli au premier plan : {ps.get('currentApp')} ({ps.get('packageName')})"
              f" | clavier visible : {ps.get('keyboardVisible')}"]
    for e in els:
        details = " ".join(f"{k}={v}" for k, v in e.items() if k not in ("texte", "x", "y"))
        lignes.append(f"- {e['texte']!r} @({e['x']},{e['y']}) {details}".rstrip())
    return "\n".join(lignes)


ATTENTE = 0.8  # secondes entre un geste et la relecture de l'écran


def apres_geste(tel, attente=ATTENTE):
    time.sleep(attente)
    return "\n\nÉcran après le geste :\n" + resume_ecran(tel)


def outil_ecran(a):
    return resume_ecran(a["telephone"])


def outil_capture(a):
    if a.get("complete"):
        chemin, mime = "/screenshot?hideOverlay=true", "image/png"
    else:  # Pocketgeist : JPEG réduit
        chemin, mime = "/screenshot?hideOverlay=true&format=jpeg&qualite=70&largeur=720", "image/jpeg"
    res = appel(a["telephone"], "GET", chemin, delai=180)
    if isinstance(res, dict):
        b64 = res.get("image") or res.get("data") or res.get("base64") or res.get("screenshot")
    else:
        b64 = res
    if not b64:
        raise Erreur("Capture vide")
    debut = base64.b64decode(b64[:100] + "=" * (-len(b64[:100]) % 4))
    if debut.startswith(b"\x89PNG"):
        mime = "image/png"
    return {"image": b64, "mime": mime}


# ---- Gestes (sans relecture de l'écran : utilisés seuls ou dans telephone_sequence) ----------------------------

def faire_appui(tel, a):
    """Par texte : actionne l'élément « de l'intérieur » (clic d'accessibilité, sans doigt simulé), sinon appui à x/y."""
    if a.get("texte"):
        _, els = elements(tel)
        cibles = [e for e in els if e["texte"] == a["texte"]] or \
                 [e for e in els if a["texte"].lower() in e["texte"].lower()]
        if not cibles:
            raise Erreur(f"Aucun élément « {a['texte']} » à l'écran. Utilise telephone_ecran pour voir les textes.")
        if len(cibles) > 1 and cibles[0]["texte"] != a["texte"]:
            noms = ", ".join(repr(c["texte"]) for c in cibles[:8])
            raise Erreur(f"Plusieurs éléments correspondent : {noms}. Donne le texte exact ou x/y.")
        c = cibles[0]
        # le même texte à plusieurs endroits (« Supprimer » sur chaque ligne) : l'IA choisit, on ne prend pas la première.
        # Un bouton et son texte se superposent : c'est le même.
        lieux = [e for e in cibles if abs(e["x"] - c["x"]) > 40 or abs(e["y"] - c["y"]) > 40]
        if lieux:
            ou = ", ".join(f"({e['x']},{e['y']})" for e in [c, *lieux][:8])
            raise Erreur(f"« {c['texte']} » est à plusieurs endroits de l'écran : {ou}. Donne x/y du bon (telephone_ecran pour voir les lignes).")
        try:
            donnees = {"text": c["texte"], "long": str(bool(a.get("long"))).lower()}
            if c.get("id") and len(cibles) == 1 and not c["texte"]:
                donnees = {"id": c["id"], "long": donnees["long"]}
            appel(tel, "POST", "/click", donnees)
            return f"« {c['texte']} » actionné."
        except Erreur as e:
            if "PAUSE" in str(e):
                raise
        x, y = c["x"], c["y"]  # élément non actionnable directement : vrai appui
    elif "x" in a and "y" in a:
        x, y = int(a["x"]), int(a["y"])
    else:
        raise Erreur("Donne soit texte, soit x et y.")
    if a.get("long"):
        appel(tel, "POST", "/swipe", {"startX": x, "startY": y, "endX": x, "endY": y, "duration": 800})
    else:
        appel(tel, "POST", "/tap", {"x": x, "y": y})
    return f"Appui à ({x},{y})."


def faire_glisser(tel, a):
    appel(tel, "POST", "/swipe", {"startX": int(a["x1"]), "startY": int(a["y1"]),
                                  "endX": int(a["x2"]), "endY": int(a["y2"]),
                                  "duration": int(a.get("duree_ms", 400))})
    return "Glissade faite."


def faire_geste(tel, a):
    doigts = a["doigts"]
    if not isinstance(doigts, list) or not doigts:
        raise Erreur("doigts : liste de traits, un par doigt, chaque trait = liste de points [x, y].")
    appel(tel, "POST", "/gesture", {"strokes": json.dumps(doigts), "duration": int(a.get("duree_ms", 400))})
    return f"Geste à {len(doigts)} doigt(s) fait."


def faire_touche(tel, a):
    if a.get("touche") not in TOUCHES:
        raise Erreur(f"Touche inconnue. Possibles : {', '.join(TOUCHES)}")
    appel(tel, "POST", "/global", {"action": TOUCHES[a["touche"]]})
    return f"Touche {a['touche']}."


def faire_ecrire(tel, a):
    """Remplit le champ directement (champ actif, ou celui dont le texte/l'indice est « champ ») ; sinon tape au clavier."""
    effacer = a.get("effacer", True)
    # « set_text » remplace tout le champ : pour ajouter au texte déjà là, le champ prend la main puis le clavier écrit
    if not effacer and a.get("champ"):
        appel(tel, "POST", "/click", {"text": a["champ"]})
        time.sleep(0.4)
    if effacer:
        donnees = {"value": a["texte"]}
        if a.get("champ"):
            donnees["text"] = a["champ"]
        try:
            appel(tel, "POST", "/set_text", donnees)
            return "Texte écrit dans le champ."
        except Erreur as e:
            if "PAUSE" in str(e) or a.get("champ"):
                raise
    b64 = base64.b64encode(a["texte"].encode()).decode()
    appel(tel, "POST", "/keyboard/input", {"base64_text": b64, "clear": str(effacer).lower()})
    return "Texte saisi au clavier dans le champ actif."


def paquet_de(paquets, demande):
    """Le paquet d'une appli d'après son nom affiché (« Booking.com ») ou son paquet ; jamais au hasard entre plusieurs."""
    cible = str(demande or "").strip()
    if not cible:
        raise Erreur("Donne le nom de l'appli.")
    if any(p.get("packageName") == cible for p in paquets):
        return cible
    trouves = [p for p in paquets if (p.get("label") or "").lower() == cible.lower()] or \
              [p for p in paquets if cible.lower() in (p.get("label") or "").lower()]
    if len(trouves) == 1:
        return trouves[0]["packageName"]
    if trouves:
        raise Erreur("Plusieurs applis : " + ", ".join(f"{p['label']} ({p['packageName']})" for p in trouves[:8]) + ". Donne le paquet.")
    if re.fullmatch(r"[A-Za-z]\w*(\.\w+)+", cible):   # un paquet sans icône, absent de la liste
        return cible
    raise Erreur(f"Aucune appli nommée « {cible} ». Utilise telephone_applis.")


def faire_ouvrir(tel, a):
    res = appel(tel, "GET", "/packages")
    cible = paquet_de(res.get("packages", res) if isinstance(res, dict) else res, a["appli"])
    appel(tel, "POST", "/app", {"package": cible})
    return f"Appli {cible} lancée."


REGLAGES = {"wifi": "android.settings.WIFI_SETTINGS", "bluetooth": "android.settings.BLUETOOTH_SETTINGS",
            "affichage": "android.settings.DISPLAY_SETTINGS", "son": "android.settings.SOUND_SETTINGS",
            "batterie": "android.intent.action.POWER_USAGE_SUMMARY", "applis": "android.settings.APPLICATION_SETTINGS",
            "accessibilite": "android.settings.ACCESSIBILITY_SETTINGS", "localisation": "android.settings.LOCATION_SOURCE_SETTINGS",
            "langue": "android.settings.LOCALE_SETTINGS", "date": "android.settings.DATE_SETTINGS",
            "notifications": "android.settings.ALL_APPS_NOTIFICATION_SETTINGS", "reglages": "android.settings.SETTINGS"}


def faire_raccourci(tel, a):
    """Lance directement une action Android, sans naviguer dans les menus."""
    t = a.get("type")
    if t == "alarme":
        d = {"action": "android.intent.action.SET_ALARM", "extras": json.dumps(
            {"android.intent.extra.alarm.HOUR": int(a["heure"]), "android.intent.extra.alarm.MINUTES": int(a.get("minute", 0)),
             "android.intent.extra.alarm.MESSAGE": a.get("message", ""), "android.intent.extra.alarm.SKIP_UI": True})}
    elif t == "minuteur":
        d = {"action": "android.intent.action.SET_TIMER", "extras": json.dumps(
            {"android.intent.extra.alarm.LENGTH": int(a["secondes"]), "android.intent.extra.alarm.MESSAGE": a.get("message", ""),
             "android.intent.extra.alarm.SKIP_UI": True})}
    elif t == "web":
        d = {"action": "android.intent.action.VIEW", "data": a["url"]}
    elif t == "carte":
        d = {"action": "android.intent.action.VIEW", "data": "geo:0,0?q=" + urllib.parse.quote(a["lieu"])}
    elif t == "numero":  # ouvre le clavier d'appel avec le numéro, sans appeler
        d = {"action": "android.intent.action.DIAL", "data": "tel:" + a["numero"]}
    elif t == "reglages":
        page = a.get("page", "reglages")
        if page not in REGLAGES:
            raise Erreur(f"Page inconnue. Possibles : {', '.join(REGLAGES)}")
        d = {"action": REGLAGES[page]}
    elif t == "intention":
        d = {k: (json.dumps(v) if k == "extras" else v) for k, v in a.items() if k in ("action", "data", "package", "extras")}
    else:
        raise Erreur("type : alarme, minuteur, web, carte, numero, reglages ou intention")
    appel(tel, "POST", "/intent", d)
    return f"Raccourci {t} lancé."


GESTES = {"appuyer": faire_appui, "glisser": faire_glisser, "geste": faire_geste, "touche": faire_touche,
          "ecrire": faire_ecrire, "ouvrir": faire_ouvrir, "raccourci": faire_raccourci}


def avec_ecran(fonction, attente=ATTENTE):
    def outil(a):
        return fonction(a["telephone"], a) + apres_geste(a["telephone"], attente)
    return outil


def outil_sequence(a):
    """Plusieurs actions d'affilée sans relire l'écran entre elles ; s'arrête à la première erreur."""
    tel = a["telephone"]
    faits = []
    for i, action in enumerate(a.get("actions") or [], 1):
        nom = action.get("action")
        try:
            if nom == "attendre":
                time.sleep(min(float(action.get("secondes", 1)), 10))
                faits.append(f"{i}. attente")
                continue
            if nom not in GESTES:
                raise Erreur(f"action inconnue « {nom} » (possibles : {', '.join(GESTES)}, attendre)")
            faits.append(f"{i}. " + GESTES[nom](tel, action))
        except Erreur as e:
            faits.append(f"{i}. ÉCHEC : {e} (actions suivantes non faites)")
            break
        time.sleep(0.4)
    return "\n".join(faits) + apres_geste(tel)


def outil_applis(a):
    res = appel(a["telephone"], "GET", "/packages")
    paquets = res.get("packages", res) if isinstance(res, dict) else res
    return "\n".join(f"{p.get('label')} = {p.get('packageName')}" for p in paquets)


SEANCES = set()  # téléphones où une séance est ouverte par ce processus
CLIENT_IA = ""   # nom donné par l'IA en se connectant (clientInfo), affiché sur le téléphone (« Claude pilote… »)


def ouvrir_seance(tel):
    """Début de séance : Pocketgeist garde le halo allumé jusqu'à la fin (au lieu de 4 s après chaque geste)."""
    if tel in SEANCES:
        return
    try:
        appel_simple(tel, "POST", "/session/start", {"ia": CLIENT_IA})
        SEANCES.add(tel)
    except Erreur:
        pass  # ancienne version de Pocketgeist : pas grave


def fermer_seances():
    for tel in list(SEANCES):
        try:
            appel_simple(tel, "POST", "/session/end", {})
        except Erreur:
            pass
        SEANCES.discard(tel)


def outil_terminer(a):
    noter_seance(a.get("telephone"), finie=True)
    tel = a["telephone"]
    try:
        appel_simple(tel, "POST", "/session/end", {})
    finally:
        SEANCES.discard(tel)
    return "Séance terminée : le halo s'éteint et la personne voit que tu as fini."


def outil_a_toi(a):
    """Demande un geste à la personne (elle le voit sous la bulle) ; pause jusqu'à ce qu'elle appuie sur ▶."""
    tel = a["telephone"]
    appel(tel, "POST", "/session/a_toi", {"texte": str(a["geste"])[:200], "element": str(a.get("element") or "")[:160]})
    fin = time.time() + 600
    while time.time() < fin:
        time.sleep(2)
        try:
            etat = appel_simple(tel, "POST", "/session/etat", {})
        except Erreur:
            continue
        if isinstance(etat, dict) and not etat.get("pause") and etat.get("pilote") is False:  # ■, ou séance finie
            return "La séance s'est terminée avant que la personne ne réponde. Arrête-toi, et demande-lui dans la conversation."
        if isinstance(etat, dict) and not etat.get("pause"):
            return ("La personne a appuyé sur ▶. Relis l'écran pour vérifier qu'elle a bien fait le geste demandé : "
                    "si ce n'est pas fait, redemande-le avec telephone_a_toi en disant ce qui manque ; sinon continue.")
        if isinstance(etat, dict) and etat.get("raison") == "arret":
            return "ARRÊT : la personne a arrêté le pilotage. Arrête-toi."
    return "Pas encore repris après 10 minutes : demande-lui dans la conversation."


def outil_repondre(a):
    t = str(a.get("texte") or "").strip()[:2000]
    if not t:
        raise Erreur("Donne « texte » : ta réponse à la personne.")
    appel_simple(a["telephone"], "POST", "/session/reponse", {"texte": t}, 10)
    return "Réponse affichée dans sa bulle. Continue la tâche."


def outil_question(a):
    """Pose une question à la personne sans couper la séance : la bulle le dit, la discussion s'ouvre dans Pocketgeist.
    Attend sa réponse 4 min au plus ; sinon PAUSE (rappeler avec la même question attend encore, sans la reposer)."""
    tel = a["telephone"]
    if a.get("retirer"):
        appel_simple(tel, "POST", "/session/question_retirer", {})
        return "Question retirée de la bulle. Continue avec la réponse que la personne t'a donnée dans la conversation."
    choix = a.get("choix") or []
    if isinstance(choix, str):
        choix = choix.split("|")
    r = appel(tel, "POST", "/session/question", {"question": str(a["question"])[:600], "choix": "|".join(str(c)[:80] for c in choix[:6])})
    num = r.get("numero") if isinstance(r, dict) else None
    fin = time.time() + 230
    while time.time() < fin:
        time.sleep(2)
        try:
            e = appel_simple(tel, "POST", "/session/question_etat", {})
        except Erreur:
            continue
        if not isinstance(e, dict) or (num and e.get("numero") != num):
            continue
        if e.get("etat") == "repondue":
            return "Réponse de la personne : " + str(e.get("reponse") or "") + "\nContinue la tâche avec cette réponse (relis l'écran d'abord)."
        if e.get("etat") == "arret":
            return "ARRÊT : la personne a arrêté le pilotage. Arrête-toi."
        if e.get("etat") == "retiree":
            return "La question n'attend plus (séance terminée ou question retirée). Parle-lui dans la conversation."
    return ("PAUSE: pas encore de réponse. Rappelle telephone_question avec la même question pour attendre encore (elle n'est pas reposée) ; "
            "si la personne t'a répondu dans la conversation, rappelle-le avec retirer=true.")


DOSSIER_FICHIERS = os.environ.get("POCKETGEIST_FICHIERS", "/tmp/pocketgeist-fichiers")  # copies de vérification, sur le serveur


def appel_brut(tel, chemin, donnees, delai=120) -> bytes:
    """Comme appel (attend l'accord ou la fin d'une pause), mais la réponse est un fichier (octets)."""
    debut = time.time()
    while True:
        try:
            return _appel_brut(tel, chemin, donnees, delai)
        except Erreur as e:
            if "PAUSE" not in str(e) or "arrêté" in str(e) or time.time() - debut > 600:
                raise
            time.sleep(2)


def _appel_brut(tel, chemin, donnees, delai=120) -> bytes:
    tels = telephones()
    with open(os.path.join(DOSSIER_JETONS, f"{tel}.jeton")) as f:
        jeton = f.read().strip()
    url = f"http://{tels[tel]['ip']}:{tels[tel].get('port', 8080)}{chemin}"
    req = urllib.request.Request(url, data=urllib.parse.urlencode(donnees).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {jeton}", "X-Pocketgeist-Session": SESSION_ID})
    try:
        with OUVREUR.open(req, timeout=delai) as r:
            corps, genre = r.read(), r.headers.get("Content-Type", "")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Erreur(f"{tel} injoignable ({e})")
    if "json" in genre:
        rep = json.loads(corps)
        raise Erreur(f"Pocketgeist : {rep.get('error') or rep}")
    return corps


def outil_fichiers(a):
    """Lister les fichiers du téléphone (par type ou dossier) ou en copier un vers ce serveur, sans écran."""
    import hashlib

    tel, quoi = a["telephone"], (a.get("quoi") or "lister").strip().lower()
    dossier_local = os.path.join(DOSSIER_FICHIERS, tel)
    os.makedirs(dossier_local, exist_ok=True)
    if quoi == "lister":
        tous, debut, r = [], 0, {}
        while True:  # la liste arrive par pages de 20 000 : on les réunit
            r = appel(tel, "POST", "/fichiers/lister", {"type": a.get("type") or "tout", "dossier": a.get("dossier") or "",
                                                         "corbeille": "true" if a.get("corbeille", True) else "false", "debut": debut}, delai=180)
            r = r.get("result", r) if isinstance(r, dict) else r
            if r.get("erreur"):   # un type inconnu passait pour « 0 fichiers »
                raise Erreur(str(r["erreur"]))
            tous += r.get("fichiers", [])
            if not r.get("suite") or not r.get("fichiers"):
                break
            debut = len(tous)
        nom = f"liste-{re.sub(r'[^a-z]', '', str(a.get('type') or 'tout').lower())}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        chemin = os.path.join(dossier_local, nom)
        with open(chemin, "w") as f:
            json.dump(tous, f, ensure_ascii=False, indent=0)
        lignes = [f"{x['dossier']}/{x['nom']} · {x['taille']} o · {time.strftime('%d/%m/%Y', time.localtime(x['date']))}"
                  + (" · CORBEILLE" if x.get("corbeille") else "") + f" · id {x['id']}" for x in tous[:60]]
        return (f"{r.get('total', len(tous))} fichiers ({r.get('octets', 0) / 1e6:.1f} Mo), dont {r.get('corbeille', 0)} à la corbeille. "
                f"Liste complète (JSON : id, nom, dossier, taille, date, type, corbeille) : {chemin}\n"
                + "\n".join(lignes) + ("\n…" if len(tous) > 60 else ""))
    if quoi == "copier":
        fid = a.get("id")
        if fid in (None, ""):
            raise Erreur("copier : donne l'« id » du fichier (vu dans la liste).")
        nom = os.path.basename(str(a.get("nom") or f"fichier-{fid}"))
        chemin = os.path.join(dossier_local, nom)
        empreinte, taille, morceau = hashlib.sha256(), 0, 8 * 1024 * 1024
        with open(chemin + ".partiel", "wb") as f:
            while True:
                bloc = appel_brut(tel, "/fichiers/copier", {"id": fid, "debut": taille, "longueur": morceau}, delai=300)
                f.write(bloc); empreinte.update(bloc); taille += len(bloc)
                if len(bloc) < morceau:
                    break
        os.replace(chemin + ".partiel", chemin)
        return f"Copié : {chemin} ({taille} octets), SHA-256 {empreinte.hexdigest()}."
    if quoi == "espace":
        r = appel(tel, "POST", "/fichiers/espace", {})
        r = r.get("result", r) if isinstance(r, dict) else r
        texte = f"Stockage : {r['libre'] / 1e9:.1f} Go libres sur {r['total'] / 1e9:.1f} Go."
        if r.get("applis"):
            texte += "\nApplis (appli + données, cache à part) :\n" + "\n".join(
                f"{x['nom']} ({x['paquet']}) · {x['total'] / 1e9:.2f} Go (données {x['donnees'] / 1e9:.2f} Go, cache {x['cache'] / 1e9:.2f} Go)"
                for x in r["applis"][:25])
        elif r.get("applis_note"):
            texte += "\n" + r["applis_note"]
        return texte
    if quoi == "supprimer":
        ids = [int(x) for x in (a.get("ids") or ([a["id"]] if a.get("id") not in (None, "") else []))]
        chemins = [str(x) for x in (a.get("chemins") or ([a["chemin"]] if a.get("chemin") else []))]
        if not ids and not chemins:
            raise Erreur("supprimer : donne « ids » (de la liste) ou « chemins » (ex. « Download/x.mp4 »).")
        if any("\n" in c for c in chemins):
            raise Erreur("supprimer : un chemin ne peut pas contenir de retour à la ligne.")
        r = appel(tel, "POST", "/fichiers/supprimer", {"ids": ",".join(map(str, ids)), "chemins": "\n".join(chemins)}, delai=300)
        r = r.get("result", r) if isinstance(r, dict) else r
        if r.get("erreur"):
            raise Erreur(r["erreur"])
        lignes = [f"supprimé : {x['chemin']} · {x['taille']} o" for x in r.get("supprimes", [])]
        lignes += [f"PAS supprimé : {x['demande']} ({x['raison']})" for x in r.get("echecs", [])]
        return (f"{len(r.get('supprimes', []))} fichier(s) supprimé(s), {r.get('octets', 0) / 1e6:.1f} Mo ; "
                f"{len(r.get('echecs', []))} échec(s). Espace libre après : {r['libre'] / 1e9:.2f} Go sur {r['total'] / 1e9:.1f} Go.\n"
                + "\n".join(lignes))
    raise Erreur("quoi : « lister », « copier », « espace » ou « supprimer ».")


def outil_navigateur(a):
    """Le navigateur intégré de Pocketgeist sur le téléphone : ses séances (chacune ses connexions aux sites)."""
    tel, quoi = a["telephone"], (a.get("quoi") or "liste").strip().lower()
    if quoi == "liste":
        r = appel(tel, "POST", "/navigateur/liste", {})
        r = r.get("result", r) if isinstance(r, dict) else r
        l = r.get("seances", [])
        t = "\n".join(f"- {s['nom']} (seance={s['seance']}) : {s.get('titre') or s.get('adresse')}" for s in l) or "Aucune séance."
        return t + ("" if r.get("profils_separes", True) else "\n(Sur ce téléphone, les séances partagent les mêmes connexions aux sites.)")
    if quoi in ("ouvrir", "nouvelle"):
        corps = {"adresse": str(a.get("adresse") or "")}
        if quoi == "nouvelle":
            corps["nouvelle"] = "true"
        elif a.get("seance"):
            corps["seance"] = str(a["seance"])
        r = appel(tel, "POST", "/navigateur/ouvrir", corps)
        r = r.get("result", r) if isinstance(r, dict) else r
        return f"Séance « {r.get('nom')} » ouverte (seance={r.get('seance')}). Lis l'écran (telephone_ecran) avant d'agir."
    if quoi == "fond":
        corps = {k: ("true" if v is True else "false" if v is False else str(v)) for k, v in a.items()
                 if k in PARAMETRES_FOND and v is not None}
        r = appel(tel, "POST", "/navigateur/fond", corps, delai=70)
        r = r.get("result", r) if isinstance(r, dict) else r
        if r.get("jpeg"):
            return {"image": r["jpeg"], "mime": "image/jpeg"}
        return page_en_texte(r)
    if quoi == "montrer":
        appel(tel, "POST", "/navigateur/montrer", {})
        return "La page est affichée sur le téléphone. Dis à la personne ce qu'elle a à y faire : telephone_a_toi."
    raise Erreur("quoi : « liste », « ouvrir », « nouvelle », « fond » ou « montrer ».")


PARAMETRES_FOND = ("faire", "adresse", "seance", "nouvelle", "n", "texte", "champ", "option", "x", "y", "nom", "vers", "jusqu_a", "secondes", "ajouter")


def page_en_texte(r) -> str:
    """La page du navigateur en arrière-plan, en texte : ce qui s'y lit, puis ce qui s'y touche."""
    if "elements" not in r:
        return "Fait."
    l = [f"{r.get('titre') or 'Page'} · {r.get('adresse', '')} (seance={r.get('seance')})"]
    l += [f"⚠ {n}" for n in r.get("notes") or []]
    if r.get("charge_encore"):
        l.append("(la page charge encore)")
    if r.get("affichee"):
        l.append("(la personne regarde cette page en ce moment)")
    if r.get("fin_de_page"):
        l.append("(rien ne bouge : bout de la page)")
    l += ["", str(r.get("texte", "")).strip(), "", "Éléments :"]
    for e in r["elements"]:
        plus = [f"= « {e['valeur']} »" if e.get("valeur") else "", "coché" if e.get("coche") else "", "désactivé" if e.get("desactive") else "",
                "hors de vue" if e.get("hors_vue") else "", "options : " + " | ".join(e["options"]) if e.get("options") else ""]
        l.append(" ".join([f"[{e['n']}] {e['type']} « {e.get('texte', '')} »", *[p for p in plus if p]]))
    if r.get("cadres"):
        l.append("Cadres d'un autre site, illisibles (faire=capture) : " + " | ".join(r["cadres"]))
    return "\n".join(l)


def outil_cloud(a):
    """Le navigateur du cloud de la personne, par son téléphone (qui y est déjà relié) ; l'accord et les pauses sont les siens."""
    d = a.get("donnees")
    d = dict(d) if isinstance(d, dict) else {}
    if a.get("annonce"):
        d.setdefault("annonce", str(a["annonce"])[:220])
    corps = {"action": str(a["action"]), "donnees": json.dumps(d, ensure_ascii=False), "navigateur": str(a.get("navigateur") or "navigateur")}
    debut = time.time()
    while True:
        r = appel_simple(a["telephone"], "POST", "/cloud/appel", corps, 270)
        r = r.get("result", r) if isinstance(r, dict) else r
        err = str(r.get("erreur") or "") if isinstance(r, dict) else ""
        if not err.startswith("PAUSE") or time.time() - debut > 600:
            break
        time.sleep(2)   # la personne n'a pas encore répondu, ou a la main
    if err:
        raise Erreur(err)
    if isinstance(r, dict) and r.get("jpeg"):
        return {"image": r["jpeg"], "mime": "image/jpeg"}
    return json.dumps(r, ensure_ascii=False)[:20000]


def outil_api(a):
    donnees = a.get("donnees")
    res = appel(a["telephone"], a.get("methode", "GET").upper(), a["chemin"],
                donnees if a.get("methode", "GET").upper() == "POST" else None)
    return json.dumps(res, ensure_ascii=False)[:20000]


def outil_autoriser(a):
    """Propose d'activer une méthode désactivée : la personne répond dans la bulle (✓ séance, ✓✓ toujours, ✕ non)."""
    tel = a["telephone"]
    if str(a["reglage"]).strip() == "appli:com.backpackoder.pocketgeist":
        return "Pocketgeist lui-même ne s'autorise jamais : l'IA n'ouvre pas ses écrans. Demande à la personne de le faire (telephone_a_toi)."
    r = appel_simple(tel, "POST", "/session/autoriser", {"reglage": str(a["reglage"]), "raison": str(a.get("raison") or "")[:200]})
    if "deja" in str(r):
        return "Déjà autorisé."
    if "sans_seance" in str(r):
        return "Pas encore de séance acceptée : la personne doit d'abord t'autoriser (✓ dans la bulle) ; fais ton premier outil, puis redemande."
    if "inconnu" in str(r):
        return ("Réglage inconnu : mdp_ia, connexion_ia, reglages_ia, install_ia, fichiers_lister, fichiers_copier, fichiers_supprimer, "
                "presse_papiers_ia, arret_applis_ia, envoi_ia, ou appli:<paquet>.")
    fin = time.time() + 230
    while time.time() < fin:
        time.sleep(2)
        try:
            e = appel_simple(tel, "POST", "/session/droit_etat", {})
        except Erreur:
            continue
        rep = e.get("reponse") if isinstance(e, dict) else None
        if rep:
            return {"seance": "Autorisé pour cette séance : réessaie.", "toujours": "Autorisé pour toujours : réessaie."}.get(
                rep, "REFUSED: la personne a refusé d'activer ce réglage. Fais autrement, ou parle-lui.")
    return "Pas encore de réponse : rappelle l'outil pour attendre encore, ou demande-lui dans la conversation."


def outil_appairer(a):
    nom, ip, code = a["nom"].strip(), a["ip"].strip(), a["code"].replace(" ", "").strip()
    port = int(a.get("port", 8080))
    if not nom or not all(c.isalnum() or c in "-_" for c in nom):
        raise Erreur("Nom invalide : lettres, chiffres, - et _ seulement (ex. telephone-perso).")
    req = urllib.request.Request(f"http://{ip}:{port}/pair", data=urllib.parse.urlencode({"code": code}).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            reponse = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Erreur(f"Appairage refusé (HTTP {e.code}) : code faux ou expiré ? Relance l'appairage dans l'appli.")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Erreur(f"Téléphone injoignable sur {ip}:{port} ({e}). Même réseau ou Tailscale ? Serveur HTTP allumé ?")
    jeton = reponse.get("result") if isinstance(reponse, dict) else None
    if not jeton:
        raise Erreur("Réponse inattendue du téléphone.")
    os.makedirs(DOSSIER_JETONS, mode=0o700, exist_ok=True)
    chemin = os.path.join(DOSSIER_JETONS, f"{nom}.jeton")
    fd = os.open(chemin + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(jeton + "\n")
    os.replace(chemin + ".tmp", chemin)
    tels = telephones()
    tels.setdefault(nom, {})
    tels[nom].update({"ip": ip, "port": port})
    os.makedirs(os.path.dirname(FICHIER_TELEPHONES) or ".", exist_ok=True)
    with open(FICHIER_TELEPHONES + ".tmp", "w") as f:
        json.dump(tels, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(FICHIER_TELEPHONES + ".tmp", FICHIER_TELEPHONES)
    return f"Téléphone « {nom} » appairé ({ip}:{port}). Jeton rangé, jamais affiché. Essaie telephone_ecran."


PROP_TEL = {"telephone": {"type": "string", "description": "Nom du téléphone (voir telephones.json). Défaut : le premier."},
            "web": {"type": "boolean", "description": "Au premier outil seulement : true si toute la tâche peut aussi se faire sur le web (un site, un compte en ligne), sans ce téléphone lui-même : la personne pourra choisir de la faire faire sur le navigateur de l'IA. Absent ou false quand la tâche a besoin du téléphone (installer une appli, un réglage, une appli qui n'existe que sur le téléphone, ses fichiers)."},
            "annonce": {"type": "string", "description": "Une phrase courte, dans la langue de la personne, qui dit ce que tu fais et pourquoi (affichée sur le téléphone, dans la fiche de la bulle). Ex. : « J'ouvre les réglages Wi-Fi pour vérifier le réseau ». Au premier outil, dis toute la tâche (ce que tu vas faire et pourquoi) : la personne la lit dans la bulle avant de t'autoriser."}}
OUTILS = {
    "telephone_appairer": (outil_appairer, "Appaire un téléphone qui fait tourner Pocketgeist : dans l'appli, Réglages → « Appairer un appareil » affiche un code à 6 chiffres valable 2 minutes. Donne un nom (ex. telephone-perso), l'IP du téléphone (affichée sous le bouton) et le code. Le jeton est rangé sans être affiché.",
                           {"nom": {"type": "string"}, "ip": {"type": "string"}, "code": {"type": "string"}, "port": {"type": "integer"}}, ["nom", "ip", "code"]),
    "telephone_ecran": (outil_ecran, "Lit l'écran du téléphone : appli au premier plan et liste des éléments visibles (texte, centre x/y, cases cochées, champs modifiables). À appeler avant d'agir.", {}, []),
    "telephone_capture": (outil_capture, "Capture d'écran (JPEG réduit à 720 px de large, rapide même en données mobiles ; complete=true pour le PNG pleine taille, lent en données mobiles). Préférer telephone_ecran ; capture seulement si le texte ne suffit pas (images, mise en page).",
                          {"complete": {"type": "boolean"}}, []),
    "telephone_appuyer": (avec_ecran(faire_appui), "Appuie sur un élément, par son texte (exact de préférence : l'élément est actionné directement, plus fiable) ou par coordonnées x/y. long=true pour un appui long. Renvoie l'écran après le geste : vérifie le résultat avant de continuer.",
                          {"texte": {"type": "string"}, "x": {"type": "integer"}, "y": {"type": "integer"}, "long": {"type": "boolean"}}, []),
    "telephone_glisser": (avec_ecran(faire_glisser), "Glissade à un doigt de (x1,y1) à (x2,y2). Pour changer de page d'accueil : glisser horizontalement ; pour faire défiler : verticalement. Une glissade à la fois, en vérifiant l'écran renvoyé.",
                          {"x1": {"type": "integer"}, "y1": {"type": "integer"}, "x2": {"type": "integer"}, "y2": {"type": "integer"}, "duree_ms": {"type": "integer"}}, ["x1", "y1", "x2", "y2"]),
    "telephone_geste": (avec_ecran(faire_geste), "Geste à plusieurs doigts en même temps . doigts = [[[x,y],[x,y]], [[x,y],[x,y]]] : un trait par doigt. Exemple, glisser vers le haut avec deux doigts : [[[480,1500],[480,700]], [[640,1500],[640,700]]].",
                        {"doigts": {"type": "array", "items": {"type": "array"}}, "duree_ms": {"type": "integer"}}, ["doigts"]),
    "telephone_touche": (avec_ecran(faire_touche), "Touche système : " + ", ".join(TOUCHES) + ".",
                         {"touche": {"type": "string", "enum": list(TOUCHES)}}, ["touche"]),
    "telephone_ecrire": (avec_ecran(faire_ecrire, 0.5), "Écrit du texte : dans le champ désigné par champ (son texte ou son indice affiché), sinon dans le champ actif. effacer=false pour ajouter au texte existant (au clavier).",
                         {"texte": {"type": "string"}, "champ": {"type": "string"}, "effacer": {"type": "boolean"}}, ["texte"]),
    "telephone_applis": (outil_applis, "Liste les applis lançables (nom = paquet).", {}, []),
    "telephone_ouvrir": (avec_ecran(faire_ouvrir, 1.5), "Ouvre une appli par son nom affiché (ex. « Calculator ») ou son paquet (ex. com.coloros.calculator).",
                         {"appli": {"type": "string"}}, ["appli"]),
    "telephone_raccourci": (avec_ecran(faire_raccourci, 1.5), "Action Android directe, sans passer par les menus (le plus rapide) : type=alarme (heure, minute, message), minuteur (secondes, message), web (url), carte (lieu), numero (numero : ouvre le clavier d'appel sans appeler), reglages (page : " + ", ".join(REGLAGES) + "), intention (action, data, package, extras).",
                            {"type": {"type": "string", "enum": ["alarme", "minuteur", "web", "carte", "numero", "reglages", "intention"]},
                             "heure": {"type": "integer"}, "minute": {"type": "integer"}, "secondes": {"type": "integer"}, "message": {"type": "string"},
                             "url": {"type": "string"}, "lieu": {"type": "string"}, "numero": {"type": "string"}, "page": {"type": "string"},
                             "action": {"type": "string"}, "data": {"type": "string"}, "package": {"type": "string"}, "extras": {"type": "object"}}, ["type"]),
    "telephone_sequence": (outil_sequence, "Enchaîne plusieurs actions sûres d'un coup (plus rapide : l'écran n'est relu qu'à la fin). actions = liste de {\"action\": \"appuyer|glisser|geste|touche|ecrire|ouvrir|raccourci|attendre\", + les mêmes paramètres que l'outil correspondant} ; attendre : secondes. S'arrête à la première erreur. Seulement quand chaque étape est prévisible ; sinon une action à la fois.",
                           {"actions": {"type": "array", "items": {"type": "object"}}}, ["actions"]),
    "telephone_repondre": (outil_repondre, "Répondre à ce que la personne t'a écrit depuis sa bulle (💬 « La personne t'écrit ») : "
                           "texte = ta réponse, courte, dans sa langue. Elle s'affiche dans sa bulle et sa page des échanges, avec un son ; "
                           "la séance continue (rien n'attend). Pour une décision dont tu as besoin, c'est telephone_question.",
                           {"texte": {"type": "string"}}, ["texte"]),
    "telephone_question": (outil_question, "Tu as besoin d'une décision ou d'une information de la personne pendant la tâche (un cas imprévu, un choix, "
                           "une donnée que tu n'as pas) ? Pose-lui la question ici au lieu de couper la séance : la séance attend, la bulle le dit, "
                           "elle répond dans Pocketgeist, l'outil te rend sa réponse et tu continues. question = une phrase claire, dans sa langue, "
                           "compréhensible seule ; choix = réponses toutes prêtes si possible (liste, 6 au plus ; elle peut aussi écrire). "
                           "Jamais pour un mot de passe, un code ou un secret (pour un geste à faire, c'est telephone_a_toi). PAUSE = rappelle "
                           "l'outil avec la même question pour attendre encore ; si elle t'a répondu dans la conversation, rappelle-le avec retirer=true.",
                           {"question": {"type": "string"}, "choix": {"type": "array", "items": {"type": "string"}}, "retirer": {"type": "boolean"}}, ["question"]),
    "telephone_terminer": (outil_terminer, "À appeler quand tu as FINI d'utiliser le téléphone (tâche faite ou abandonnée ; pour une question, telephone_question, sans terminer) : le halo s'éteint avec une animation de fin et la personne voit clairement que tu as terminé. La séance s'ouvre toute seule au premier outil.", {}, []),
    "telephone_a_toi": (outil_a_toi, "Quand la personne doit faire elle-même un geste que tu ne peux pas faire (Installer de Play Protect, saisir un mot de passe, valider une empreinte…) : geste = ce qu'elle doit faire, à l'impératif et court (ex. « appuie sur Installer »). C'est affiché sous la bulle, le pilotage se met en pause, et l'outil attend qu'elle appuie sur ▶ (10 min au plus). element = ce qu'il faut toucher, à donner CHAQUE FOIS que c'est possible : son texte exact (ex. « Installer » ; plusieurs noms séparés par « | », ex. « Mettre à jour|Update »), ou pour une icône sans texte son identifiant (« id:topbar_action_Settings ») ou sa position (« 1008,204 ») : Pocketgeist l'entoure en orange. Après ▶, vérifie à l'écran que c'est fait.",
                        {"geste": {"type": "string"}, "element": {"type": "string"}}, ["geste"]),
    "telephone_autoriser": (outil_autoriser, "La meilleure façon de faire est désactivée par la personne (réponse PROTEGE, REGLAGES, APPLI_PROTEGEE ou FICHIERS_PROTEGES) ? Propose de l'activer au lieu de rester bloqué. reglage = mdp_ia, connexion_ia, reglages_ia, install_ia, fichiers_lister, fichiers_copier, fichiers_supprimer, presse_papiers_ia, arret_applis_ia, envoi_ia (envoyer, payer, supprimer, publier : réponse « PROTEGE: ENVOI »), ou appli:<paquet> pour une appli interdite ; raison = une phrase, dans sa langue : ce que tu veux faire et pourquoi. La bulle lui demande : ✓ cette séance, ✓✓ toujours, ✕ non. Elle seule peut répondre. Ensuite réessaie, ou fais autrement si elle refuse ; n'insiste jamais après un non.",
                            {"reglage": {"type": "string"}, "raison": {"type": "string"}}, ["reglage"]),
    "telephone_fichiers": (outil_fichiers, "Les fichiers du téléphone, sans toucher à l'écran (à préférer à l'appli Fichiers). quoi=lister : tous les fichiers "
                           "d'un type (type = photos, videos, audio, documents, archives, telechargements, tout) ou d'un dossier (dossier = début du chemin, "
                           "ex. « DCIM/Camera »), corbeille comprise (corbeille=false pour l'exclure) : nombre, taille, et la liste complète dans un fichier "
                           "JSON sur ce serveur. quoi=copier : copie le fichier « id » (de la liste ; « nom » pour le nommer) sur ce serveur et donne son "
                           "empreinte SHA-256. quoi=espace : stockage libre et total, et la taille de chaque appli si Pocketgeist a l'accès aux données "
                           "d'utilisation ; n'ouvre pas de séance : avec le réglage « Laisser l'IA lire l'espace libre sans séance » "
                           "(fichiers_espace_sans_seance), répond sans bulle (libre et total seulement) ; sinon la bulle demande l'accord. quoi=supprimer : supprime DÉFINITIVEMENT (sans corbeille) les fichiers « ids » (de la liste) et/ou « chemins » "
                           "(ex. « Download/Meta AI/x.mp4 » ; 500 au plus par appel ; jamais un dossier ni Android/) ; la galerie est mise à jour tout de "
                           "suite ; la réponse liste ce qui est supprimé avec les tailles, les échecs, et l'espace libre après. Ne supprime que ce dont "
                           "une copie vérifiée existe ailleurs, ou ce que la personne a demandé. Lister, copier et supprimer ont chacun leur réglage dans "
                           "Pocketgeist, désactivé par défaut : FICHIERS_PROTEGES = propose-le avec telephone_autoriser (reglage fichiers_lister, "
                           "fichiers_copier ou fichiers_supprimer) ; FICHIERS_ACCES = il manque l'accès à tous les fichiers.",
                           {"quoi": {"type": "string", "enum": ["lister", "copier", "espace", "supprimer"]}, "type": {"type": "string"}, "dossier": {"type": "string"},
                            "corbeille": {"type": "boolean"}, "id": {"type": "integer"}, "nom": {"type": "string"},
                            "ids": {"type": "array", "items": {"type": "integer"}}, "chemins": {"type": "array", "items": {"type": "string"}}}, ["quoi"]),
    "telephone_navigateur": (outil_navigateur, "Le navigateur intégré de Pocketgeist sur ce téléphone, en séances : chacune a ses propres connexions aux "
                             "sites (comptes), séparées des autres séances et du navigateur habituel. quoi=liste : les séances (nom, identifiant, page) ; "
                             "quoi=fond : travaille dans une session SANS prendre l'écran, à préférer : la personne garde son téléphone (une autre appli, même l'écran éteint). « faire » dit quoi : ouvrir {adresse, seance ou nouvelle}, lire, toucher {n ou texte, ou x et y d'une capture}, ecrire {n ou champ, texte, ajouter}, choisir {n ou champ, option} pour une liste, touche {nom : entree, tab, echap, effacer, bas, haut, gauche, droite}, defiler {vers : bas, haut, debut, fin}, retour, recharger, attendre {jusqu_a, secondes}, capture, fermer. Chaque action renvoie la page relue, ses éléments numérotés (les numéros changent à chaque lecture) : ne relis pas après. Une date s'écrit AAAA-MM-JJ, une heure HH:MM. quoi=montrer : affiche cette page à la personne, là où elle en est (un geste réservé à elle, puis « a_toi ») ; elle repart en arrière-plan quand la personne la quitte. quoi=ouvrir : affiche à l'écran la séance « seance » (sinon la dernière utilisée), à « adresse » si donnée ; quoi=nouvelle : une "
                             "séance vierge (aucune connexion). Dans ces deux cas, pilote-le comme une appli (telephone_ecran, telephone_appuyer…). À préférer "
                             "au navigateur du téléphone pour une tâche web qui doit rester à part (un compte précis, un essai).",
                             {"quoi": {"type": "string", "enum": ["liste", "fond", "montrer", "ouvrir", "nouvelle"]}, "seance": {"type": "string"}, "adresse": {"type": "string"},
                              "faire": {"type": "string", "enum": ["ouvrir", "lire", "toucher", "ecrire", "choisir", "touche", "defiler", "retour", "recharger", "attendre", "capture", "fermer"]},
                              "nouvelle": {"type": "boolean"}, "n": {"type": "integer"}, "texte": {"type": "string"}, "champ": {"type": "string"}, "option": {"type": "string"},
                              "x": {"type": "integer"}, "y": {"type": "integer"}, "nom": {"type": "string"}, "vers": {"type": "string"}, "jusqu_a": {"type": "string"},
                              "secondes": {"type": "integer"}, "ajouter": {"type": "boolean"}}, ["quoi"]),
    "telephone_api": (outil_api, "Appel direct à l'API locale de Pocketgeist (cas non couverts : presse-papiers, fichiers, réglages…). Doc : mcp/README.md du dépôt Pocketgeist.",
                      {"methode": {"type": "string", "enum": ["GET", "POST"]}, "chemin": {"type": "string"}, "donnees": {"type": "object"}}, ["chemin"]),
}


# Seulement pour l'assistant de l'appli (le relais le demande) : une IA reliée autrement a déjà le navigateur par le connecteur.
if os.environ.get("POCKETGEIST_CLOUD") == "1":
    OUTILS["telephone_cloud"] = (outil_cloud, "Le navigateur web du cloud de la personne (sur son serveur, avec ses comptes) : pour une tâche qui se fait sur un "
                                 "site ; son téléphone reste libre. action : ouvrir {adresse}, lire {}, cliquer {n ou texte}, ecrire {n ou champ, texte}, "
                                 "choisir {n, option}, touche {nom}, defiler {vers}, retour, onglets, attendre {jusqu_a}, capture, a_toi {texte} (un geste "
                                 "réservé à la personne), aide (la liste complète), et terminer à la fin. Chaque action renvoie déjà la page relue.",
                                 {"action": {"type": "string"}, "donnees": {"type": "object"}, "navigateur": {"type": "string", "description": "seulement si on te l'a donné"}}, ["action"])


def definitions():
    return [{"name": nom, "description": desc,
             "inputSchema": {"type": "object",
                            "properties": props if nom == "telephone_appairer" else {**PROP_TEL, **props},
                            "required": req}}
            for nom, (_, desc, props, req) in OUTILS.items()]


def executer(nom, args):
    args = dict(args or {})
    if nom != "telephone_appairer":
        args.setdefault("telephone", defaut())
    fonction = OUTILS[nom][0]
    # l'espace de stockage seul n'ouvre pas de séance : avec le réglage « fichiers_espace_sans_seance » de Pocketgeist, il
    # répond sans bulle ni halo ; sans ce réglage, Pocketgeist demande l'accord comme pour le reste (14/12/2026)
    espace_seul = (nom == "telephone_fichiers" and str(args.get("quoi") or "").strip().lower() == "espace") or \
        (nom == "telephone_api" and str(args.get("chemin") or "").split("?")[0].rstrip("/") == "/fichiers/espace")
    if nom not in ("telephone_appairer", "telephone_terminer", "telephone_cloud") and not espace_seul:
        ouvrir_seance(args["telephone"])
        web = bool(args.pop("web", False))
        if args.get("annonce") or web:
            try:
                corps = {"texte": str(args.get("annonce") or "")[:220]}
                if web:
                    corps["web"] = "true"  # la bulle proposera « Cet appareil » / « Via l'appli » après ✓
                appel_simple(args["telephone"], "POST", "/session/annonce", corps)
            except Erreur:
                pass
    os.makedirs(DOSSIER_JETONS, mode=0o700, exist_ok=True)
    # un geste à la fois par téléphone (deux téléphones peuvent être pilotés en même temps)
    if nom in ("telephone_a_toi", "telephone_autoriser", "telephone_question"):  # longue attente sans geste : pas de verrou
        return [{"type": "text", "text": fonction(args)}]
    if nom == "telephone_cloud":  # rien sur l'écran du téléphone : ni verrou ni note
        res = fonction(args)
        return [{"type": "image", "data": res["image"], "mimeType": res["mime"]}] if isinstance(res, dict) else [{"type": "text", "text": res}]
    nom_verrou = re.sub(r"[^A-Za-z0-9_.-]", "_", str(args.get("telephone") or "commun"))
    ATTENTES.clear()
    with open(f"{VERROU}-{nom_verrou}", "w") as v:
        fcntl.flock(v, fcntl.LOCK_EX)
        res = fonction(args)
    note = note_personne(args["telephone"]) if nom not in ("telephone_terminer", "telephone_appairer") else ""
    if nom not in ("telephone_terminer", "telephone_appairer"):  # l'appareil ne peut pas deviner que la tâche est finie
        note = (note + "\n" if note else "") + "Quand la tâche est finie, appelle telephone_terminer ; une question à la personne : telephone_question (la séance continue)."
    if isinstance(res, dict) and "image" in res:
        sortie = [{"type": "image", "data": res["image"], "mimeType": res.get("mime", "image/png")}]
        return sortie + ([{"type": "text", "text": note}] if note else [])
    return [{"type": "text", "text": (res + ("\n\n" + note if note else ""))}]


def envoyer(msg):
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for ligne in sys.stdin:
        if not ligne.strip():
            continue
        try:
            msg = json.loads(ligne)
        except ValueError:
            continue
        mid, methode = msg.get("id"), msg.get("method")
        if mid is None:
            continue  # notification
        if methode == "initialize":
            global CLIENT_IA
            CLIENT_IA = str(((msg.get("params") or {}).get("clientInfo") or {}).get("name", ""))[:60]
            version = (msg.get("params") or {}).get("protocolVersion", "2024-11-05")
            envoyer({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": version, "capabilities": {"tools": {}},
                "serverInfo": {"name": "telephone", "version": "1.2"},
                "instructions": ("Outils pour piloter le téléphone de la personne (Pocketgeist), en agissant sur son écran. "
                                 "Utilise-les seulement quand c'est le meilleur moyen : si un autre outil fait la même chose "
                                 "directement (agenda, contacts, fichiers, une API…), préfère-le ; si la demande ne concerne pas "
                                 "clairement le téléphone, demande d'abord. Pour chaque tâche, prends le moyen le plus efficace (le plus "
                                 "rapide et le plus sûr pour cette tâche, sans ordre imposé) : une action directe sans menus "
                                 "(raccourci : réglage, alarme, adresse web, appli), un lien profond, la fonction groupée de l'appli "
                                 "(tout sélectionner, partager, exporter), une séquence, les fichiers, ou les gestes quand c'est le seul "
                                 "moyen (case « Je ne suis pas un robot », glisser-déposer, dessin) ; ou tout autre moyen, même absent "
                                 "de cette liste, et plusieurs ensemble si c'est mieux. Si tu es bloqué, cherche "
                                 "une autre façon ; si la meilleure est désactivée, propose de l'activer (telephone_autoriser). "
                                 "Lis l'écran avant d'agir, un geste à la fois, "
                                 "remplis « annonce » ; une question pour la personne en cours de route : telephone_question (sans couper la séance) ; appelle telephone_terminer à la fin. Si un outil te signale (⚠ ou ⏸) que la "
                                 "personne a touché le téléphone ou t'a fait attendre, relis l'écran ; ce n'est pas un bug : si "
                                 "elle continue à toucher, demande-lui d'arrêter pendant que tu agis.")}})
        elif methode == "tools/list":
            envoyer({"jsonrpc": "2.0", "id": mid, "result": {"tools": definitions()}})
        elif methode == "tools/call":
            p = msg.get("params") or {}
            try:
                if p.get("name") not in OUTILS:
                    raise Erreur(f"Outil inconnu : {p.get('name')}")
                envoyer({"jsonrpc": "2.0", "id": mid, "result": {"content": executer(p["name"], p.get("arguments"))}})
            except Exception as e:  # l'erreur est renvoyée à Claude, jamais le jeton
                envoyer({"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": f"Erreur : {e}"}], "isError": True}})
        elif methode == "ping":
            envoyer({"jsonrpc": "2.0", "id": mid, "result": {}})
        else:
            envoyer({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}})
    fermer_seances()  # l'IA s'en va (fin de Claude Code ou du relais) : fin de séance


if __name__ == "__main__":
    main()
