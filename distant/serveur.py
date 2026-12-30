#!/usr/bin/env python3
"""Pocketgeist Distant : entre l'IA et le navigateur de travail. L'IA ne parle jamais à Brave directement : elle passe
ici, où s'appliquent les mêmes réglages que sur le téléphone (mots de passe, connexion, sites interdits), et où chaque
action est écrite au journal (nom de l'action et réussite, jamais le contenu des pages ni le texte tapé)."""
import base64, functools, hashlib, hmac, ipaddress, json, os, queue, re, socket, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

class Refus(Exception):
    pass


JETON = os.environ["JETON"]
JETONS = [j for j in (JETON, os.environ.get("JETON_EN_PLUS", "")) if j]   # un second jeton accepté, facultatif (27/12/2026)
DOSSIER = os.environ.get("DOSSIER", "/donnees")
REGLAGES = os.path.join(DOSSIER, "reglages.json")
JOURNAL = os.path.join(DOSSIER, "journal.jsonl")
JOURNAL_MAX = 2_000_000   # octets : au-delà, la moitié la plus ancienne s'efface
DEFAUTS = {"mdp_ia": False, "connexion_ia": False, "envoi_ia": False, "sites_interdits": []}
VOIR = os.environ.get("VOIR", "")
NOM = os.environ.get("NOM", "")  # le nom que la personne donne à cet appareil (« NAS », « VPS »…), affiché par ses applis
SUFFIXE_NOM = f" ({NOM})" if NOM else ""
ATTENTE = 230  # sous les délais de l'IA : au-delà, elle rappelle le même outil
etat = {"navigateur": None}
pw = None

# La séance, suivie par la bulle du téléphone. C'est le téléphone qui vient ici (il est souvent derrière une box ou en 4G).
cv = threading.Condition()
S = {"version": 0, "par": "", "etat": "libre", "raison": "", "ia": "", "annonces": [], "pause": None, "a_toi": "", "a_toi_zone": None, "a_toi_num": 0, "ecran": [1280, 800, 1], "reponse": None,
     "arret": 0.0, "vu": 0.0, "question": None, "num_question": 0, "reponse_question": None,
     "redemander": False,  # après ■ ou une séance finie en pause : l'accord n'est plus donné d'office par la bulle
     "reponse_ia": None}  # la réponse de l'IA à ce que la personne lui a écrit : {"num", "texte"} (18/12/2026)


def changer(**kw):
    with cv:
        if "pause" in kw or "etat" in kw:
            S["copie_ia"] = False   # la personne a pu copier autre chose
        S.update(kw)
        S["version"] += 1
        cv.notify_all()


def annoncer(texte):
    texte = (texte or "").strip()[:220]
    with cv:
        if texte and (not S["annonces"] or S["annonces"][-1] != texte):
            S["annonces"] = (S["annonces"] + [texte])[-30:]
            S["version"] += 1
            cv.notify_all()


def garde(annonce, ia):
    """Avant toute action : l'accord dans la bulle, puis pas de pause. Mêmes réponses que sur le téléphone."""
    with cv:
        if S["arret"] and time.time() - S["arret"] >= 600:
            S["arret"] = 0.0  # un vieil arrêt ne compte plus (ni ici ni plus bas)
        if S["arret"]:  # l'arrêt vaut pour l'IA qui travaillait, pas pour une séance d'après
            S["arret"] = 0.0
            raise Refus("STOPPED: la personne a arrêté le pilotage. Ne réessaie pas tout seul : parle-lui dans la conversation.")
        if S["etat"] == "libre":
            S.update(etat="demande", raison=(annonce or "").strip()[:220], ia=ia or "", annonces=[], reponse=None, pause=None,
                     messages=[])   # ce que la personne avait écrit à une IA d'avant ne va pas à celle-ci
            S["version"] += 1
            cv.notify_all()
        fin = time.time() + ATTENTE
        while S["etat"] == "demande" and time.time() < fin:
            cv.wait(1)
        if S["etat"] == "demande":
            raise Refus("PAUSE: pas encore de réponse dans la bulle. Rappelle le même outil pour attendre encore."
                        + ("" if time.time() - S["vu"] < 40 else " Le téléphone n'est pas relié pour l'instant."))
        if S["reponse"] in ("telephone", "pc"):
            ou = ("son téléphone (outils du téléphone, Pocketgeist)" if S["reponse"] == "telephone"
                  else "son PC (outils du PC, Pocketgeist Desktop)")
            S.update(reponse=None, etat="libre")
            raise Refus(f"APPAREIL: la personne veut que tu fasses cette tâche sur {ou}, pas sur le navigateur distant{SUFFIXE_NOM}. Ne réessaie pas ici.")
        if S["reponse"] == "non":
            S.update(reponse=None, etat="libre")
            raise Refus("REFUSED: la personne a refusé. Ne réessaie pas tout seul : parle-lui dans la conversation.")
        while S["pause"] and time.time() < fin:
            cv.wait(1)
        if S["pause"]:
            raise Refus("PAUSE: la personne a mis en pause. Rappelle le même outil pour attendre encore.")
        if S["arret"] or S["etat"] != "accepte":
            S["arret"] = 0.0
            raise Refus("STOPPED: la personne a arrêté le pilotage. Ne réessaie pas tout seul : parle-lui dans la conversation.")
    annoncer(annonce)


def en_pause_voulue():
    """La séance se termine pendant une pause de la personne : finir puis recommencer ne doit pas la lever."""
    return S["redemander"] or S["pause"] in ("manuelle", "a_toi")


def encore_permis():
    """Juste avant de faire une action de l'IA : elle a pu attendre son tour, et la personne appuyer sur ■ ou ⏸ entre-temps."""
    with cv:
        if S["arret"] or S["etat"] != "accepte":
            S["arret"] = 0.0
            raise Refus("STOPPED: la personne a arrêté le pilotage. Ne réessaie pas tout seul : parle-lui dans la conversation.")
        if S["pause"]:
            raise Refus("PAUSE: la personne a mis en pause. Rappelle le même outil pour attendre encore.")


def sans_contenu(action, res):
    """⏸ ou ■ pendant l'action : rien de la page ne part vers l'IA (29/12/2026). Une lecture est refusée ; un geste est dit fait,
    sans la page, pour qu'elle ne le refasse pas."""
    try:
        encore_permis()
        return res
    except Refus:
        if action in ("lire", "capture", "onglets", "telechargements"):
            raise
        return {"fait": True, "suite": "PAUSE: l'action est faite, ne la refais pas. La personne a mis en pause : la page ne t'est pas montrée. "
                                       "Relis-la (lire) quand elle aura repris."}


def noms_du_geste(texte, nom=None):
    """Ce que la personne doit toucher : « element » donné (plusieurs noms séparés par |), sinon ce que la consigne cite
    entre guillemets (« Appuie sur « Se connecter » »)."""
    noms = str(nom).split("|") if nom else re.findall(r"[«“\"]\s*([^«»“”\"]{2,80}?)\s*[»”\"]", texte or "")
    return [" ".join(n.lower().split()) for n in noms if n.strip()][:6]


# Un champ de mot de passe, même quand le site l'affiche en clair (« voir le mot de passe » change son type) ; marqué dès qu'il
# a été vu en mot de passe. « aPasse » : la zone en contient un.
PASSE = r"""const passe = e => { if (!e || e.tagName !== 'INPUT') return false; if (e.type === 'password') { e.setAttribute('data-pg-mdp', ''); return true }
  return e.hasAttribute('data-pg-mdp') || ['text', 'tel'].includes(e.type) && (/(current|new)-password/i.test(e.getAttribute('autocomplete') || '')
    || /passw|passwd|pwd|mot.?de.?passe|contrase/i.test((e.name || '') + ' ' + (e.id || ''))); };
  const aPasse = z => [...z.querySelectorAll('input')].some(passe);
  // un mot de passe qui a son propre bouton de connexion (menu « Log in » d'un site) ne concerne pas les autres boutons de la
  // page (30/12/2026 : « CONTINUE » d'un enregistrement de vol était refusé). Au moindre doute, le bouton reste protégé.
  const MOT_CO = /connect|connexion|identifi|log ?-?in|sign ?-?in|log ?on|iniciar|acceder|entrar|ingresar|anmelden|einloggen|accedi|giri[sş]/i;
  const PAS_CO = /oubli|forgot|olvid|affich|show|mostrar|voir|annul|cancel|ferm|close|cr[ée]er|create|sign ?-?up|register|inscri|regist|google|apple|facebook/i;
  const dit = (b) => String(b.innerText || b.value || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  const aSonBouton = (p, b) => { for (let z = p.parentElement; z; z = z.parentElement) {
      if (z.contains(b)) return false;
      if ([...z.querySelectorAll('button,input[type=submit],[role=button]')].some((x) => { const t = dit(x), r = x.getBoundingClientRect(); return t && r.width > 1 && !PAS_CO.test(t) && (MOT_CO.test(t) || x.type === 'submit' && !!x.form && x.form === p.form) })) return true }
    return false };
  const connecte = (z, b) => [...z.querySelectorAll('input')].some((p) => passe(p) && (MOT_CO.test(dit(b)) || !aSonBouton(p, b)));"""

TROUVER = """(noms) => {
  const vus = [...document.querySelectorAll('a[href],button,input,textarea,select,[role=button],[role=link],[role=textbox],[onclick],label')].filter(e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width && r.height && r.bottom > 0 && r.top < innerHeight && s.visibility !== 'hidden' && e.type !== 'hidden' });
  const nom = e => ((e.type !== 'password' && e.tagName !== 'SELECT' && (e.innerText || (e.type === 'submit' || e.type === 'button') && e.value))
    || e.getAttribute('aria-label') || e.placeholder || e.title || '').toLowerCase().split(/\\s+/).join(' ').trim();
  for (const n of noms) { const e = vus.find(e => nom(e) === n); if (e) return e }
  for (const n of noms) { const e = vus.find(e => nom(e).includes(n) && nom(e).length <= n.length * 2 + 4); if (e) return e }
  return null }"""


def mesurer_ecran(c, p):
    """L'échelle de l'écran (1 : ordinateur ; 1,6 : session au format téléphone), et sa taille en points pour qui montre
    cet écran ailleurs. [c] : une liaison CDP vers la page [p] ; la fenêtre du navigateur remplit l'écran."""
    m = c.send("Page.getLayoutMetrics")
    css = m["cssLayoutViewport"]["clientWidth"]
    echelle = round(m["layoutViewport"]["clientWidth"] / css, 2) if css else 1
    f = c.send("Browser.getWindowForTarget")["bounds"]
    if f.get("windowState") == "maximized":
        e = [round(f["width"] * echelle), round(f["height"] * echelle), echelle]
        if e != S["ecran"]:
            changer(ecran=e)
    return f, echelle


def zone_du_geste(noms):
    """Où est cet élément sur l'écran du navigateur (gauche, haut, droite, bas) ; None s'il ne se voit pas. Ne change pas
    d'onglet : la personne est peut-être allée ailleurs."""
    p = etat.get("page")
    if not noms or p is None or p.is_closed() or p.evaluate("document.visibilityState") != "visible":
        return None
    for cadre in p.frames[:12]:
        try:
            e = cadre.evaluate_handle(TROUVER, noms).as_element()
            r = e.bounding_box() if e else None  # dans la page entière, même pour un cadre intégré
        except Exception:  # cadre rechargé ou d'un autre site : on passe au suivant
            continue
        if r:
            # la fenêtre d'après le navigateur, jamais d'après la page : Brave donne aux pages de fausses tailles (anti-pistage)
            c = p.context.new_cdp_session(p)
            f, k = mesurer_ecran(c, p)
            c.detach()
            large, haute = p.evaluate("[innerWidth, innerHeight]")
            x = max(0, f.get("left", 0)) + (f["width"] - large) / 2
            y = f.get("top", 0) + f["height"] - haute   # la page touche le bas de la fenêtre
            return [round(v * k) for v in (x + r["x"], y + r["y"], x + r["x"] + r["width"], y + r["y"] + r["height"])]
    return None


def suivre_zone(noms):
    """La bulle du téléphone ne reste pas devant l'élément à toucher : elle a besoin de savoir où il est."""
    sortie = queue.Queue()
    travaux.put(("vue/element", {"noms": noms}, sortie, time.time() + 3))
    try:
        ok, zone = sortie.get(timeout=4)
    except queue.Empty:
        return
    zone = zone if ok else None
    if S["pause"] == "a_toi" and S["a_toi_zone"] != zone:
        changer(a_toi_zone=zone)


def a_toi(texte, nom=None):
    texte = (texte or "").strip()[:300]
    if not (S["pause"] == "a_toi" and S["a_toi"] == texte):   # sinon l'IA rappelle seulement pour attendre encore
        changer(pause="a_toi", a_toi=texte, a_toi_zone=None, a_toi_num=S["a_toi_num"] + 1)
    noms, fin = noms_du_geste(texte, nom), time.time() + ATTENTE
    while S["pause"] == "a_toi" and time.time() < fin:
        if noms:
            suivre_zone(noms)
        with cv:
            if S["pause"] == "a_toi":
                cv.wait(1.5)
    with cv:
        if S["pause"] == "a_toi":
            return {"reponse": "PAUSE: pas encore de ▶. Rappelle le même outil pour attendre encore."}
        if S["arret"] or S["etat"] != "accepte":   # ■ n'est pas « j'ai fini » (27/12/2026)
            S["arret"] = 0.0
            raise Refus("STOPPED: la personne a arrêté le pilotage. Ne réessaie pas tout seul : parle-lui dans la conversation.")
    return {"reponse": "La personne a appuyé sur ▶. Regarde la page : si ce n'est pas fait, redemande-le ; sinon continue."}


def question(texte, choix, retirer=False):
    """L'IA pose une question pendant la séance (16/11/2026) : la séance attend, la bulle de l'appareil qui suit le dit et ouvre
    la discussion ; la réponse revient ici. Rappeler avec la même question attend encore ; retirer=True l'efface (réponse
    donnée dans la conversation)."""
    texte = (texte or "").strip()[:600]
    with cv:
        if retirer:
            if S["pause"] == "question":
                S.update(pause=None, question=None); S["version"] += 1; cv.notify_all()
            return {"reponse": "Question retirée de la bulle."}
        if not texte:
            raise Refus("Question vide.")
        if S["pause"] not in (None, "question"):   # la poser puis la retirer levait la pause de la personne (29/12/2026)
            raise Refus("PAUSE: la personne a mis en pause. Rappelle le même outil pour attendre encore.")
        q = S["question"]
        if not (S["pause"] == "question" and q and q["texte"] == texte):
            S["num_question"] += 1
            if isinstance(choix, str):
                choix = choix.split("|")
            choix = [str(c).strip()[:80] for c in (choix or []) if str(c).strip()][:6]
            S.update(pause="question", reponse_question=None, copie_ia=False,
                     question={"num": S["num_question"], "texte": texte, "choix": list(dict.fromkeys(choix))})
            S["version"] += 1; cv.notify_all()
        fin = time.time() + ATTENTE
        while S["pause"] == "question" and time.time() < fin:
            cv.wait(1)
        if S["pause"] == "question":
            return {"reponse": "PAUSE: pas encore de réponse. Rappelle le même outil avec la même question pour attendre encore "
                               "(ou retirer=true si la personne t'a répondu dans la conversation)."}
        if S["arret"] or S["etat"] != "accepte":
            S["arret"] = 0.0   # l'IA vient de l'apprendre : la prochaine demande de la personne repart normalement
            raise Refus("STOPPED: la personne a arrêté le pilotage. Ne réessaie pas tout seul : parle-lui dans la conversation.")
        r, S["reponse_question"] = S["reponse_question"], None
    return {"reponse": "Réponse de la personne : " + (r or "(vide)") + "\nContinue la tâche avec cette réponse."}


def apercu_telephone(d):
    """La page à la taille d'un téléphone, dans un navigateur caché : rien ne s'affiche sur l'écran que la personne regarde
    (avant, une page « aperçu téléphone » ouverte dans Brave donnait une vue étroite et grise sur tous ses appareils, 18/11/2026).
    Sans les comptes de Brave : pour voir l'allure d'une page, pas pour agir dessus."""
    adresse = str(d.get("adresse") or "").strip()
    if not adresse:
        raise Refus("Donne « adresse » : la page à voir à la taille d'un téléphone.")
    site_permis(adresse)
    appareil = dict(pw.devices.get(str(d.get("appareil") or "Pixel 7"), pw.devices["Pixel 7"]))
    nav = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
    try:
        ctx = nav.new_context(**appareil)
        p = ctx.new_page()
        p.goto(adresse, wait_until="domcontentloaded", timeout=30000)
        p.wait_for_timeout(int(min(float(d.get("attendre") or 1.5), 10) * 1000))
        site_permis(p.url)   # la page a pu renvoyer ailleurs
        r = p.evaluate(LIRE, "")
        image = p.screenshot(type="jpeg", quality=70, full_page=bool(d.get("toute_la_page")), timeout=15000)
        return {"titre": r.get("titre"), "adresse": r.get("adresse"), "texte": (r.get("texte") or "")[:6000],
                "elements": [{k: e[k] for k in ("balise", "texte") if k in e} for e in r.get("elements", [])][:200],
                "taille": appareil.get("viewport"), "jpeg": base64.b64encode(image).decode()}
    finally:
        nav.close()


def fin_seance():
    """La séance se termine : les onglets ouverts pendant la séance se ferment (ceux d'avant et ceux que l'IA a gardés restent)."""
    S["fin_a"] = time.time()
    travaux.put(("vue/ranger_onglets", {}, queue.Queue(), time.time() + 60))


def repondre_bulle(quoi, par="", texte=None):
    # la demande arrive sur plusieurs appareils : seule la première réponse compte (un ✕ tardif ailleurs ne coupe rien)
    if quoi in ("oui", "non", "telephone", "pc") and S["etat"] != "demande":
        return
    if quoi == "oui":
        S["debut_a"] = time.time()
        tient = bool(S.get("main_personne")) and time.time() - S.get("main_vue", 0) < 60   # la personne se sert du navigateur : l'IA attend
        changer(etat="accepte", reponse="oui", par=par, redemander=False,  # la séance appartient à l'appareil qui a accepté
                pause="manuelle" if tient else None, pause_main=tient)
    elif quoi == "non":
        changer(etat="libre", reponse="non", raison="")
    elif quoi in ("telephone", "pc"):
        changer(etat="libre", reponse=quoi, raison="")
    elif quoi == "pause":
        changer(pause="manuelle", pause_main=False)   # sa pause à elle : rendre la main ne l'enlève pas
    elif quoi == "reprendre":
        if S["pause"] != "question":  # une question attend sa réponse, pas un ▶
            changer(pause=None, a_toi="", pause_main=False)
    elif quoi == "reponse_question":
        if S["pause"] == "question":
            changer(pause=None, question=None, reponse_question=str(texte or "").strip()[:2000])
    elif quoi == "message":  # la personne écrit à l'IA depuis sa bulle (26/11/2026) : remis avec la réponse de son prochain outil
        t = str(texte or "").strip()[:2000]
        if t and S["etat"] == "accepte":
            with cv:
                S.setdefault("messages", []).append(t)
    elif quoi == "arret":
        changer(etat="libre", redemander=True, pause=None, a_toi="", arret=time.time(), annonces=[], question=None, messages=[])
        fin_seance()


def main_personne(depuis):
    """La personne a pris (ou rendu : None) la main sur la page de Mon cloud : l'IA est en pause tant qu'elle l'a, sans rien voir
    de ce qu'elle tape (29/12/2026). Répété par Mon cloud : une même prise ne remet pas en pause après un ▶."""
    with cv:
        avant, S["main_personne"], S["main_vue"] = S.get("main_personne"), depuis, time.time()
        if depuis and depuis != avant:
            S["copie_ia"] = False
            if S["etat"] == "accepte" and not S["pause"]:
                S.update(pause="manuelle", pause_main=True)
        elif not depuis and S.get("pause_main"):
            if S["pause"] == "manuelle":
                S["pause"] = None
            S["pause_main"] = False
        else:
            return
        S["version"] += 1
        cv.notify_all()


def suivre(depuis):
    with cv:
        S["vu"] = time.time()
        fin = time.time() + 25
        while S["version"] == depuis and time.time() < fin:  # après un redémarrage du serveur, la version repart de 0 : on répond tout de suite
            cv.wait(1)
        S["vu"] = time.time()
        return {k: S[k] for k in ("version", "etat", "par", "raison", "ia", "annonces", "pause", "a_toi", "a_toi_zone", "a_toi_num", "ecran", "question", "reponse_ia", "redemander")} | {"voir": VOIR, "nom": NOM}


# Playwright ne supporte qu'un fil : toutes les actions passent par celui-ci
travaux = queue.Queue()


def ouvrier():
    global pw
    pw = sync_playwright().start()
    while True:
        action, d, sortie, limite = travaux.get()
        if time.time() > limite:  # l'appelant a déjà reçu « délai dépassé » : on ne la fait pas en retard
            sortie.put((False, Refus("Délai dépassé : action abandonnée.")))
            continue
        if d.pop("_seance", False):
            try:
                encore_permis()
            except Refus as e:
                sortie.put((False, e))
                continue
            d["_arretable"] = True
        if action == "apercu_telephone":
            try:
                sortie.put((True, apercu_telephone(d)))
            except Exception as e:
                sortie.put((False, e))
            continue
        try:
            if action == "vue/agrandir":  # la fenêtre de Brave remplit toujours l'écran fixe du NAS
                try:
                    q = page()
                    c = q.context.new_cdp_session(q)
                    w = c.send("Browser.getWindowForTarget")
                    if w["bounds"].get("windowState") != "maximized":
                        c.send("Browser.setWindowBounds", {"windowId": w["windowId"], "bounds": {"windowState": "maximized"}})
                    mesurer_ecran(c, q)
                    c.detach()
                except Exception:
                    pass
                sortie.put((True, {"ok": True}))
                continue
            if action == "vue/ranger_onglets":
                avant, garder = etat.pop("onglets_avant", None), etat.pop("garder", set())
                if avant is not None and etat.get("navigateur") is not None:
                    ouverts = [x for x in etat["navigateur"].contexts[0].pages if not x.is_closed()]
                    fermer = [x for x in ouverts if x not in avant and x not in garder]
                    if fermer and len(fermer) == len(ouverts):
                        fermer = fermer[1:]  # jamais tout : Brave garderait une fenêtre vide
                    for x in fermer:
                        try:
                            x.close()
                        except Exception:
                            pass
                    etat["page"] = None
                    noter("onglets_fermes", True, str(len(fermer)))
                sortie.put((True, {"ok": True}))
                continue
            if action == "vue/defiler":
                # l'onglet que je regarde (celui qui est devant), pas forcément celui de l'IA ; sans le changer
                page()  # (reconnexion au navigateur si besoin)
                vus = [x for x in etat["navigateur"].contexts[0].pages if not x.is_closed()]
                q = next((x for x in vus if x.evaluate("document.visibilityState") == "visible"), None) or page()
                q.mouse.move(float(d.get("x", 200)), float(d.get("y", 300)))
                q.mouse.wheel(float(d.get("dx", 0)), float(d.get("dy", 0)))
                sortie.put((True, {"ok": True}))
                continue
            if action == "vue/element":
                sortie.put((True, zone_du_geste(d["noms"])))
                continue
            sortie.put((True, faire(action, d)))
        except Exception as e:
            sortie.put((False, e))

# repère ce qui se touche sur la page, et le numérote : l'IA agit par numéro, pas par coordonnées
LIRE = """(pref) => {
  const vus = [];
  document.querySelectorAll('[data-pg]').forEach(e => e.removeAttribute('data-pg'));
  const sel = 'a[href],button,input,textarea,select,[role=button],[role=link],[role=textbox],[contenteditable=true],[onclick]';
  let n = 0;
  for (const e of document.querySelectorAll(sel)) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || !r.height || s.visibility === 'hidden' || s.display === 'none') continue;
    if (e.type === 'hidden') continue;
    n++; const id = pref ? pref + '.' + n : String(n); e.setAttribute('data-pg', id);
    vus.push({n: id, balise: e.tagName.toLowerCase(), type: e.type || null,
      texte: (e.innerText || !passe(e) && e.value || e.getAttribute('aria-label') || e.placeholder || e.title || e.name || '').trim().slice(0, 80)});
    if (n >= 200) break;
  }
  return {titre: document.title, adresse: location.href, texte: (document.body.innerText || '').slice(0, 6000), elements: vus,
          mot_de_passe: aPasse(document)};
}""".replace("{", "{ " + PASSE, 1)


derniers_reglages = None


def reglages():
    """Les réglages de la personne. Le fichier illisible ou abîmé ne rend jamais les sites interdits permis : les derniers
    bons servent encore, sinon l'IA attend (28/12/2026)."""
    global derniers_reglages
    try:
        with open(REGLAGES, encoding="utf-8") as f:
            derniers_reglages = {**DEFAUTS, **json.load(f)}
    except FileNotFoundError:
        return dict(DEFAUTS)
    except (OSError, ValueError, TypeError):
        if derniers_reglages is None:
            raise Refus("REGLAGES: les réglages de ce navigateur sont illisibles : la personne doit les vérifier (reglages.json).")
    return dict(derniers_reglages)


verrou_journal = threading.Lock()


def noter(action, ok, erreur=None):
    with verrou_journal:
        with open(JOURNAL, "a") as f:
            f.write(json.dumps({"t": int(time.time()), "action": action, "ok": ok, "erreur": erreur}) + "\n")
            taille = f.tell()
        if taille > JOURNAL_MAX:
            with open(JOURNAL, "rb") as f:
                f.seek(taille // 2)
                f.readline()   # jamais une ligne coupée
                fin = f.read()
            with open(JOURNAL + ".tmp", "wb") as f:
                f.write(fin)
            os.replace(JOURNAL + ".tmp", JOURNAL)


def page():
    b = etat["navigateur"]
    if b is None or not b.is_connected():
        b = etat["navigateur"] = pw.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=10000)
    c = b.contexts[0]
    # l'onglet où l'IA travaille (gardé), sinon le dernier ; toujours mis devant : la personne voit ce que fait l'IA
    # (15/11/2026 : l'IA travaillait dans un onglet caché derrière un autre, « rien ne bouge »)
    p = etat.get("page")
    if p is None or p.is_closed() or p.context is not c:
        ouvertes = [x for x in c.pages if not x.is_closed()]  # un onglet fermé à la main ne doit pas bloquer la suite
        p = ouvertes[-1] if ouvertes else c.new_page()
        etat["page"] = p
    try:
        p.bring_to_front()
    except Exception:
        pass
    return p


NOMS_DU_KIT = re.compile(r"(navigateur|telephone|distant|distant-navigateur)(-\d{1,2})?|ecran-telephone|moncloud")


def adresses_ip(hote):
    try:
        return {i[4][0].split("%")[0] for i in socket.getaddrinfo(hote, None)}
    except (OSError, UnicodeError):
        return set()


@functools.lru_cache(maxsize=2)
def adresses_du_kit(_minute):
    """Les adresses des programmes du kit dans leur réseau : l'écran du navigateur (port 3000) et celui du téléphone
    (port 8000) n'y demandent aucun jeton. Relues chaque minute."""
    return set().union(*(adresses_ip(n) for n in (socket.gethostname(), "navigateur", "telephone", "ecran-telephone", "moncloud")))


def hote_interne(hote):
    """L'adresse vise ce serveur lui-même (outils de débogage du navigateur, écran, serveur de Pocketgeist), un programme
    du kit ou les métadonnées du nuage : jamais pour l'IA (01/12/2026, 28/12/2026). Le réseau local reste permis."""
    hote = hote.rstrip(".")
    if not hote:
        return False
    if hote in ("localhost", "localhost.localdomain", "ip6-localhost", "metadata.google.internal") or hote.endswith(".localhost") or NOMS_DU_KIT.fullmatch(hote):
        return True
    ips = adresses_ip(hote)
    for ip in ips:
        a = ipaddress.ip_address(ip)
        a = getattr(a, "ipv4_mapped", None) or a
        if a.is_loopback or a.is_unspecified or a.is_link_local:
            return True
    return bool(ips & adresses_du_kit(int(time.time() // 60)))


@functools.lru_cache(maxsize=500)
def _interne_vu(hote, _minute):
    return hote_interne(hote)


def cadres_permis(p):
    """Un écran du serveur affiché dans un cadre de la page : ni vu (capture), ni touché, ni tapé (28/12/2026)."""
    for f in p.frames[1:]:
        if _interne_vu((urlparse(f.url).hostname or "").lower().rstrip("."), int(time.time() // 60)):
            raise Refus("SITE_PROTEGE: cette page montre un écran du serveur du navigateur lui-même : jamais pour l'IA.")


def site_permis(adresse):
    hote = (urlparse(adresse).hostname or "").lower().rstrip(".")
    if hote_interne(hote):
        raise Refus("SITE_PROTEGE: cette adresse vise le serveur du navigateur lui-même (ou ses métadonnées) : jamais pour l'IA.")
    for s in reglages()["sites_interdits"]:
        s = s.lower().strip()
        if s and (hote == s or hote.endswith("." + s)):
            raise Refus(f"SITE_PROTEGE: {hote} est interdit à l'IA. Propose de l'autoriser, ou demande à la personne de le faire.")


def adresse_permise(adresse):
    """Une adresse que l'IA veut ouvrir : une page web permise, jamais file:// (fichiers du serveur) ni chrome://."""
    if urlparse(adresse).scheme not in ("http", "https"):
        raise Refus("SITE_PROTEGE: seules les adresses http:// et https:// s'ouvrent.")
    site_permis(adresse)


def lire(p):
    """La page et ses cadres intégrés (iframes) : chaque élément a un numéro, « 2.15 » pour le 15e du cadre 2."""
    site_permis(p.url)   # un clic ou une redirection a pu mener à un site interdit
    r = p.evaluate(LIRE, "")
    for i, f in enumerate(p.frames):
        if i == 0 or f.is_detached():
            continue
        try:
            site_permis(f.url)
            c = f.evaluate(LIRE, str(i))
        except Exception:
            continue
        if c.get("elements") or (c.get("texte") or "").strip():
            r["elements"] += c["elements"]
            r["texte"] += f"\n\n[cadre {i} : {(c.get('adresse') or '')[:80]}]\n" + (c.get("texte") or "")[:2000]
            r["mot_de_passe"] = r["mot_de_passe"] or c.get("mot_de_passe")
    r["onglets"] = len(p.context.pages)
    return r


def element(p, n):
    s = str(n)
    if "." in s:  # dans un cadre intégré
        i = int(s.split(".", 1)[0])
        if i >= len(p.frames):
            raise Refus("Ce cadre n'existe plus : relis la page (action lire).")
        site_permis(p.frames[i].url)
        e = p.frames[i].locator(f'[data-pg="{s}"]')
        if e.count() == 0:
            raise Refus("Cet élément n'existe plus : relis la page (action lire).")
        return e.first
    return element_principal(p, n)


def par_texte(p, d):
    """« n » donné, ou sinon « texte » : l'élément dont le texte (ou l'étiquette) est ce texte, sinon celui qui le contient.
    L'IA n'a plus à relire la page pour trouver un numéro (17/11/2026 : cliquer {"texte": …} échouait)."""
    if d.get("n") not in (None, ""):
        return d["n"]
    t = str(d.get("texte_bouton") or d.get("texte") or "").strip().lower()
    if not t:
        raise Refus("Donne « n » (le numéro de l'élément, voir lire) ou « texte » (le texte du bouton ou du lien).")
    els = lire(p).get("elements") or []
    t = " ".join(t.split())

    def txt(e):
        return " ".join(str(e.get("texte") or "").lower().split())
    exacts = [e for e in els if txt(e) == t]
    contient = [e for e in els if t in txt(e)]
    choix = exacts or contient
    if not choix:
        raise Refus(f"Aucun élément avec le texte « {t[:60]} » : relis la page (lire) ou donne son numéro.")
    return choix[0]["n"]


def element_principal(p, n):
    e = p.locator(f'[data-pg="{int(n)}"]')
    if e.count() == 0:
        raise Refus("Cet élément n'existe plus : relis la page (action lire).")
    return e.first


# Envoyer, payer, supprimer, publier (01/12/2026) : une page peut contenir des consignes cachées qui détournent l'IA ;
# ces boutons-là sont réservés à la personne (À toi), sauf réglage envoi_ia. Mêmes mots que sur le téléphone et le PC ;
# le libellé peut continuer après le verbe (« Payer 12,00 € », « Envoyer le message »).
MOTS_SENSIBLES = re.compile(r"^(envoyer|send|enviar|répondre et envoyer|confirmer et payer|payer|pay|pagar|paiement|payment|pago|"
    r"payer maintenant|pay now|pagar ahora|acheter|buy|buy now|comprar|acheter maintenant|commander|order now|place order|place your order|"
    r"passer (la )?commande|(confirmer|valider) (la )?commande|(confirmer|valider) (le )?(paiement|virement)|"
    r"confirm (order|payment|purchase|and pay|transfer)|confirmar (pedido|pago|compra|y pagar|transferencia)|réaliser la commande|virement|faire un virement|transf[eé]rer|transfer|transferir|envoyer l'argent|"
    r"send money|enviar dinero|supprimer|delete|eliminar|borrar|effacer|supprimer définitivement|delete forever|delete permanently|"
    r"eliminar (definitivamente|para siempre)|vider la corbeille|empty trash|vaciar papelera|publier|publish|post|publicar|tweet|"
    r"poster|partager maintenant|share now|compartir ahora|s'abonner|subscribe|suscribirse|souscrire)( .*)?$", re.I)  # « Payer 12,00 € » aussi


def libelle_sensible(texte):
    return bool(texte) and bool(MOTS_SENSIBLES.match(str(texte).strip().rstrip(".…! ").strip()))


BOUTON = "button,a,input,summary,label,[role=button],[role=menuitem],[onclick]"


def sensible(e):
    """Le libellé du bouton (texte, aria-label, valeur, titre) envoie, paie, supprime ou publie. L'icône ou le texte posé dans
    un bouton compte comme ce bouton (27/12/2026 : cliquer sur l'icône d'un bouton Payer passait à côté)."""
    try:
        t = e.evaluate("""(x, sel) => { const l = [x, x.closest && x.closest(sel)].filter(Boolean);
          return l.flatMap(y => [y.innerText, y.getAttribute('aria-label'), y.value, y.title]).filter(Boolean).map(s => String(s).trim()) }""", BOUTON)
    except Exception:
        return False
    return any(libelle_sensible(x) for x in t)


def connexion(e):
    """Un bouton qui valide un formulaire avec un mot de passe : se connecter à un compte."""
    return e.evaluate("(x, sel) => { " + PASSE + """ const b = (x.closest && x.closest(sel)) || x; const f = b.closest('form') || b.ownerDocument;
      return connecte(f, b) && (b.type === 'submit' || b.tagName === 'BUTTON' || b.getAttribute('role') === 'button'); }""", BOUTON)


def verifier_bouton(e, r):
    """Avant tout clic de l'IA, quelle que soit l'action qui clique (cliquer, cliquer_ici, telecharger, touche)."""
    if e is None:
        return
    if not r["envoi_ia"] and sensible(e):
        raise Refus("ENVOI_PROTEGE: ce bouton envoie, paie, supprime ou publie quelque chose : c'est réservé à la personne "
                    "(À toi, en lui disant sur quoi appuyer). N'essaie pas un autre chemin pour le même envoi.")
    if not r["connexion_ia"] and connexion(e):
        raise Refus("CONNEXION_PROTEGEE: se connecter à un compte est réservé à la personne (À toi).")


def element_sous(p, x, y):
    """L'élément sous un point de la page, en descendant dans les cadres intégrés (un paiement est souvent dans un cadre)."""
    cadre = p
    for _ in range(5):
        e = cadre.evaluate_handle("([x, y]) => { let e = document.elementFromPoint(x, y); while (e && e.shadowRoot) { const f = e.shadowRoot.elementFromPoint(x, y); if (!f || f === e) break; e = f } return e }", [x, y]).as_element()
        dedans = e.content_frame() if e is not None and e.evaluate("e => e.tagName === 'IFRAME' || e.tagName === 'FRAME'") else None
        if dedans is None:
            return e
        r = e.evaluate("e => { const r = e.getBoundingClientRect(); return [r.left + e.clientLeft, r.top + e.clientTop] }")
        x, y, cadre = x - r[0], y - r[1], dedans
    return e


def element_actif(p):
    """L'élément qui a le clavier, en descendant dans les cadres intégrés."""
    cadre, e = p, None
    for _ in range(5):
        e = cadre.evaluate_handle("() => { let e = document.activeElement; while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement; return e }").as_element()
        dedans = e.content_frame() if e is not None and e.evaluate("e => e.tagName === 'IFRAME' || e.tagName === 'FRAME'") else None
        if dedans is None:
            return e
        cadre = dedans
    return e


TOUCHES_NEUTRES = r"Enter|Return|Tab|Escape|Page(Up|Down)|Arrow\w+|Home|End|Backspace|Delete|F\d{1,2}"   # n'écrivent rien


def mot_de_passe(e):
    return e is not None and bool(e.evaluate("e => { " + PASSE + " return passe((e.tagName === 'LABEL' && e.control) || e) }"))


def verifier_entree(p, r, espace=False):
    """Entrée (touche, ou retour à la ligne tapé) : elle vaut un clic sur le bouton qui a le focus, valide un formulaire, ou
    envoie un message. Permise dans un champ de recherche, et partout où rien ne s'envoie."""
    e = element_actif(p)
    if e is None:
        return
    champ = e.evaluate("e => { " + PASSE + """ const t = (e.type || '').toLowerCase(), ed = e.isContentEditable || e.tagName === 'TEXTAREA' || e.getAttribute('role') === 'textbox';
      const saisie = ed || (e.tagName === 'INPUT' && !['button', 'submit', 'reset', 'image', 'checkbox', 'radio'].includes(t));
      const ind = [t, e.getAttribute('role'), e.name, e.id, e.placeholder, e.getAttribute('aria-label'), e.form && e.form.getAttribute('role'), e.form && e.form.action].join(' ');
      return {saisie, passe: !!(e.form || e.tagName === 'INPUT') && connecte(e.form || e.ownerDocument, e), recherche: /search|recherch|busc|combobox|\\bq\\b/i.test(ind)} }""")
    if not champ["saisie"]:
        return verifier_bouton(e, r)   # un bouton a le focus : Entrée ou Espace vaut un clic
    if espace:
        return
    if champ["passe"] and not r["connexion_ia"]:
        raise Refus("CONNEXION_PROTEGEE: valider une page de connexion est réservé à la personne (À toi).")
    if champ["recherche"] or r["envoi_ia"]:
        return
    # le bouton du formulaire ; sans formulaire, un bouton « Envoyer » visible dans la page
    libelles = e.evaluate("""e => { const zone = e.form || e.ownerDocument;
      return [...zone.querySelectorAll('button,input[type=submit],input[type=image],[role=button]')].filter(b => { const r = b.getBoundingClientRect(); return r.width && r.height }).slice(0, 400)
        .flatMap(b => [b.innerText, b.getAttribute('aria-label'), b.value, b.title]).filter(Boolean).map(s => String(s).trim()) }""")
    if any(libelle_sensible(x) for x in libelles):
        raise Refus("ENVOI_PROTEGE: Entrée enverrait ce message ou validerait ce formulaire : c'est réservé à la personne "
                    "(À toi, en lui disant sur quoi appuyer). Pour aller à la ligne dans un message : Shift+Enter.")


def decrire(action, d, p):
    """Ce que fait l'IA, en une phrase, quand elle ne le dit pas elle-même (la bulle doit toujours montrer ce qui se passe)."""
    try:
        if action == "ouvrir":
            return "Ouvre " + (urlparse(str(d.get("adresse", ""))).hostname or str(d.get("adresse", ""))[:60])
        if action in ("cliquer", "ecrire"):
            t = ""
            try:
                e = element(p, d.get("n"))
                t = (e.inner_text(timeout=1000) or e.get_attribute("aria-label") or e.get_attribute("placeholder") or "").strip()[:50]
            except Exception:
                pass
            if action == "cliquer":
                return f"Clique sur « {t} »" if t else "Clique dans la page"
            return f"Écrit dans « {t} »" if t else "Écrit dans un champ"
        return {"lire": "Lit la page", "retour": "Revient à la page précédente", "capture": "Regarde la page",
                "defiler": "Fait défiler la page", "touche": f"Appuie sur {d.get('nom', '')}".strip(),
                "cliquer_ici": "Clique dans la page", "taper": "Tape au clavier", "choisir": f"Choisit « {str(d.get('option', ''))[:40]} »",
                "onglets": "Regarde les onglets", "onglet": "Change d'onglet", "nouvel_onglet": "Ouvre un nouvel onglet",
                "fermer_onglet": "Ferme un onglet", "telecharger": "Télécharge un fichier",
                "telechargements": "Regarde les fichiers téléchargés"}.get(action, "")
    except Exception:
        return ""


def verifier_presse_papiers(nom, actif_secret):
    """Coller ce que la personne a copié (un mot de passe, un code…) reviendrait à le lire à l'écran (29/12/2026). L'IA colle
    seulement ce qu'elle vient de copier elle-même ; dans un champ de mot de passe (droit déjà vérifié), rien ne se lit."""
    *avec, touche = nom.split("+")
    colle = touche.lower() == "v" and ({"Control", "Meta"} & set(avec)) or touche == "Insert" and "Shift" in avec
    if colle and not S.get("copie_ia") and not actif_secret:
        raise Refus("PRESSE_PAPIERS: le presse-papiers contient peut-être ce que la personne a copié (un mot de passe, un code…) : tu ne "
                    "le colles pas. Pour écrire un texte : ecrire ou taper. Pour copier puis coller, copie d'abord toi-même "
                    "(Control+c). Si c'est ce qu'elle a copié qu'il faut coller, demande-lui de le faire (À toi).")


def faire(action, d):
    p = page()
    if etat.get("onglets_avant") is None:  # premier geste de la séance : les onglets d'avant resteront à la fin
        etat["onglets_avant"] = {x for x in p.context.pages if not x.is_closed()}
    if d.pop("_ia", False) and not d.get("annonce"):  # seulement les actions de l'IA (pas celles de ma vue)
        t = decrire(action, d, p)
        if t:
            annoncer(t)
    if action not in ("ouvrir", "nouvel_onglet", "onglets", "onglet", "fermer_onglet", "retour"):   # partir d'un site interdit reste possible
        site_permis(p.url)
    if action in ("capture", "cliquer_ici", "taper", "touche"):
        cadres_permis(p)
    arretable = d.pop("_arretable", False)
    r = reglages()
    if action == "ouvrir":
        adresse_permise(str(d["adresse"]))
        p.goto(str(d["adresse"]), wait_until="domcontentloaded", timeout=30000)
        return lire(p)
    if action == "lire":
        return lire(p)
    if action == "cliquer":
        e = element(p, par_texte(p, d))
        verifier_bouton(e, r)
        e.click(timeout=10000)
        p.wait_for_load_state("domcontentloaded", timeout=15000)
        return lire(p)
    if action == "ecrire":
        e = element(p, par_texte(p, {"n": d.get("n"), "texte": d.get("champ") or ""}) if d.get("n") in (None, "") else d["n"])
        if mot_de_passe(e) and not r["mdp_ia"]:
            raise Refus("MOT_DE_PASSE: taper un mot de passe est réservé à la personne (À toi).")
        e.fill(str(d.get("texte", "")), timeout=10000)
        return lire(p)
    if action == "retour":
        p.go_back(wait_until="domcontentloaded", timeout=15000)
        return lire(p)
    if action == "defiler":  # dy > 0 : vers le bas ; ou « vers » : haut, bas, debut, fin
        vers = str(d.get("vers") or "")
        if vers in ("debut", "fin"):
            p.keyboard.press("Home" if vers == "debut" else "End")
        else:
            dy = int(d.get("dy") or (-700 if vers == "haut" else 700))
            p.mouse.move(200, 300)
            p.mouse.wheel(0, dy)
        p.wait_for_timeout(400)
        return lire(p)
    if action == "cliquer_ici":  # comme un doigt ou une souris : un clic à un endroit de l'écran (x, y de la capture)
        x, y = float(d["x"]), float(d["y"])
        verifier_bouton(element_sous(p, x, y), r)
        p.mouse.click(x, y)
        try:
            p.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        return lire(p)
    if action == "taper":  # comme un clavier : tape le texte là où se trouve le curseur (listes, calendriers, champs spéciaux)
        if mot_de_passe(element_actif(p)) and not r["mdp_ia"]:
            raise Refus("MOT_DE_PASSE: taper un mot de passe est réservé à la personne (À toi).")
        texte = str(d.get("texte", ""))
        if re.search(r"[\r\n]", texte):   # un retour à la ligne presse Entrée
            verifier_entree(p, r)
        elif " " in texte:   # une espace sur un bouton qui a le focus l'actionne
            verifier_entree(p, r, espace=True)
        for i in range(0, len(texte), 20):   # par morceaux : ■ arrête aussi un long texte
            if arretable:
                encore_permis()
            p.keyboard.type(texte[i:i + 20], delay=40)
        return lire(p)
    if action == "choisir":  # une liste déroulante : choisit l'option par son texte (ou sa valeur)
        e = element(p, par_texte(p, {"n": d.get("n"), "texte": d.get("champ") or ""}) if d.get("n") in (None, "") else d["n"])
        voulu = str(d.get("option", ""))
        try:
            e.select_option(label=voulu, timeout=5000)
        except Exception:
            try:
                e.select_option(value=voulu, timeout=5000)
            except Exception:
                options = e.evaluate("s => Array.from(s.options || []).map(o => o.label)")
                proches = [o for o in options if voulu.lower() in o.lower()]
                if len(proches) != 1:
                    raise Refus(f"Option introuvable ou ambiguë : « {voulu} ». Options proches : " + ", ".join(proches[:15] or options[:15]))
                e.select_option(label=proches[0], timeout=5000)
        return lire(p)
    if action == "touche":  # Enter, Tab, Escape, PageDown, ArrowDown… ou n'importe quelle touche (a, F, Control+a…)
        nom = str(d.get("nom") or "")
        if nom not in TOUCHES and not re.fullmatch(r"((Control|Alt|Shift|Meta)\+)*([^\s+]|F\d{1,2}|[A-Z][A-Za-z]+)", nom):
            raise Refus("Touche inconnue : " + ", ".join(sorted(TOUCHES)) + ", une lettre ou un chiffre, avec Control+ / Shift+ / Alt+ si besoin.")
        fin = nom.split("+")[-1]
        if not re.fullmatch(TOUCHES_NEUTRES, fin) and not r["mdp_ia"] and mot_de_passe(element_actif(p)):   # lettre par lettre, ou collé
            raise Refus("MOT_DE_PASSE: taper un mot de passe est réservé à la personne (À toi).")
        if fin in ("Enter", "Return") and "Shift" not in nom.split("+") or fin in ("Space", " "):
            verifier_entree(p, r, espace=fin in ("Space", " "))
        verifier_presse_papiers(nom, mot_de_passe(element_actif(p)))
        p.keyboard.press(nom)
        if fin.lower() in ("c", "x") and {"Control", "Meta"} & set(nom.split("+")[:-1]):
            S["copie_ia"] = True
        try:
            p.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        return lire(p)
    if action == "onglets":
        return {"onglets": [{"n": i, "titre": x.title()[:100], "adresse": x.url, "actif": x is p}
                            for i, x in enumerate(p.context.pages) if not x.is_closed()]}
    if action in ("onglet", "fermer_onglet"):
        pages = [x for x in p.context.pages if not x.is_closed()]
        i = int(d.get("n", -1))
        if not 0 <= i < len(pages):
            raise Refus("Onglet inconnu : regarde la liste (action onglets).")
        if action == "fermer_onglet":
            pages[i].close()
            etat["page"] = None
            return {"ok": True, "onglets": len(pages) - 1}
        etat["page"] = pages[i]
        return lire(page())
    if action == "nouvel_onglet":
        adresse = str(d.get("adresse") or "about:blank")
        if adresse != "about:blank":
            adresse_permise(adresse)
        q = p.context.new_page()
        etat["page"] = q
        if adresse != "about:blank":
            q.goto(adresse, wait_until="domcontentloaded", timeout=30000)
        return lire(page())
    if action == "garder_onglet":  # cet onglet reste ouvert après la séance
        etat.setdefault("garder", set()).add(p)
        return {"ok": True, "garde": p.title()[:80]}
    if action == "telecharger":  # clique sur un lien ou un bouton qui télécharge un fichier, et attend le fichier
        e = element(p, par_texte(p, d))
        verifier_bouton(e, r)
        avant = set(os.listdir(TELECHARGEMENTS)) if os.path.isdir(TELECHARGEMENTS) else set()
        c = p.context.new_cdp_session(p)
        try:
            c.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": DOSSIER_BRAVE, "eventsEnabled": True})
        except Exception:
            pass
        e.click(timeout=10000)
        fin = time.time() + 90
        while time.time() < fin:
            p.wait_for_timeout(700)
            if not os.path.isdir(TELECHARGEMENTS):
                continue
            nouveaux = [x for x in set(os.listdir(TELECHARGEMENTS)) - avant if not x.endswith((".crdownload", ".tmp", ".part"))]
            if nouveaux:
                x = max(nouveaux, key=lambda y: os.path.getmtime(os.path.join(TELECHARGEMENTS, y)))
                p.wait_for_timeout(500)
                return {"fichier": x, "taille": os.path.getsize(os.path.join(TELECHARGEMENTS, x)),
                        "suite": "Il est dans les téléchargements du navigateur cloud (action telechargements) ; récupère-le avec l'action fichier (nom), "
                                 "puis efface-le avec effacer_telechargement (nom, sha256) une fois la copie vérifiée."}
        raise Refus("Aucun fichier téléchargé en 90 s : la page en a peut-être ouvert un dans un onglet (onglets), ou il faut cliquer ailleurs.")
    if action == "telechargements":
        if not os.path.isdir(TELECHARGEMENTS):
            return {"fichiers": []}
        return {"fichiers": [{"nom": x, "taille": os.path.getsize(os.path.join(TELECHARGEMENTS, x))}
                             for x in sorted(os.listdir(TELECHARGEMENTS)) if not x.startswith(".")]}
    if action == "capture":
        return {"jpeg": capture(p)}
    raise Refus("Action inconnue.")


# les actions de l'IA : une autre est refusée tout de suite, sans demander l'accord de la personne pour rien (16/11/2026 :
# un essai d'action retirée a ouvert une séance acceptée qui n'a rien fait pendant 3 min)
ACTIONS = {"ouvrir", "lire", "cliquer", "cliquer_ici", "ecrire", "taper", "choisir", "retour", "defiler", "touche", "onglets", "onglet", "fermer_onglet",
           "nouvel_onglet", "garder_onglet", "capture", "telecharger", "telechargements"}
# hors du navigateur (sans le fil de Playwright) : récupérer un fichier téléchargé, attendre, l'aide
ACTIONS_SERVEUR = {"fichier", "effacer_telechargement", "attendre", "aide", "apercu_telephone"}
TELECHARGEMENTS = "/telechargements"  # dossier des téléchargements de Brave, vu d'ici
DOSSIER_BRAVE = "/config/Downloads"  # le même, vu par Brave
AIDE = {
    "actions": {
        "ouvrir": {"adresse": "https://…"}, "lire": {}, "cliquer": {"n": "15 ou 2.15", "ou texte": "texte du bouton ou du lien"},
        "ecrire": {"n": "numéro du champ", "ou champ": "étiquette du champ", "texte": "ce qu'il faut écrire"},
        "cliquer_ici": {"x": "abscisse dans la capture", "y": "ordonnée dans la capture"},
        "taper": {"texte": "tapé au clavier là où est le curseur"}, "choisir": {"n": "numéro de la liste déroulante", "ou champ": "son étiquette", "option": "texte de l'option"},
        "retour": {}, "defiler": {"vers": "haut|bas|debut|fin", "ou dy": 700}, "touche": {"nom": "Enter|Tab|Escape|ArrowDown|a|F|Control+a…"},
        "onglets": {}, "onglet": {"n": 2}, "nouvel_onglet": {"adresse": "…"}, "fermer_onglet": {"n": 2}, "garder_onglet": {},
        "capture": {}, "telecharger": {"n": "…", "ou texte": "…"}, "telechargements": {},
        "fichier": {"nom": "…"}, "effacer_telechargement": {"nom": "…", "sha256": "…"},
        "attendre": {"jusqu_a": "un bout d'adresse ou de texte de la page", "secondes": "230 au plus"},
        "apercu_telephone": {"adresse": "…", "toute_la_page": False, "appareil": "Pixel 7 (ou iPhone 13…)"},
        "a_toi": {"texte": "le geste à faire par la personne", "element": "le texte exact du bouton à toucher (la bulle s'écarte s'il est dessous)"}, "question": {"question": "…", "choix": ["…"]}, "dire": {"texte": "ta réponse à ce qu'elle t'a écrit"}, "terminer": {},
    },
    "conseils": ["cliquer, ecrire, retour, defiler, touche renvoient déjà la page relue : pas besoin de lire après.",
                 "Comme un humain quand un élément ne se laisse pas faire (calendrier, case dans un cadre, bouton dessiné) : capture, puis cliquer_ici x y et taper ; une liste déroulante : choisir.",
                 "Pour attendre que la personne finisse quelque chose (connexion), attendre plutôt que relire en boucle.",
                 "Un fichier à télécharger : telecharger, puis fichier (nom) pour le récupérer et effacer_telechargement (nom, sha256) une fois vérifié.",
                 "Voir une page à la taille d'un téléphone : apercu_telephone (navigateur caché, capture et texte), jamais une page "
                 "« aperçu téléphone » ouverte dans ce navigateur (l'écran que la personne regarde doit rester un écran d'ordinateur)."],
}

TOUCHES = {"Enter", "Tab", "Shift+Tab", "Escape", "PageDown", "PageUp", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight",
           "Home", "End", "Backspace", "Delete", "Space"}


# Pendant la capture, le texte des mots de passe est transparent : ni ses lettres, ni sa longueur.
CACHER = "() => { " + PASSE + """ for (const e of document.querySelectorAll('input')) if (passe(e) && e.value && !e.hasAttribute('data-pg-cache')) {
  e.setAttribute('data-pg-cache', e.style.getPropertyValue('color') + '|' + e.style.getPropertyPriority('color')); e.style.setProperty('color', 'transparent', 'important') } }"""
REMONTRER = """() => { for (const e of document.querySelectorAll('[data-pg-cache]')) { const [c, i] = e.getAttribute('data-pg-cache').split('|');
  e.removeAttribute('data-pg-cache'); e.style.removeProperty('color'); if (c) e.style.setProperty('color', c, i) } }"""


def capture(p):
    """L'image de la page pour l'IA, sans les mots de passe qui y sont tapés."""
    def partout(script):
        for cadre in p.frames[:12]:
            try:
                cadre.evaluate(script)
            except Exception:   # cadre rechargé ou parti entre-temps
                continue

    partout(CACHER)
    try:
        return _capture(p)
    finally:
        partout(REMONTRER)


def _capture(p):
    """Directement à Brave : Playwright rendait une image plus grande que la page (1440 pour 1080), d'où le blanc et les touchers à côté."""
    # en points de la page, ceux de cliquer_ici : à l'échelle 1,6 (session au format téléphone), l'image est réduite d'autant
    c = p.context.new_cdp_session(p)
    try:
        m = c.send("Page.getLayoutMetrics")
        css = m["cssVisualViewport"]
        k = m["layoutViewport"]["clientWidth"] / (m["cssLayoutViewport"]["clientWidth"] or 1)
        if k > 1.05:
            zone = {"x": css["pageX"], "y": css["pageY"], "width": css["clientWidth"], "height": css["clientHeight"], "scale": 1 / k}
            return c.send("Page.captureScreenshot", {"format": "jpeg", "quality": 60, "clip": zone})["data"]
    finally:
        c.detach()
    return base64.b64encode(p.screenshot(type="jpeg", quality=55, timeout=8000)).decode()


class Requete(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def repondre(self, code, corps):
        # la réponse d'une action de l'IA emporte les messages que la personne lui a écrits entre-temps
        action = self.path.strip("/")
        if isinstance(corps, dict) and (action in ACTIONS or action in ("attendre", "question")) and S.get("messages"):
            with cv:
                messages, S["messages"] = S.get("messages") or [], []
            corps = dict(corps, message_de_la_personne=" / ".join(messages),
                         consigne_message="La personne t'a écrit depuis sa bulle : tiens-en compte avant de continuer. Si elle te pose "
                                          "une question ou attend un mot de toi, réponds-lui avec l'action « dire » (texte) : ta réponse "
                                          "s'affiche dans sa bulle (elle ne voit pas forcément ta conversation).")
        data = json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        return self.repondre(404, {"erreur": "inconnu"})

    def do_POST(self):
        recu = self.headers.get("Authorization", "").encode()
        if not any(hmac.compare_digest(recu, ("Bearer " + j).encode()) for j in JETONS):
            return self.repondre(401, {"erreur": "jeton"})
        action = self.path.strip("/")
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
            if action == "suivre":
                return self.repondre(200, suivre(int(d.get("depuis", 0))))
            if action == "repondre" and d.get("quoi"):   # les boutons de la bulle ; sans « quoi », c'est l'IA (ancien nom de « dire »)
                repondre_bulle(d.get("quoi"), str(d.get("par") or ""), d.get("texte"))
                noter("bulle_" + str(d.get("quoi")), True)
                return self.repondre(200, {"ok": True})
            if action == "main":   # Mon cloud : la personne a pris ou rendu la main sur sa page
                # rendre la main lève la pause : seulement Mon cloud, qui l'écrit dans l'en-tête (une IA ne choisit que le corps)
                if not d.get("depuis") and self.headers.get("X-Pocketgeist-Main") != "rendue":
                    raise Refus("Action réservée à la personne : main.")
                main_personne(d.get("depuis") or None)
                return self.repondre(200, {"ok": True})
            if action == "terminer":
                changer(etat="libre", redemander=en_pause_voulue(), pause=None, a_toi="", raison="", annonces=[], arret=0.0, question=None, messages=[])
                fin_seance()
                noter(action, True)
                return self.repondre(200, {"ok": True})
            if action == "vue/defiler":
                # ma vue (téléphone) fait défiler la page : ne clique sur rien, permis à tout moment ; passe par le navigateur
                # lui-même (le glissé envoyé à travers l'image ne faisait pas défiler : 15/11/2026)
                sortie = queue.Queue()
                travaux.put((action, d, sortie, time.time() + 8))
                ok, res = sortie.get(timeout=10)
                return self.repondre(200 if ok else 500, res if ok else {"erreur": str(res)[:200]})
            if action == "aide":
                return self.repondre(200, AIDE)
            if action in ("dire", "repondre"):  # l'IA répond à ce que la personne lui a écrit : affiché dans sa bulle (18/12/2026)
                texte_ia = str(d.get("texte") or "").strip()[:2000]
                if S["etat"] != "accepte" or not texte_ia:
                    return self.repondre(200, {"ok": False, "raison": "pas de séance" if texte_ia else "texte vide"})
                with cv:
                    n = ((S.get("reponse_ia") or {}).get("num") or 0) + 1
                    S["reponse_ia"] = {"num": n, "texte": texte_ia}
                    S["version"] += 1
                    cv.notify_all()
                return self.repondre(200, {"ok": True, "info": "Réponse affichée dans sa bulle. Continue la tâche."})
            if action == "presence":  # l'IA dit ce qu'elle fait ailleurs (crochet de la VM) : la bulle l'affiche, la séance reste ouverte
                if S["etat"] != "accepte":
                    return self.repondre(200, {"ok": False, "raison": "pas de séance"})
                texte_ia = str(d.get("texte") or "").strip()[:120]
                if texte_ia:
                    annoncer(texte_ia)
                S["derniere"] = time.time()
                return self.repondre(200, {"ok": True})
            if action == "apercu_telephone":  # navigateur caché, rien sur l'écran partagé ; mais avec l'accord (01/12/2026)
                garde(d.get("annonce"), d.get("ia"))
                adresse_permise(str(d.get("adresse") or ""))
                sortie = queue.Queue()
                d["_seance"] = True
                travaux.put((action, d, sortie, time.time() + 80))
                ok, res = sortie.get(timeout=90)
                if not ok:
                    raise res if isinstance(res, Refus) else Refus("Aperçu impossible : " + str(res)[:200])
                noter(action, True)
                return self.repondre(200, res)
            if action in ("fichier", "effacer_telechargement"):  # un fichier téléchargé : récupéré, puis effacé d'ici
                # seulement pendant une séance acceptée, ou dans les 15 minutes après (01/12/2026)
                if S["etat"] != "accepte" and time.time() - S.get("fin_a", 0) > 900:
                    raise Refus("SEANCE: les téléchargements se récupèrent pendant une séance acceptée (ou juste après) : commence par une action.")
                if S["etat"] == "accepte":
                    encore_permis()
                nom = os.path.basename(str(d.get("nom") or ""))
                chemin = os.path.join(TELECHARGEMENTS, nom)
                # la séance finie, seulement ce qui y a été téléchargé (29/12/2026 : tout le dossier restait lisible 15 min)
                if S["etat"] != "accepte" and os.path.isfile(chemin) and not S.get("debut_a", 0) <= os.path.getmtime(chemin) <= S.get("fin_a", 0) + 5:
                    raise Refus("SEANCE: ce fichier ne vient pas de la séance qui vient de finir : commence par une action.")
                if not nom or not os.path.isfile(chemin):
                    raise Refus("Fichier introuvable dans les téléchargements (action telechargements pour la liste).")
                contenu = open(chemin, "rb").read()
                empreinte = hashlib.sha256(contenu).hexdigest()
                if action == "effacer_telechargement":
                    if d.get("sha256") != empreinte:
                        raise Refus("Empreinte différente : le fichier n'est pas effacé (vérifie la copie).")
                    os.remove(chemin)
                    noter(action, True)
                    return self.repondre(200, {"ok": True})
                if len(contenu) > 40 * 1024 * 1024:
                    raise Refus("Fichier de plus de 40 Mo : trop gros pour cette voie.")
                noter(action, True)
                return self.repondre(200, {"nom": nom, "taille": len(contenu), "sha256": empreinte,
                                           "contenu": base64.b64encode(contenu).decode()})
            if action == "question" and S["etat"] == "accepte" and (d.get("retirer") or S["pause"] in (None, "question")):  # pendant la séance : la pause d'une question ne bloque pas sa propre attente
                S["derniere"] = time.time()
                res = question(d.get("question"), d.get("choix"), bool(d.get("retirer")))
                S["derniere"] = time.time()
                noter(action, True)
                return self.repondre(200, res)
            if action not in ACTIONS and action not in ("a_toi", "question", "attendre"):
                raise Refus("Action inconnue : " + action[:40] + " (" + ", ".join(sorted(ACTIONS)) + ").")
            S["derniere"] = time.time()  # l'IA est là, même si elle attend une pause (l'expiration ne la coupe pas)
            garde(d.get("annonce"), d.get("ia"))
            S["derniere"] = time.time()
            if action == "question":  # première demande de la séance : l'accord vient d'être donné
                res = question(d.get("question"), d.get("choix"), bool(d.get("retirer")))
                noter(action, True)
                return self.repondre(200, res)
            if action == "attendre":  # attendre ici qu'un bout d'adresse ou de texte apparaisse, au lieu de relire en boucle
                cherche = str(d.get("jusqu_a") or "").strip().lower()
                if not cherche:
                    raise Refus("Donne « jusqu_a » : un bout d'adresse ou de texte que la page doit montrer.")
                fin = time.time() + min(float(d.get("secondes") or ATTENTE), ATTENTE)
                while True:
                    sortie = queue.Queue()
                    travaux.put(("lire", {"_seance": True}, sortie, time.time() + 20))
                    ok, res = sortie.get(timeout=25)
                    if not ok and isinstance(res, Refus):   # ■, ⏸, ou un site interdit : dit tout de suite
                        raise res
                    if ok:
                        encore_permis()   # ⏸ pendant la lecture : rien ne part
                    if ok and (cherche in str(res.get("adresse", "")).lower() or cherche in str(res.get("texte", "")).lower()):
                        S["derniere"] = time.time()
                        noter(action, True)
                        return self.repondre(200, res | {"trouve": True})
                    if time.time() > fin:
                        S["derniere"] = time.time()
                        return self.repondre(200, {"trouve": False, "adresse": res.get("adresse") if ok else None,
                                                   "suite": "PAUSE: pas encore. Rappelle attendre pour attendre encore, ou demande à la personne (question)."})
                    S["derniere"] = time.time()
                    time.sleep(2)
            if action == "a_toi":
                res = a_toi(d.get("texte"), d.get("element"))
                noter(action, True)
                return self.repondre(200, res)
            sortie = queue.Queue()
            d["_ia"] = d["_seance"] = True
            travaux.put((action, d, sortie, time.time() + 115))
            try:
                ok, res = sortie.get(timeout=120)
            except queue.Empty:
                raise Refus("PAUSE: l'action a pris trop de temps ; elle est peut-être faite quand même : relis la page avant de la refaire.")
            S["derniere"] = time.time()
            if not ok:
                raise res
            noter(action, True)
            self.repondre(200, sans_contenu(action, res))
        except Refus as e:
            noter(action, False, str(e).split(":")[0])
            self.repondre(403, {"erreur": str(e)})
        except Exception as e:
            noter(action, False, type(e).__name__)
            etat["navigateur"] = None
            self.repondre(500, {"erreur": str(e)[:300]})


def veilleur():
    """Une séance sans aucune action de l'IA pendant 3 min se termine (conversation fermée sans « terminer ») ;
    le travailleur du navigateur est relancé s'il est tombé."""
    global fil_ouvrier
    tour = 0
    while True:
        time.sleep(10)
        tour += 1
        try:
            if tour % 6 == 1:  # toutes les minutes (et au démarrage)
                travaux.put(("vue/agrandir", {}, queue.Queue(), time.time() + 30))
            silence = time.time() - S.get("derniere", time.time())
            # 3 min sans signe de vie ; 10 min pendant une pause qui attend la personne (l'IA qui attend rappelle son outil)
            if S["etat"] == "accepte" and ((not S["pause"] and silence > 180) or (S["pause"] and S["pause"] != "arret" and silence > 600)):
                changer(etat="libre", redemander=en_pause_voulue(), pause=None, a_toi="", raison="", annonces=[], arret=0.0, question=None)
                fin_seance()
                noter("expiration", True)
            if not fil_ouvrier.is_alive():
                noter("ouvrier_relance", True)
                etat["navigateur"] = None
                fil_ouvrier = threading.Thread(target=ouvrier, daemon=True)
                fil_ouvrier.start()
        except Exception as e:   # disque plein… : la surveillance continue
            print("veilleur :", repr(e), flush=True)

if __name__ == "__main__":
    fil_ouvrier = threading.Thread(target=ouvrier, daemon=True)
    fil_ouvrier.start()
    threading.Thread(target=veilleur, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8043), Requete).serve_forever()
