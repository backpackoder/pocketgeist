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
    let reponse;
    try {
      reponse = { id: demande.id, ok: true, resultat: await traiter(demande) };
    } catch (e) {
      reponse = { id: demande.id, ok: false, erreur: String((e && e.message) || e).slice(0, 600) };
    }
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(reponse));
  };
}

// le service de l'extension peut s'endormir : un réveil toutes les 30 s le relance et refait la connexion
chrome.alarms.create("pocketgeist", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(() => relier());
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
  if (["127.0.0.1", "localhost", "[::1]"].includes(u.hostname) && (u.port === "8000" || u.pathname.startsWith("/pocketgeist"))) return true;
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
  const sensible = (el) => el.type === "password" || /^(cc-|one-time-code|current-password|new-password)/i.test(el.getAttribute("autocomplete") || "") ||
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
      if (el.type === "password") x.mot_de_passe = true;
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
    page_de_connexion: !!document.querySelector("input[type=password]"),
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
  const pageMdp = !!document.querySelector("input[type=password]");
  const nom = (el.innerText || el.value || el.getAttribute("aria-label") || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
  const motConnexion = permis.mots_connexion ? new RegExp(permis.mots_connexion, "i").test(nom) : false;
  const refusConnexion = { erreur: "CONNEXION_PROTEGEE: c'est la validation d'une page de connexion et la personne n'a pas autorisé l'IA à se connecter à ses comptes. Demande-lui de valider elle-même (outil AToi, element=« " + (nom || "Se connecter").slice(0, 40) + " »), ou propose de l'autoriser (outil Autoriser, reglage=connexion_ia)." };
  if (d.action === "cliquer") {
    const envoi = el.type === "submit" || el.type === "image" || (el.tagName === "BUTTON" && (!el.type || el.type === "submit") && el.form);
    // comme à l'écran : sur une page avec un mot de passe, un bouton d'envoi ou au nom de connexion (« Suivant »…) est refusé
    if (!permis.connexion && pageMdp && (envoi || motConnexion)) return refusConnexion;
    // envoyer, payer, supprimer, publier : réservé à la personne sans le droit envoi_ia (01/12/2026)
    const libelle = nom.replace(/[.…!?: ]+$/, "").trim(); // même fin retirée que protections.FIN_DE_LIBELLE
    if (permis.mots_envoi && !permis.envoi && new RegExp(permis.mots_envoi, "i").test(libelle))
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
    if (el.type === "password" && !permis.mdp) {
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
  if (d.vers === "haut" || d.vers === "debut") scrollTo(0, 0);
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
