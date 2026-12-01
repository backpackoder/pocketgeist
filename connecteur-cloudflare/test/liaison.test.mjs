// Liaison d'une IA par code (01/12/2026) : avec les applis récentes, un code juste ne relie rien tant que la personne
// n'a pas confirmé sur l'appareil qui l'a montré. node --test connecteur-cloudflare/test/
import { test } from "node:test";
import assert from "node:assert/strict";
import { Registre } from "../src/index.js";

function etat() {
  const m = new Map();
  return { storage: {
    async get(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async put(k, v) { m.set(k, structuredClone(v)); },
    async delete(k) { m.delete(k); },
    async list({ prefix }) { return new Map([...m].filter(([k]) => k.startsWith(prefix))); },
    async getAlarm() { return 1; }, async setAlarm() {},
  } };
}
const appel = async (r, chemin, corps) => (await r.fetch(new Request("https://interne" + chemin, { method: "POST", body: JSON.stringify(corps) }))).json();
const demande = { client_id: "cli", redirect_uri: "https://claude.ai/api/mcp/auth_callback", challenge: "x", state: "s", nom: "Claude", ip: "198.51.100.1" };

async function appareils() {
  const r = new Registre(etat());
  const a = await appel(r, "/inscrire", { genre: "telephone", nom: "A" });
  const b = await appel(r, "/inscrire", { genre: "pc", nom: "B" });
  return { r, a: { id: a.appareil_id, secret: a.secret }, b: { id: b.appareil_id, secret: b.secret } };
}

test("ancienne appli : le code juste relie directement (compatibilité)", async () => {
  const { r, a } = await appareils();
  const { code } = await appel(r, "/code", { ...a });
  const x = await appel(r, "/echanger_code", { ...demande, code });
  assert.ok(x.ok && x.code_oauth && !x.attente);
});

test("appli récente : le code juste attend la confirmation de l'appareil", async () => {
  const { r, a } = await appareils();
  const { code } = await appel(r, "/code", { ...a, confirmer: true });
  const x = await appel(r, "/echanger_code", { ...demande, code });
  assert.ok(x.ok && x.attente && !x.code_oauth, "pas de liaison avant la confirmation");
  assert.equal(x.app, a.id);
  assert.deepEqual(await appel(r, "/demande_etat", { d: x.attente }), { ok: true, pret: false });
  const ok = await appel(r, "/approuver", { ...a, d: x.attente });
  assert.ok(ok.ok);
  const e = await appel(r, "/demande_etat", { d: x.attente });
  assert.ok(e.pret && e.code_oauth);
});

test("un autre appareil ne peut pas confirmer à sa place", async () => {
  const { r, a, b } = await appareils();
  const { code } = await appel(r, "/code", { ...a, confirmer: true });
  const x = await appel(r, "/echanger_code", { ...demande, code });
  const autre = await appel(r, "/approuver", { ...b, d: x.attente });
  assert.equal(autre.ok, false);
  const faux = await appel(r, "/approuver", { id: a.id, secret: "mauvais", d: x.attente });
  assert.equal(faux.ok, false);
});

test("refus sur l'appareil : la page l'apprend et rien n'est relié", async () => {
  const { r, a } = await appareils();
  const { code } = await appel(r, "/code", { ...a, confirmer: true });
  const x = await appel(r, "/echanger_code", { ...demande, code });
  await appel(r, "/refuser", { ...a, d: x.attente });
  assert.equal((await appel(r, "/approuver", { ...a, d: x.attente })).ok, false);
  const e = await appel(r, "/demande_etat", { d: x.attente });
  assert.deepEqual(e, { ok: false, refusee: true });
});

test("un code ne sert qu'une fois, un code faux est compté", async () => {
  const { r, a } = await appareils();
  const { code } = await appel(r, "/code", { ...a, confirmer: true });
  assert.ok((await appel(r, "/echanger_code", { ...demande, code })).ok);
  assert.equal((await appel(r, "/echanger_code", { ...demande, client_id: "autre", code })).ok, false);
});
