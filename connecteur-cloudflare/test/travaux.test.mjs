// Plusieurs IA en même temps (29/12/2026) : les appareils d'un même compte, et eux seuls, se disent ce que leurs IA font.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Registre, Appareil, travauxPropres } from "../src/index.js";

globalThis.WebSocketRequestResponsePair ??= class {};
function magasin() {
  const m = new Map();
  return { m, storage: {
    async get(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async put(k, v) { m.set(k, structuredClone(v)); }, async delete(k) { m.delete(k); },
    async list({ prefix }) { return new Map([...m].filter(([k]) => k.startsWith(prefix))); },
    async getAlarm() { return 1; }, async setAlarm() {},
  } };
}
const fauxWs = (id) => { let f = { id }; return { recus: [], readyState: 1, send(x) { this.recus.push(JSON.parse(x)); }, close() { this.readyState = 3; },
  serializeAttachment(v) { f = structuredClone(v); }, deserializeAttachment: () => f }; };

function monde() {
  const { m, storage } = magasin(), objets = {}, ws = {};
  const env = {
    REGISTRE: { idFromName: (n) => n, get: () => ({ fetch: (u, i) => reg.fetch(new Request(u, i)) }) },
    APPAREIL: { idFromName: (n) => n, get: (n) => ({ fetch: (u, i) => objets[n].fetch(new Request(u, i)) }) },
  };
  const reg = new Registre({ storage }, env);
  for (const [id, compte] of [["tel", "c1"], ["pc", "c1"], ["ancien", "c1"], ["nuage", "c1"], ["voisin", "c2"]]) {
    m.set("app:" + id, { genre: id === "pc" ? "pc" : id === "nuage" ? "cloud" : "telephone", nom: "Mon " + id, compte });
    ws[id] = fauxWs(id);
    objets[id] = new Appareil({ setWebSocketAutoResponse() {}, getWebSockets: () => (ws[id].readyState === 1 ? [ws[id]] : []) }, env);
  }
  m.set("compte:c1", { appareils: ["tel", "pc", "ancien", "nuage"] });
  m.set("compte:c2", { appareils: ["voisin"] });
  const dire = (id, x) => objets[id].webSocketMessage(ws[id], JSON.stringify(x));
  return { ws, objets, dire, m };
}
const T = { cle: "s1", lieu: "ecran", ia: "Claude", texte: "Remplit le formulaire", etat: "travaille" };

test("un travail arrive chez les appareils du compte qui savent le montrer, et chez personne d'autre", async () => {
  const w = monde();
  await w.dire("tel", { travaux: [] }); await w.dire("voisin", { travaux: [] });
  await w.dire("pc", { travaux: [T] });
  assert.deepEqual(w.ws.tel.recus, [{ method: "autres/travaux", params: { appareil: { id: "pc", genre: "pc", nom: "Mon pc" }, travaux: [T] } }]);
  assert.equal(w.ws.voisin.recus.length, 0);
  assert.equal(w.ws.ancien.recus.length, 0, "une version d'avant ne reçoit rien");
});

test("un appareil qui arrive voit ce qui se passe déjà", async () => {
  const w = monde();
  await w.dire("pc", { travaux: [T] });
  await w.dire("tel", { travaux: [] });
  assert.equal(w.ws.tel.recus.length, 1);
  assert.equal(w.ws.tel.recus[0].params.travaux[0].texte, T.texte);
});

test("la liaison coupée : le travail disparaît chez les autres", async () => {
  const w = monde();
  await w.dire("tel", { travaux: [] }); await w.dire("pc", { travaux: [T] });
  w.ws.pc.readyState = 3;
  await w.objets.pc.webSocketClose(w.ws.pc, 1000);
  assert.deepEqual(w.ws.tel.recus.at(-1).params.travaux, []);
});

test("de loin : pause, arrêt et refus seulement, et seulement dans le même compte", async () => {
  const w = monde();
  await w.dire("tel", { travaux: [] }); await w.dire("pc", { travaux: [T] }); await w.dire("voisin", { travaux: [] });
  const avant = w.ws.pc.recus.length;
  for (const quoi of ["oui", "reprendre", "message", ""]) await w.dire("tel", { ordre: { appareil: "pc", cle: "s1", quoi } });
  await w.dire("voisin", { ordre: { appareil: "pc", cle: "s1", quoi: "arret" } });
  assert.equal(w.ws.pc.recus.length, avant);
  await w.dire("tel", { ordre: { appareil: "pc", cle: "s1", quoi: "pause" } });
  assert.deepEqual(w.ws.pc.recus.at(-1), { method: "autres/ordre", params: { quoi: "pause", cle: "s1", de: "Mon tel" } });
});

test("un appareil retiré du compte ne dit et ne reçoit plus rien", async () => {
  const w = monde();
  await w.dire("tel", { travaux: [] }); await w.dire("pc", { travaux: [] });
  w.m.set("compte:c1", { appareils: ["tel"] }); w.m.set("app:pc", { genre: "pc", nom: "Mon pc" });
  const n = w.ws.tel.recus.length;
  await w.dire("pc", { travaux: [T] }); await w.dire("pc", { ordre: { appareil: "tel", cle: "x", quoi: "arret" } });
  assert.equal(w.ws.tel.recus.length, n);
});

test("contenu nettoyé et cadence limitée", async () => {
  const p = travauxPropres([{ ...T, texte: "a\nb" + "x".repeat(900), secret: "s" }, { ...T, etat: "autre" }, null, { ...T, cle: "" }]);
  assert.equal(p.length, 1); assert.equal(p[0].texte.length, 220); assert.ok(!("secret" in p[0])); assert.ok(!p[0].texte.includes("\n"));
  const w = monde();
  await w.dire("tel", { travaux: [] });
  for (let i = 0; i < 90; i++) await w.dire("pc", { travaux: [{ ...T, texte: "t" + i }] });
  assert.ok(w.ws.tel.recus.length <= 60);
});

test("réseau tombé sans adieu : le travail disparaît aussi chez les autres", async () => {
  const w = monde();
  await w.dire("tel", { travaux: [] }); await w.dire("pc", { travaux: [T] });
  w.ws.pc.readyState = 3;
  await w.objets.pc.webSocketError(w.ws.pc, new Error("coupé"));
  assert.deepEqual(w.ws.tel.recus.at(-1).params.travaux, []);
});

test("seul dans son compte : le registre n'est pas redemandé à chaque phrase, et un appareil qui arrive voit la suite", async () => {
  const w = monde(); let appels = 0;
  w.m.set("compte:c1", { appareils: ["pc"] });
  const vrai = w.objets.pc.pairs.bind(w.objets.pc); w.objets.pc.pairs = (id) => { appels++; return vrai(id); };
  await w.dire("pc", { travaux: [] });
  for (let i = 0; i < 10; i++) await w.dire("pc", { travaux: [{ ...T, texte: "t" + i }] });
  assert.equal(appels, 1);
  w.m.set("compte:c1", { appareils: ["pc", "tel"] });
  await w.dire("tel", { travaux: [] });
  assert.equal(w.ws.tel.recus.at(-1).params.travaux[0].texte, "t9");
  await w.dire("pc", { travaux: [] });
  assert.deepEqual(w.ws.tel.recus.at(-1).params.travaux, []);
});

test("textes trop longs pour la liaison : raccourcis, pas perdus", async () => {
  const w = monde(), vrai = w.ws.pc.serializeAttachment.bind(w.ws.pc);
  w.ws.pc.serializeAttachment = (v) => { if (JSON.stringify(v).length > 1000) throw new Error("trop gros"); vrai(v); };
  await w.dire("tel", { travaux: [] });
  await w.dire("pc", { travaux: [1, 2, 3, 4].map((n) => ({ ...T, cle: "s" + n, texte: "é".repeat(220) })) });
  assert.equal(w.ws.tel.recus.at(-1).params.travaux.length, 4);
});
