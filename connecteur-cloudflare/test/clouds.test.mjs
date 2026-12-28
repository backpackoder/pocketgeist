// Pages des clouds à part, réseau IPv6, fiches des connexions, appareil retiré (27/12/2026)
import { test } from "node:test";
import assert from "node:assert/strict";
globalThis.WebSocketRequestResponsePair ??= class { };
const { default: connecteur, Registre, Tunnel, reseauDe } = await import("../src/index.js");

function stockage() {
  const m = new Map(); let lus = 0;
  return { m, get lus() { return lus; },
    async get(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async put(k, v) { m.set(k, structuredClone(v)); }, async delete(k) { m.delete(k); },
    async list({ prefix }) { const r = [...m].filter(([k]) => k.startsWith(prefix)); lus += r.length; return new Map(r); },
    async getAlarm() { return 1; }, async setAlarm() {} };
}
const demander = async (o, chemin, corps) => (await o.fetch(new Request("https://interne" + chemin, { method: "POST", body: JSON.stringify(corps) }))).json();

test("une personne en IPv6 compte pour un seul réseau", () => {
  assert.equal(reseauDe("1.2.3.4"), "1.2.3.4");
  assert.equal(reseauDe("::ffff:1.2.3.4"), "1.2.3.4");
  assert.equal(reseauDe("2001:db8:0:7:aaaa::1"), reseauDe("2001:0db8:0000:0007:bbbb:1:2:3"));
  assert.notEqual(reseauDe("2001:db8:0:7::1"), reseauDe("2001:db8:0:8::1"));
  assert.equal(reseauDe("2001:db8::1"), "2001:db8:0:0::/64");
});

test("les pages des clouds sont à une autre adresse que la page de connexion", async () => {
  const id = "abcdefghijkl";
  const r = await connecteur.fetch(new Request(`https://co.example/c/${id}/x?pgt=1`), { CLOUDS: "https://clouds.example" });
  assert.equal(r.status, 302); assert.equal(r.headers.get("location"), `https://clouds.example/c/${id}/x?pgt=1`);
  for (const p of ["/authorize", "/mcp", "/", "/appareil/inscription"])
    assert.equal((await connecteur.fetch(new Request("https://clouds.example" + p), { SEULEMENT_CLOUDS: "1" })).status, 404, p);
  const sw = await connecteur.fetch(new Request(`https://co.example/c/${id}/sw.js`, { headers: { "service-worker": "script" } }), {});
  assert.equal(sw.status, 403);
});

test("le téléphone reçoit l'adresse des clouds, le PC celle du connecteur", async () => {
  const s = stockage(), r = new Registre({ storage: s });
  const nuage = await demander(r, "/inscrire", { genre: "cloud" }), tel = await demander(r, "/inscrire", { genre: "telephone" }), pc = await demander(r, "/inscrire", { genre: "pc" });
  for (const x of [nuage, tel, pc]) { const f = await s.get("app:" + x.appareil_id); f.compte = "h"; await s.put("app:" + x.appareil_id, f); }
  const env = { CLOUDS: "https://clouds.example", REGISTRE: { idFromName: (n) => n, get: () => ({ fetch: (q, i) => r.fetch(new Request(q, i)) }) },
    TUNNEL: { idFromName: (n) => n, get: () => ({ fetch: async () => new Response('{"ok":true}') }) } };
  const ouvrir = async (x) => (await (await connecteur.fetch(new Request("https://co.example/compte/ouvrir", { method: "POST",
    headers: { authorization: `Bearer ${x.appareil_id}:${x.secret}` }, body: JSON.stringify({ appareil: nuage.appareil_id }) }), env)).json()).url;
  assert.ok((await ouvrir(tel)).startsWith("https://clouds.example/c/")); assert.ok((await ouvrir(pc)).startsWith("https://co.example/c/"));
});

test("/comptes nomme les applis d'IA sans relire les jetons de tout le monde à chaque fois", async () => {
  const s = stockage(), r = new Registre({ storage: s });
  const a = await demander(r, "/inscrire", { genre: "pc" }), g = await r.nouveauGroupe(a.appareil_id), futur = Date.now() / 1000 + 9999;
  await s.put("renouv:x", { groupe: g, ia: "ChatGPT", expire: futur });
  for (let i = 0; i < 500; i++) await s.put("renouv:autre" + i, { groupe: "autre" + i, ia: "Claude", expire: futur });
  const id = { id: a.appareil_id, secret: a.secret };
  assert.deepEqual(await demander(r, "/comptes", id), { ok: true, comptes: 1, ias: ["ChatGPT"] });
  const lus = s.lus;
  await r.noterIa(g, "Gemini", futur);
  assert.deepEqual((await demander(r, "/comptes", id)).ias, ["ChatGPT", "Gemini"]);
  assert.equal(s.lus, lus, "une seule relecture, la première fois");
});

test("un appareil retiré du compte : les pages ouvertes chez les autres se ferment", async () => {
  const s = stockage(), r = new Registre({ storage: s });
  const [a, b] = [await demander(r, "/inscrire", {}), await demander(r, "/inscrire", { genre: "cloud" })];
  for (const x of [a, b]) { const f = await s.get("app:" + x.appareil_id); f.compte = "h"; await s.put("app:" + x.appareil_id, f); }
  await s.put("compte:h", { appareils: [a.appareil_id, b.appareil_id], cree: 1 });
  const rep = await demander(r, "/compte_retirer", { id: b.appareil_id, secret: b.secret, autre: a.appareil_id });
  assert.deepEqual(rep.appareils.sort(), [a.appareil_id, b.appareil_id].sort());
  const st = stockage(); await st.put("session:1", { expire: Date.now() + 1e6 }); const fermes = [];
  const t = new Tunnel({ storage: st, setWebSocketAutoResponse() {}, getTags: () => ["v", "v1"], getWebSockets: (x) => x === "v" ? [{ close: (c) => fermes.push(c) }] : [] });
  await demander(t, "/sessions_effacer", {});
  assert.equal((await st.list({ prefix: "session:" })).size, 0); assert.deepEqual(fermes, [1008]);
});

test("une IA en boucle est freinée, pas les autres", async () => {
  const s = stockage(), r = new Registre({ storage: s });
  const h = async (v) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(v)))].map((b) => b.toString(16).padStart(2, "0")).join("");
  for (const g of ["g1", "g2"]) { await s.put("groupe:" + g, { appareils: ["x"], dernier: {} }); await s.put("jeton:" + (await h(g)), { groupe: g, ia: "Claude", expire: Date.now() / 1000 + 999 }); }
  let trop = 0; for (let i = 0; i < 600; i++) if ((await demander(r, "/acces", { jeton: "g1" })).trop) trop++;
  assert.ok(trop > 100); assert.equal((await demander(r, "/acces", { jeton: "g2" })).groupe, "g2");
});
