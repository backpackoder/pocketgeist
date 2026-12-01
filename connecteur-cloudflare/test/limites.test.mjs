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
