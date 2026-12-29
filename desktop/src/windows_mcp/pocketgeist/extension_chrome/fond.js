// Pocketgeist Desktop : extension du navigateur (24/11/2026).
// Elle relie Chrome (ou Edge) à Pocketgeist Desktop sur ce même ordinateur, par ws://127.0.0.1:8000 seulement.
// L'IA qui pilote le PC (avec l'accord donné dans la bulle) lit et utilise les pages par leur code : onglets, liens avec
// leur adresse, boutons et champs par sélecteur, scripts, téléchargements. L'extension ne parle à aucun autre serveur.
// Les protections (mots de passe, pages de connexion, scripts) sont décidées par Pocketgeist Desktop, qui envoie ici
// ce qui est permis à chaque demande.

const ADRESSE = "ws://127.0.0.1:8000/pocketgeist/extension";
const VERSION = chrome.runtime.getManifest().version;
let ws = null;
let ouverte = false;

let essai = false;
let minuterie = null;
function plusTard(ms) {
  clearTimeout(minuterie); // une seule relance prévue à la fois (le réveil de 30 s en ajoutait d'autres)
  minuterie = setTimeout(relier, ms);
}
async function relier() {
  if (essai || (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING))) return;
  // d'abord demander si Pocketgeist Desktop répond : une WebSocket refusée s'inscrit dans les « Erreurs » de
  // l'extension (vu après un redémarrage de l'appli), une requête refusée et rattrapée, non
  essai = true;
  try {
    await fetch("http://127.0.0.1:8000/pocketgeist/diag", { cache: "no-store" });
  } catch (e) {
    essai = false;
    chrome.action.setBadgeText({ text: "·" });
    plusTard(5000);
    return;
  }
  essai = false;
  try {
    ws = new WebSocket(ADRESSE);
  } catch (e) {
    return;
  }
  ws.onopen = () => {
    ouverte = true;
    ws.send(JSON.stringify({ bonjour: VERSION, navigateur: navigator.userAgent }));
    chrome.action.setBadgeText({ text: "" });
  };
  ws.onclose = (e) => {
    ouverte = false;
    chrome.action.setBadgeText({ text: "·" });
    finDuTravail(); // Pocketgeist ne répond plus : aucun onglet ne reste en mode spectateur
    // 4409 : un autre navigateur (ou profil) est déjà relié à Pocketgeist Desktop ; on ne lui vole pas la place
    plusTard(e && e.code === 4409 ? 20000 : 5000);
  };
  ws.onerror = () => {};
  ws.onmessage = async (evt) => {
    let demande;
    try {
      demande = JSON.parse(evt.data);
    } catch (e) {
      return;
    }
    if (demande.recharger) {
      chrome.runtime.reload(); // Pocketgeist Desktop a une version plus récente de l'extension sur le disque
      return;
    }
    if (demande.ping) {
      ws.send(JSON.stringify({ pong: demande.ping }));
      return;
    }
    if (demande.seance) {
      nouvelleSeance(demande.seance); // l'état de la séance : groupe d'onglets et mode spectateur
      return;
    }
    let reponse;
    // l'état de la séance arrive aussi avec chaque demande : la première action après l'accord est déjà marquée
    if (demande.etat_seance && JSON.stringify(demande.etat_seance) !== JSON.stringify(SEANCE)) nouvelleSeance(demande.etat_seance);
    const cible = await avantTravail(demande);
    try {
      const resultat = await traiter(demande);
      reponse = { id: demande.id, ok: true, resultat };
      await apresTravail(demande, resultat, cible);
    } catch (e) {
      reponse = { id: demande.id, ok: false, erreur: String((e && e.message) || e).slice(0, 600) };
      await apresTravail(demande, null, cible);
    }
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(reponse));
  };
}

// le service de l'extension peut s'endormir : un réveil toutes les 30 s le relance et refait la connexion
chrome.alarms.create("pocketgeist", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(() => {
  relier();
  majSpectateur(); // filet : un onglet resté calme plus d'une minute est rendu
});
chrome.runtime.onStartup.addListener(() => relier());
chrome.runtime.onInstalled.addListener(() => relier());
relier();

// ---------- onglets ----------

async function ongletCible(d) {
  if (d.onglet) {
    const t = await chrome.tabs.get(Number(d.onglet));
    if (!t) throw new Error("Onglet introuvable : " + d.onglet + " (action onglets pour la liste).");
    return t;
  }
  const [t] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!t) throw new Error("Aucun onglet au premier plan.");
  return t;
}

function interdite(adresse) {
  // seulement les pages web (http, https) ; jamais la fenêtre de Pocketgeist (127.0.0.1:8000, adresse avec jeton),
  // ni les pages du navigateur, ni les boutiques d'extensions, ni data:, file:, javascript:, blob:
  let u;
  try {
    u = new URL(adresse || "");
  } catch (e) {
    return true;
  }
  if (u.protocol !== "http:" && u.protocol !== "https:") return true;
  // toutes les façons d'écrire « cet ordinateur » : localhost., x.localhost, 127.0.0.2, 0.0.0.0
  const hote = u.hostname.replace(/\.$/, "");
  if ((/^(127\.|0\.0\.0\.0$)/.test(hote) || /(^|\.)localhost$/.test(hote) || /^\[::(1|ffff:7f.*)?\]$/.test(hote)) && (u.port === "8000" || u.pathname.startsWith("/pocketgeist"))) return true;
  return /^https:\/\/(chrome\.google\.com\/webstore|chromewebstore\.google\.com|microsoftedge\.microsoft\.com\/addons)/i.test(u.href);
}

function sansJeton(adresse) {
  return String(adresse || "").replace(/#t=[^&]*/, "#t=…");
}

function verifierOnglet(t) {
  if (interdite(t.url)) throw new Error("PAGE_PROTEGEE: ce n'est pas une page web (" + sansJeton(t.url).slice(0, 60) +
    ") : l'extension n'y agit pas. Ouvre une page web (action ouvrir) ou utilise l'écran.");
}

async function attendreChargement(id, secondes, avant) {
  // juste après une navigation, l'onglet peut encore dire « complete » pour l'ancienne page : on attend qu'il change
  const fin = Date.now() + secondes * 1000;
  let parti = !avant;
  while (Date.now() < fin) {
    const t = await chrome.tabs.get(id);
    if (!parti && (t.status !== "complete" || t.url !== avant || Date.now() > fin - secondes * 1000 + 3000)) parti = true;
    if (parti && t.status === "complete") return t;
    await new Promise((r) => setTimeout(r, 250));
  }
  return chrome.tabs.get(id);
}

// ---------- les onglets de travail : groupe « Pocketgeist » et mode spectateur (01/12/2026) ----------
// Comme l'extension Claude pour Chrome : les onglets où l'IA travaille par l'outil Page vont dans un groupe d'onglets
// « Pocketgeist » (violet ; gris « Pocketgeist ⏸ » pendant une pause), pour que la personne voie où elle travaille. À la
// fin de la séance, le groupe est défait (les onglets restent, jamais fermés) : une séance suivante ne mélange pas ses
// onglets avec ceux d'avant, et rien ne reste à ranger à la main. Un onglet déjà dans un groupe de la personne y reste.
// Mode spectateur : l'onglet où l'IA agit reçoit un calque transparent (on regarde, on fait défiler ; clics et clavier
// retenus) avec « Pocketgeist travaille dans cet onglet » et « Reprendre la main » (pause, comme un geste sur le PC).
// Retiré à la pause, à « À toi », à une question, à la fin de la séance, ou après une minute sans action de l'IA sur
// cet onglet. Les actions de l'IA passent : ce sont des événements créés par le code (isTrusted faux), jamais retenus.
let SEANCE = { active: false, pause: "", numero: 0, langue: "fr", qui: "" };
let seanceConnue = false;
const TRAVAIL = { onglet: null, a: 0, enCours: 0 }; // l'onglet où l'IA agit, sa dernière action, actions en cours
const SPECT = new Set(); // onglets où le calque est posé
const CALME_MS = 60000; // une minute sans action de l'IA sur l'onglet : il est rendu à la personne
const TITRE = "Pocketgeist";
const ACTIONS_TRAVAIL = new Set(["onglet", "ouvrir", "retour", "lire", "texte", "cliquer", "ecrire", "defiler", "attendre", "script"]);
const GROUPES = new Map(); // fenêtre → groupe « Pocketgeist »
let calmeMinuterie = null;

function textesSpectateur() {
  const l = SEANCE.langue;
  const T = (fr, en, es) => (l === "fr" ? fr : l === "es" ? es : en);
  return {
    titre: T("Pocketgeist travaille dans cet onglet", "Pocketgeist is working in this tab", "Pocketgeist está trabajando en esta pestaña"),
    sous: T("Tu peux regarder et faire défiler ; tes clics et ton clavier sont retenus.", "You can watch and scroll; your clicks and keys are held.",
      "Puedes mirar y desplazarte; tus clics y tu teclado se retienen."),
    bouton: T("Reprendre la main", "Take over", "Retomar el control"),
    pause: T("Pause demandée…", "Pausing…", "Pausa pedida…"),
  };
}

function doitMontrer() {
  return SEANCE.active && !SEANCE.pause && TRAVAIL.onglet != null && (TRAVAIL.enCours > 0 || Date.now() - TRAVAIL.a < CALME_MS);
}

async function poserCalque(id, montrer) {
  try {
    const t = await chrome.tabs.get(id);
    if (montrer && (interdite(t.url) || t.discarded)) return; // jamais sur chrome://, la boutique, Pocketgeist
    await chrome.scripting.executeScript({ target: { tabId: id }, func: pgSpectateur, args: [montrer, textesSpectateur()] });
    montrer ? SPECT.add(id) : SPECT.delete(id);
  } catch (e) {
    if (!montrer) SPECT.delete(id); // onglet fermé, page protégée : rien à retirer
  }
}

async function majSpectateur() {
  const voulu = doitMontrer() ? TRAVAIL.onglet : null;
  for (const id of [...SPECT]) if (id !== voulu) await poserCalque(id, false);
  if (voulu != null) await poserCalque(voulu, true);
}

async function notreGroupe(fenetre) {
  const connu = GROUPES.get(fenetre);
  if (connu != null) {
    try {
      const g = await chrome.tabGroups.get(connu);
      if (g && g.windowId === fenetre) return g;
    } catch (e) {}
    GROUPES.delete(fenetre);
  }
  const g = (await chrome.tabGroups.query({ windowId: fenetre })).find((x) => (x.title || "").startsWith(TITRE));
  if (g) GROUPES.set(fenetre, g.id);
  return g || null;
}

function habit() {
  return SEANCE.pause ? { title: TITRE + " ⏸", color: "grey" } : { title: TITRE, color: "purple" };
}

async function grouper(id) {
  if (!chrome.tabGroups || !chrome.tabs.group) return;
  try {
    const t = await chrome.tabs.get(id);
    if (t.pinned || interdite(t.url)) return; // un onglet épinglé le reste
    if (t.groupId !== -1) {
      const g = await chrome.tabGroups.get(t.groupId);
      if ((g.title || "").startsWith(TITRE)) GROUPES.set(t.windowId, g.id);
      return; // déjà dans le nôtre, ou dans un groupe de la personne : on n'y touche pas
    }
    const g = await notreGroupe(t.windowId);
    if (g) await chrome.tabs.group({ groupId: g.id, tabIds: [id] });
    else {
      const nouveau = await chrome.tabs.group({ tabIds: [id], createProperties: { windowId: t.windowId } });
      GROUPES.set(t.windowId, nouveau);
      await chrome.tabGroups.update(nouveau, habit());
    }
  } catch (e) {}
}

async function nosGroupes() {
  if (!chrome.tabGroups) return [];
  try {
    return (await chrome.tabGroups.query({})).filter((g) => (g.title || "").startsWith(TITRE));
  } catch (e) {
    return [];
  }
}

async function habillerGroupes() {
  for (const g of await nosGroupes()) {
    try {
      await chrome.tabGroups.update(g.id, habit());
    } catch (e) {}
  }
}

async function degrouper() {
  for (const g of await nosGroupes()) {
    try {
      const onglets = await chrome.tabs.query({ groupId: g.id });
      if (onglets.length) await chrome.tabs.ungroup(onglets.map((t) => t.id)); // les onglets restent ouverts
    } catch (e) {}
  }
  GROUPES.clear();
}

function finDuTravail() {
  TRAVAIL.onglet = null;
  TRAVAIL.enCours = 0;
  majSpectateur();
}

function nouvelleSeance(e) {
  const avant = SEANCE;
  const premiere = !seanceConnue;
  seanceConnue = true;
  SEANCE = Object.assign({ active: false, pause: "", numero: 0, langue: "fr", qui: "" }, e || {});
  if (!SEANCE.active) {
    finDuTravail();
    // fin de séance (ou reste d'une séance coupée net, au premier état reçu) : le groupe est défait
    if (avant.active || premiere) degrouper();
    return;
  }
  if (!premiere && avant.active && SEANCE.numero !== avant.numero) {
    finDuTravail(); // une autre séance : on repart d'un groupe neuf
    degrouper();
  }
  if (avant.pause !== SEANCE.pause || !avant.active) habillerGroupes();
  majSpectateur();
}

function travailler(id) {
  if (id == null) return;
  TRAVAIL.onglet = id;
  TRAVAIL.a = Date.now();
  clearTimeout(calmeMinuterie);
  calmeMinuterie = setTimeout(majSpectateur, CALME_MS + 200);
}

// avant une action de l'outil Page : l'onglet visé passe dans le groupe et en mode spectateur avant que l'IA y agisse
async function avantTravail(d) {
  if (!ACTIONS_TRAVAIL.has(d.action) || d.montrer || !SEANCE.active) return null; // montrer : AToi met la page devant la personne
  if (d.action === "ouvrir" && d.nouvel_onglet) {
    TRAVAIL.enCours++;
    return -1; // l'onglet n'existe pas encore : il sera marqué après
  }
  try {
    const t = await ongletCible(d);
    if (interdite(t.url) && d.action !== "ouvrir") return null;
    TRAVAIL.enCours++;
    travailler(t.id);
    await grouper(t.id);
    await majSpectateur();
    return t.id;
  } catch (e) {
    return null;
  }
}

async function apresTravail(d, resultat, cible) {
  if (cible == null) return;
  TRAVAIL.enCours = Math.max(0, TRAVAIL.enCours - 1);
  const id = resultat && typeof resultat === "object" && resultat.onglet ? Number(resultat.onglet) : cible > 0 ? cible : null;
  if (id != null) {
    travailler(id);
    await grouper(id);
  }
  await majSpectateur(); // après une navigation, le calque est reposé sur la nouvelle page
}

// une navigation dans l'onglet de travail efface le calque : il est reposé dès que la page est prête
chrome.tabs.onUpdated.addListener((id, info) => {
  if (info.status === "complete" && id === TRAVAIL.onglet && doitMontrer()) poserCalque(id, true);
});
chrome.tabs.onRemoved.addListener((id) => {
  SPECT.delete(id);
  if (id === TRAVAIL.onglet) TRAVAIL.onglet = null;
});
// le calque garde un lien avec l'extension : s'il se coupe (extension rechargée, service arrêté), il se retire seul
chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "pg-spectateur") port.disconnect();
});
chrome.runtime.onMessage.addListener((m, envoyeur) => {
  // « Reprendre la main » : seulement depuis un onglet où le calque est posé (le calque vérifie que c'est un vrai clic)
  if (m && m.pg === "reprendre_main" && envoyeur.tab && SPECT.has(envoyeur.tab.id) && ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ evenement: "reprendre_main" }));
    TRAVAIL.onglet = null; // l'onglet est rendu tout de suite, sans attendre que la pause revienne de Pocketgeist
    majSpectateur();
  }
});

function pgSpectateur(montrer, txt) {
  // Monde isolé de l'extension : la page ne voit ni le calque (racine fermée) ni ses fonctions.
  const ancien = globalThis.__pgSpect;
  if (!montrer) {
    if (ancien) ancien.retirer(true);
    return { ok: true };
  }
  if (ancien && ancien.vivant()) {
    ancien.maj(txt);
    return { ok: true };
  }
  if (ancien) ancien.retirer(false);
  const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const hote = document.createElement("pocketgeist-spectateur");
  hote.setAttribute("style", "all:initial;position:fixed;inset:0;z-index:2147483647;pointer-events:none;display:block");
  const ombre = hote.attachShadow({ mode: "closed" });
  ombre.innerHTML = `<style>
  :host{all:initial}
  .voile{position:fixed;inset:0;pointer-events:auto;cursor:default;background:transparent;box-shadow:inset 0 0 0 3px rgba(124,92,250,.55),inset 0 0 28px rgba(124,92,250,.25);opacity:0;transition:opacity .2s ease}
  .bandeau{position:fixed;left:50%;bottom:22px;transform:translate(-50%,12px);pointer-events:auto;display:flex;align-items:center;gap:12px;
   width:max-content;max-width:calc(100vw - 32px);box-sizing:border-box;padding:10px 10px 10px 16px;border-radius:18px;background:rgba(30,24,48,.94);color:#EEE9FF;
   border:1px solid #7C5CFA;box-shadow:0 10px 30px rgba(0,0,0,.35);font:500 14px/1.35 "Segoe UI",system-ui,sans-serif;opacity:0;
   transition:opacity .2s ease,transform .22s cubic-bezier(.2,.8,.2,1)}
  .on .voile{opacity:1}.on .bandeau{opacity:1;transform:translate(-50%,0)}
  .point{width:10px;height:10px;border-radius:50%;background:#B39DFF;flex:none;animation:pouls 1.6s ease-in-out infinite}
  @keyframes pouls{50%{box-shadow:0 0 0 6px rgba(179,157,255,0)}0%,100%{box-shadow:0 0 0 0 rgba(179,157,255,.5)}}
  .t b{display:block;font-weight:600}.t span{display:block;color:#A69DC4;font-size:12.5px}
  button{all:unset;box-sizing:border-box;display:inline-flex;align-items:center;gap:8px;padding:9px 14px;border-radius:12px;background:#7C5CFA;color:#fff;
   font:600 13.5px "Segoe UI",system-ui,sans-serif;cursor:pointer;white-space:nowrap;transition:filter .15s,transform .12s}
  button:hover{filter:brightness(1.12)}button:active{transform:scale(.97)}button:focus-visible{outline:2px solid #B39DFF;outline-offset:2px}
  button[disabled]{opacity:.6;cursor:default}
  .secoue .bandeau{animation:secoue .35s ease}
  @keyframes secoue{25%{transform:translate(calc(-50% - 6px),0)}75%{transform:translate(calc(-50% + 6px),0)}}
  @media (prefers-reduced-motion:reduce){.voile,.bandeau{transition:none}.point{animation:none}.secoue .bandeau{animation:none}}
  </style><div class="racine"><div class="voile"></div><div class="bandeau" role="status"><span class="point"></span>
  <span class="t"><b></b><span></span></span><button type="button"><span aria-hidden="true">✋</span><span class="lib"></span></button></div></div>`;
  const racine = ombre.querySelector(".racine");
  const bouton = ombre.querySelector("button");
  const maj = (t) => {
    ombre.querySelector(".t b").textContent = t.titre;
    ombre.querySelector(".t > span").textContent = t.sous;
    if (!bouton.disabled) ombre.querySelector(".lib").textContent = t.bouton;
    racine.dataset.pause = t.pause;
  };
  maj(txt);
  let secoueT = 0;
  const secouer = () => {
    if (reduit) return;
    racine.classList.remove("secoue");
    void racine.offsetWidth;
    racine.classList.add("secoue");
    clearTimeout(secoueT);
    secoueT = setTimeout(() => racine.classList.remove("secoue"), 400);
  };
  // clics et clavier de la personne retenus ; les événements créés par le code (actions de l'IA) passent toujours
  const types = ["keydown", "keypress", "keyup", "beforeinput", "paste", "cut", "drop", "dragstart", "contextmenu",
    "mousedown", "mouseup", "click", "dblclick", "auxclick", "pointerdown", "pointerup", "touchstart", "touchend"];
  // vu de la fenêtre, un événement du calque vise l'hôte (racine fermée) : seul le bouton le laisse passer, repéré par
  // la position du pointeur ou par le focus du clavier ; un clic sur le voile ne descend jamais jusqu'à la page
  const surBouton = (e) => {
    if (e.target !== hote) return false;
    if (e.type.startsWith("key") || e.type === "beforeinput") return ombre.activeElement === bouton;
    const p = e.changedTouches ? e.changedTouches[0] : e;
    return !!p && typeof p.clientX === "number" && bouton.contains(ombre.elementFromPoint(p.clientX, p.clientY));
  };
  const retenir = (e) => {
    if (!e.isTrusted || surBouton(e)) return; // les actions de l'IA (créées par le code) et le bouton passent
    e.stopImmediatePropagation();
    if (e.cancelable) e.preventDefault();
    if (e.type === "keydown" || e.type === "mousedown" || e.type === "touchstart") secouer();
  };
  for (const t of types) addEventListener(t, retenir, true);
  bouton.addEventListener("click", (e) => {
    if (!e.isTrusted || bouton.disabled) return; // seulement un vrai clic de la personne
    bouton.disabled = true;
    ombre.querySelector(".lib").textContent = racine.dataset.pause || "…";
    try {
      chrome.runtime.sendMessage({ pg: "reprendre_main" });
    } catch (x) {}
  });
  // une page qui refait tout son document peut retirer le calque : il revient
  const garde = new MutationObserver(() => {
    if (!hote.isConnected) document.documentElement.append(hote);
  });
  let port = null;
  const retirer = (anime) => {
    garde.disconnect();
    for (const t of types) removeEventListener(t, retenir, true);
    try {
      port && port.disconnect();
    } catch (x) {}
    if (globalThis.__pgSpect === moi) globalThis.__pgSpect = null;
    racine.classList.remove("on");
    if (anime && !reduit) setTimeout(() => hote.remove(), 220);
    else hote.remove();
  };
  const moi = { retirer, maj, vivant: () => hote.isConnected };
  globalThis.__pgSpect = moi;
  document.documentElement.append(hote);
  garde.observe(document.documentElement, { childList: true });
  try {
    port = chrome.runtime.connect({ name: "pg-spectateur" });
    port.onDisconnect.addListener(() => retirer(true));
  } catch (x) {}
  requestAnimationFrame(() => racine.classList.add("on"));
  return { ok: true };
}

// ---------- dans la page (fonctions injectées : elles ne voient rien d'autre que leurs arguments) ----------

function pgLire(options) {
  // Lancée dans le monde isolé de l'extension : la page ne voit ni ne change la table des numéros (globalThis.__pg).
  const max = Math.min(Number(options.max) || 300, 1500);
  const cherche = (options.cherche || "").toLowerCase();
  const racine = options.zone ? document.querySelector(options.zone) : document;
  if (!racine) return { erreur: "Zone introuvable : " + options.zone };
  const etiquette = (el) => {
    let t = el.getAttribute("aria-label") || "";
    if (!t && el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) t = l.innerText;
    }
    if (!t && el.closest("label")) t = el.closest("label").innerText;
    if (!t) t = el.getAttribute("placeholder") || el.getAttribute("title") || el.getAttribute("name") || "";
    return t;
  };
  const selecteur = (el) => {
    if (el.id && document.querySelectorAll("#" + CSS.escape(el.id)).length === 1) return "#" + CSS.escape(el.id);
    const parts = [];
    let e = el;
    while (e && e.nodeType === 1 && parts.length < 6) {
      let p = e.tagName.toLowerCase();
      if (e.id && document.querySelectorAll("#" + CSS.escape(e.id)).length === 1) {
        parts.unshift("#" + CSS.escape(e.id));
        break;
      }
      const freres = e.parentElement ? [...e.parentElement.children].filter((x) => x.tagName === e.tagName) : [];
      if (freres.length > 1) p += ":nth-of-type(" + (freres.indexOf(e) + 1) + ")";
      parts.unshift(p);
      e = e.parentElement;
    }
    return parts.join(" > ");
  };
  const sorte = (el) => {
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute("role");
    if (tag === "a") return "lien";
    if (tag === "button" || role === "button" || (tag === "input" && ["button", "submit", "reset", "image"].includes(el.type))) return "bouton";
    if (tag === "select") return "liste";
    if (tag === "textarea" || el.isContentEditable) return "champ";
    if (tag === "input" && ["checkbox", "radio"].includes(el.type)) return el.type === "checkbox" ? "case" : "choix";
    if (tag === "input") return "champ";
    if (role) return role;
    if (tag === "summary") return "dépliant";
    return "cliquable";
  };
  // un champ dont la valeur est sensible n'est jamais renvoyé (mot de passe, carte bancaire, code à usage unique)
  // « voir le mot de passe » change le type du champ : il reste un mot de passe
  const passe = (e) => { if (!e || e.tagName !== "INPUT") return false; const vus = (globalThis.__pgMdp ??= new WeakSet()); if (e.type === "password") { vus.add(e); return true; }
    return vus.has(e) || ["text", "tel"].includes(e.type) && (/(current|new)-password/i.test(e.getAttribute("autocomplete") || "") || /passw|passwd|pwd|mot.?de.?passe|contrase/i.test((e.name || "") + " " + (e.id || ""))); };
  const aPasse = () => [...document.querySelectorAll("input")].some(passe);
  const sensible = (el) => passe(el) || /^(cc-|one-time-code|current-password|new-password)/i.test(el.getAttribute("autocomplete") || "") ||
    /pass|pwd|mot.?de.?passe|cvc|cvv|otp/i.test((el.name || "") + " " + (el.id || ""));
  const requete = 'a[href], button, input:not([type=hidden]), select, textarea, [contenteditable=""], [contenteditable=true], ' +
    '[role=button], [role=link], [role=menuitem], [role=tab], [role=checkbox], [role=option], [role=switch], summary, [onclick]';
  // position calculée une seule fois par élément (les pages de milliers d'éléments restaient lentes)
  const tous = [...racine.querySelectorAll(requete)].map((el) => {
    const r = el.getBoundingClientRect();
    const a = r.width > 0 && r.height > 0;
    return { el, a, ecran: a && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth };
  });
  tous.sort((x, y) => (y.ecran ? 1 : 0) - (x.ecran ? 1 : 0)); // d'abord ce qui est à l'écran, puis le reste
  const table = [];
  const sortie = [];
  for (const { el, a, ecran } of tous) {
    if (sortie.length >= max) break;
    const s = sorte(el);
    let vis = a;
    if (vis) {
      const st = getComputedStyle(el);
      vis = st.visibility !== "hidden" && st.display !== "none";
    }
    if (!vis && s !== "lien") continue; // un lien caché (menu replié) garde son adresse ; le reste caché ne sert à rien
    // innerText est vide pour un élément caché (menu replié) : textContent garde son texte
    let texte = (s === "champ" || s === "liste" || s === "case" || s === "choix") ? etiquette(el) : (el.innerText || (!vis && el.textContent) || el.value || etiquette(el) || "");
    texte = texte.replace(/\s+/g, " ").trim().slice(0, 120);
    const href = s === "lien" ? el.href : "";
    if (cherche && !(texte.toLowerCase().includes(cherche) || href.toLowerCase().includes(cherche))) continue;
    if (!texte && !href && s !== "champ") continue;
    table.push(el);
    const x = { n: table.length, sorte: s, texte };
    if (href) x.href = href.slice(0, 400);
    if (s === "champ") {
      x.type = el.type || (el.isContentEditable ? "texte riche" : "texte");
      if (passe(el)) x.mot_de_passe = true;
      else if (sensible(el)) x.sensible = true;
      else if (el.value) x.valeur = String(el.value).slice(0, 120);
    }
    if (s === "case" || s === "choix") x.coche = !!el.checked;
    if (s === "liste") x.options = [...el.options].slice(0, 30).map((o) => (o.selected ? "▶ " : "") + o.text.trim().slice(0, 60));
    if (el.disabled) x.inactif = true;
    if (!vis) x.cache = true;
    else if (!ecran) x.hors_ecran = true;
    x.selecteur = selecteur(el);
    sortie.push(x);
  }
  globalThis.__pg = { table, adresse: location.href };
  return {
    titre: document.title,
    adresse: location.href,
    elements: sortie,
    total: tous.length,
    page_de_connexion: aPasse(),
    defilement: Math.round((scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight)) * 100),
  };
}

function pgAgir(d, permis) {
  // Autonome : chrome.scripting.executeScript n'envoie que le texte de cette fonction.
  const trouver = () => {
    if (d.n) {
      const t = globalThis.__pg;
      if (!t || t.adresse !== location.href) return { erreur: "NUMEROS_PERIMES: la page a changé depuis ta dernière lecture : relis-la (action lire)." };
      const el = t.table[Number(d.n) - 1];
      if (!el || !el.isConnected) return { erreur: "NUMEROS_PERIMES: l'élément " + d.n + " n'existe plus (la page a changé) : relis-la (action lire)." };
      return { el };
    }
    if (d.selecteur) {
      const el = document.querySelector(d.selecteur);
      return el ? { el } : { erreur: "INTROUVABLE: aucun élément pour ce sélecteur." };
    }
    const voulu = String(d.champ ? d.champ : d.texte || "").toLowerCase().trim();
    if (!voulu) return { erreur: "Donne n, selecteur, ou texte (champ pour ecrire)." };
    const candidats = [...document.querySelectorAll(d.champ ? "input, textarea, select, [contenteditable]" :
      "a, button, [role=button], [role=link], [role=menuitem], [role=tab], input[type=submit], input[type=button], summary, label")];
    // tous les noms possibles d'un élément : son texte, son étiquette, aria-label, placeholder, title, name
    const nomsDe = (x) => [x.innerText, d.champ ? "" : x.value, x.getAttribute("aria-label"), x.getAttribute("placeholder"),
      x.getAttribute("title"), x.getAttribute("name"), x.id && document.querySelector('label[for="' + CSS.escape(x.id) + '"]')?.innerText,
      x.closest("label")?.innerText]
      .filter(Boolean).map((t) => String(t).replace(/\s+/g, " ").trim().toLowerCase()).filter(Boolean);
    const el = candidats.find((x) => nomsDe(x).includes(voulu)) || candidats.find((x) => nomsDe(x).some((t) => t.includes(voulu)));
    return el ? { el } : { erreur: "INTROUVABLE: aucun élément « " + voulu.slice(0, 60) + " » (relis la page : action lire)." };
  };
  const trouve = trouver();
  if (trouve.erreur) return trouve;
  const el = trouve.el;
  const passe = (e) => { if (!e || e.tagName !== "INPUT") return false; const vus = (globalThis.__pgMdp ??= new WeakSet()); if (e.type === "password") { vus.add(e); return true; }
    return vus.has(e) || ["text", "tel"].includes(e.type) && (/(current|new)-password/i.test(e.getAttribute("autocomplete") || "") || /passw|passwd|pwd|mot.?de.?passe|contrase/i.test((e.name || "") + " " + (e.id || ""))); };
  const aPasse = () => [...document.querySelectorAll("input")].some(passe);
  const pageMdp = aPasse();
  // le geste actionne le bouton qui contient l'élément (« 12,00 € » dans « Payer ») : tous ses noms comptent, pas le premier
  const bouton = el.closest("button, a, [role=button], [role=menuitem], [role=link], label, summary") || el;
  const cible = bouton.tagName === "LABEL" && bouton.control ? bouton.control : bouton;
  const noms = [...new Set([el, bouton, cible])].flatMap((x) => [x.innerText, /^(button|submit|reset|image)$/i.test(x.type || "") ? x.value : "",
    x.getAttribute("aria-label"), x.getAttribute("title"), x.getAttribute("alt"), x.querySelector?.("img[alt]")?.alt])
    .filter(Boolean).map((t) => String(t).replace(/\s+/g, " ").trim()).filter(Boolean);
  const nom = (el.innerText || el.value || el.getAttribute("aria-label") || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
  const motConnexion = permis.mots_connexion ? noms.some((t) => new RegExp(permis.mots_connexion, "i").test(t)) : false;
  const refusConnexion = { erreur: "CONNEXION_PROTEGEE: c'est la validation d'une page de connexion et la personne n'a pas autorisé l'IA à se connecter à ses comptes. Demande-lui de valider elle-même (outil AToi, element=« " + (nom || "Se connecter").slice(0, 40) + " »), ou propose de l'autoriser (outil Autoriser, reglage=connexion_ia)." };
  if (d.action === "cliquer") {
    const envoi = [el, cible].some((x) => x.type === "submit" || x.type === "image");
    // comme à l'écran : sur une page avec un mot de passe, un bouton d'envoi ou au nom de connexion (« Suivant »…) est refusé
    if (!permis.connexion && pageMdp && (envoi || motConnexion)) return refusConnexion;
    // envoyer, payer, supprimer, publier : réservé à la personne sans le droit envoi_ia (01/12/2026)
    const libelle = permis.mots_envoi && noms.map((t) => t.replace(/[.…!?: ]+$/, "").trim()) // même fin retirée que protections.FIN_DE_LIBELLE
      .find((t) => new RegExp(permis.mots_envoi, "i").test(t));
    if (libelle && !permis.envoi)
      return { erreur: "ENVOI_PROTEGE: « " + libelle.slice(0, 40) + " » envoie, paie, supprime ou publie quelque chose, et la personne n'a pas autorisé l'IA à le faire seule. Si c'est bien ce qu'elle t'a demandé, propose de l'activer pour cette séance (outil Autoriser, reglage=envoi_ia), ou demande-lui de cliquer elle-même (outil AToi, element=« " + libelle.slice(0, 40) + " »)." };
    el.scrollIntoView({ block: "center", inline: "center" });
    const r = el.getBoundingClientRect();
    const o = { bubbles: true, cancelable: true, view: window, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    try {
      el.dispatchEvent(new PointerEvent("pointerdown", o));
      el.dispatchEvent(new MouseEvent("mousedown", o));
      el.dispatchEvent(new PointerEvent("pointerup", o));
      el.dispatchEvent(new MouseEvent("mouseup", o));
    } catch (e) {}
    if (el.focus) el.focus();
    el.click();
    return { ok: true, texte: nom.slice(0, 80) };
  }
  if (d.action === "ecrire") {
    if (passe(el) && !permis.mdp) {
      return { erreur: "MOT_DE_PASSE: c'est un champ mot de passe : tu n'y écris jamais. Demande à la personne de le remplir (outil AToi)." };
    }
    el.scrollIntoView({ block: "center" });
    el.focus();
    const texte = String(d.texte ?? "");
    if (el.tagName === "SELECT") {
      const opt = [...el.options].find((o) => o.text.trim().toLowerCase() === texte.toLowerCase()) ||
        [...el.options].find((o) => o.text.toLowerCase().includes(texte.toLowerCase()) || o.value === texte);
      if (!opt) return { erreur: "Option introuvable dans la liste : " + texte };
      el.value = opt.value;
    } else if (el.isContentEditable) {
      if (!d.ajouter) document.execCommand("selectAll", false);
      document.execCommand("insertText", false, texte);
    } else if (el.type === "checkbox" || el.type === "radio") {
      const voulu = !/^(non|false|0|off|décoch)/i.test(texte);
      if (el.checked !== voulu) el.click();
    } else {
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const regler = Object.getOwnPropertyDescriptor(proto, "value").set;
      regler.call(el, d.ajouter ? el.value + texte : texte); // passe par le vrai réglage de valeur (React, Vue…)
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    if (d.entree) {
      if (!permis.connexion && pageMdp) {
        return { ok: true, attention: "Texte écrit, mais Entrée non envoyée : page de connexion (CONNEXION_PROTEGEE)." };
      }
      // Entrée envoie un message ou valide un formulaire : réservé à la personne sans le droit envoi_ia (01/12/2026)
      if (!permis.envoi) {
        return { ok: true, attention: "Texte écrit, mais Entrée non envoyée (ENVOI_PROTEGE) : la personne n'a pas autorisé l'IA à envoyer seule. Si c'est bien ce qu'elle t'a demandé, propose de l'activer pour cette séance (outil Autoriser, reglage=envoi_ia, raison = ce que tu envoies et à qui), ou demande-lui d'envoyer elle-même (outil AToi). Pour aller à une adresse, utilise l'action ouvrir." };
      }
      for (const t of ["keydown", "keypress", "keyup"]) {
        el.dispatchEvent(new KeyboardEvent(t, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
      }
      if (el.form && el.form.requestSubmit) {
        try { el.form.requestSubmit(); } catch (e) {}
      }
    }
    return { ok: true };
  }
  if (d.action === "defiler") {
    el.scrollIntoView({ block: "center" });
    return { ok: true };
  }
  return { erreur: "Action inconnue dans la page : " + d.action };
}

function pgTexte(d) {
  const z = d.selecteur ? document.querySelector(d.selecteur) : document.body;
  if (!z) return { erreur: "Zone introuvable : " + d.selecteur };
  const t = (z.innerText || "").replace(/\n{3,}/g, "\n\n");
  const debut = Number(d.depuis) || 0;
  const max = Math.min(Number(d.max) || 20000, 60000);
  return { titre: document.title, adresse: location.href, texte: t.slice(debut, debut + max), longueur: t.length, suite: debut + max < t.length ? debut + max : null };
}

function pgDefiler(d) {
  if (d.vers === "debut") scrollTo(0, 0);
  else if (d.vers === "fin") scrollTo(0, document.documentElement.scrollHeight);
  else scrollBy(0, Number(d.dy) || (d.vers === "haut" ? -innerHeight * 0.8 : innerHeight * 0.8));
  return { defilement: Math.round((scrollY / Math.max(1, document.documentElement.scrollHeight - innerHeight)) * 100) };
}

function pgContient(cherche) {
  const c = String(cherche).toLowerCase();
  return location.href.toLowerCase().includes(c) || (document.body?.innerText || "").toLowerCase().includes(c);
}

async function dansLaPage(t, func, args) {
  verifierOnglet(t);
  if (t.discarded) {
    // Chrome a mis l'onglet en veille (économie de mémoire) : on le recharge en arrière-plan, sans l'afficher
    await chrome.tabs.reload(t.id);
    t = await attendreChargement(t.id, 30, null);
    if (t.discarded || t.status !== "complete") throw new Error("ONGLET_EN_VEILLE: l'onglet ne s'est pas rechargé ; affiche-le (action onglet) puis relis-le.");
  }
  let r;
  try {
    [r] = await chrome.scripting.executeScript({ target: { tabId: t.id }, func, args });
  } catch (e) {
    if (/Cannot access|permission/i.test(String(e))) {
      let permis = false;
      try { permis = await chrome.permissions.contains({ origins: [new URL(t.url).origin + "/*"] }); } catch (x) {}
      throw new Error(permis
        ? "PAGE_INACCESSIBLE: Chrome refuse l'accès à cette page (" + new URL(t.url).hostname + ") : " + String(e).slice(0, 160)
        : "ACCES_AUX_SITES: l'extension n'a pas le droit de lire " + new URL(t.url).hostname + ". La personne doit régler « Accès aux sites » sur « Sur tous les sites » dans chrome://extensions → Pocketgeist Desktop → Détails (outil AToi).");
    }
    throw e;
  }
  if (!r || r.result === undefined || r.result === null) throw new Error("La page n'a pas répondu (rien n'a été fait).");
  if (r.result && r.result.erreur) throw new Error(r.result.erreur);
  return r.result;
}

// ---------- les demandes de Pocketgeist Desktop ----------

async function traiter(d) {
  const permis = d.permis || {};
  switch (d.action) {
    case "onglets": {
      const liste = await chrome.tabs.query({});
      const [actif] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
      return liste.map((t) => ({ onglet: t.id, titre: (t.title || "").slice(0, 120), adresse: sansJeton(t.url).slice(0, 300),
        affiche: !!(actif && t.id === actif.id), fenetre: t.windowId, chargement: t.status !== "complete" }));
    }
    case "onglet": {
      verifierOnglet(await chrome.tabs.get(Number(d.onglet)));
      const t = await chrome.tabs.update(Number(d.onglet), { active: true });
      await chrome.windows.update(t.windowId, { focused: true });
      return { onglet: t.id, titre: t.title, adresse: t.url };
    }
    case "ouvrir": {
      if (interdite(d.adresse)) throw new Error("PAGE_PROTEGEE: l'extension n'ouvre que des pages web (http, https), jamais Pocketgeist, les pages du navigateur ni la boutique d'extensions.");
      let t, avant = null;
      if (d.nouvel_onglet) t = await chrome.tabs.create({ url: d.adresse, active: true });
      else {
        const c = await ongletCible(d);
        avant = c.url;
        t = await chrome.tabs.update(c.id, { url: d.adresse });
      }
      t = await attendreChargement(t.id, 30, avant || "about:blank");
      return { onglet: t.id, titre: t.title, adresse: t.url, chargement: t.status !== "complete" };
    }
    case "fermer_onglet": {
      const t = await ongletCible(d);
      if (interdite(t.url) && /^https?:/i.test(t.url || "")) throw new Error("PAGE_PROTEGEE: cet onglet n'est pas à toi, il reste ouvert.");
      await chrome.tabs.remove(t.id);
      return { ferme: t.id };
    }
    case "retour": {
      const t = await ongletCible(d);
      await chrome.tabs.goBack(t.id);
      const u = await attendreChargement(t.id, 15, t.url);
      return { onglet: u.id, titre: u.title, adresse: u.url };
    }
    case "lire": {
      const t = await ongletCible(d);
      return Object.assign({ onglet: t.id }, await dansLaPage(t, pgLire, [d]));
    }
    case "texte": {
      const t = await ongletCible(d);
      return Object.assign({ onglet: t.id }, await dansLaPage(t, pgTexte, [d]));
    }
    case "cliquer":
    case "ecrire": {
      const t = await ongletCible(d);
      const r = await dansLaPage(t, pgAgir, [d, permis]);
      await new Promise((ok) => setTimeout(ok, 600)); // la page réagit (menu, chargement)
      const apres = await attendreChargement(t.id, 10, null);
      return Object.assign({}, r, { adresse: apres.url, titre: apres.title });
    }
    case "defiler": {
      const t = await ongletCible(d);
      if (d.n || d.selecteur || d.texte) return dansLaPage(t, pgAgir, [Object.assign({}, d, { action: "defiler" }), permis]);
      return dansLaPage(t, pgDefiler, [d]);
    }
    case "attendre": {
      const t = await ongletCible(d);
      const fin = Date.now() + Math.min(Number(d.secondes) || 30, 200) * 1000;
      while (Date.now() < fin) {
        try {
          const u = await chrome.tabs.get(t.id);
          if (u.status === "complete" && (await dansLaPage(u, pgContient, [d.jusqu_a]))) return { trouve: true, adresse: u.url, titre: u.title };
        } catch (e) {}
        await new Promise((r) => setTimeout(r, 700));
      }
      return { trouve: false };
    }
    case "script": {
      if (!permis.script) throw new Error("CONSOLE_PROTEGEE: lancer du code dans une page web n'est pas autorisé (outil Autoriser, reglage=console_ia).");
      const t = await ongletCible(d);
      verifierOnglet(t);
      const code = String(d.code || "");
      // userScripts : le code passe même sur les pages qui interdisent eval (Chrome 135+, « Autoriser les scripts
      // utilisateur » dans les détails de l'extension) ; sinon dans la page elle-même
      const borner = (v) => {
        let texte;
        try { texte = JSON.stringify(v); } catch (e) { texte = String(v); }
        return texte && texte.length > 200000 ? texte.slice(0, 200000) + "… (tronqué)" : v;
      };
      if (chrome.userScripts && chrome.userScripts.execute) {
        let reponses = null;
        try {
          reponses = await chrome.userScripts.execute({ target: { tabId: t.id }, js: [{ code: "(async () => {" + code + "\n})()" }], world: "MAIN" });
        } catch (e) {
          reponses = null; // scripts utilisateur pas autorisés : on passe par la page (le code n'a pas tourné)
        }
        if (reponses) {
          const [r] = reponses;
          if (r && r.error) throw new Error(String(r.error).slice(0, 600)); // le code a tourné et a échoué : jamais relancé
          return { resultat: borner(r ? r.result : null) };
        }
      }
      const [r] = await chrome.scripting.executeScript({
        target: { tabId: t.id }, world: "MAIN",
        func: async (c) => {
          try { return { v: await (0, eval)("(async () => {" + c + "\n})()") }; } catch (e) { return { e: String(e), csp: e instanceof EvalError }; }
        },
        args: [code],
      });
      if (r && r.result && r.result.e) {
        throw new Error(r.result.csp ? "SCRIPT_BLOQUE: cette page interdit le code ajouté (le script n'a pas tourné). Il faut activer « Autoriser les scripts utilisateur » dans chrome://extensions → Pocketgeist Desktop → Détails (à faire par la personne)." : r.result.e);
      }
      return { resultat: borner(r && r.result ? r.result.v : null) };
    }
    case "telechargements": {
      const depuis = d.depuis ? new Date(d.depuis * 1000).toISOString() : undefined;
      const fin = Date.now() + Math.min(Number(d.attendre) || 0, 200) * 1000;
      for (;;) {
        const liste = await chrome.downloads.search({ orderBy: ["-startTime"], limit: 10, startedAfter: depuis });
        const sortie = liste.map((x) => ({ fichier: x.filename, etat: x.state, octets: x.bytesReceived, total: x.totalBytes,
          adresse: (x.finalUrl || x.url || "").slice(0, 200), debut: x.startTime, erreur: x.error || undefined }));
        const enCours = sortie.some((x) => x.etat === "in_progress");
        if (!d.attendre || (sortie.length && !enCours) || Date.now() > fin) return sortie;
        await new Promise((r) => setTimeout(r, 1000));
      }
    }
    default:
      throw new Error("Action inconnue : " + d.action);
  }
}
