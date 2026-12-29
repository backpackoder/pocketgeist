/**
 * Connecteur Pocketgeist sur Cloudflare (Workers + Durable Objects) : l'appli d'une IA (Claude, ChatGPT, Gemini, Le Chat) pilote les appareils Pocketgeist
 * (téléphones Android, et PC avec Pocketgeist Desktop) par UN seul connecteur (…/mcp ; …/pc/mcp reste valable).
 *
 * - Le téléphone (Pocketgeist, réglage « Connecteur ») s'inscrit une fois (POST /appareil/inscription → identifiant +
 *   secret), puis garde une connexion WebSocket sortante (GET /appareil/ws) : rien à ouvrir chez l'utilisateur.
 * - Pour relier un compte Claude, l'utilisateur demande un code dans Pocketgeist (POST /appareil/code), ajoute le
 *   connecteur dans l'appli Claude (adresse …/mcp) et tape ce code sur la page de connexion (OAuth + PKCE).
 * - Les outils (lire l'écran, appuyer, écrire…) sont ici ; chaque geste est envoyé au téléphone, qui l'exécute avec
 *   toutes les protections de Pocketgeist (halo, bulle, pause au toucher, réglages protégés) et répond.
 * - Seules des applis d'IA connues peuvent se relier (RETOURS) ; secrets et jetons ne sont gardés qu'en empreinte (SHA-256) ;
 *   rien de ce qui passe (écran, textes) n'est enregistré.
 */

import { ICONE_PNG, ICONE_SVG } from "./icone.js";

/** Les applis d'IA qui peuvent se relier (27/12/2026 : plus seulement Claude), reconnues à l'adresse où elles reçoivent
 *  l'autorisation. Cette adresse est chez elles : personne ne peut se faire passer pour l'une d'elles, et le nom montré à la
 *  personne vient d'ici, jamais de ce que le client déclare. Une appli en plus = une ligne ici, avec sa source.
 *  ChatGPT : developers.openai.com/apps-sdk/build/auth ; Gemini : developers.google.com/connected-apps/mcp/oauth ;
 *  Le Chat (Mistral) : adresse constatée par plusieurs serveurs MCP publics (non publiée par Mistral). */
const RETOURS = [
  ["Claude", /^https:\/\/claude\.(ai|com)\/api\/mcp\/auth_callback$/],
  ["ChatGPT", /^https:\/\/chatgpt\.com\/(connector_platform_oauth_redirect|connector\/oauth\/[A-Za-z0-9_-]{1,128})$/],
  ["Gemini", /^https:\/\/oauth-redirect(-sandbox|-test)?\.googleusercontent\.com\/[ra]\/[A-Za-z0-9_-]{1,160}$/],
  ["Le Chat", /^https:\/\/callback\.mistral\.ai\/v1\/integrations_auth\/oauth2_callback$/],
];
/** L'IA à qui appartient cette adresse de retour, ou "" si elle n'est pas permise. */
export function iaDuRetour(uri) { const u = String(uri || ""); return (RETOURS.find(([, re]) => re.test(u)) || [""])[0]; }
const DUREE_DEMANDE = 300; // une demande de connexion attend la réponse du téléphone 5 minutes
const DUREE_CODE = 120, DUREE_AUTORISATION = 300, DUREE_ACCES = 3600, DUREE_RENOUV = 90 * 86400, ESSAIS_MAX = 5, LOT_MAX = 20;
const APPELS_MINUTE = 240;
const ECHECS_GLOBAL = 30, ECHECS_IP = 10, INSCRIPTIONS_IP = 30;
// Comptes Pocketgeist (16/12/2026) : un e-mail et un code reçu par mail relient les appareils d'une même personne.
// L'adresse n'est gardée qu'en empreinte (et une forme masquée « t•••@gmail.com » pour l'affichage) ; le code n'est
// gardé qu'en empreinte, 10 minutes, 5 essais. Envois : au plus 5 par adresse et 10 par réseau par heure, 250 par jour
// pour tout le connecteur (offre gratuite de Brevo : 300 par jour).
const DUREE_CODE_COMPTE = 600, ESSAIS_COMPTE = 5, ENVOIS_ADRESSE_H = 5, ENVOIS_IP_H = 10, ENVOIS_JOUR = 250;
const EXPEDITEUR = "pocketgeist.app@outlook.com"; // adresse gratuite : Brevo refuse proton.me (DMARC strict, 16/12/2026)

// ---------------------------------------------------------------------------------------------------------------
// Utilitaires
const enc = new TextEncoder();
async function empreinte(v) {
  const h = await crypto.subtle.digest("SHA-256", enc.encode(v));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function aleatoire(n = 32) {
  const b = crypto.getRandomValues(new Uint8Array(n));
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function code6() { return String(crypto.getRandomValues(new Uint32Array(1))[0] % 1000000).padStart(6, "0"); }
function json(obj, statut = 200, entetes = {}) {
  return new Response(JSON.stringify(obj), { status: statut, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...entetes } });
}
function html(t, statut = 200) { return new Response(t, { status: statut, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } }); }
function echap(s) { return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
async function s256(v) {
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(v)));
  return btoa(String.fromCharCode(...h)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
/** L'adresse e-mail telle qu'on la compare (minuscules, sans espaces), ou "" si elle n'en est pas une. */
export function adresseNormale(v) {
  const a = String(v || "").trim().toLowerCase();
  return a.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(a) ? a : "";
}
/** La forme affichée d'une adresse : première lettre, puis le domaine (« t•••@gmail.com »). */
export function adresseMasquee(a) { const [n, dom] = a.split("@"); return (n[0] || "") + "•••@" + dom; }
const MAILS = {
  fr: { sujet: (c) => `${c} est ton code Pocketgeist`, corps: (c) => `Ton code Pocketgeist : <b style="font-size:24px;letter-spacing:4px">${c}</b><br><br>Il est valable 10 minutes. Si tu n'as rien demandé, ignore ce message : rien ne se passera.` },
  es: { sujet: (c) => `${c} es tu código de Pocketgeist`, corps: (c) => `Tu código de Pocketgeist: <b style="font-size:24px;letter-spacing:4px">${c}</b><br><br>Es válido 10 minutos. Si no has pedido nada, ignora este mensaje: no pasará nada.` },
  en: { sujet: (c) => `${c} is your Pocketgeist code`, corps: (c) => `Your Pocketgeist code: <b style="font-size:24px;letter-spacing:4px">${c}</b><br><br>It is valid for 10 minutes. If you did not ask for it, ignore this message: nothing will happen.` },
};
/** Envoie le code par Brevo (clé : secret BREVO_KEY du Worker). Rien n'est gardé de l'envoi. */
async function envoyerCode(env, adresse, code, lang) {
  if (!env.BREVO_KEY) return false;
  const m = MAILS[lang] || MAILS.en;
  const r = await fetch("https://api.brevo.com/v3/smtp/email", { method: "POST",
    headers: { "api-key": env.BREVO_KEY, "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify({ sender: { name: "Pocketgeist", email: env.EXPEDITEUR || EXPEDITEUR }, to: [{ email: adresse }],
      subject: m.sujet(code), htmlContent: `<div style="font-family:system-ui,sans-serif;font-size:16px;color:#1c1630">${m.corps(code)}</div>` }) });
  return r.ok;
}
const registre = (env) => env.REGISTRE.get(env.REGISTRE.idFromName("registre"));
const appareil = (env, id) => env.APPAREIL.get(env.APPAREIL.idFromName(id));
/** Ferme les pages ouvertes chez ces appareils (écran, navigateur du cloud) : chacun les rouvre depuis Pocketgeist s'il est encore du compte. */
async function fermerPages(env, appareils) {
  await Promise.all((appareils || []).map((id) => rpc(tunnel(env, id), "/sessions_effacer", {}).catch(() => {})));
}
async function rpc(stub, chemin, corps) {
  const r = await stub.fetch("https://interne" + chemin, { method: "POST", body: JSON.stringify(corps || {}) });
  return r.json();
}

// ---------------------------------------------------------------------------------------------------------------
// Point d'entrée
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const base = url.origin;
    BASE = base;
    const p = url.pathname;
    if (env.SEULEMENT_CLOUDS && !p.startsWith("/c/")) return new Response("inconnu", { status: 404 });
    try {
      if (p === "/favicon.ico" || p === "/icon.png" || p === "/apple-touch-icon.png")
        return new Response(Uint8Array.from(atob(ICONE_PNG), (c) => c.charCodeAt(0)), { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } });
      if (p === "/icon.svg") return new Response(ICONE_SVG, { headers: { "content-type": "image/svg+xml", "cache-control": "public, max-age=86400" } });
      if (p === "/" ) return html(`<link rel="icon" href="/icon.png">` + `<p style="font-family:system-ui">👻 Connecteur Pocketgeist. Ajoute <b>${base}/mcp</b> comme connecteur personnalisé dans l'appli de ton IA (Claude, ChatGPT, Gemini, Le Chat).</p>`);
      if (p.startsWith("/.well-known/oauth-protected-resource"))
        return json({ resource: base + (p.endsWith("/pc/mcp") ? "/pc/mcp" : "/mcp"), authorization_servers: [base], bearer_methods_supported: ["header"] });
      if (p.startsWith("/.well-known/oauth-authorization-server"))
        return json({ issuer: base, authorization_endpoint: base + "/authorize", token_endpoint: base + "/token", registration_endpoint: base + "/register",
          response_types_supported: ["code"], grant_types_supported: ["authorization_code", "refresh_token"],
          code_challenge_methods_supported: ["S256"], token_endpoint_auth_methods_supported: ["none"] });
      // --- côté téléphone
      if (p === "/appareil/inscription" && req.method === "POST") {
        let d = {}; try { d = (await req.json()) || {}; } catch {}
        const r = await rpc(registre(env), "/inscrire", { genre: ["pc", "cloud"].includes(d.genre) ? d.genre : "telephone", nom: String(d.nom || "").slice(0, 40), ip: reseau(req) });
        return r.trop ? json({ erreur: "trop d'inscriptions depuis cette adresse : réessaie dans une heure" }, 429) : json(r);
      }
      if (p === "/appareil/ws") {
        const [id, secret] = authAppareil(req, url);
        const v = id ? await rpc(registre(env), "/verifier", { id, secret }) : { ok: false };
        // 410 : fiche effacée (« Couper toutes les connexions ») : l'appli oublie son identifiant et se réinscrit
        if (!v.ok) return new Response(v.inconnu ? "appareil inconnu" : "refusé", { status: v.inconnu ? 410 : 401 });
        const h = new Headers(req.headers); h.set("x-pg-appareil", id); // l'identité vérifiée ici, jamais celle que l'appareil dirait
        return appareil(env, id).fetch(new Request(req, { headers: h }));
      }
      if (p === "/appareil/code" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        // confirmer : l'appli confirmera la liaison elle-même après le code (versions du 01/12/2026 et suivantes)
        const r = await rpc(registre(env), "/code", { id, secret, confirmer: !!(d && d.confirmer) });
        return r.ok ? json({ code: r.code, expire_s: DUREE_CODE }) : json({ erreur: "refusé" }, 401);
      }
      if (p === "/appareil/comptes" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const r = await rpc(registre(env), "/comptes", { id, secret });
        return r.ok ? json({ comptes: r.comptes, ias: r.ias }) : json({ erreur: "refusé" }, 401);
      }
      if (p === "/appareil/approuver" && req.method === "POST") {
        // le téléphone (Pocketgeist) autorise la demande ouverte dans la page de connexion
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/approuver", { id, secret, d: String(d.demande || "") });
        return r.ok ? json({ ok: true, nom: r.nom }) : json({ erreur: r.raison || "refusé" }, r.raison ? 410 : 401);
      }
      if (p === "/appareil/refuser" && req.method === "POST") { // la personne a refusé la liaison sur son appareil
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/refuser", { id, secret, d: String(d.demande || "") });
        return r.ok ? json({ ok: true }) : json({ erreur: "refusé" }, 401);
      }
      if (p === "/appareil/demande" && req.method === "POST") { // le nom de l'IA qui demande : pas celui du lien, qu'on peut truquer
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/demande_lire", { id, secret, d: String(d.demande || "") });
        return r.ok ? json({ nom: r.nom }) : json({ erreur: "refusé" }, 401);
      }
      if (p === "/appareil/nom" && req.method === "POST") { // l'appareil donne son nom (sans écraser celui choisi par la personne)
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/nommer", { id, secret, nom: String(d.nom || "") });
        return r.ok ? json({ ok: true }) : json({ erreur: "refusé" }, 401);
      }
      // --- comptes Pocketgeist (16/12/2026) : e-mail + code reçu par mail ; l'appareil qui se connecte rejoint le compte
      if (p === "/compte/code" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        return await demanderCode(env, req, String(d.email || ""), String(d.langue || ""), { id, secret });
      }
      if (p === "/compte/connexion" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const email = adresseNormale(d.email);
        if (!email) return json({ erreur: "adresse" }, 400);
        const r = await rpc(registre(env), "/compte_lier", { id, secret, email_h: await empreinte(email), masque: adresseMasquee(email),
          code: String(d.code || "").replace(/\s/g, ""), ip: reseau(req) });
        await fermerPages(env, r.anciens); // passé d'un compte à un autre : l'ancien n'y a plus accès (28/12/2026)
        return r.ok ? json({ ok: true, compte: r.masque }) : json({ erreur: r.raison || "refusé" }, r.raison === "trop" ? 429 : 401);
      }
      if (p === "/compte/appareils" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const r = await rpc(registre(env), "/compte_appareils", { id, secret });
        if (!r.ok) return json({ erreur: "refusé" }, 401);
        // un cloud est en ligne quand son tunnel est ouvert ; un téléphone ou un PC, quand sa liaison l'est
        // « partage » : son tunnel est ouvert, les autres appareils du compte peuvent ouvrir sa page (un cloud) ou voir et
        // piloter son écran (un téléphone ou un PC qui l'a permis) (16/12/2026)
        await Promise.all(r.appareils.map(async (a) => {
          const t = a.id !== id && !!(await rpc(tunnel(env, a.id), "/en_ligne", {}).catch(() => ({}))).ok;
          a.partage = t;
          a.en_ligne = a.id === id || t || (a.genre !== "cloud" && !!(await rpc(appareil(env, a.id), "/en_ligne", {}).catch(() => ({}))).ok);
        }));
        return json({ compte: r.masque, appareils: r.appareils });
      }
      if (p === "/compte/retirer" && req.method === "POST") { // se déconnecter du compte, ou retirer un autre appareil du compte
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/compte_retirer", { id, secret, autre: String(d.appareil || "") });
        await fermerPages(env, r.appareils);
        return r.ok ? json({ ok: true }) : json({ erreur: "refusé" }, 401);
      }
      if (p === "/compte/renommer" && req.method === "POST") { // le nom d'un appareil du compte (sans « appareil » : celui qui demande)
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const r = await rpc(registre(env), "/compte_renommer", { id, secret, autre: String(d.appareil || ""), nom: String(d.nom || "") });
        return r.ok ? json({ ok: true, nom: r.nom }) : json({ erreur: r.raison || "refusé" }, r.raison ? 400 : 401);
      }
      // --- tunnel d'un cloud (16/12/2026) : le kit s'y branche ; les appareils du même compte ouvrent sa page
      if (p === "/tunnel/source") {
        const [id, secret] = authAppareil(req, url);
        const v = id ? await rpc(registre(env), "/verifier", { id, secret }) : { ok: false };
        if (!v.ok) return new Response("refusé", { status: 401 });
        return tunnel(env, id).fetch(new Request("https://interne/source", req));
      }
      if (p === "/compte/ouvrir" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const d = await req.json().catch(() => ({}));
        const cible = String(d.appareil || "");
        const r = await rpc(registre(env), "/compte_ouvrir", { id, secret, cible });
        if (!r.ok) return json({ erreur: r.raison || "refusé" }, 403);
        if (!(await rpc(tunnel(env, cible), "/en_ligne", {})).ok) return json({ erreur: "hors_ligne" }, 409);
        // l'appli Android garde une page tant que son adresse ne change pas : elle reçoit tout de suite l'adresse des clouds.
        // Les autres gardent celle du connecteur (le PC jusqu'à la version 155 n'accepte qu'elle) et suivent le renvoi.
        const ou = env.CLOUDS && r.genre === "telephone" ? env.CLOUDS : base;
        return json({ url: ou + "/c/" + cible + "/?pgt=" + encodeURIComponent(r.ticket) });
      }
      const mc = p.match(/^\/c\/([A-Za-z0-9_-]{8,64})(\/.*)?$/);
      if (mc) {
        // la page d'un cloud vient de chez quelqu'un : elle ne partage jamais l'adresse de la page de connexion (27/12/2026).
        // CLOUDS : l'adresse du second Worker (wrangler.clouds.toml) ; sans lui (son propre connecteur), tout reste ici.
        if (env.CLOUDS && !env.SEULEMENT_CLOUDS) return req.method === "GET" ? Response.redirect(env.CLOUDS + p + url.search, 302) : json({ erreur: "inconnu" }, 404);
        // aucun programme installé dans le navigateur (service worker) : il pourrait agir sur les autres pages de cette adresse
        if ((req.headers.get("service-worker") || "").toLowerCase() === "script") return new Response("refusé", { status: 403 });
        const cible = mc[1], reste = mc[2] || "/", prefixe = "/c/" + cible;
        if (!mc[2]) return Response.redirect(base + prefixe + "/" + url.search, 302);
        const billet = url.searchParams.get("pgt");
        if (billet) { // billet à usage unique (60 s) : il devient un cookie de session limité à ce cloud
          const r = await rpc(registre(env), "/ticket_utiliser", { ticket: billet, cible });
          if (!r.ok) return html("Lien expiré : rouvre cet appareil depuis Pocketgeist.", 403);
          const { jeton } = await rpc(tunnel(env, cible), "/session_creer", { de: r.de || "" });
          url.searchParams.delete("pgt");
          return new Response(null, { status: 302, headers: { location: prefixe + reste + url.search,
            "set-cookie": `pgc=${jeton}; Path=${prefixe}/; Max-Age=43200; HttpOnly; Secure; SameSite=Lax`, "cache-control": "no-store" } });
        }
        const r2 = new Request(req);
        r2.headers.set("x-pg-chemin", reste + url.search);
        r2.headers.set("x-pg-base", prefixe);
        return tunnel(env, cible).fetch(r2);
      }
      if (p === "/appareil/revoquer" && req.method === "POST") {
        const [id, secret] = authAppareil(req, url);
        const r = await rpc(registre(env), "/revoquer", { id, secret });
        await fermerPages(env, r.appareils);
        if (r.ok) await rpc(appareil(env, id), "/fermer", {}).catch(() => {}); // liaison fermée : l'appli repart à neuf
        return r.ok ? json({ ok: true }) : json({ erreur: "refusé" }, 401);
      }
      // --- OAuth
      if (p === "/register" && req.method === "POST") {
        const d = await req.json().catch(() => ({}));
        const retours = (Array.isArray(d?.redirect_uris) ? d.redirect_uris : []).filter((r) => typeof r === "string" && iaDuRetour(r)).slice(0, 10);
        if (!retours.length) return json({ error: "invalid_redirect_uri", error_description: "Applis permises : " + RETOURS.map(([n]) => n).join(", ") }, 400);
        const r = await rpc(registre(env), "/client", { redirect_uris: retours, client_name: iaDuRetour(retours[0]), ip: reseau(req) });
        if (r.trop) return json({ error: "too_many_requests" }, 429);
        return json({ client_id: r.client_id, redirect_uris: retours, token_endpoint_auth_method: "none",
          grant_types: ["authorization_code", "refresh_token"], response_types: ["code"], client_name: String(d.client_name || "").slice(0, 80) }, 201);
      }
      if (p === "/authorize") return autoriser(req, env, url);
      if (p === "/authorize/etat") {
        // la page attend que le téléphone autorise ; une fois autorisé, elle repart vers l'appli de l'IA
        const r = await rpc(registre(env), "/demande_etat", { d: url.searchParams.get("d") || "" });
        if (!r.ok) return json({ fin: true, refusee: !!r.refusee });
        if (!r.pret) return json({ pret: false });
        const retour = new URL(r.redirect_uri);
        retour.searchParams.set("code", r.code_oauth);
        if (r.state) retour.searchParams.set("state", r.state);
        return json({ pret: true, url: retour.toString() });
      }
      if (p === "/token" && req.method === "POST") {
        const f = Object.fromEntries(new URLSearchParams(await req.text()));
        const r = await rpc(registre(env), "/jeton", { ...f, verif: f.code_verifier ? await s256(f.code_verifier) : "" });
        return json(r.erreur ? { error: r.erreur } : r, r.erreur ? 400 : 200);
      }
      // --- MCP
      if (p === "/mcp" || p === "/pc/mcp") {
        if (req.method !== "POST") return json({ erreur: "POST seulement" }, 405, { allow: "POST" });
        const auth = req.headers.get("authorization") || "";
        const r = auth.startsWith("Bearer ") ? await rpc(registre(env), "/acces", { jeton: auth.slice(7).trim() }) : {};
        if (r.trop) return json({ error: "too_many_requests", error_description: "Trop d'appels en une minute : attends un peu." }, 429, { "retry-after": "60" });
        if (!r.groupe) return json({ error: "invalid_token" }, 401, { "www-authenticate": `Bearer resource_metadata="${base}/.well-known/oauth-protected-resource${p === "/pc/mcp" ? "/pc/mcp" : ""}"` });
        let msg;
        try { msg = await req.json(); } catch { return json({ jsonrpc: "2.0", error: { code: -32700, message: "JSON invalide" } }, 400); }
        const lot = Array.isArray(msg) ? msg : [msg];
        // chaque appel compte dans la limite par minute : un lot ne sert pas à la contourner
        if (lot.length > LOT_MAX || lot.some((m) => !m || typeof m !== "object")) return json({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "Lot refusé" } }, 400);
        // une session MCP par conversation : l'identifiant est donné à l'initialisation et renvoyé ensuite par le client
        const init = lot.some((m) => m && m.method === "initialize");
        const sessionMcp = init ? aleatoire(12) : (req.headers.get("mcp-session-id") || "");
        const ctx = { env, groupe: r.groupe, seance: sessionMcp, ia: r.ia };
        const reps = [];
        for (const m of lot) { const x = await traiterMcp(m, ctx); if (x) reps.push(x); }
        const entetes = init ? { "mcp-session-id": sessionMcp } : {};
        if (!reps.length) return new Response(null, { status: 202, headers: entetes });
        return json(Array.isArray(msg) ? reps : reps[0], 200, entetes);
      }
      return json({ erreur: "inconnu" }, 404);
    } catch (e) {
      return json({ erreur: "interne", detail: String(e && e.message || e).slice(0, 200) }, 500);
    }
  },
};

/** Le réseau de la personne, pour les limites : son adresse IPv4, ou le bloc /64 de son adresse IPv6 (27/12/2026 : chaque
 *  adresse d'un même bloc comptait à part, les limites ne limitaient rien). Exportée pour les tests. */
export function reseauDe(ip) {
  const a = String(ip || "").toLowerCase();
  if (!a.includes(":")) return a;
  const v4 = a.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
  if (v4) return v4[1];
  const [g, d] = a.split("::"), debut = g ? g.split(":") : [], fin = d ? d.split(":") : [];
  const tout = a.includes("::") ? [...debut, ...Array(Math.max(0, 8 - debut.length - fin.length)).fill("0"), ...fin] : debut;
  return tout.slice(0, 4).map((x) => x.replace(/^0+(?=.)/, "") || "0").join(":") + "::/64";
}
const reseau = (req) => reseauDe(req.headers.get("cf-connecting-ip"));

function authAppareil(req, url) {
  const a = req.headers.get("authorization") || "";
  const v = a.startsWith("Bearer ") ? a.slice(7) : ""; // jamais dans l'adresse : elle finit dans les journaux (01/12/2026)
  const i = v.indexOf(":");
  return i > 0 ? [v.slice(0, i), v.slice(i + 1)] : [null, null];
}

/** Envoie un code de compte : demandé par un appareil (auth) ou par la page de connexion de l'appli Claude (sans appareil). */
async function codeCompte(env, req, brut, lang, auth) {
  const email = adresseNormale(brut);
  if (!email) return { ok: false, raison: "adresse" };
  const r = await rpc(registre(env), "/compte_code", { ...(auth || {}), sans_appareil: !auth, email_h: await empreinte(email),
    ip: reseau(req), jour: new Date().toISOString().slice(0, 10) });
  if (!r.ok) return { ok: false, raison: r.raison || "refusé" };
  const l = ["fr", "es", "en"].includes(lang) ? lang : langue(req).lang;
  if (!(await envoyerCode(env, email, r.code, l))) return { ok: false, raison: "envoi" };
  return { ok: true, compte: adresseMasquee(email) };
}
async function demanderCode(env, req, brut, lang, auth) {
  const r = await codeCompte(env, req, brut, lang, auth);
  if (!r.ok) return json({ erreur: r.raison }, { adresse: 400, trop: 429, envoi: 502, inconnu: 410 }[r.raison] || 401);
  return json({ ok: true, compte: r.compte, expire_s: DUREE_CODE_COMPTE });
}

// ---------------------------------------------------------------------------------------------------------------
// Page de connexion (le code vient de l'appli Pocketgeist)
// Page de connexion dans la langue du navigateur (français, espagnol, sinon anglais)
export const TEXTES = {
  fr: { lang: "fr", compte_intro: "Ou avec ton compte Pocketgeist : tous les appareils de ce compte seront reliés.", compte_bouton: "Recevoir un code par e-mail", email: "ton@adresse.fr",
        compte_envoye: (m) => `Code envoyé à ${m}, valable 10 minutes.`, compte_valider: "Se connecter", compte_vide: "Aucun appareil dans ce compte : connecte d'abord un appareil dans Pocketgeist (Réglages → Compte).",
        compte_trop: "Trop de demandes : réessaie dans une heure.", compte_envoi: "L'e-mail n'a pas pu partir : réessaie plus tard.", adresse: "Adresse e-mail non valable.",
        intro: (n) => `${n} demande à piloter tes appareils avec Pocketgeist.`, ouvrir: "Ouvrir Pocketgeist pour autoriser",
        attente: "En attente de ta réponse dans Pocketgeist…", pc: "Avec un code : dans Pocketgeist (sur ton téléphone ou ton PC) : Réglages → Applis reliées → une IA à relier → « Afficher un code », puis tape-le ici (valable 2 minutes).",
        bouton: "Autoriser avec le code", code_tel: "Voir mon code dans Pocketgeist", ou_code: "Ou avec un code : ouvre Pocketgeist, copie le code, reviens ici et colle-le.", faux: "Code faux ou expiré.", trop: "Trop d'essais : demande un nouveau code dans Pocketgeist.", ton_ia: "Ton IA",
        confirmer: (n) => `Code bon. Pour relier ${n}, confirme maintenant dans Pocketgeist, sur l'appareil qui a affiché le code.`,
        refuse: "Refusé sur l'appareil : rien n'est relié.", expire: "Pas de réponse de l'appareil : recommence depuis l'appli de ton IA." },
  es: { lang: "es", compte_intro: "O con tu cuenta de Pocketgeist: se vincularán todos los dispositivos de esta cuenta.", compte_bouton: "Recibir un código por correo", email: "tu@correo.es",
        compte_envoye: (m) => `Código enviado a ${m}, válido 10 minutos.`, compte_valider: "Iniciar sesión", compte_vide: "No hay ningún dispositivo en esta cuenta: conecta primero un dispositivo en Pocketgeist (Ajustes → Cuenta).",
        compte_trop: "Demasiadas solicitudes: vuelve a intentarlo dentro de una hora.", compte_envoi: "No se ha podido enviar el correo: inténtalo más tarde.", adresse: "Dirección de correo no válida.",
        intro: (n) => `${n} pide controlar tus dispositivos con Pocketgeist.`, ouvrir: "Abrir Pocketgeist para permitir",
        attente: "Esperando tu respuesta en Pocketgeist…", pc: "Con un código: en Pocketgeist (en tu teléfono o tu PC): Ajustes → Apps vinculadas → una IA por vincular → « Mostrar un código », y escríbelo aquí (válido 2 minutos).",
        bouton: "Permitir con el código", code_tel: "Ver mi código en Pocketgeist", ou_code: "O con un código: abre Pocketgeist, copia el código, vuelve aquí y pégalo.", faux: "Código incorrecto o caducado.", trop: "Demasiados intentos: pide un código nuevo en Pocketgeist.", ton_ia: "Tu IA",
        confirmer: (n) => `Código correcto. Para vincular ${n}, confírmalo ahora en Pocketgeist, en el dispositivo que mostró el código.`,
        refuse: "Rechazado en el dispositivo: no se ha vinculado nada.", expire: "Sin respuesta del dispositivo: vuelve a empezar desde la app de tu IA." },
  en: { lang: "en", compte_intro: "Or with your Pocketgeist account: all the devices of this account will be linked.", compte_bouton: "Get a code by email", email: "you@example.com",
        compte_envoye: (m) => `Code sent to ${m}, valid for 10 minutes.`, compte_valider: "Sign in", compte_vide: "No device in this account yet: first sign in on a device in Pocketgeist (Settings → Account).",
        compte_trop: "Too many requests: try again in an hour.", compte_envoi: "The email could not be sent: try again later.", adresse: "Invalid email address.",
        intro: (n) => `${n} asks to control your devices with Pocketgeist.`, ouvrir: "Open Pocketgeist to allow",
        attente: "Waiting for your answer in Pocketgeist…", pc: "With a code: in Pocketgeist (on your phone or PC): Settings → Linked apps → an AI to link → « Show a code », then type it here (valid 2 minutes).",
        bouton: "Allow with the code", code_tel: "See my code in Pocketgeist", ou_code: "Or with a code: open Pocketgeist, copy the code, come back here and paste it.", faux: "Wrong or expired code.", trop: "Too many attempts: get a new code in Pocketgeist.", ton_ia: "Your AI",
        confirmer: (n) => `Code accepted. To link ${n}, confirm now in Pocketgeist, on the device that showed the code.`,
        refuse: "Declined on the device: nothing is linked.", expire: "No answer from the device: start again from your AI's app." },
};
function langue(req) {
  const l = (req.headers.get("accept-language") || "").toLowerCase();
  const premiere = l.split(",")[0] || "";
  return premiere.startsWith("fr") ? TEXTES.fr : premiere.startsWith("es") ? TEXTES.es : TEXTES.en;
}
export const PAGE = (t, cache, erreur, nom, demande, android) => `<!doctype html><html lang="${t.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pocketgeist</title><link rel="icon" href="/icon.png"><link rel="apple-touch-icon" href="/icon.png"><style>body{background:#14111f;color:#f2eeff;font-family:system-ui,sans-serif;display:flex;justify-content:center;padding:40px 16px}
.c{max-width:420px;background:#1e1a2e;border:1px solid #3a3360;border-radius:20px;padding:28px}h1{font-size:22px;margin:0 0 12px}p{color:#c9c2e6;line-height:1.5}.e{color:#ff8a8a}.p{font-size:14px;color:#a79fc9}
.o{display:block;text-align:center;text-decoration:none;margin:18px 0 6px;padding:16px;font-size:17px;border-radius:14px;background:#b39dff;color:#14111f;font-weight:600}
input{font-size:30px;letter-spacing:10px;text-align:center;width:100%;padding:14px 10px;border-radius:16px;border:1px solid #3a3360;background:#14111f;color:#fff;box-sizing:border-box;outline:none;transition:border-color .15s}
input:focus{border-color:#7c5cfa}input::placeholder{color:#4a4370}
button{margin-top:12px;width:100%;padding:15px;font-size:16px;font-weight:600;border:0;border-radius:16px;background:#7c5cfa;color:#fff;cursor:pointer}
.s{display:block;text-align:center;text-decoration:none;margin:4px 0 16px;padding:14px;font-size:16px;border-radius:16px;border:1px solid #7c5cfa;color:#b39dff;font-weight:600}
hr{border:0;border-top:1px solid #3a3360;margin:22px 0}input.m{font-size:17px;letter-spacing:0;text-align:left}</style></head>
<body><div class="c"><h1><img src="/icon.svg" width="34" height="34" style="vertical-align:middle;border-radius:9px;margin-right:8px">Pocketgeist</h1><p>${echap(t.intro(nom))}</p>
${demande ? `<a class="o" href="pocketgeist://approuver?d=${echap(demande)}&amp;n=${encodeURIComponent(nom)}">${t.ouvrir}</a><p class="p" id="att">${t.attente}</p>
<script>let n=0;const i=setInterval(async()=>{if(document.hidden&&n>10)return;if(++n>200){clearInterval(i);return}try{const r=await (await fetch("/authorize/etat?d=${demande}")).json();if(r.pret){clearInterval(i);location.href=r.url}if(r.fin){clearInterval(i);document.getElementById("att").textContent=""}}catch(e){}},2000)</script>` : ""}
<hr><p class="p">${android ? t.ou_code : t.pc}</p>${android ? `<a class="s" href="pocketgeist://code">${t.code_tel}</a>` : ""}${erreur ? `<p class="e">${echap(erreur)}</p>` : ""}<form method="post" action="/authorize">${cache}
<input name="code_tel" inputmode="numeric" autocomplete="one-time-code" maxlength="9" placeholder="••••••" autofocus>
<button type="submit">${t.bouton}</button></form>
<hr><p class="p">${t.compte_intro}</p><form method="post" action="/authorize">${cache}
<input class="m" name="email" type="email" autocomplete="email" maxlength="254" placeholder="${t.email}" required>
<button type="submit">${t.compte_bouton}</button></form></div></body></html>`;

// Connexion par le compte : le code reçu par e-mail
export const PAGE_COMPTE = (t, cache, email, masque, erreur) => PAGE(t, "", "", "", "", false).split("<hr>")[0].replace(/<p>[^]*?<\/p>\s*$/, "") +
  `<p>${echap(t.compte_envoye(masque))}</p>${erreur ? `<p class="e">${echap(erreur)}</p>` : ""}<form method="post" action="/authorize">${cache}
<input type="hidden" name="email" value="${echap(email)}"><input name="code_compte" inputmode="numeric" autocomplete="one-time-code" maxlength="9" placeholder="••••••" autofocus>
<button type="submit">${t.compte_valider}</button></form></div></body></html>`;

const ATTENTE = (t, nom, demande) => `<!doctype html><html lang="${t.lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pocketgeist</title><link rel="icon" href="/icon.png"><style>body{background:#14111f;color:#f2eeff;font-family:system-ui,sans-serif;display:flex;justify-content:center;padding:40px 16px}
.c{max-width:420px;background:#1e1a2e;border:1px solid #3a3360;border-radius:20px;padding:28px}h1{font-size:22px;margin:0 0 12px}p{color:#c9c2e6;line-height:1.5}.p{font-size:14px;color:#a79fc9}.e{color:#ff8a8a}</style></head>
<body><div class="c"><h1><img src="/icon.svg" width="34" height="34" style="vertical-align:middle;border-radius:9px;margin-right:8px">Pocketgeist</h1>
<p>${echap(t.confirmer(nom))}</p><p class="p" id="att">${t.attente}</p>
<script>let n=0;const i=setInterval(async()=>{if(++n>200){clearInterval(i);return}try{const r=await (await fetch("/authorize/etat?d=${demande}")).json();if(r.pret){clearInterval(i);location.href=r.url}
if(r.fin){clearInterval(i);const a=document.getElementById("att");a.className="e";a.textContent=r.refusee?${JSON.stringify(t.refuse)}:${JSON.stringify(t.expire)}}}catch(e){}},2000)</script></div></body></html>`;

async function autoriser(req, env, url) {
  const params = req.method === "POST" ? Object.fromEntries(new URLSearchParams(await req.text())) : Object.fromEntries(url.searchParams);
  const { code_tel, email, code_compte, ...p } = params;
  if (p.response_type !== "code" || !iaDuRetour(p.redirect_uri) || p.code_challenge_method !== "S256" || !p.code_challenge || Object.values(p).some((v) => v.length > 2000))
    return html("Demande refusée : cette appli d'IA n'est pas reconnue par Pocketgeist.", 400);
  const cli = await rpc(registre(env), "/client_lire", { client_id: p.client_id });
  if (!cli.ok || !cli.redirect_uris.includes(p.redirect_uri)) return html("Client inconnu.", 400);
  const cache = Object.entries(p).map(([k, v]) => `<input type="hidden" name="${echap(k)}" value="${echap(v)}">`).join("");
  const t = langue(req);
  const nom = iaDuRetour(p.redirect_uri); // jamais le nom que le client se donne
  if (req.method !== "POST") {
    const dem = await rpc(registre(env), "/demande", { client_id: p.client_id, redirect_uri: p.redirect_uri, challenge: p.code_challenge, state: p.state, nom });
    return html(PAGE(t, cache, "", nom, dem.d, /android|windows/i.test(req.headers.get("user-agent") || "")));
  }
  if (email !== undefined) { // avec le compte Pocketgeist : d'abord le code par e-mail, puis ce code
    const adr = adresseNormale(email), ip = reseau(req);
    const msg = { adresse: t.adresse, trop: t.compte_trop, envoi: t.compte_envoi, vide: t.compte_vide, code: t.faux };
    if (!adr) return html(PAGE(t, cache, t.adresse, nom, "", false), 400);
    if (code_compte === undefined) {
      const r = await codeCompte(env, req, adr, t.lang, null);
      if (!r.ok) return html(PAGE(t, cache, msg[r.raison] || t.compte_envoi, nom, "", false), r.raison === "trop" ? 429 : 200);
      return html(PAGE_COMPTE(t, cache, adr, r.compte, ""));
    }
    const r = await rpc(registre(env), "/compte_autoriser", { email_h: await empreinte(adr), code: String(code_compte).replace(/\s/g, ""), ip,
      client_id: p.client_id, redirect_uri: p.redirect_uri, challenge: p.code_challenge });
    if (!r.ok) return r.raison === "code" ? html(PAGE_COMPTE(t, cache, adr, adresseMasquee(adr), t.faux))
      : html(PAGE(t, cache, msg[r.raison] || t.faux, nom, "", false), r.raison === "trop" ? 403 : 200);
    const retour = new URL(p.redirect_uri);
    retour.searchParams.set("code", r.code_oauth);
    if (p.state) retour.searchParams.set("state", p.state);
    return Response.redirect(retour.toString(), 302);
  }
  const r = await rpc(registre(env), "/echanger_code", { code: String(code_tel || "").replace(/\s/g, ""), client_id: p.client_id,
    redirect_uri: p.redirect_uri, challenge: p.code_challenge, state: p.state, nom, ip: reseau(req) });
  if (!r.ok) return html(PAGE(t, cache, r.trop ? t.trop : t.faux, nom, "", /android|windows/i.test(req.headers.get("user-agent") || "")), r.trop ? 403 : 200);
  if (r.attente) {
    // l'appareil demande la confirmation à la personne ; la page attend sa réponse, puis repart vers l'appli de l'IA
    await rpc(appareil(env, r.app), "/appel", { methode: "liaison/confirmer", params: { demande: r.attente, nom }, delai: 8 }).catch(() => {});
    return html(ATTENTE(t, nom, r.attente));
  }
  const retour = new URL(p.redirect_uri);
  retour.searchParams.set("code", r.code_oauth);
  if (p.state) retour.searchParams.set("state", p.state);
  return Response.redirect(retour.toString(), 302);
}

// Inscriptions (appareils, clients OAuth) : au plus INSCRIPTIONS_IP par adresse et par heure (01/12/2026 : sinon une
// boucle remplit le stockage et use l'offre gratuite de tout le monde). L'adresse n'est gardée qu'en empreinte, 1 heure.
export async function inscriptionPermise(s, ip, t) {
  if (!ip) return true;
  const k = "limite:inscr:" + (await empreinte(ip));
  const l = ((await s.get(k)) || []).filter((x) => t - x < 3600_000);
  if (l.length >= INSCRIPTIONS_IP) return false;
  l.push(t);
  await s.put(k, l);
  return true;
}

// Limites des codes faux (stockage clé → liste d'instants) ; exportées pour les tests
export async function limiteAtteinte(s, ip, t) {
  const g = ((await s.get("limite:global")) || []).filter((x) => t - x < 60_000);
  if (g.length >= ECHECS_GLOBAL) return true;
  if (!ip) return false;
  const l = ((await s.get("limite:ip:" + (await empreinte(ip)))) || []).filter((x) => t - x < 600_000);
  return l.length >= ECHECS_IP;
}
export async function noterEchec(s, ip, t) {
  const g = ((await s.get("limite:global")) || []).filter((x) => t - x < 60_000);
  g.push(t);
  await s.put("limite:global", g.slice(-ECHECS_GLOBAL * 2));
  if (ip) {
    const k = "limite:ip:" + (await empreinte(ip));  // l'adresse n'est gardée que sous forme d'empreinte, 10 minutes
    const l = ((await s.get(k)) || []).filter((x) => t - x < 600_000);
    l.push(t);
    await s.put(k, l.slice(-ECHECS_IP * 2));
  }
}

/** Au plus n envois dans la fenêtre (ms) pour cette clé ; compte l'envoi s'il est permis. Exportée pour les tests. */
export async function envoiPermis(s, cle, n, fenetre, t = Date.now()) {
  const k = "limite:envoi:" + cle;
  const l = ((await s.get(k)) || []).filter((x) => t - x < fenetre);
  if (l.length >= n) return false;
  l.push(t); await s.put(k, l);
  return true;
}
const groupeDuCompte = (h) => "compte-" + h.slice(0, 32);

// ---------------------------------------------------------------------------------------------------------------
// Registre : appareils, clients OAuth, codes et jetons (un seul objet, stockage SQLite)
export class Registre {
  constructor(state) { this.s = state.storage; this.essais = new Map(); this.cadence = new Map(); }
  // Codes à 6 chiffres : on ne peut pas les deviner en essayant beaucoup (27/11/2026). Les essais par client ne
  // suffisent pas (n'importe qui peut créer des clients) : au plus ECHECS_GLOBAL codes faux par minute pour tout le
  // connecteur, et ECHECS_IP par adresse en 10 minutes sur la page de connexion ; au-delà, refus le temps que ça passe.
  // Les compteurs sont dans le stockage (01/12/2026) : un redémarrage du connecteur ne les remet plus à zéro.
  /** Le nombre d'essais de ce client ou de cette connexion ; oublié 10 minutes après le premier. */
  essai(cle) {
    const t = Date.now();
    for (const [k, v] of this.essais) if (t - v.depuis > 600_000) this.essais.delete(k);
    const e = this.essais.get(cle) || { n: 0, depuis: t };
    e.n++; this.essais.set(cle, e);
    return e.n;
  }
  async bloque(ip) { return limiteAtteinte(this.s, ip, Date.now()); }
  async echec(ip) { return noterEchec(this.s, ip, Date.now()); }
  async nouveauGroupe(app, g = aleatoire(16)) {
    if (await this.s.get("groupe:" + g)) return g;
    await this.s.put("groupe:" + g, { appareils: [], dernier: {}, cree: Date.now() / 1000 });
    await this.ajouter(g, app);
    return g;
  }
  async ajouter(g, app) {
    const grp = await this.s.get("groupe:" + g);
    if (!grp.appareils.includes(app)) { grp.appareils.push(app); await this.s.put("groupe:" + g, grp); }
    const idx = (await this.s.get("appgroupes:" + app)) || [];
    if (!idx.includes(g)) { idx.push(g); await this.s.put("appgroupes:" + app, idx); }
  }
  async retirer(g, app) {
    const grp = await this.s.get("groupe:" + g);
    const idx = ((await this.s.get("appgroupes:" + app)) || []).filter((x) => x !== g);
    await this.s.put("appgroupes:" + app, idx);
    if (!grp) return;
    grp.appareils = grp.appareils.filter((x) => x !== app);
    if (grp.appareils.length) { await this.s.put("groupe:" + g, grp); return; }
    await this.s.delete("groupe:" + g); // plus aucun appareil : la connexion est coupée (jetons supprimés)
    for (const prefixe of ["jeton:", "renouv:"]) {
      const tout = await this.s.list({ prefix: prefixe });
      for (const [k, v] of tout) if (v.groupe === g) await this.s.delete(k);
    }
  }
  /** Code de compte : bon, pas expiré, 5 essais au plus ; effacé dès qu'il a servi ou qu'il a trop échoué. */
  async verifierCodeCompte(d) {
    if (await this.bloque(d.ip)) return { ok: false, raison: "trop" };
    const k = "ccode:" + (d.email_h || "");
    const c = await this.s.get(k);
    if (!c || c.expire < Date.now() / 1000) { await this.echec(d.ip); return { ok: false, raison: "code" }; }
    if (c.h !== (await empreinte(String(d.code || "") + d.email_h))) {
      c.essais++; await this.echec(d.ip);
      if (c.essais >= ESSAIS_COMPTE) { await this.s.delete(k); return { ok: false, raison: "trop" }; }
      await this.s.put(k, c);
      return { ok: false, raison: "code" };
    }
    await this.s.delete(k);
    return { ok: true };
  }
  async quitterCompte(id) {
    const app = await this.s.get("app:" + id);
    if (!app || !app.compte) return;
    const k = "compte:" + app.compte, c = await this.s.get(k);
    if (c) {
      c.appareils = c.appareils.filter((x) => x !== id);
      if (c.appareils.length) await this.s.put(k, c); else await this.s.delete(k); // plus d'appareil : le compte disparaît
    }
    await this.retirer(groupeDuCompte(app.compte), id);
    delete app.compte; await this.s.put("app:" + id, app);
  }
  /** L'appli d'IA qui se sert de cette connexion, et jusqu'à quand (son jeton de renouvellement). */
  async noterIa(g, ia, expire) {
    const grp = await this.s.get("groupe:" + g);
    if (!grp || !grp.ias && grp.dernier && Object.keys(grp.dernier).length) return; // ancienne fiche : complétée par /comptes
    grp.ias = { ...(grp.ias || {}), [ia || "Claude"]: expire };
    await this.s.put("groupe:" + g, grp);
  }
  async appareilsDe(g) {
    const grp = await this.s.get("groupe:" + (g || ""));
    if (!grp) return [];
    const out = [];
    for (const id of grp.appareils) {
      const a = await this.s.get("app:" + id);
      if (a) out.push({ id, genre: a.genre || "telephone", nom: a.nom || "", dernier: (grp.dernier || {})[a.genre || "telephone"] === id, dernier_tous: (grp.dernier || {}).tous === id });
    }
    return out;
  }
  // Ménage toutes les heures : codes, demandes, autorisations et jetons expirés sont effacés (27/11/2026) ; rien
  // d'expiré ne reste stocké (page de confidentialité).
  async alarm() {
    const maintenant = Date.now() / 1000;
    let n = 0;
    for (const prefixe of ["code:", "ccode:", "ticket:", "demande:", "auth:", "jeton:", "renouv:"]) {
      const tout = await this.s.list({ prefix: prefixe });
      for (const [k, v] of tout) if (v && v.expire && v.expire < maintenant) { await this.s.delete(k); n++; }
    }
    for (const [k, v] of await this.s.list({ prefix: "limite:" })) { // compteurs : 10 minutes (codes faux), 1 heure (inscriptions, envois), 1 jour (envois du jour)
      const garde = k.startsWith("limite:envoi:jour:") ? 86400_000 : 3600_000;
      if (!Array.isArray(v) || !v.some((x) => Date.now() - x < garde)) { await this.s.delete(k); n++; }
    }
    // clients OAuth jamais utilisés (24 h), appareils jamais reliés à aucune connexion (30 jours) : effacés (01/12/2026).
    // Un appareil effacé reçoit 410 à sa prochaine liaison et se réinscrit tout seul.
    for (const [k, v] of await this.s.list({ prefix: "client:" }))
      if (v && v.utilise === false && v.cree && v.cree < maintenant - 86400) { await this.s.delete(k); n++; } // les anciens (sans le champ) restent
    for (const [k, v] of await this.s.list({ prefix: "app:" })) {
      if (!v || !v.menage || !v.cree || v.cree > maintenant - 30 * 86400) continue; // seulement ceux inscrits depuis le 01/12/2026
      const id = k.slice(4);
      if (!((await this.s.get("appgroupes:" + id)) || []).length) { await this.s.delete(k); await this.s.delete("appgroupes:" + id); n++; }
    }
    console.log(`ménage : ${n} entrées expirées effacées`);
    await this.s.setAlarm(Date.now() + 3600_000);
  }

  async fetch(req) {
    if (!this.menage) { this.menage = true; if (!(await this.s.getAlarm())) await this.s.setAlarm(Date.now() + 60_000); }
    const p = new URL(req.url).pathname;
    const d = await req.json().catch(() => ({}));
    const maintenant = Date.now() / 1000;
    const okApp = async () => { const a = await this.s.get("app:" + d.id); return a && a.secret === (await empreinte(d.secret || "")); };
    switch (p) {
      case "/inscrire": {
        if (!(await inscriptionPermise(this.s, d.ip, Date.now()))) return json({ trop: true });
        const id = aleatoire(12), secret = aleatoire(32);
        await this.s.put("app:" + id, { secret: await empreinte(secret), cree: maintenant, genre: ["pc", "cloud"].includes(d.genre) ? d.genre : "telephone", nom: d.nom || "", menage: true });
        return json({ appareil_id: id, secret });
      }
      case "/genre": { const a = await this.s.get("app:" + d.id); return json({ genre: (a && a.genre) || "telephone" }); }
      case "/verifier": return json({ ok: await okApp(), inconnu: !(await this.s.get("app:" + d.id)) });
      case "/code": {
        if (!(await okApp())) return json({ ok: false });
        const code = code6();
        await this.s.put("code:" + code, { app: d.id, confirmer: !!d.confirmer, expire: maintenant + DUREE_CODE });
        return json({ ok: true, code });
      }
      case "/revoquer": {
        if (!(await okApp())) return json({ ok: false });
        // l'appareil quitte toutes ses connexions ; une connexion sans appareil perd ses jetons (d'accès ET de
        // renouvellement : sinon l'appli Claude pourrait se reconnecter toute seule)
        const moi = await this.s.get("app:" + d.id), cpt = moi.compte && (await this.s.get("compte:" + moi.compte));
        const appareils = (cpt && cpt.appareils) || [d.id];
        await this.quitterCompte(d.id); // son compte Pocketgeist aussi
        for (const g of (await this.s.get("appgroupes:" + d.id)) || []) await this.retirer(g, d.id);
        await this.s.delete("appgroupes:" + d.id);
        for (const prefixe of ["jeton:", "renouv:", "code:", "auth:"]) {
          const tout = await this.s.list({ prefix: prefixe });
          for (const [k, v] of tout) if (v.app === d.id && !v.groupe) await this.s.delete(k);
        }
        // la fiche de l'appareil (type, nom, empreinte du secret) est effacée aussi : rien ne reste de lui ici ;
        // l'appli oublie son identifiant et se réinscrit à neuf si son connecteur reste allumé (27/11/2026)
        await this.s.delete("app:" + d.id);
        return json({ ok: true, appareils });
      }
      case "/comptes": {
        if (!(await okApp())) return json({ ok: false });
        // les applis d'IA de chaque connexion sont notées dans sa fiche (noterIa) : relire tous les jetons du connecteur à chaque
        // demande coûtait le carré du nombre d'utilisateurs ; une connexion d'avant le 27/12/2026 est complétée une seule fois
        const siens = (await this.s.get("appgroupes:" + d.id)) || [], ias = new Set();
        let n = 0, tout = null;
        for (const g of siens) {
          const grp = await this.s.get("groupe:" + g);
          if (!grp) continue;
          n++;
          if (!grp.ias) {
            tout = tout || (await this.s.list({ prefix: "renouv:" }));
            grp.ias = {};
            for (const [, v] of tout) if (v.groupe === g && v.expire > maintenant) grp.ias[v.ia || "Claude"] = Math.max(v.expire, grp.ias[v.ia || "Claude"] || 0);
            await this.s.put("groupe:" + g, grp);
          }
          for (const [nom, expire] of Object.entries(grp.ias)) if (expire > maintenant) ias.add(nom);
        }
        return json({ ok: true, comptes: n, ias: [...ias] });
      }
      case "/client": {
        if (!(await inscriptionPermise(this.s, d.ip, Date.now()))) return json({ trop: true });
        const id = aleatoire(18);
        await this.s.put("client:" + id, { redirect_uris: d.redirect_uris, nom: d.client_name, cree: maintenant, utilise: false });
        return json({ client_id: id });
      }
      case "/client_lire": {
        const c = await this.s.get("client:" + (d.client_id || ""));
        return json(c ? { ok: true, redirect_uris: c.redirect_uris, nom: c.nom || "" } : { ok: false });
      }
      case "/demande": {
        const id = aleatoire(16);
        await this.s.put("demande:" + id, { client_id: d.client_id, redirect_uri: d.redirect_uri, challenge: d.challenge, state: d.state || "",
          nom: d.nom || "", expire: maintenant + DUREE_DEMANDE });
        return json({ d: id });
      }
      case "/demande_etat": {
        const g = await this.s.get("demande:" + (d.d || ""));
        if (!g || g.expire < maintenant) return json({ ok: false });
        if (g.refusee) { await this.s.delete("demande:" + d.d); return json({ ok: false, refusee: true }); }
        if (!g.code_oauth) return json({ ok: true, pret: false });
        await this.s.delete("demande:" + d.d);
        return json({ ok: true, pret: true, code_oauth: g.code_oauth, redirect_uri: g.redirect_uri, state: g.state });
      }
      case "/refuser": {
        if (!(await okApp())) return json({ ok: false });
        const g = await this.s.get("demande:" + (d.d || ""));
        if (g && (!g.app || g.app === d.id) && !g.code_oauth) { g.refusee = true; await this.s.put("demande:" + d.d, g); }
        return json({ ok: true });
      }
      case "/demande_lire": {
        if (!(await okApp())) return json({ ok: false });
        const g = await this.s.get("demande:" + (d.d || ""));
        return json(g && g.expire >= maintenant ? { ok: true, nom: g.nom || "" } : { ok: false });
      }
      case "/approuver": {
        if (!(await okApp())) return json({ ok: false });
        const g = await this.s.get("demande:" + (d.d || ""));
        if (!g || g.expire < maintenant || g.code_oauth || g.refusee) return json({ ok: false, raison: "expiree" });
        // après un code : seul l'appareil qui l'a montré peut confirmer (01/12/2026)
        if (g.app && g.app !== d.id) return json({ ok: false, raison: "expiree" });
        if (g.relier) { // « relier » depuis la conversation : l'appareil rejoint la connexion
          if (!(await this.s.get("groupe:" + g.relier))) return json({ ok: false, raison: "expiree" });
          const a = await this.s.get("app:" + d.id);
          if (a && g.nom_appareil) { a.nom = g.nom_appareil; await this.s.put("app:" + d.id, a); }
          await this.ajouter(g.relier, d.id);
          await this.s.delete("demande:" + d.d);
          return json({ ok: true, nom: g.nom });
        }
        const code_oauth = aleatoire(32);
        await this.s.put("auth:" + code_oauth, { app: d.id, client_id: g.client_id, redirect_uri: g.redirect_uri, challenge: g.challenge, expire: maintenant + DUREE_AUTORISATION });
        g.code_oauth = code_oauth;
        await this.s.put("demande:" + d.d, g);
        return json({ ok: true, nom: g.nom });
      }
      case "/echanger_code": {
        const n = this.essai(d.client_id);
        if (n > ESSAIS_MAX || await this.bloque(d.ip)) return json({ ok: false, trop: true });
        const c = await this.s.get("code:" + d.code);
        if (!c || c.expire < maintenant) { await this.echec(d.ip); return json({ ok: false }); }
        await this.s.delete("code:" + d.code);
        this.essais.delete(d.client_id);
        if (c.confirmer) {
          // le code seul ne suffit plus : l'appareil qui l'a montré demande « Autoriser ? » à la personne (01/12/2026).
          // Deviner un code ne relie donc rien : il faudrait aussi que la personne accepte sur son appareil.
          const id = aleatoire(16);
          await this.s.put("demande:" + id, { client_id: d.client_id, redirect_uri: d.redirect_uri, challenge: d.challenge, state: d.state || "",
            nom: d.nom || "", app: c.app, expire: maintenant + DUREE_DEMANDE });
          return json({ ok: true, attente: id, app: c.app });
        }
        const code_oauth = aleatoire(32);
        await this.s.put("auth:" + code_oauth, { app: c.app, client_id: d.client_id, redirect_uri: d.redirect_uri, challenge: d.challenge, expire: maintenant + DUREE_AUTORISATION });
        return json({ ok: true, code_oauth });
      }
      case "/jeton": {
        let app, groupe, ia;
        if (d.grant_type === "authorization_code") {
          const a = await this.s.get("auth:" + (d.code || ""));
          await this.s.delete("auth:" + (d.code || ""));
          if (!a || a.expire < maintenant || a.client_id !== d.client_id || a.redirect_uri !== d.redirect_uri || a.challenge !== d.verif) return json({ erreur: "invalid_grant" });
          app = a.app; groupe = a.groupe; ia = iaDuRetour(a.redirect_uri); // par un compte : la connexion du compte (tous ses appareils)
        } else if (d.grant_type === "refresh_token") {
          const k = "renouv:" + (await empreinte(d.refresh_token || ""));
          const r = await this.s.get(k);
          await this.s.delete(k);
          if (!r || r.expire < maintenant) return json({ erreur: "invalid_grant" });
          app = r.app; groupe = r.groupe; ia = r.ia || "Claude"; // avant le 27/12/2026 : Claude seulement
        } else return json({ erreur: "unsupported_grant_type" });
        if (groupe) { if (!(await this.s.get("groupe:" + groupe))) return json({ erreur: "invalid_grant" }); }
        else {
          if (!(await this.s.get("app:" + app))) return json({ erreur: "invalid_grant" });
          // nouvelle autorisation = nouvelle connexion ; jeton d'avant la fusion = la connexion « ancien-<appareil> »
          groupe = await this.nouveauGroupe(app, d.grant_type === "refresh_token" ? "ancien-" + app : undefined);
        }
        const acces = aleatoire(32), renouv = aleatoire(32);
        await this.s.put("jeton:" + (await empreinte(acces)), { groupe, ia, expire: maintenant + DUREE_ACCES });
        if (d.client_id) { const cl = await this.s.get("client:" + d.client_id); if (cl && !cl.utilise) { cl.utilise = true; await this.s.put("client:" + d.client_id, cl); } }
        await this.s.put("renouv:" + (await empreinte(renouv)), { groupe, ia, expire: maintenant + DUREE_RENOUV });
        await this.noterIa(groupe, ia, maintenant + DUREE_RENOUV);
        return json({ access_token: acces, token_type: "Bearer", expires_in: DUREE_ACCES, refresh_token: renouv });
      }
      case "/acces": {
        const k = "jeton:" + (await empreinte(d.jeton || ""));
        const j = await this.s.get(k);
        if (!j || j.expire <= maintenant) return json({});
        if (!j.groupe) { // jeton d'avant la fusion (un seul appareil) : il devient une connexion
          if (!(await this.s.get("app:" + j.app))) return json({});
          j.groupe = await this.nouveauGroupe(j.app, "ancien-" + j.app); await this.s.put(k, j);
        }
        // au plus APPELS_MINUTE par connexion : une IA en boucle ne consomme pas l'offre gratuite de tout le monde (en mémoire : rien à écrire)
        const c = this.cadence.get(j.groupe), min = Math.floor(maintenant / 60);
        if (!c || c.min !== min) { if (this.cadence.size > 5000) this.cadence.clear(); this.cadence.set(j.groupe, { min, n: 1 }); }
        else if (++c.n > APPELS_MINUTE) return json({ trop: true });
        return (await this.s.get("groupe:" + j.groupe)) ? json({ groupe: j.groupe, ia: j.ia || "Claude" }) : json({});
      }
      // --- comptes Pocketgeist : codes envoyés par mail, appareils rattachés au compte
      case "/compte_code": {
        if (!d.sans_appareil && !(await okApp())) return json({ ok: false, ...((await this.s.get("app:" + d.id)) ? {} : { raison: "inconnu" }) }); // l'appli se réinscrit
        if (!d.email_h) return json({ ok: false, raison: "adresse" });
        if (!(await envoiPermis(this.s, "adresse:" + d.email_h, ENVOIS_ADRESSE_H, 3600_000)) ||
            !(await envoiPermis(this.s, "ip:" + (await empreinte(d.ip || "")), ENVOIS_IP_H, 3600_000)) ||
            !(await envoiPermis(this.s, "jour:" + (d.jour || ""), ENVOIS_JOUR, 86400_000))) return json({ ok: false, raison: "trop" });
        const code = code6();
        await this.s.put("ccode:" + d.email_h, { h: await empreinte(code + d.email_h), expire: maintenant + DUREE_CODE_COMPTE, essais: 0 });
        return json({ ok: true, code });
      }
      case "/compte_lier": {
        if (!(await okApp())) return json({ ok: false });
        const v = await this.verifierCodeCompte(d);
        if (!v.ok) return json(v);
        const app = await this.s.get("app:" + d.id);
        let anciens = [];
        if (app.compte && app.compte !== d.email_h) { // un appareil n'a qu'un compte
          anciens = (await this.s.get("compte:" + app.compte))?.appareils || [d.id];
          await this.quitterCompte(d.id);
        }
        const k = "compte:" + d.email_h;
        const c = (await this.s.get(k)) || { appareils: [], cree: maintenant, masque: d.masque };
        if (!c.appareils.includes(d.id)) c.appareils.push(d.id);
        c.masque = d.masque || c.masque;
        await this.s.put(k, c);
        app.compte = d.email_h; await this.s.put("app:" + d.id, app);
        // l'appli Claude reliée par le compte voit tous ses appareils : ils sont dans la connexion du compte
        const g = groupeDuCompte(d.email_h);
        if (!(await this.s.get("groupe:" + g))) await this.s.put("groupe:" + g, { appareils: [], dernier: {}, cree: Date.now() / 1000, compte: d.email_h });
        await this.ajouter(g, d.id);
        return json({ ok: true, masque: c.masque, anciens });
      }
      case "/compte_appareils": {
        if (!(await okApp())) return json({ ok: false });
        const app = await this.s.get("app:" + d.id);
        const c = app.compte && (await this.s.get("compte:" + app.compte));
        if (!c) return json({ ok: true, masque: "", appareils: [] });
        const appareils = [];
        for (const id of c.appareils) {
          const a = await this.s.get("app:" + id);
          if (a) appareils.push({ id, genre: a.genre || "telephone", nom: a.nom || "", moi: id === d.id });
        }
        return json({ ok: true, masque: c.masque, appareils });
      }
      case "/compte_pairs": { // les autres appareils du même compte (appel interne : la liaison de l'appareil est déjà vérifiée)
        const app = await this.s.get("app:" + d.id);
        const c = app && app.compte && (await this.s.get("compte:" + app.compte));
        if (!c || !c.appareils.includes(d.id)) return json({ ok: false, appareils: [] });
        const appareils = [];
        for (const id of c.appareils) {
          const a = id !== d.id && (await this.s.get("app:" + id));
          if (a && a.genre !== "cloud") appareils.push({ id, genre: a.genre || "telephone", nom: a.nom || "" });
        }
        return json({ ok: true, moi: { id: d.id, genre: app.genre || "telephone", nom: app.nom || "" }, appareils });
      }
      case "/compte_retirer": {
        if (!(await okApp())) return json({ ok: false });
        const app = await this.s.get("app:" + d.id);
        if (!app.compte) return json({ ok: true });
        const cible = d.autre || d.id;
        const c = await this.s.get("compte:" + app.compte);
        if (!c || !c.appareils.includes(cible)) return json({ ok: false });
        const appareils = c.appareils; // tous : leurs pages ouvertes se ferment (celui qui part y avait peut-être accès)
        await this.quitterCompte(cible);
        return json({ ok: true, appareils });
      }
      case "/compte_renommer": { // soi-même, ou un autre appareil du même compte ; ce nom remplace celui d'avant partout
        if (!(await okApp())) return json({ ok: false });
        const nom = String(d.nom || "").replace(/[\u0000-\u001f\u007f]+/g, " ").trim().slice(0, 40);
        if (!nom) return json({ ok: false, raison: "nom" });
        const moi = await this.s.get("app:" + d.id), cible = d.autre || d.id;
        const a = cible === d.id ? moi : await this.s.get("app:" + cible);
        if (!moi.compte || !a || a.compte !== moi.compte) return json({ ok: false });
        a.nom = nom; await this.s.put("app:" + cible, a);
        return json({ ok: true, nom });
      }
      case "/compte_ouvrir": { // un appareil du compte demande à ouvrir la page d'un cloud du même compte
        if (!(await okApp())) return json({ ok: false });
        const moi = await this.s.get("app:" + d.id), cible = await this.s.get("app:" + (d.cible || ""));
        if (!moi || !moi.compte || !cible || cible.compte !== moi.compte) return json({ ok: false, raison: "compte" });
        if (d.cible === d.id) return json({ ok: false, raison: "moi" });
        const ticket = aleatoire(24);
        // « de » : le nom de l'appareil qui ouvre, montré sur l'appareil ouvert quand il demande l'accord
        await this.s.put("ticket:" + (await empreinte(ticket)), { cible: d.cible, de: String(moi.nom || "").slice(0, 40), expire: maintenant + 60 });
        return json({ ok: true, ticket, genre: moi.genre || "telephone" });
      }
      case "/ticket_utiliser": {
        const k = "ticket:" + (await empreinte(String(d.ticket || "")));
        const t = await this.s.get(k);
        await this.s.delete(k);
        const ok = !!t && t.expire >= maintenant && t.cible === d.cible;
        return json({ ok, de: ok ? t.de || "" : "" });
      }
      case "/compte_autoriser": { // page de connexion de l'appli Claude : e-mail + code → la connexion du compte
        const v = await this.verifierCodeCompte(d);
        if (!v.ok) return json(v);
        const c = await this.s.get("compte:" + d.email_h);
        if (!c || !c.appareils.length) return json({ ok: false, raison: "vide" });
        const code_oauth = aleatoire(32);
        await this.s.put("auth:" + code_oauth, { groupe: groupeDuCompte(d.email_h), client_id: d.client_id, redirect_uri: d.redirect_uri,
          challenge: d.challenge, expire: maintenant + DUREE_AUTORISATION });
        return json({ ok: true, code_oauth });
      }
      // --- une connexion (un ajout du connecteur dans l'appli Claude) = un ou plusieurs appareils reliés
      case "/groupe": return json({ appareils: await this.appareilsDe(d.groupe) });
      case "/relier": {
        const cle = "g:" + d.groupe, n = this.essai(cle);
        if (n > ESSAIS_MAX || await this.bloque("")) return json({ ok: false, trop: true });
        const c = await this.s.get("code:" + String(d.code || "").replace(/\s/g, ""));
        if (!c || c.expire < maintenant) { await this.echec(""); return json({ ok: false }); }
        await this.s.delete("code:" + String(d.code || "").replace(/\s/g, ""));
        this.essais.delete(cle);
        const a = await this.s.get("app:" + c.app);
        if (!a) return json({ ok: false });
        if (c.confirmer) {
          // applis récentes : le code seul ne relie rien ; l'appareil demande « Autoriser ? » (01/12/2026)
          const id = aleatoire(16);
          await this.s.put("demande:" + id, { relier: d.groupe, nom_appareil: d.nom ? String(d.nom).slice(0, 40) : "", nom: d.ia || "Claude",
            app: c.app, expire: maintenant + DUREE_DEMANDE });
          return json({ ok: true, attente: id, id: c.app, genre: a.genre || "telephone" });
        }
        if (d.nom) { a.nom = String(d.nom).slice(0, 40); await this.s.put("app:" + c.app, a); }
        await this.ajouter(d.groupe, c.app);
        return json({ ok: true, id: c.app, genre: a.genre || "telephone" });
      }
      case "/renommer": {
        const g = await this.s.get("groupe:" + d.groupe);
        if (!g || !g.appareils.includes(d.id)) return json({ ok: false });
        const a = await this.s.get("app:" + d.id);
        a.nom = String(d.nom || "").slice(0, 40); await this.s.put("app:" + d.id, a);
        return json({ ok: true });
      }
      case "/oublier": {
        const g = await this.s.get("groupe:" + d.groupe);
        if (!g || !g.appareils.includes(d.id)) return json({ ok: false });
        await this.retirer(d.groupe, d.id);
        return json({ ok: true });
      }
      case "/dernier": {
        const g = await this.s.get("groupe:" + d.groupe);
        if (g) { g.dernier = g.dernier || {}; g.dernier[d.genre] = d.id; g.dernier.tous = d.id; await this.s.put("groupe:" + d.groupe, g); }
        return json({ ok: true });
      }
      case "/outils_pc": { // les actions du PC de CETTE connexion, gardées pour quand il n'est pas en ligne (01/12/2026 :
        // une seule liste commune laissait le PC de quelqu'un écrire les consignes vues par tous les autres)
        if (!d.groupe) return json({ outils: [] });
        if (d.outils) { await this.s.put("outils_pc:" + d.groupe, d.outils); return json({ ok: true }); }
        return json({ outils: (await this.s.get("outils_pc:" + d.groupe)) || [] });
      }
      case "/nommer": { // l'appareil lui-même donne son nom (versions récentes de Pocketgeist)
        if (!(await okApp())) return json({ ok: false });
        const a = await this.s.get("app:" + d.id);
        if (!a.nom) { a.nom = String(d.nom || "").slice(0, 40); await this.s.put("app:" + d.id, a); }
        return json({ ok: true });
      }
    }
    return json({ erreur: "inconnu" }, 404);
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Appareil : garde la connexion WebSocket du téléphone et lui transmet les gestes
// La liaison en cours d'un appareil : la dernière ouverte. Cloudflare rend encore celles déjà fermées ici tant que l'autre
// côté n'a pas répondu (téléphone passé du Wi-Fi à la 4G) : elles ne comptent plus (28/12/2026).
const vivante = (liste) => liste.filter((w) => w.readyState === undefined || w.readyState === 1).pop();
// Plusieurs IA en même temps (29/12/2026) : chaque appareil du compte dit aux autres ce qu'une IA fait chez lui (jamais l'écran),
// pour qu'une seule bulle les montre toutes. De loin, on peut seulement ralentir l'IA : pause, arrêt, refus. ✓ et ▶ restent sur
// l'appareil où elle travaille. Rien n'est gardé après la liaison.
const ETATS_TRAVAIL = ["demande", "travaille", "pause", "a_toi", "question"];
const ORDRES_TRAVAIL = ["pause", "arret", "non"];
export function travauxPropres(liste) {
  const mot = (v, n) => String(v ?? "").replace(/[\u0000-\u001f\u007f]+/g, " ").trim().slice(0, n);
  return (Array.isArray(liste) ? liste : []).slice(0, 4).filter((t) => t && ETATS_TRAVAIL.includes(t.etat) && mot(t.cle, 40))
    .map((t) => ({ cle: mot(t.cle, 40), lieu: t.lieu === "fond" ? "fond" : "ecran", ia: mot(t.ia, 40), texte: mot(t.texte, 220), etat: t.etat }));
}
export class Appareil {
  constructor(state, env) { this.state = state; this.env = env; this.attente = new Map(); this.n = 0; this.cadence = [];
    state.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong")); }
  async fetch(req) {
    const url = new URL(req.url);
    if (req.headers.get("upgrade") === "websocket") {
      for (const ancien of this.state.getWebSockets()) try { ancien.close(1000, "remplacé"); } catch {}
      const [client, serveur] = Object.values(new WebSocketPair());
      this.state.acceptWebSocket(serveur);
      serveur.serializeAttachment({ id: req.headers.get("x-pg-appareil") || "" });
      return new Response(null, { status: 101, webSocket: client });
    }
    if (url.pathname === "/en_ligne") return json({ ok: !!vivante(this.state.getWebSockets()) });
    if (url.pathname === "/travaux") this.seulA = 0; // un autre appareil du compte vient d'arriver
    if (url.pathname === "/travaux") return json({ travaux: this.fiche(vivante(this.state.getWebSockets())).travaux || [] });
    if (url.pathname === "/pousser") { // un message sans réponse, seulement aux versions qui le comprennent
      const { methode, params } = await req.json();
      const ws = vivante(this.state.getWebSockets());
      if (!ws || !this.fiche(ws).suit) return json({ ok: false });
      ws.send(JSON.stringify({ method: methode, params }));
      return json({ ok: true });
    }
    if (url.pathname === "/fermer") { // fiche effacée : la liaison de l'appareil est coupée
      for (const w of this.state.getWebSockets()) { try { w.close(4401, "efface"); } catch (_) {} }
      return json({ ok: true });
    }
    if (url.pathname === "/appel") {
      const { methode, params, delai } = await req.json();
      const ws = vivante(this.state.getWebSockets());
      if (!ws) return json({ erreur: "L'appareil n'est pas connecté (Pocketgeist fermé, sans réseau, ou connecteur désactivé)." });
      const id = ++this.n;
      // minuteur annulé dès la réponse : en attente, il empêche l'objet de dormir et tout ce temps est compté dans l'offre gratuite
      const promesse = new Promise((ok) => {
        const m = setTimeout(() => { if (this.attente.delete(id)) ok({ erreur: "Le téléphone ne répond pas." }); }, (delai || 60) * 1000);
        this.attente.set(id, (r) => { clearTimeout(m); ok(r); });
      });
      ws.send(JSON.stringify({ id, method: methode, params: params || {} }));
      return json(await promesse);
    }
    return json({ erreur: "inconnu" }, 404);
  }
  async webSocketMessage(ws, message) {
    let d; try { d = JSON.parse(message); } catch { return; }
    if (d && Array.isArray(d.travaux)) return this.annoncerTravaux(ws, travauxPropres(d.travaux));
    if (d && d.ordre && typeof d.ordre === "object") return this.transmettreOrdre(ws, d.ordre);
    const ok = d && this.attente.get(d.id);
    if (ok) { this.attente.delete(d.id); ok(d); }
  }
  async webSocketClose(ws, code) {
    const f = this.fiche(ws);
    try { ws.close(code, "fin"); } catch {}
    // coupé pendant qu'une IA y travaillait : elle disparaît des autres bulles (sauf si l'appareil s'est déjà rebranché)
    if (f.travaux && f.travaux.length && !vivante(this.state.getWebSockets().filter((w) => w !== ws))) await this.diffuser(f.id, []);
  }
  /** Réseau tombé sans adieu : comme une liaison fermée, sinon son IA restait affichée chez les autres (29/12/2026). */
  webSocketError(ws) { return this.webSocketClose(ws, 1011); }
  fiche(ws) { try { return (ws && ws.deserializeAttachment()) || {}; } catch { return {}; } }
  /** 60 messages par minute au plus et par appareil : au-delà, ils sont ignorés (l'offre gratuite du connecteur). */
  tropVite() {
    const t = Date.now();
    this.cadence = this.cadence.filter((x) => t - x < 60_000);
    return this.cadence.push(t) > 60;
  }
  /** Ce que la liaison retient (Cloudflare : 2 Ko au plus) : des textes trop longs sont raccourcis plutôt que perdus. */
  retenir(ws, id, travaux) {
    try { ws.serializeAttachment({ id, suit: true, travaux }); }
    catch { ws.serializeAttachment({ id, suit: true, travaux: travaux.map((t) => ({ ...t, ia: t.ia.slice(0, 20), texte: t.texte.slice(0, 60) })) }); }
  }
  pairs(id) { return rpc(registre(this.env), "/compte_pairs", { id }).catch(() => ({ ok: false, appareils: [] })); }
  async annoncerTravaux(ws, travaux) {
    const f = this.fiche(ws);
    if (!f.id || this.tropVite()) return;
    const arrive = !f.suit;
    this.retenir(ws, f.id, travaux);
    // seul dans son compte : inutile de le redemander au registre à chaque phrase (offre gratuite) ; un appareil qui arrive
    // demande lui-même ce qui se passe ici
    if (!arrive && Date.now() - (this.seulA || 0) < 60_000) return;
    const r = arrive || travaux.length || (f.travaux || []).length ? await this.diffuser(f.id, travaux, !arrive || travaux.length > 0) : null;
    if (!arrive || !r || !r.ok) return;
    await Promise.all(r.appareils.map(async (a) => { // il vient d'arriver : ce qui se passe déjà chez les autres
      const t = (await rpc(appareil(this.env, a.id), "/travaux", {}).catch(() => ({}))).travaux || [];
      if (t.length) try { ws.send(JSON.stringify({ method: "autres/travaux", params: { appareil: a, travaux: t } })); } catch {}
    }));
  }
  async diffuser(id, travaux, dire = true) {
    const r = await this.pairs(id);
    this.seulA = r.ok && !r.appareils.length ? Date.now() : 0;
    if (r.ok && dire) await Promise.all(r.appareils.map((a) =>
      rpc(appareil(this.env, a.id), "/pousser", { methode: "autres/travaux", params: { appareil: r.moi, travaux } }).catch(() => {})));
    return r;
  }
  async transmettreOrdre(ws, o) {
    const f = this.fiche(ws);
    if (!f.id || !ORDRES_TRAVAIL.includes(o.quoi) || this.tropVite()) return;
    const r = await this.pairs(f.id);
    if (!r.ok || !r.appareils.some((a) => a.id === o.appareil)) return; // seulement un appareil du même compte
    await rpc(appareil(this.env, o.appareil), "/pousser",
      { methode: "autres/ordre", params: { quoi: o.quoi, cle: String(o.cle || "").slice(0, 40), de: r.moi.nom } }).catch(() => {});
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Outils MCP (mêmes noms et même comportement que l'outil MCP local `mcp/pocketgeist_mcp.py`)
class Erreur extends Error {}
// Le nom de l'IA (affiché dans la bulle) vient du jeton : l'appli à qui la personne a donné l'accès (RETOURS).
const nomIA = (ctx) => ctx.ia || "Claude";
let BASE = "";

async function notePersonne(stub) {
  const notes = [];
  if (stub.__attente > 3) notes.push(`⏸ Il a fallu attendre ${stub.__attente} s que la personne appuie sur ▶ (elle avait la main) : relis l'écran avant de continuer, il a pu changer.`);
  try {
    const e = await geste(stub, "session/etat", { __essai: true });
    const ms = e && typeof e === "object" ? Number(e.geste_ms ?? -1) : -1;
    if (ms >= 0 && ms < 15000 && !(stub.__attente > 3)) notes.push(`⚠ La personne a touché le téléphone il y a ${Math.max(1, Math.floor(ms / 1000))} s : ton geste a pu être gêné ou interrompu. Relis l'écran ; si ça se répète, demande-lui de ne pas toucher pendant que tu agis.`);
    if (e && e.pause) notes.push("⏸ Le pilotage est en pause en ce moment (la personne a la main) : tes prochains gestes attendront qu'elle appuie sur ▶.");
  } catch {}
  try { // ce que la personne t'a écrit dans Pocketgeist (bouton des échanges) depuis ton dernier outil (26/11/2026)
    const m = await geste(stub, "session/messages", {});
    for (const t of (m && m.messages) || []) notes.push(`💬 La personne t'écrit depuis sa bulle : « ${t} ». Tiens-en compte avant de continuer. Si elle te pose une question ou attend un mot de toi, réponds-lui avec l'action « repondre » (ta réponse s'affiche dans sa bulle : elle ne voit pas forcément cette conversation) ; l'action « question » seulement si tu as besoin d'une décision d'elle.`);
  } catch {}
  stub.__attente = 0;
  return notes.join("\n");
}

async function geste(stub, methode, params, delai) {
  params = { ...(params || {}), _seance: stub.__seance || "" };
  const r = await rpc(stub, "/appel", { methode, params, delai });
  if (r.erreur) throw new Erreur(r.erreur);
  const res = r.result !== undefined ? r.result : r;
  if (res && typeof res === "object" && res.status && res.status !== "success") {
    // pause (accord demandé, personne qui a la main) : on attend un peu et on réessaie, sauf après « Arrêter »
    const err = String(res.error || "");
    if (/^PAUSE/.test(err) && !/arrêté/.test(err) && !params.__essai) {
      stub.__attente = (stub.__attente || 0);
      for (let i = 0; i < 30; i++) {
        await attendre(3000);
        stub.__attente += 3;
        const r2 = await rpc(stub, "/appel", { methode, params, delai });
        const v2 = r2.result !== undefined ? r2.result : r2;
        if (!(v2 && typeof v2 === "object" && v2.status && v2.status !== "success" && /^PAUSE/.test(String(v2.error || "")) && !/arrêté/.test(String(v2.error || "")))) {
          if (v2 && typeof v2 === "object" && v2.status && v2.status !== "success") throw new Erreur("Pocketgeist : " + (v2.error || JSON.stringify(v2)));
          let w = v2 && v2.result !== undefined ? v2.result : v2;
          if (typeof w === "string" && /^[\[{]/.test(w)) { try { w = JSON.parse(w); } catch {} }
          return w;
        }
      }
    }
    throw new Erreur("Pocketgeist : " + (res.error || JSON.stringify(res)));
  }
  let v = res && res.result !== undefined ? res.result : res;
  if (typeof v === "string" && /^[\[{]/.test(v)) { try { v = JSON.parse(v); } catch {} }
  return v;
}
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));

async function elements(stub) {
  const etat = await geste(stub, "state", { filter: true });
  const out = [];
  const walk = (n) => {
    if (Array.isArray(n)) return n.forEach(walk);
    if (!n || typeof n !== "object") return;
    const texte = (n.text || n.contentDescription || n.hint || "").trim();
    const b = n.boundsInScreen;
    if ((texte || n.isClickable || n.isCheckable || n.isEditable) && n.isVisibleToUser !== false && b) {
      const e = { texte: texte.slice(0, 120), x: Math.floor((b.left + b.right) / 2), y: Math.floor((b.top + b.bottom) / 2) };
      const rid = (n.resourceId || "").split("/").pop(); if (rid) e.id = rid;
      const classe = (n.className || "").split(".").pop();
      if (["Switch", "CheckBox", "RadioButton", "EditText", "Button", "ImageButton"].includes(classe)) e.type = classe;
      if (n.isCheckable) e.coche = !!n.isChecked;
      if (n.isEditable) e.modifiable = true;
      if (n.isClickable) e.cliquable = true;
      out.push(e);
    }
    (n.children || []).forEach(walk);
  };
  walk(etat && etat.a11y_tree);
  return [etat && etat.phone_state || {}, out];
}
async function resume(stub) {
  const [ps, els] = await elements(stub);
  const l = [`Appli au premier plan : ${ps.currentApp} (${ps.packageName}) | clavier visible : ${ps.keyboardVisible}`];
  for (const e of els) l.push(`- ${JSON.stringify(e.texte)} @(${e.x},${e.y}) ` + Object.entries(e).filter(([k]) => !["texte", "x", "y"].includes(k)).map(([k, v]) => `${k}=${v}`).join(" "));
  return l.join("\n");
}
async function apres(stub, ms = 800) { await attendre(ms); return "\n\nÉcran après le geste :\n" + (await resume(stub)); }

const TOUCHES = { retour: 1, accueil: 2, recentes: 3, notifications: 4, reglages_rapides: 5, alimentation: 6, verrouiller: 8 };
const REGLAGES = { wifi: "android.settings.WIFI_SETTINGS", bluetooth: "android.settings.BLUETOOTH_SETTINGS", affichage: "android.settings.DISPLAY_SETTINGS",
  son: "android.settings.SOUND_SETTINGS", batterie: "android.intent.action.POWER_USAGE_SUMMARY", applis: "android.settings.APPLICATION_SETTINGS",
  accessibilite: "android.settings.ACCESSIBILITY_SETTINGS", localisation: "android.settings.LOCATION_SOURCE_SETTINGS", langue: "android.settings.LOCALE_SETTINGS",
  date: "android.settings.DATE_SETTINGS", notifications: "android.settings.ALL_APPS_NOTIFICATION_SETTINGS", reglages: "android.settings.SETTINGS" };

async function appui(stub, a) {
  if (a.texte) {
    const [, els] = await elements(stub);
    let c = els.filter((e) => e.texte === a.texte);
    if (!c.length) c = els.filter((e) => e.texte.toLowerCase().includes(String(a.texte).toLowerCase()));
    if (!c.length) throw new Erreur(`Aucun élément « ${a.texte} » à l'écran. Utilise l'action « ecran ».`);
    if (c.length > 1 && c[0].texte !== a.texte) throw new Erreur("Plusieurs éléments correspondent : " + c.slice(0, 8).map((e) => JSON.stringify(e.texte)).join(", "));
    // le même texte à plusieurs endroits (« Supprimer » sur chaque ligne) : l'IA choisit ; un bouton et son texte superposés sont le même
    const ailleurs = c.filter((e) => Math.abs(e.x - c[0].x) > 40 || Math.abs(e.y - c[0].y) > 40);
    if (ailleurs.length) throw new Erreur(`« ${c[0].texte} » est à plusieurs endroits de l'écran : ${[c[0], ...ailleurs].slice(0, 8).map((e) => `(${e.x},${e.y})`).join(", ")}. Donne x et y du bon.`);
    try { await geste(stub, "click", { text: c[0].texte, long: !!a.long }); return `« ${c[0].texte} » actionné.`; }
    catch (e) { if (String(e.message).includes("PAUSE")) throw e; }
    a = { ...a, x: c[0].x, y: c[0].y };
  }
  if (a.x === undefined || a.y === undefined) throw new Erreur("Donne soit texte, soit x et y.");
  if (a.long) await geste(stub, "swipe", { startX: a.x, startY: a.y, endX: a.x, endY: a.y, duration: 800 });
  else await geste(stub, "tap", { x: a.x, y: a.y });
  return `Appui à (${a.x},${a.y}).`;
}
export async function ecrire(stub, a) {
  // « set_text » remplace tout le champ : pour ajouter au texte déjà là, le champ prend la main puis le clavier écrit (audit du 28/12/2026)
  if (a.effacer !== false) {
    try { await geste(stub, "set_text", a.champ ? { value: a.texte, text: a.champ } : { value: a.texte }); return "Texte écrit dans le champ."; }
    catch (e) { if (String(e.message).includes("PAUSE") || a.champ) throw e; }
  } else if (a.champ) { await geste(stub, "click", { text: a.champ }); await attendre(400); }
  await geste(stub, "keyboard/input", { base64_text: btoa(unescape(encodeURIComponent(a.texte))), clear: a.effacer !== false });
  return "Texte saisi au clavier.";
}
/** Le paquet d'une appli d'après son nom affiché (« Booking.com ») ou son paquet ; jamais au hasard entre plusieurs. Même règle que le MCP. */
export function paquetDe(paquets, demande) {
  const cible = String(demande || "").trim(), bas = cible.toLowerCase();
  if (!bas) throw new Erreur("Donne le nom de l'appli.");
  if (paquets.some((x) => x.packageName === cible)) return cible;
  const nom = (x) => (x.label || "").toLowerCase();
  const exact = paquets.filter((x) => nom(x) === bas);
  const t = exact.length ? exact : paquets.filter((x) => nom(x).includes(bas));
  if (t.length === 1) return t[0].packageName;
  if (t.length) throw new Erreur("Plusieurs applis : " + t.slice(0, 8).map((x) => `${x.label} (${x.packageName})`).join(", ") + ". Donne le paquet.");
  if (/^[a-z]\w*(\.\w+)+$/i.test(cible)) return cible;   // un paquet sans icône, absent de la liste
  throw new Erreur(`Aucune appli nommée « ${cible} ». Utilise l'action « applis ».`);
}
async function ouvrir(stub, a) {
  const r = await geste(stub, "packages", {});
  const cible = paquetDe((r && r.packages) || r || [], a.appli);
  await geste(stub, "app", { package: cible });
  return `Appli ${cible} lancée.`;
}
async function raccourci(stub, a) {
  let d;
  switch (a.type) {
    case "alarme": d = { action: "android.intent.action.SET_ALARM", extras: JSON.stringify({ "android.intent.extra.alarm.HOUR": +a.heure, "android.intent.extra.alarm.MINUTES": +(a.minute || 0), "android.intent.extra.alarm.MESSAGE": a.message || "", "android.intent.extra.alarm.SKIP_UI": true }) }; break;
    case "minuteur": d = { action: "android.intent.action.SET_TIMER", extras: JSON.stringify({ "android.intent.extra.alarm.LENGTH": +a.secondes, "android.intent.extra.alarm.MESSAGE": a.message || "", "android.intent.extra.alarm.SKIP_UI": true }) }; break;
    case "web": d = { action: "android.intent.action.VIEW", data: a.url }; break;
    case "carte": d = { action: "android.intent.action.VIEW", data: "geo:0,0?q=" + encodeURIComponent(a.lieu) }; break;
    case "numero": d = { action: "android.intent.action.DIAL", data: "tel:" + a.numero }; break;
    case "reglages": if (!REGLAGES[a.page || "reglages"]) throw new Erreur("Page inconnue : " + Object.keys(REGLAGES).join(", ")); d = { action: REGLAGES[a.page || "reglages"] }; break;
    default: throw new Erreur("type : alarme, minuteur, web, carte, numero ou reglages");
  }
  await geste(stub, "intent", d);
  return `Raccourci ${a.type} lancé.`;
}
const GESTES = {
  appuyer: appui, ecrire, ouvrir, raccourci,
  glisser: async (s, a) => { await geste(s, "swipe", { startX: +a.x1, startY: +a.y1, endX: +a.x2, endY: +a.y2, duration: +(a.duree_ms || 400) }); return "Glissade faite."; },
  touche: async (s, a) => { if (!(a.touche in TOUCHES)) throw new Erreur("Touche inconnue"); await geste(s, "global", { action: TOUCHES[a.touche] }); return `Touche ${a.touche}.`; },
};

const PARAMETRES_FOND = ["faire", "adresse", "seance", "nouvelle", "n", "texte", "champ", "option", "x", "y", "nom", "vers", "jusqu_a", "secondes", "ajouter"];
/** La page du navigateur en arrière-plan, en texte : ce qui s'y lit, puis ce qui s'y touche (même forme que mcp/pocketgeist_mcp.py). */
export function pageEnTexte(r) {
  if (!r.elements) return "Fait.";
  const l = [`${r.titre || "Page"} · ${r.adresse || ""} (seance=${r.seance})`, ...(r.notes || []).map((n) => "⚠ " + n)];
  if (r.charge_encore) l.push("(la page charge encore)");
  if (r.affichee) l.push("(la personne regarde cette page en ce moment)");
  if (r.fin_de_page) l.push("(rien ne bouge : bout de la page)");
  l.push("", String(r.texte || "").trim(), "", "Éléments :");
  for (const e of r.elements) l.push([`[${e.n}] ${e.type} « ${e.texte || ""} »`, e.valeur && `= « ${e.valeur} »`, e.coche && "coché", e.desactive && "désactivé",
    e.hors_vue && "hors de vue", e.options && e.options.length && "options : " + e.options.join(" | ")].filter(Boolean).join(" "));
  if ((r.cadres || []).length) l.push("Cadres d'un autre site, illisibles (faire=capture) : " + r.cadres.join(" | "));
  return l.join("\n");
}
const ANNONCE = { annonce: { type: "string", description: "Une phrase courte, dans la langue de la personne, qui dit ce que tu fais et pourquoi (affichée en sous-titre sur son téléphone). Au premier appel, dis toute la tâche (ce que tu vas faire et pourquoi) : la personne la lit dans la bulle avant de t'autoriser." } };

const OUTILS = {
  telephone_ecran: ["Lit l'écran du téléphone : appli au premier plan et éléments visibles (texte, centre x/y, cases cochées, champs). À appeler avant d'agir.", {}, [], (s) => resume(s)],
  telephone_capture: ["Capture d'écran JPEG réduite. Préférer l'action « ecran » ; seulement si le texte ne suffit pas.", {}, [], async (s) => {
    const r = await geste(s, "screenshot", { hideOverlay: true, format: "jpeg", qualite: 70, largeur: 720 }, 120);
    const b64 = typeof r === "string" ? r : r && (r.image || r.data || r.base64 || r.screenshot);
    if (!b64) throw new Erreur("Capture vide"); return { image: b64 }; }],
  telephone_appuyer: ["Appuie sur un élément, par son texte (exact de préférence) ou par x/y ; long=true pour un appui long. Renvoie l'écran après le geste.",
    { texte: { type: "string" }, x: { type: "integer" }, y: { type: "integer" }, long: { type: "boolean" } }, [], async (s, a) => (await appui(s, a)) + (await apres(s))],
  telephone_glisser: ["Glissade à un doigt de (x1,y1) à (x2,y2), une à la fois en vérifiant l'écran renvoyé.",
    { x1: { type: "integer" }, y1: { type: "integer" }, x2: { type: "integer" }, y2: { type: "integer" }, duree_ms: { type: "integer" } }, ["x1", "y1", "x2", "y2"], async (s, a) => (await GESTES.glisser(s, a)) + (await apres(s))],
  telephone_touche: ["Touche système : " + Object.keys(TOUCHES).join(", ") + ".", { touche: { type: "string", enum: Object.keys(TOUCHES) } }, ["touche"], async (s, a) => (await GESTES.touche(s, a)) + (await apres(s))],
  telephone_ecrire: ["Écrit du texte dans le champ désigné par champ (son texte ou indice), sinon dans le champ actif.",
    { texte: { type: "string" }, champ: { type: "string" }, effacer: { type: "boolean" } }, ["texte"], async (s, a) => (await ecrire(s, a)) + (await apres(s, 500))],
  telephone_stockage: ["Espace de stockage du téléphone : libre et total, et la taille de chaque appli (les plus grosses d'abord) si Pocketgeist a l'accès aux données d'utilisation.", {}, [], async (s) => {
    const r = await geste(s, "fichiers/espace", {});
    let t = `Stockage : ${(r.libre / 1e9).toFixed(1)} Go libres sur ${(r.total / 1e9).toFixed(1)} Go.`;
    if (r.applis && r.applis.length) t += "\n" + r.applis.slice(0, 25).map((x) => `${x.nom} (${x.paquet}) · ${(x.total / 1e9).toFixed(2)} Go (données ${(x.donnees / 1e9).toFixed(2)} Go, cache ${(x.cache / 1e9).toFixed(2)} Go)`).join("\n");
    else if (r.applis_note) t += "\n" + r.applis_note;
    return t; }],
  telephone_navigateur: ["Le navigateur intégré de Pocketgeist sur le téléphone, en séances : chacune a ses propres connexions aux sites (comptes), séparées des autres et du navigateur habituel. quoi=liste : les séances ; quoi=fond : travaille dans une session SANS prendre l'écran, à préférer : la personne garde son téléphone (une autre appli, même l'écran éteint). « faire » dit quoi : ouvrir {adresse, seance ou nouvelle}, lire, toucher {n ou texte, ou x et y d'une capture}, ecrire {n ou champ, texte, ajouter}, choisir {n ou champ, option} pour une liste, touche {nom : entree, tab, echap, effacer, bas, haut, gauche, droite}, defiler {vers : bas, haut, debut, fin}, retour, recharger, attendre {jusqu_a, secondes}, capture, fermer. Chaque action renvoie la page relue, ses éléments numérotés (les numéros changent à chaque lecture) : ne relis pas après. Une date s'écrit AAAA-MM-JJ, une heure HH:MM. quoi=montrer : affiche cette page à la personne, là où elle en est (un geste réservé à elle, puis « a_toi ») ; elle repart en arrière-plan quand la personne la quitte. quoi=ouvrir : affiche à l'écran la séance « seance » (sinon la dernière), à « adresse » si donnée (http ou https) ; quoi=nouvelle : une séance vierge. Dans ces deux cas, pilote-le comme une appli.",
    { quoi: { type: "string", enum: ["liste", "fond", "montrer", "ouvrir", "nouvelle"] }, seance: { type: "string" }, adresse: { type: "string" },
      faire: { type: "string", enum: ["ouvrir", "lire", "toucher", "ecrire", "choisir", "touche", "defiler", "retour", "recharger", "attendre", "capture", "fermer"] },
      nouvelle: { type: "boolean" }, n: { type: "integer" }, texte: { type: "string" }, champ: { type: "string" }, option: { type: "string" }, x: { type: "integer" }, y: { type: "integer" },
      nom: { type: "string" }, vers: { type: "string" }, jusqu_a: { type: "string" }, secondes: { type: "integer" }, ajouter: { type: "boolean" } }, ["quoi"], async (s, a) => {
      if (a.quoi === "liste") {
        const r = await geste(s, "navigateur/liste", {});
        return ((r && r.seances) || []).map((x) => `- ${x.nom} (seance=${x.seance}) : ${x.titre || x.adresse}`).join("\n") || "Aucune séance.";
      }
      if (a.quoi === "fond") {
        const p = {};
        for (const k of PARAMETRES_FOND) if (a[k] !== undefined && a[k] !== null) p[k] = a[k];
        const r = await geste(s, "navigateur/fond", p, 70);
        return r && r.jpeg ? { image: r.jpeg } : pageEnTexte(r || {});
      }
      if (a.quoi === "montrer") { await geste(s, "navigateur/montrer", {}); return "La page est affichée sur le téléphone. Dis à la personne ce qu'elle a à y faire : action a_toi."; }
      const r = await geste(s, "navigateur/ouvrir", { adresse: a.adresse || "", ...(a.quoi === "nouvelle" ? { nouvelle: true } : a.seance ? { seance: a.seance } : {}) });
      return `Séance « ${r && r.nom} » ouverte (seance=${r && r.seance}).` + (await apres(s, 1500)); }],
  telephone_applis: ["Liste les applis lançables (nom = paquet).", {}, [], async (s) => { const r = await geste(s, "packages", {}); return ((r && r.packages) || r || []).map((p) => `${p.label} = ${p.packageName}`).join("\n"); }],
  telephone_ouvrir: ["Ouvre une appli par son nom affiché ou son paquet.", { appli: { type: "string" } }, ["appli"], async (s, a) => (await ouvrir(s, a)) + (await apres(s, 1500))],
  telephone_raccourci: ["Action Android directe sans menus : type=alarme (heure, minute, message), minuteur (secondes, message), web (url), carte (lieu), numero (numero : clavier d'appel sans appeler), reglages (page : " + Object.keys(REGLAGES).join(", ") + ").",
    { type: { type: "string", enum: ["alarme", "minuteur", "web", "carte", "numero", "reglages"] }, heure: { type: "integer" }, minute: { type: "integer" }, secondes: { type: "integer" }, message: { type: "string" }, url: { type: "string" }, lieu: { type: "string" }, numero: { type: "string" }, page: { type: "string" } },
    ["type"], async (s, a) => (await raccourci(s, a)) + (await apres(s, 1500))],
  telephone_sequence: ["Enchaîne plusieurs actions sûres (écran relu à la fin) : actions = liste de {action: appuyer|glisser|touche|ecrire|ouvrir|raccourci|attendre, + paramètres}.",
    { actions: { type: "array", items: { type: "object" } } }, ["actions"], async (s, a) => {
      const faits = [];
      for (const [i, act] of (a.actions || []).entries()) {
        try {
          if (act.action === "attendre") { await attendre(Math.min(+act.secondes || 1, 10) * 1000); faits.push(`${i + 1}. attente`); continue; }
          if (!GESTES[act.action]) throw new Erreur("action inconnue " + act.action);
          faits.push(`${i + 1}. ` + (await GESTES[act.action](s, act)));
        } catch (e) { faits.push(`${i + 1}. ÉCHEC : ${e.message} (actions suivantes non faites)`); break; }
        await attendre(400);
      }
      return faits.join("\n") + (await apres(s));
    }],
  telephone_a_toi: ["Quand la personne doit faire elle-même un geste que tu ne peux pas faire (Installer de Play Protect, mot de passe, empreinte…) : geste = ce qu'elle doit faire, à l'impératif et court. C'est affiché sous la bulle, le pilotage se met en pause, et l'outil attend qu'elle appuie sur ▶ (2 min, rappelle-le pour attendre encore). element = ce qu'il faut toucher, à donner CHAQUE FOIS que c'est possible : son texte exact (ex. « Installer » ; plusieurs noms séparés par « | », ex. « Mettre à jour|Update »), ou pour une icône sans texte son identifiant (« id:topbar_action_Settings ») ou sa position (« 1008,204 ») : Pocketgeist l'entoure en orange. Après ▶, vérifie à l'écran que c'est fait.",
    { geste: { type: "string" }, element: { type: "string" } }, ["geste"], async (s, a) => {
      await geste(s, "session/a_toi", { texte: String(a.geste || "").slice(0, 200), element: String(a.element || "").slice(0, 160) });
      for (let i = 0; i < 40; i++) {
        await attendre(3000);
        const e = await geste(s, "session/etat", {}).catch(() => null);
        if (e && !e.pause && e.pilote === false) return "La séance s'est terminée avant que la personne ne réponde. Arrête-toi, et demande-lui dans la conversation."; // ■, ou séance finie
        if (e && !e.pause) return "La personne a appuyé sur ▶. Relis l'écran pour vérifier qu'elle a bien fait le geste demandé : si ce n'est pas fait, redemande-le avec l'action « a_toi » en disant ce qui manque ; sinon continue.";
        if (e && e.raison === "arret") return "ARRÊT : la personne a arrêté le pilotage. Arrête-toi.";
      }
      return "Pas encore repris : rappelle l'action « a_toi » pour attendre encore, ou demande-lui dans la conversation.";
    }],
  telephone_repondre: ["Répondre à ce que la personne t'a écrit depuis sa bulle (💬 « La personne t'écrit ») : texte = ta réponse, courte, dans sa langue. Elle s'affiche dans sa bulle et dans sa page des échanges, avec un son ; la séance continue (rien n'attend). Pour une décision dont tu as besoin, c'est l'action « question ».",
    { texte: { type: "string" } }, ["texte"], async (s, a) => {
      const t = String(a.texte || "").trim().slice(0, 2000);
      if (!t) throw new Erreur("Donne « texte » : ta réponse à la personne.");
      await geste(s, "session/reponse", { texte: t });
      return "Réponse affichée dans sa bulle. Continue la tâche.";
    }],
  telephone_question: ["Tu as besoin d'une décision ou d'une information de la personne pendant la tâche (cas imprévu, choix, donnée que tu n'as pas) ? Pose-lui la question ici au lieu de couper la séance : la séance attend, la bulle le dit, elle répond dans Pocketgeist, l'outil te rend sa réponse et tu continues. question = une phrase claire, dans sa langue, compréhensible seule ; choix = réponses toutes prêtes si possible (6 au plus ; elle peut aussi écrire). Jamais pour un mot de passe, un code ou un secret (pour un geste, c'est a_toi). PAUSE = rappelle avec la même question pour attendre encore ; si elle t'a répondu dans la conversation, rappelle avec retirer=true.",
    { question: { type: "string" }, choix: { type: "array", items: { type: "string" } }, retirer: { type: "boolean" } }, ["question"], async (s, a) => {
      if (a.retirer) { await geste(s, "session/question_retirer", {}); return "Question retirée de la bulle. Continue avec la réponse qu'elle t'a donnée dans la conversation."; }
      const choix = (Array.isArray(a.choix) ? a.choix : String(a.choix || "").split("|")).map(c => String(c).slice(0, 80)).filter(Boolean).slice(0, 6);
      const r = await geste(s, "session/question", { question: String(a.question || "").slice(0, 600), choix: choix.join("|") });
      const num = r && r.numero;
      for (let i = 0; i < 40; i++) {
        await attendre(3000);
        const e = await geste(s, "session/question_etat", {}).catch(() => null);
        if (!e || (num && e.numero !== num)) continue;
        if (e.etat === "repondue") return "Réponse de la personne : " + (e.reponse || "") + "\nContinue la tâche avec cette réponse (relis l'écran d'abord).";
        if (e.etat === "arret") return "ARRÊT : la personne a arrêté le pilotage. Arrête-toi.";
        if (e.etat === "retiree") return "La question n'attend plus (séance terminée ou question retirée). Parle-lui dans la conversation.";
      }
      return "PAUSE: pas encore de réponse. Rappelle l'action « question » avec la même question pour attendre encore (elle n'est pas reposée).";
    }],
  telephone_autoriser: ["La meilleure façon de faire est désactivée par la personne (réponse PROTEGE, REGLAGES ou APPLI_PROTEGEE) ? Propose de l'activer au lieu de rester bloqué. reglage = mdp_ia, connexion_ia, reglages_ia, install_ia, envoi_ia (envoyer, payer, supprimer, publier : réponse « PROTEGE: ENVOI »), fichiers_lire (PC : lire un fichier), ou appli:<paquet> pour une appli interdite ; raison = une phrase : ce que tu veux faire et pourquoi. La bulle lui demande : ✓ cette séance, ✓✓ toujours, ✕ non. Elle seule peut répondre. N'insiste jamais après un non.",
    { reglage: { type: "string" }, raison: { type: "string" } }, ["reglage"], async (s, a) => {
      if (String(a.reglage || "").trim() === "appli:com.backpackoder.pocketgeist")
        return "Pocketgeist lui-même ne s'autorise jamais : l'IA n'ouvre pas ses écrans. Demande à la personne de le faire (a_toi).";
      const r = await geste(s, "session/autoriser", { reglage: String(a.reglage || ""), raison: String(a.raison || "").slice(0, 200) });
      if (String(r).includes("deja")) return "Déjà autorisé.";
      if (String(r).includes("sans_seance"))
        return "Pas encore de séance acceptée : la personne doit d'abord t'autoriser (✓ dans la bulle) ; fais ta première action, puis redemande.";
      if (String(r).includes("inconnu")) return "Réglage inconnu : mdp_ia, connexion_ia, reglages_ia, install_ia, envoi_ia ou fichiers_lire.";
      for (let i = 0; i < 40; i++) {
        await attendre(3000);
        const e = await geste(s, "session/droit_etat", {}).catch(() => null);
        if (e && e.reponse) return e.reponse === "non" ? "REFUSED: la personne a refusé. Fais autrement, ou parle-lui." : "Autorisé : réessaie.";
      }
      return "Pas encore de réponse : rappelle l'action « autoriser » pour attendre encore.";
    }],
  telephone_terminer: ["À appeler quand tu as FINI d'utiliser le téléphone : le halo s'éteint et la personne voit que tu as terminé.", {}, [], async (s) => { await geste(s, "session/end", {}); return "Séance terminée."; }],
};

// ---------------------------------------------------------------------------------------------------------------
// Un seul connecteur pour tous les appareils (décision du 05/11/2026 : l'offre gratuite de Claude n'autorise qu'un
// connecteur personnalisé). Une connexion (un ajout du connecteur dans l'appli Claude) relie un ou plusieurs appareils ;
// l'IA ne choisit l'appareil que si c'est vraiment ambigu : l'action dit si c'est un téléphone ou un PC, un seul
// appareil de ce type en ligne = lui, plusieurs = le dernier utilisé (ou celui nommé dans « appareil »).
const ACTIONS_TEL = Object.keys(OUTILS).map((n) => n.replace(/^telephone_/, ""));
const ACTIONS_CONNEXION = {
  appareils: "Liste les appareils reliés à ce connecteur (nom, type, en ligne ou non, dernier utilisé).",
  relier: "Relie un autre appareil à ce connecteur : la personne ouvre Pocketgeist (téléphone) ou Pocketgeist Desktop (PC) sur cet appareil, Réglages → Applis reliées → une IA marquée « Relier » → « Afficher un code », et te donne le code à 6 chiffres. Paramètres : code (obligatoire), nom (facultatif, ex. « PC du bureau »).",
  renommer: "Donne un nom à un appareil relié. Paramètres : appareil (son nom actuel), nom.",
  oublier: "Retire un appareil de ce connecteur (il n'est plus pilotable d'ici ; il reste installé). Paramètre : appareil. Seulement à la demande de la personne.",
};
// Le navigateur cloud de la personne (son VPS, son NAS : kit de la page de téléchargement), joint par son téléphone ou
// son PC, qui relaie (27/11/2026). Rien à relier de plus ici ; l'accord se donne dans la bulle, comme pour le reste.
const ACTIONS_NAVIGATEUR = ["ouvrir", "lire", "cliquer", "ecrire", "retour", "defiler", "touche", "onglets", "onglet",
  "nouvel_onglet", "fermer_onglet", "garder_onglet", "capture", "telecharger", "telechargements", "attendre",
  "apercu_telephone", "a_toi", "question", "dire", "terminer", "navigateurs"];
ACTIONS_CONNEXION.navigateur = "Travaille dans le navigateur cloud de la personne (installé sur son serveur ; utile quand la bulle répond APPAREIL, ou pour une tâche web qu'elle veut voir faite ailleurs que sur son téléphone ou son PC). Paramètre quoi : " + ACTIONS_NAVIGATEUR.join(", ") + " ; puis selon quoi : adresse (ouvrir, nouvel_onglet), n ou texte (cliquer, telecharger), n ou champ et texte (ecrire), vers ou dy (defiler), nom (touche), jusqu_a et secondes (attendre), question et choix (question), texte (dire : ta réponse à ce que la personne t'a écrit, affichée dans sa bulle). cliquer, ecrire, retour, defiler et touche renvoient la page relue. « terminer » à la fin. Si le cloud a plusieurs navigateurs : quoi=navigateurs les liste (identifiant, nom, état), et le paramètre navigateur choisit lequel (un navigateur éteint s'allume tout seul).";
const PROPS_CONNEXION = {
  appareil: { type: "string", description: "Facultatif : le nom de l'appareil à piloter, seulement si plusieurs appareils du même type sont reliés et que la personne a dit lequel. Sinon ne le mets pas : le bon appareil est choisi tout seul." },
  code: { type: "string", description: "Action relier : le code à 6 chiffres affiché par l'appareil." },
  nom: { type: "string", description: "Actions relier et renommer : le nom de l'appareil. Action navigateur (touche) : la touche." },
  quoi: { type: "string", description: "Action navigateur : ce qu'il faut faire dans le navigateur cloud (ouvrir, lire, cliquer…)." },
  navigateur: { type: "string", description: "Action navigateur, facultatif : l'identifiant du navigateur du cloud à utiliser (donné par quoi=navigateurs, ex. navigateur-2). Sans lui : le navigateur principal." },
};
const sansAccent = (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").trim();

async function listeAppareils(ctx) {
  const liste = (await rpc(registre(ctx.env), "/groupe", { groupe: ctx.groupe })).appareils || [];
  await Promise.all(liste.map(async (a) => { try { a.en_ligne = !!(await rpc(appareil(ctx.env, a.id), "/en_ligne", {})).ok; } catch { a.en_ligne = false; } }));
  for (const a of liste) {
    const base = a.genre === "pc" ? "PC" : a.genre === "cloud" ? "Cloud" : "Téléphone";
    const memes = liste.filter((x) => x.genre === a.genre && !x.nom);
    a.nom_affiche = a.nom || (memes.length > 1 ? `${base} ${memes.indexOf(a) + 1}` : base);
  }
  return liste;
}
const COMMENT_RELIER = (genre) => genre === "pc"
  ? "Aucun PC relié à ce connecteur. Pour en relier un : dans Pocketgeist Desktop sur ce PC, Réglages → Applis reliées → une IA marquée « Relier » → « Afficher un code », puis action « relier » avec ce code."
  : "Aucun téléphone relié à ce connecteur. Pour en relier un : dans Pocketgeist sur ce téléphone, Réglages → Applis reliées → une IA marquée « Relier » → « Afficher un code », puis action « relier » avec ce code.";

function choisir(liste, genre, demande) {
  let c = liste.filter((a) => a.genre === genre);
  if (demande) {
    const n = sansAccent(demande);
    let t = liste.filter((a) => sansAccent(a.nom_affiche) === n);
    if (!t.length) t = liste.filter((a) => sansAccent(a.nom_affiche).includes(n) || n.includes(sansAccent(a.nom_affiche)));
    if (t.length && !t.some((a) => a.genre === genre))
      return { erreur: `« ${t[0].nom_affiche} » est un ${t[0].genre === "pc" ? "PC" : "téléphone"} : cette action est pour un ${genre === "pc" ? "PC" : "téléphone"}. Regarde la liste des actions de l'outil.` };
    t = t.filter((a) => a.genre === genre);
    if (!t.length) return { erreur: `Aucun appareil « ${demande} ». Appareils reliés : ${liste.map((a) => a.nom_affiche).join(", ") || "aucun"}.` };
    c = t;
  }
  if (!c.length) return { erreur: COMMENT_RELIER(genre) };
  const enLigne = c.filter((a) => a.en_ligne);
  if (!enLigne.length) return { erreur: `${c.length === 1 ? `« ${c[0].nom_affiche} » n'est pas en ligne` : "Aucun de ces appareils n'est en ligne"} (${genre === "pc" ? "PC éteint ou en veille, ou Pocketgeist Desktop fermé" : "Pocketgeist fermé, téléphone sans réseau"}, ou connecteur désactivé). Dis-le à la personne.` };
  if (enLigne.length === 1) return { a: enLigne[0] };
  return { a: enLigne.find((a) => a.dernier) || enLigne[0], doute: enLigne };
}

async function outilsPc(ctx, liste) {
  // les actions du PC : demandées à un PC en ligne (et gardées), sinon les dernières connues
  for (const a of liste.filter((x) => x.genre === "pc" && x.en_ligne)) {
    const r = await rpc(appareil(ctx.env, a.id), "/appel", { methode: "mcp/outils", params: {}, delai: 30 }).catch(() => ({}));
    const outils = (r.result && r.result.outils) || [];
    if (outils.length) { await rpc(registre(ctx.env), "/outils_pc", { groupe: ctx.groupe, outils }); return outils; }
  }
  return (await rpc(registre(ctx.env), "/outils_pc", { groupe: ctx.groupe })).outils || [];
}
const lignesPc = (outils) => outils.map((o) => `- ${o.name} : ${String(o.description || "").slice(0, 600)}`).join("\n");

async function OUTIL(ctx) {
  const liste = await listeAppareils(ctx);
  const tel = liste.some((a) => a.genre === "telephone"), pc = liste.some((a) => a.genre === "pc");
  const proprietes = { action: { type: "string", description: "Ce que tu fais (voir la liste dans la description de l'outil)." }, ...ANNONCE, ...PROPS_CONNEXION };
  const parties = ["Pilote les appareils de la personne reliés à ce connecteur (Pocketgeist : téléphone Android ; Pocketgeist Desktop : PC Windows). Choisis l'action avec « action », et ses paramètres à côté. L'appareil est choisi tout seul d'après l'action (téléphone ou PC) ; ne mets « appareil » que si la personne a nommé l'un de plusieurs appareils du même type."];
  if (tel) {
    const l = [];
    for (const [nom, [desc, props, req]] of Object.entries(OUTILS)) {
      l.push(`- ${nom.replace(/^telephone_/, "")} : ${desc}` + (Object.keys(props).length ? ` Paramètres : ${Object.keys(props).join(", ")}${req.length ? ` (obligatoires : ${req.join(", ")})` : ""}.` : ""));
      for (const [k, v] of Object.entries(props)) if (!(k in proprietes)) proprietes[k] = v;
    }
    parties.push("Actions du téléphone :\n" + l.join("\n"));
  }
  if (pc) {
    const outils = await outilsPc(ctx, liste);
    for (const o of outils) for (const [k, v] of Object.entries((o.inputSchema || {}).properties || {})) if (!(k in proprietes)) proprietes[k] = v;
    parties.push("Actions du PC (noms en anglais ; résous chaque tâche par le moyen le plus efficace pour elle : Commande, Page pour une page web, actions directes, la souris quand c'est le seul moyen ; EndSession à la fin) :\n" + (outils.length ? lignesPc(outils) : "(le PC n'est pas en ligne : action « appareils » pour vérifier)"));
  }
  parties.push("Actions du connecteur :\n" + Object.entries(ACTIONS_CONNEXION).map(([k, v]) => `- ${k} : ${v}`).join("\n"));
  if (!liste.length) parties.push("Aucun appareil n'est encore relié : action « relier » avec le code affiché par l'appareil.");
  return { name: "pocketgeist", description: parties.join("\n\n"), inputSchema: { type: "object", properties: proprietes, required: ["action"] } };
}

async function actionNavigateur(ctx, a) {
  const quoi = a.quoi === "repondre" ? "dire" : String(a.quoi || ""); // ancien nom
  if (!ACTIONS_NAVIGATEUR.includes(quoi)) throw new Erreur("Donne « quoi » : " + ACTIONS_NAVIGATEUR.join(", ") + ".");
  const navigateur = String(a.navigateur || "");
  if (navigateur && !/^navigateur(-[0-9]{1,2})?$/.test(navigateur)) throw new Erreur("Navigateur inconnu : " + navigateur + " (quoi=navigateurs pour la liste).");
  // un navigateur en plus (ou leur liste) : seulement par un appareil qui sait les joindre (relié à la page Mon cloud)
  const copie = navigateur !== "" && navigateur !== "navigateur";
  const liste = (await listeAppareils(ctx)).filter((x) => x.en_ligne).sort((x, y) => (y.dernier_tous ? 1 : 0) - (x.dernier_tous ? 1 : 0));
  let relais = null, simple = null;
  for (const x of liste) {
    const r = await rpc(appareil(ctx.env, x.id), "/appel", { methode: "distant/etat", params: {}, delai: 15 }).catch(() => ({}));
    const v = r.result !== undefined ? r.result : r;
    if (v && v.relie && v.copies) { relais = x; break; }
    if (v && v.relie && !simple) simple = x;
  }
  if (!relais && quoi === "navigateurs") {
    if (simple) return [{ type: "text", text: JSON.stringify({ navigateurs: [{ navigateur: "navigateur" }] }) }];
  } else if (!relais && !copie) relais = simple;
  if (!relais && copie) throw new Erreur("Aucun appareil en ligne n'est relié à la page Mon cloud (avec une version de Pocketgeist qui sait joindre ses autres navigateurs) : seul le navigateur principal est utilisable, sans le paramètre navigateur.");
  if (!relais) throw new Erreur("Aucun navigateur cloud joignable : la personne doit l'installer (kit de la page de téléchargement de Pocketgeist) et le régler dans Pocketgeist (Réglages → Mon navigateur cloud), sur un téléphone ou un PC en ligne.");
  const donnees = { ...a, ia: nomIA(ctx) };
  delete donnees.quoi; delete donnees.appareil; delete donnees.code; delete donnees.navigateur;
  const r = await rpc(appareil(ctx.env, relais.id), "/appel", { methode: "distant/appel", params: { action: quoi, donnees, navigateur }, delai: 280 });
  const v = r.result !== undefined ? r.result : r;
  if (r.erreur) throw new Erreur(r.erreur);
  if (v && v.erreur) throw new Erreur(String(v.erreur));
  if (v && v.jpeg) return [{ type: "image", data: v.jpeg, mimeType: "image/jpeg" }];
  return [{ type: "text", text: typeof v === "string" ? v : JSON.stringify(v) }];
}

async function actionConnexion(ctx, action, a) {
  const reg = registre(ctx.env);
  if (action === "appareils") {
    const liste = await listeAppareils(ctx);
    if (!liste.length) return "Aucun appareil relié. " + COMMENT_RELIER("telephone").replace(/^Aucun téléphone relié à ce connecteur\. /, "");
    return liste.map((x) => `- ${x.nom_affiche} : ${x.genre === "pc" ? "PC (Pocketgeist Desktop)" : x.genre === "cloud" ? "cloud (Pocketgeist pour Linux : pas encore pilotable par ce connecteur)" : "téléphone (Pocketgeist)"}, ${x.en_ligne ? "en ligne" : "pas en ligne"}${x.dernier_tous ? ", utilisé en dernier" : ""}`).join("\n");
  }
  if (action === "relier") {
    const r = await rpc(reg, "/relier", { groupe: ctx.groupe, code: String(a.code || ""), nom: a.nom ? String(a.nom) : "", ia: nomIA(ctx) });
    if (r.trop) throw new Erreur("Trop d'essais : demande à la personne un nouveau code dans Pocketgeist, et réessaie dans quelques minutes.");
    if (!r.ok) throw new Erreur("Code faux ou expiré (valable 2 minutes) : demande-lui d'afficher un nouveau code.");
    if (r.attente) {
      await rpc(appareil(ctx.env, r.id), "/appel", { methode: "liaison/confirmer", params: { demande: r.attente, nom: nomIA(ctx) }, delai: 8 }).catch(() => {});
      return "Code bon. L'appareil demande maintenant à la personne de confirmer (« Autoriser ») : demande-lui d'appuyer dessus, puis vérifie avec l'action « appareils ». Sans sa confirmation, rien n'est relié.";
    }
    const liste = await listeAppareils(ctx);
    const x = liste.find((y) => y.id === r.id) || {};
    let t = `« ${x.nom_affiche || (r.genre === "pc" ? "PC" : "Téléphone")} » est relié à ce connecteur (${r.genre === "pc" ? "PC" : "téléphone"}${x.en_ligne ? ", en ligne" : ", pas en ligne pour l'instant"}).`;
    if (r.genre === "pc") { const o = await outilsPc(ctx, liste); if (o.length) t += " Ses actions (même outil « pocketgeist ») :\n" + lignesPc(o); }
    else t += " Ses actions (même outil « pocketgeist ») : " + ACTIONS_TEL.join(", ") + ".";
    return t;
  }
  const liste = await listeAppareils(ctx);
  const n = sansAccent(a.appareil);
  const proches = liste.filter((y) => n && sansAccent(y.nom_affiche).includes(n));
  const x = liste.find((y) => sansAccent(y.nom_affiche) === n) || (proches.length === 1 ? proches[0] : null);
  if (!x && proches.length > 1) throw new Erreur(`« ${a.appareil} » désigne plusieurs appareils : ${proches.map((y) => y.nom_affiche).join(", ")}. Donne le nom entier.`);
  if (!x) throw new Erreur(`Aucun appareil « ${a.appareil || ""} ». Appareils reliés : ${liste.map((y) => y.nom_affiche).join(", ") || "aucun"}.`);
  if (action === "renommer") {
    if (!String(a.nom || "").trim()) throw new Erreur("Donne le nouveau nom dans « nom ».");
    await rpc(reg, "/renommer", { groupe: ctx.groupe, id: x.id, nom: String(a.nom).trim() });
    return `« ${x.nom_affiche} » s'appelle maintenant « ${String(a.nom).trim().slice(0, 40)} ».`;
  }
  await rpc(reg, "/oublier", { groupe: ctx.groupe, id: x.id });
  return `« ${x.nom_affiche} » n'est plus relié à ce connecteur.` + (liste.length === 1 ? " C'était le dernier appareil : la connexion est coupée (il faudra rajouter le connecteur)." : "");
}

async function appelTelephone(stub, nom, a) {
  const o = OUTILS[nom];
  if (!o) return { content: [{ type: "text", text: "Action inconnue" }], isError: true };
  if (nom !== "telephone_terminer") {
    await geste(stub, "session/start", { ia: stub.__ia || "Claude" }).catch(() => {});
    if (a.annonce) await geste(stub, "session/annonce", { texte: String(a.annonce).slice(0, 220) }).catch(() => {});
  }
  stub.__attente = 0;
  const r = await o[3](stub, a);
  const contenu = r && r.image ? [{ type: "image", data: r.image, mimeType: "image/jpeg" }] : [{ type: "text", text: String(r) }];
  // ce que la personne a fait pendant l'outil : sinon l'IA croit à un geste raté
  const note = nom === "telephone_terminer" ? "" : await notePersonne(stub);
  if (note) contenu.push({ type: "text", text: note });
  return { content: contenu };
}

async function appelPc(stub, nom, a) {
  const r = await rpc(stub, "/appel", { methode: "mcp/appel", params: { nom, arguments: a, seance: stub.__seance || "", ia: stub.__ia || "Claude" }, delai: 290 });
  if (r.erreur) return { content: [{ type: "text", text: "Erreur : " + r.erreur }], isError: true };
  const res = r.result || {};
  return { content: res.content || [{ type: "text", text: String(res.error || "(rien)") }], isError: !!res.isError };
}

async function traiterMcp(m, ctx) {
  const { id, method } = m;
  const params = m.params || {};
  if (id === undefined || id === null) return null; // notification
  const rep = (result) => ({ jsonrpc: "2.0", id, result });
  if (method === "initialize") {
    return rep({ protocolVersion: params.protocolVersion || "2025-06-18", capabilities: { tools: {} },
      serverInfo: { name: "pocketgeist", title: "Pocketgeist", version: "2.0",
        icons: [{ src: BASE + "/icon.png", mimeType: "image/png", sizes: ["192x192"] }, { src: BASE + "/icon.svg", mimeType: "image/svg+xml", sizes: ["any"] }] },
      instructions: "Outils pour piloter les appareils de la personne (Pocketgeist : téléphone Android ; Pocketgeist Desktop : PC Windows), en agissant sur leur écran. Un seul outil, « pocketgeist », avec le paramètre « action ». L'appareil est choisi d'après l'action (téléphone ou PC) : ne demande pas lequel, sauf vrai doute entre deux appareils du même type. Utilise-les seulement quand c'est le meilleur moyen : si un autre outil fait la même chose directement (agenda, contacts, fichiers, une API…), préfère-le. Pour chaque tâche, prends le moyen le plus efficace (le plus rapide et le plus sûr pour cette tâche, sans ordre imposé) : commande (PC), adresse ou lien direct, outil Page pour une page web (PC), fonction groupée de l'appli (tout sélectionner, exporter), raccourci, ou les gestes quand c'est le seul moyen (case « Je ne suis pas un robot », glisser-déposer) ; ou tout autre moyen, et plusieurs ensemble si c'est mieux. Si tu es bloqué, cherche une autre façon ; si la meilleure est désactivée, propose de l'activer (action « autoriser » au téléphone, « Autoriser » au PC). Lis l'écran avant d'agir, un geste à la fois, remplis « annonce » (au premier appel, dis toute la tâche : la personne la lit avant de t'autoriser) ; à la fin : « terminer » (téléphone) ou « EndSession » (PC). Si un outil te signale (⚠ ou ⏸) que la personne a touché l'appareil ou t'a fait attendre, relis l'écran ; ce n'est pas un bug. Pour relier un autre appareil : action « relier » avec le code qu'il affiche." });
  }
  // Un seul outil « pocketgeist » (paramètre action) : l'appli Claude demande la permission par outil ; avec un
  // seul outil, un « Toujours autoriser » suffit, pour chaque personne (décision du 04/11/2026).
  if (method === "tools/list") return rep({ tools: [await OUTIL(ctx)] });
  if (method === "tools/call") {
    const a = { ...(params.arguments || {}) };
    let action = String(a.action || "");
    if (/^telephone_/.test(params.name || "")) action = params.name.replace(/^telephone_/, ""); // anciens noms
    delete a.action;
    const demande = a.appareil; delete a.appareil;
    try {
      if (action === "navigateur") return rep({ content: await actionNavigateur(ctx, a) });
      if (Object.hasOwn(ACTIONS_CONNEXION, action)) return rep({ content: [{ type: "text", text: await actionConnexion(ctx, action, { ...a, appareil: demande }) }] });
      const genre = ACTIONS_TEL.includes(action) || params.name === "pocketgeist" && !action ? "telephone" : "pc";
      if (!action) throw new Erreur("Donne « action ».");
      const liste = await listeAppareils(ctx);
      const c = choisir(liste, genre, demande);
      if (c.erreur) throw new Erreur(c.erreur);
      const stub = appareil(ctx.env, c.a.id);
      stub.__seance = ctx.seance;
      stub.__ia = nomIA(ctx);
      delete a.code; delete a.nom;
      const res = genre === "pc" ? await appelPc(stub, action, a) : await appelTelephone(stub, "telephone_" + action, a);
      if (!c.a.dernier || !c.a.dernier_tous) await rpc(registre(ctx.env), "/dernier", { groupe: ctx.groupe, id: c.a.id, genre }).catch(() => {});
      // l'appareil ne peut pas deviner que la tâche est finie : l'IA doit le dire (sinon la bulle attend pour rien)
      // (le PC ajoute lui-même ce rappel)
      if (genre === "telephone" && action !== "terminer") res.content.push({ type: "text", text: "Quand la tâche est finie, appelle l'action « terminer »." });
      if (liste.length > 1) res.content.push({ type: "text", text: `(Appareil : ${c.a.nom_affiche})` + (c.doute
        ? ` Plusieurs ${genre === "pc" ? "PC" : "téléphones"} sont en ligne (${c.doute.map((x) => x.nom_affiche).join(", ")}) : j'ai pris celui utilisé en dernier. Si la personne parlait d'un autre, refais avec « appareil ».` : "") });
      return rep(res);
    } catch (e) {
      return rep({ content: [{ type: "text", text: "Erreur : " + (e.message || e) }], isError: true });
    }
  }
  if (method === "ping") return rep({});
  return { jsonrpc: "2.0", id, error: { code: -32601, message: "Méthode inconnue : " + method } };
}

// ---------------------------------------------------------------------------------------------------------------
// Tunnel d'un cloud (16/12/2026) : Pocketgeist pour Linux (le kit) garde une connexion sortante vers ce connecteur
// (/tunnel/source) ; les appareils du même compte ouvrent sa page par https://…/c/<cloud>/ avec un billet à usage unique
// (/compte/ouvrir), puis un cookie de session (12 h, limité à ce chemin). Les requêtes et les WebSockets (écrans du
// navigateur et du téléphone) passent par ce tunnel, sans rien ouvrir chez la personne. Rien n'est gardé de ce qui passe.
// Trames du tunnel (binaire) : 1 octet de genre, 4 octets de numéro de flux (petit-boutiste), puis le contenu.
export const T = { REQ: 1, REQ_MORCEAU: 2, REQ_FIN: 3, REP: 11, REP_MORCEAU: 12, REP_FIN: 13, REP_ERREUR: 14,
  WS_OUVRIR: 21, WS_OK: 22, WS_REFUS: 23, WS_TEXTE: 24, WS_BINAIRE: 25, WS_FERMER: 26 };
export function trame(genre, id, contenu) {
  const c = contenu === undefined ? new Uint8Array(0) : typeof contenu === "string" ? enc.encode(contenu) : new Uint8Array(contenu);
  const t = new Uint8Array(5 + c.length);
  t[0] = genre; new DataView(t.buffer).setUint32(1, id, true); t.set(c, 5);
  return t;
}
export function lireTrame(b) {
  const u = new Uint8Array(b);
  return { genre: u[0], id: new DataView(u.buffer, u.byteOffset).getUint32(1, true), contenu: u.subarray(5) };
}
const dec = new TextDecoder();
const tunnel = (env, id) => env.TUNNEL.get(env.TUNNEL.idFromName("tunnel:" + id));
const MORCEAU = 512 * 1024; // un message WebSocket de Cloudflare fait au plus 1 Mio
const ENTETES_RETIRES = ["cookie", "authorization", "host", "cf-connecting-ip", "cf-ray", "cf-visitor", "cf-ipcountry", "x-forwarded-for", "x-real-ip", "x-pg-chemin", "x-pg-base", "x-pg-appareil"];

export class Tunnel {
  constructor(state) { this.state = state; this.s = state.storage; this.reps = new Map(); this.ouvertures = new Map();
    // l'objet s'endort en gardant ses liaisons ouvertes : un numéro encore pris mélangerait deux écrans
    this.n = 1 + Math.max(0, ...state.getWebSockets("v").flatMap((w) => state.getTags(w)).map((t) => +t.slice(1) || 0));
    // le « ping » de 30 s du kit est rendu sans réveiller l'objet (les trois clients ignorent ce texte)
    state.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong")); }
  source() { return vivante(this.state.getWebSockets("source")); }
  async fetch(req) {
    const url = new URL(req.url);
    if (url.pathname === "/source") { // le kit se branche (un seul à la fois)
      const anciennes = this.state.getWebSockets("source");
      for (const w of anciennes) try { w.close(1000, "remplacé"); } catch {}
      if (anciennes.length) this.couper(); // tout de suite : la fin de l'ancienne liaison peut arriver bien après
      const [c, s] = Object.values(new WebSocketPair());
      this.state.acceptWebSocket(s, ["source"]);
      return new Response(null, { status: 101, webSocket: c });
    }
    if (url.pathname === "/session_creer") {
      const jeton = aleatoire(32);
      const d = await req.json().catch(() => ({}));
      await this.s.put("session:" + (await empreinte(jeton)), { expire: Date.now() + 12 * 3600_000, de: String(d.de || "").slice(0, 40) });
      for (const [k, v] of await this.s.list({ prefix: "session:" })) if (v.expire < Date.now()) await this.s.delete(k);
      return json({ jeton });
    }
    if (url.pathname === "/en_ligne") return json({ ok: !!this.source() });
    if (url.pathname === "/sessions_effacer") {
      for (const [k] of await this.s.list({ prefix: "session:" })) await this.s.delete(k);
      for (const v of this.state.getWebSockets("v")) try { v.close(1008, "accès retiré"); } catch {}
      return json({ ok: true });
    }
    // une requête d'un appareil du compte : sa session d'abord
    const cookie = (req.headers.get("cookie") || "").match(/(?:^|;\s*)pgc=([^;]+)/);
    const sess = cookie && (await this.s.get("session:" + (await empreinte(cookie[1]))));
    if (!sess || sess.expire < Date.now()) return new Response("Session expirée : rouvre cet appareil depuis Pocketgeist.", { status: 401 });
    const src = this.source();
    if (!src) return new Response("Cet appareil n'est pas en ligne.", { status: 503 });
    const chemin = req.headers.get("x-pg-chemin") || "/", base = req.headers.get("x-pg-base") || "";
    const entetes = {};
    for (const [k, v] of req.headers) if (!ENTETES_RETIRES.includes(k.toLowerCase())) entetes[k] = v;
    entetes["x-pg-appareil"] = encodeURIComponent(sess.de || "");   // qui regarde (posé ici seulement, jamais par le client)
    const id = this.n++;
    if ((req.headers.get("upgrade") || "").toLowerCase() === "websocket") {
      const ok = new Promise((r) => { const m = setTimeout(() => r(false), 15000); this.ouvertures.set(id, (v) => { clearTimeout(m); r(v); }); });
      src.send(trame(T.WS_OUVRIR, id, JSON.stringify({ chemin, entetes })));
      const rep = await ok;
      this.ouvertures.delete(id);
      if (!rep) return new Response("refusé", { status: 502 });
      const [c, s] = Object.values(new WebSocketPair());
      this.state.acceptWebSocket(s, ["v", "v" + id]);
      // le sous-protocole choisi par l'écran (le navigateur l'exige en retour s'il en a demandé un)
      return new Response(null, { status: 101, webSocket: c, headers: rep.protocole ? { "sec-websocket-protocol": rep.protocole } : {} });
    }
    const debut = new Promise((r) => this.reps.set(id, { debut: r, ecrivain: null }));
    src.send(trame(T.REQ, id, JSON.stringify({ methode: req.method, chemin, entetes })));
    if (req.body) {
      const lecteur = req.body.getReader();
      for (;;) { const { value, done } = await lecteur.read(); if (done) break;
        for (let i = 0; i < value.length; i += MORCEAU) src.send(trame(T.REQ_MORCEAU, id, value.subarray(i, i + MORCEAU))); }
    }
    src.send(trame(T.REQ_FIN, id));
    let m;
    const r = await Promise.race([debut, new Promise((ok) => { m = setTimeout(() => ok(null), 60000); })]);
    clearTimeout(m);
    if (!r) { this.reps.delete(id); return new Response("Pas de réponse de l'appareil.", { status: 504 }); }
    if (r.erreur) return new Response(r.erreur, { status: 502 });
    const h = new Headers();
    for (const [k, v] of Object.entries(r.entetes || {})) {
      const kl = k.toLowerCase();
      if (["set-cookie", "content-length", "transfer-encoding", "connection", "service-worker-allowed", "clear-site-data"].includes(kl)) continue;
      // une redirection vers « /… » reste sous l'adresse de ce cloud
      h.set(k, kl === "location" && v.startsWith("/") && !v.startsWith("//") ? base + v : v);
    }
    return new Response([101, 204, 304].includes(r.statut) ? null : r.flux, { status: r.statut, headers: h });
  }
  webSocketMessage(ws, msg) {
    const tags = this.state.getTags(ws);
    if (tags.includes("source")) {
      if (typeof msg === "string") return; // « ping » du kit
      const { genre, id, contenu } = lireTrame(msg);
      const r = this.reps.get(id);
      if (genre === T.REP && r) {
        const { readable, writable } = new TransformStream();
        r.ecrivain = writable.getWriter();
        const d = JSON.parse(dec.decode(contenu));
        r.debut({ statut: d.statut, entetes: d.entetes, flux: readable });
      } else if (genre === T.REP_MORCEAU && r && r.ecrivain) r.ecrivain.write(contenu.slice());
      else if (genre === T.REP_FIN && r) { if (r.ecrivain) r.ecrivain.close().catch(() => {}); this.reps.delete(id); }
      else if (genre === T.REP_ERREUR && r) { r.debut({ erreur: dec.decode(contenu) || "erreur" }); this.reps.delete(id); }
      else if (genre === T.WS_OK || genre === T.WS_REFUS) {
        const o = this.ouvertures.get(id);
        if (o) { let d = {}; try { d = JSON.parse(dec.decode(contenu) || "{}"); } catch {} o(genre === T.WS_OK ? d : false); }
      }
      else if (genre === T.WS_TEXTE || genre === T.WS_BINAIRE || genre === T.WS_FERMER) {
        for (const v of this.state.getWebSockets("v" + id)) try {
          if (genre === T.WS_FERMER) v.close(1000, "fermé"); else v.send(genre === T.WS_TEXTE ? dec.decode(contenu) : contenu.slice());
        } catch {}
      }
      return;
    }
    const vid = tags.find((t) => t.startsWith("v") && t !== "v");
    const src = this.source();
    if (!vid || !src) return;
    const id = +vid.slice(1);
    if (typeof msg === "string") src.send(trame(T.WS_TEXTE, id, msg));
    else for (let i = 0; i < msg.byteLength; i += MORCEAU) src.send(trame(T.WS_BINAIRE, id, new Uint8Array(msg).subarray(i, i + MORCEAU)));
  }
  /** Ce qui passait par la liaison perdue s'arrête : demandes en cours et écrans ouverts. */
  couper() {
    for (const [, r] of this.reps) { if (r.ecrivain) r.ecrivain.abort("coupé").catch(() => {}); else r.debut({ erreur: "L'appareil s'est déconnecté." }); }
    this.reps.clear();
    for (const v of this.state.getWebSockets("v")) try { v.close(1001, "appareil déconnecté"); } catch {}
  }
  webSocketClose(ws) {
    const tags = this.state.getTags(ws);
    if (tags.includes("source")) {
      if (!vivante(this.state.getWebSockets("source").filter((w) => w !== ws))) this.couper(); // sinon il s'est déjà rebranché
      return;
    }
    const vid = tags.find((t) => t.startsWith("v") && t !== "v");
    const src = this.source();
    if (vid && src) try { src.send(trame(T.WS_FERMER, +vid.slice(1))); } catch {}
  }
  webSocketError(ws) { this.webSocketClose(ws); }
}
