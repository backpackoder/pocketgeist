// Tests du connecteur (01/12/2026) : node --test connecteur-cloudflare/test/
import { test } from "node:test";
import assert from "node:assert/strict";
import { limiteAtteinte, noterEchec } from "../src/index.js";

// stockage en mémoire qui imite celui des Durable Objects (get, put, delete, list)
function stockage() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async put(k, v) { m.set(k, structuredClone(v)); },
    async delete(k) { m.delete(k); },
    async list({ prefix }) { return new Map([...m].filter(([k]) => k.startsWith(prefix))); },
  };
}

test("10 codes faux depuis la même adresse bloquent cette adresse 10 minutes", async () => {
  const s = stockage(); const t = 1_000_000_000;
  for (let i = 0; i < 9; i++) await noterEchec(s, "1.2.3.4", t + i * 61_000);
  assert.equal(await limiteAtteinte(s, "1.2.3.4", t + 9 * 61_000), false);
  await noterEchec(s, "1.2.3.4", t + 9 * 61_000);
  assert.equal(await limiteAtteinte(s, "1.2.3.4", t + 9 * 61_000 + 1), true);
  assert.equal(await limiteAtteinte(s, "5.6.7.8", t + 9 * 61_000 + 1), false, "une autre adresse n'est pas bloquée");
  assert.equal(await limiteAtteinte(s, "1.2.3.4", t + 9 * 61_000 + 600_001), false, "plus bloquée 10 minutes après");
});

test("30 codes faux en une minute bloquent tout le monde, puis ça passe", async () => {
  const s = stockage(); const t = 2_000_000_000;
  for (let i = 0; i < 30; i++) await noterEchec(s, "10.0.0." + i, t + i);
  assert.equal(await limiteAtteinte(s, "", t + 100), true);
  assert.equal(await limiteAtteinte(s, "9.9.9.9", t + 100), true);
  assert.equal(await limiteAtteinte(s, "9.9.9.9", t + 60_100), false);
});

test("les compteurs survivent à un redémarrage (ils sont dans le stockage)", async () => {
  const s = stockage(); const t = 3_000_000_000;
  for (let i = 0; i < 10; i++) await noterEchec(s, "1.2.3.4", t + i);
  // un nouveau connecteur relit le même stockage
  assert.equal(await limiteAtteinte(s, "1.2.3.4", t + 20), true);
});

test("l'adresse n'est jamais gardée en clair", async () => {
  const s = stockage();
  await noterEchec(s, "203.0.113.7", 4_000_000_000);
  for (const k of s.m.keys()) assert.ok(!k.includes("203.0.113.7"), k);
});

test("la liste ne grossit pas sans fin", async () => {
  const s = stockage(); const t = 5_000_000_000;
  for (let i = 0; i < 500; i++) await noterEchec(s, "1.2.3.4", t + i);
  assert.ok((await s.get("limite:global")).length <= 60);
});

import { inscriptionPermise } from "../src/index.js";
test("inscriptions : 30 par adresse et par heure, puis refus ; une autre adresse passe", async () => {
  const s = stockage(); const t = 6_000_000_000;
  for (let i = 0; i < 30; i++) assert.equal(await inscriptionPermise(s, "198.51.100.9", t + i), true);
  assert.equal(await inscriptionPermise(s, "198.51.100.9", t + 100), false);
  assert.equal(await inscriptionPermise(s, "198.51.100.10", t + 100), true);
  assert.equal(await inscriptionPermise(s, "198.51.100.9", t + 3600_200), true, "une heure après");
});

// --- audit du 28/12/2026
import { default as connecteur, Registre, Tunnel } from "../src/index.js";
globalThis.WebSocketRequestResponsePair ??= class { };
const registre = () => { const s = stockage(); s.getAlarm = async () => 1; s.setAlarm = async () => {}; return new Registre({ storage: s }); };
const demander = async (o, chemin, corps) => (await o.fetch(new Request("https://interne" + chemin, { method: "POST", body: JSON.stringify(corps) }))).json();
const envDe = (r) => ({ REGISTRE: { idFromName: (n) => n, get: () => ({ fetch: (u, i) => r.fetch(u instanceof Request ? u : new Request(u, i)) }) } });

test("un écran resté ouvert garde son numéro quand le tunnel se réveille", () => {
  const ouvertes = [["v", "v7"], ["v", "v3"]];
  const etat = (l) => ({ storage: stockage(), setWebSocketAutoResponse() {}, getWebSockets: () => l, getTags: (w) => w });
  assert.equal(new Tunnel(etat(ouvertes)).n, 8);
  assert.equal(new Tunnel(etat([])).n, 1);
});

test("5 codes faux ne bloquent une connexion que 10 minutes", (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 1_800_000_000_000 });
  const r = registre();
  for (let i = 1; i <= 6; i++) assert.equal(r.essai("g:x"), i);
  t.mock.timers.tick(600_001);
  assert.equal(r.essai("g:x"), 1); assert.equal(r.essais.size, 1);
});

test("un lot d'appels trop grand ou mal formé est refusé, une inscription mal formée aussi", async () => {
  const r = registre();
  await r.s.put("groupe:g", { appareils: [], dernier: {} });
  const { empreinteDe } = await import("node:crypto").then((c) => ({ empreinteDe: (x) => c.createHash("sha256").update(x).digest("hex") }));
  await r.s.put("jeton:" + empreinteDe("J"), { groupe: "g", expire: Date.now() / 1000 + 100 });
  const mcp = (corps) => connecteur.fetch(new Request("https://co.example/mcp", { method: "POST", headers: { authorization: "Bearer J" }, body: JSON.stringify(corps) }), envDe(r));
  const ping = { jsonrpc: "2.0", id: 1, method: "ping" };
  assert.equal((await mcp(ping)).status, 200);
  assert.equal((await mcp(Array(20).fill(ping))).status, 200);
  assert.equal((await mcp(Array(21).fill(ping))).status, 400);
  assert.equal((await mcp(null)).status, 400); assert.equal((await mcp([null])).status, 400);
  for (const corps of [null, { redirect_uris: "x" }, { redirect_uris: [5] }])
    assert.equal((await connecteur.fetch(new Request("https://co.example/register", { method: "POST", body: JSON.stringify(corps) }), envDe(r))).status, 400);
});

test("un appareil dont la fiche a été effacée l'apprend et peut se réinscrire", async () => {
  const r = registre();
  assert.equal((await demander(r, "/compte_code", { id: "parti", secret: "s", email_h: "h" })).raison, "inconnu");
  const a = await demander(r, "/inscrire", {});
  assert.equal((await demander(r, "/compte_code", { id: a.appareil_id, secret: "faux", email_h: "h" })).raison, undefined);
});

// --- troisième audit du 28/12/2026
test("une ancienne liaison qui n'en finit pas de se fermer ne sert plus", async () => {
  const { Appareil } = await import("../src/index.js");
  const recu = [];
  const vieille = { readyState: 2, send() { throw new TypeError("Can't call WebSocket send() after close()."); }, close() {} };
  const neuve = { readyState: 1, send: (m) => { recu.push(m); ap.webSocketMessage(neuve, JSON.stringify({ id: JSON.parse(m).id, result: "vu" })); } };
  let liste = [vieille, neuve];
  const ap = new Appareil({ setWebSocketAutoResponse() {}, getWebSockets: () => liste });
  assert.equal((await demander(ap, "/appel", { methode: "state" })).result, "vu"); assert.equal(recu.length, 1);
  liste = [vieille];
  assert.equal((await demander(ap, "/en_ligne", {})).ok, false);
});

test("la fin tardive de l'ancienne liaison ne ferme pas les écrans ouverts depuis", () => {
  const fermes = [];
  const vieille = { t: ["source"], readyState: 3 }, neuve = { t: ["source"], readyState: 1 }, ecran = { t: ["v", "v2"], readyState: 1, close: (c) => fermes.push(c) };
  let toutes = [neuve, ecran];
  const t = new Tunnel({ storage: stockage(), setWebSocketAutoResponse() {}, getTags: (w) => w.t, getWebSockets: (x) => toutes.filter((w) => w.t.includes(x)) });
  t.webSocketClose(vieille); assert.deepEqual(fermes, []);
  toutes = [ecran]; t.webSocketClose(neuve); assert.deepEqual(fermes, [1001]);
});
