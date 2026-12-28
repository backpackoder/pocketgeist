// Comptes Pocketgeist (16/12/2026) : e-mail + code, appareils rattachés au compte, connexion de l'appli Claude par le compte.
// node --test connecteur-cloudflare/test/
import { test } from "node:test";
import assert from "node:assert/strict";
import { Registre, adresseNormale, adresseMasquee, envoiPermis } from "../src/index.js";

function etat() {
  const m = new Map();
  return { m, storage: {
    async get(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async put(k, v) { m.set(k, structuredClone(v)); },
    async delete(k) { m.delete(k); },
    async list({ prefix }) { return new Map([...m].filter(([k]) => k.startsWith(prefix))); },
    async getAlarm() { return 1; }, async setAlarm() {},
  } };
}
const appel = async (r, chemin, corps) => (await r.fetch(new Request("https://interne" + chemin, { method: "POST", body: JSON.stringify(corps) }))).json();
const H = "a".repeat(64), H2 = "b".repeat(64);

async function deux() {
  const e = etat(), r = new Registre(e);
  const a = await appel(r, "/inscrire", { genre: "telephone", nom: "Téléphone" });
  const b = await appel(r, "/inscrire", { genre: "pc", nom: "PC" });
  return { e, r, a: { id: a.appareil_id, secret: a.secret }, b: { id: b.appareil_id, secret: b.secret } };
}
async function lier(r, app, h = H, ip = "198.51.100.1") {
  const { code } = await appel(r, "/compte_code", { ...app, email_h: h, ip, jour: "2026-12-16" });
  return appel(r, "/compte_lier", { ...app, email_h: h, masque: "l•••@exemple.fr", code, ip });
}

test("adresses : normalisées, refusées si invalides, masquées", () => {
  assert.equal(adresseNormale("  Lea@Exemple.FR "), "lea@exemple.fr");
  for (const x of ["", "sans-arobase", "a@b", "a b@c.fr", "x".repeat(250) + "@a.fr"]) assert.equal(adresseNormale(x), "");
  assert.equal(adresseMasquee("lea@exemple.fr"), "l•••@exemple.fr");
});

test("un code sans appareil connu est refusé ; avec un appareil, il est donné une fois", async () => {
  const { r, a } = await deux();
  assert.equal((await appel(r, "/compte_code", { id: a.id, secret: "faux", email_h: H, ip: "x", jour: "j" })).ok, false);
  const c = await appel(r, "/compte_code", { ...a, email_h: H, ip: "x", jour: "j" });
  assert.ok(c.ok && /^\d{6}$/.test(c.code));
});

test("deux appareils du même e-mail sont dans le même compte et la même connexion Claude", async () => {
  const { e, r, a, b } = await deux();
  assert.ok((await lier(r, a)).ok);
  assert.ok((await lier(r, b)).ok);
  const l = await appel(r, "/compte_appareils", { ...a });
  assert.equal(l.masque, "l•••@exemple.fr");
  assert.deepEqual(l.appareils.map((x) => [x.nom, x.moi]), [["Téléphone", true], ["PC", false]]);
  const g = e.m.get("groupe:compte-" + H.slice(0, 32));
  assert.deepEqual(g.appareils, [a.id, b.id]);
});

test("un mauvais code ne relie rien ; 5 essais faux effacent le code", async () => {
  const { r, a } = await deux();
  const { code } = await appel(r, "/compte_code", { ...a, email_h: H, ip: "x", jour: "j" });
  const faux = code === "000000" ? "000001" : "000000";
  for (let i = 0; i < 4; i++) assert.equal((await appel(r, "/compte_lier", { ...a, email_h: H, code: faux, ip: "10.0.0." + i })).raison, "code");
  assert.equal((await appel(r, "/compte_lier", { ...a, email_h: H, code: faux, ip: "10.0.1.1" })).raison, "trop");
  assert.equal((await appel(r, "/compte_lier", { ...a, email_h: H, code, ip: "10.0.1.2" })).ok, false, "le bon code ne sert plus");
});

test("un code ne sert qu'une fois et ne vaut que pour son adresse", async () => {
  const { r, a, b } = await deux();
  const { code } = await appel(r, "/compte_code", { ...a, email_h: H, ip: "x", jour: "j" });
  assert.equal((await appel(r, "/compte_lier", { ...b, email_h: H2, code, ip: "y" })).ok, false);
  assert.ok((await appel(r, "/compte_lier", { ...a, email_h: H, code, ip: "y" })).ok);
  assert.equal((await appel(r, "/compte_lier", { ...b, email_h: H, code, ip: "y" })).ok, false);
});

test("se déconnecter ou retirer un appareil ; le dernier appareil parti, le compte disparaît", async () => {
  const { e, r, a, b } = await deux();
  await lier(r, a); await lier(r, b);
  assert.ok((await appel(r, "/compte_retirer", { ...a, autre: b.id })).ok);
  assert.deepEqual((await appel(r, "/compte_appareils", { ...a })).appareils.map((x) => x.id), [a.id]);
  assert.equal((await appel(r, "/compte_appareils", { ...b })).appareils.length, 0);
  assert.ok((await appel(r, "/compte_retirer", { ...a })).ok);
  assert.equal(e.m.get("compte:" + H), undefined);
  assert.equal(e.m.get("groupe:compte-" + H.slice(0, 32)), undefined);
});

test("un appareil qui change de compte quitte l'ancien", async () => {
  const { e, r, a } = await deux();
  await lier(r, a, H); await lier(r, a, H2);
  assert.equal(e.m.get("compte:" + H), undefined);
  assert.deepEqual(e.m.get("compte:" + H2).appareils, [a.id]);
});

test("un autre compte ne peut pas retirer mes appareils", async () => {
  const { r, a, b } = await deux();
  await lier(r, a, H); await lier(r, b, H2);
  assert.equal((await appel(r, "/compte_retirer", { ...b, autre: a.id })).ok, false);
});

test("appli Claude par le compte : jeton pour la connexion du compte, qui voit tous ses appareils", async () => {
  const { r, a, b } = await deux();
  await lier(r, a); await lier(r, b);
  const { code } = await appel(r, "/compte_code", { sans_appareil: true, email_h: H, ip: "z", jour: "j" });
  const x = await appel(r, "/compte_autoriser", { email_h: H, code, ip: "z", client_id: "cli", redirect_uri: "https://claude.ai/api/mcp/auth_callback", challenge: "C" });
  assert.ok(x.ok && x.code_oauth);
  const j = await appel(r, "/jeton", { grant_type: "authorization_code", code: x.code_oauth, client_id: "cli", redirect_uri: "https://claude.ai/api/mcp/auth_callback", verif: "C" });
  assert.ok(j.access_token);
  const acces = await appel(r, "/acces", { jeton: j.access_token });
  assert.equal(acces.groupe, "compte-" + H.slice(0, 32));
  assert.equal((await appel(r, "/groupe", { groupe: acces.groupe })).appareils.length, 2);
});

test("appli Claude par un compte sans appareil : refusé", async () => {
  const { r } = await deux();
  const { code } = await appel(r, "/compte_code", { sans_appareil: true, email_h: H, ip: "z", jour: "j" });
  assert.equal((await appel(r, "/compte_autoriser", { email_h: H, code, ip: "z", client_id: "c", redirect_uri: "u", challenge: "C" })).raison, "vide");
});

test("envois limités : 5 par adresse et par heure, 250 par jour", async () => {
  const { r, a } = await deux();
  for (let i = 0; i < 5; i++) assert.ok((await appel(r, "/compte_code", { ...a, email_h: H, ip: "ip" + i, jour: "j" })).ok);
  assert.equal((await appel(r, "/compte_code", { ...a, email_h: H, ip: "autre", jour: "j" })).raison, "trop");
  const s = etat().storage;
  for (let i = 0; i < 250; i++) assert.ok(await envoiPermis(s, "jour:j", 250, 86400_000, 1000 + i));
  assert.equal(await envoiPermis(s, "jour:j", 250, 86400_000, 2000), false);
  assert.ok(await envoiPermis(s, "jour:j", 250, 86400_000, 1000 + 86400_001 + 300), "le lendemain, ça repart");
});

test("un cloud (Pocketgeist pour Linux) rejoint le compte avec son genre", async () => {
  const e = etat(), r = new Registre(e);
  const c = await appel(r, "/inscrire", { genre: "cloud", nom: "Cloud NAS" });
  const app = { id: c.appareil_id, secret: c.secret };
  assert.ok((await lier(r, app)).ok);
  const l = await appel(r, "/compte_appareils", { ...app });
  assert.deepEqual(l.appareils.map((x) => x.genre), ["cloud"]);
});

test("ouvrir un appareil du compte (cloud, téléphone, PC) : même compte, billet à usage unique, nom de qui ouvre", async () => {
  const e = etat(), r = new Registre(e);
  const tel = await appel(r, "/inscrire", { genre: "telephone", nom: "Tél" });
  const cl = await appel(r, "/inscrire", { genre: "cloud", nom: "NAS" });
  const autre = await appel(r, "/inscrire", { genre: "telephone", nom: "Autre" });
  const A = { id: tel.appareil_id, secret: tel.secret }, C = { id: cl.appareil_id, secret: cl.secret }, X = { id: autre.appareil_id, secret: autre.secret };
  await lier(r, A, H); await lier(r, C, H); await lier(r, X, H2);
  assert.equal((await appel(r, "/compte_ouvrir", { ...X, cible: C.id })).raison, "compte", "un autre compte ne l'ouvre pas");
  assert.ok((await appel(r, "/compte_ouvrir", { ...C, cible: A.id })).ok, "un téléphone s'ouvre aussi (son écran partagé)");
  assert.equal((await appel(r, "/compte_ouvrir", { ...A, cible: A.id })).raison, "moi", "pas soi-même");
  const o = await appel(r, "/compte_ouvrir", { ...A, cible: C.id });
  assert.ok(o.ok && o.ticket);
  assert.equal((await appel(r, "/ticket_utiliser", { ticket: o.ticket, cible: A.id })).ok, false, "pas pour un autre appareil");
  const o2 = await appel(r, "/compte_ouvrir", { ...A, cible: C.id });
  const u = await appel(r, "/ticket_utiliser", { ticket: o2.ticket, cible: C.id });
  assert.ok(u.ok); assert.equal(u.de, "Tél", "l'appareil ouvert sait qui l'ouvre");
  assert.equal((await appel(r, "/ticket_utiliser", { ticket: o2.ticket, cible: C.id })).ok, false, "une seule fois");
});

test("trames du tunnel : genre, numéro, contenu", async () => {
  const { trame, lireTrame, T } = await import("../src/index.js");
  const t = lireTrame(trame(T.REP_MORCEAU, 70000, new Uint8Array([1, 2, 3])));
  assert.equal(t.genre, T.REP_MORCEAU); assert.equal(t.id, 70000); assert.deepEqual([...t.contenu], [1, 2, 3]);
  assert.equal(new TextDecoder().decode(lireTrame(trame(T.WS_TEXTE, 1, "é")).contenu), "é");
});

test("renommer un appareil du compte : soi-même, un autre, jamais celui d'un autre compte ni un nom vide", async () => {
  const { r, a, b } = await deux();
  await lier(r, a); await lier(r, b);
  assert.equal((await appel(r, "/compte_renommer", { ...a, nom: "  Mon\ntéléphone " })).nom, "Mon téléphone");
  assert.ok((await appel(r, "/compte_renommer", { ...a, autre: b.id, nom: "Bureau" })).ok);
  assert.deepEqual((await appel(r, "/compte_appareils", { ...b })).appareils.map((x) => x.nom), ["Mon téléphone", "Bureau"]);
  assert.equal((await appel(r, "/compte_renommer", { ...a, nom: "   " })).raison, "nom");
  await lier(r, b, H2);
  assert.equal((await appel(r, "/compte_renommer", { ...a, autre: b.id, nom: "Volé" })).ok, false);
  assert.equal((await appel(r, "/compte_renommer", { id: a.id, secret: "faux", nom: "X" })).ok, false);
});

test("passer d'un compte à un autre : tous ceux de l'ancien compte sont rendus, pour fermer leurs pages ouvertes", async () => {
  const { r, a, b } = await deux();
  assert.deepEqual((await lier(r, a)).anciens, []);
  await lier(r, b);
  assert.deepEqual((await lier(r, b)).anciens, []); // le même compte : rien à fermer
  assert.deepEqual((await lier(r, a, H2)).anciens.sort(), [a.id, b.id].sort());
});
