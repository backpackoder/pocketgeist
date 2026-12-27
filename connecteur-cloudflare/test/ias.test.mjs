// Les applis d'IA qui peuvent se relier (27/12/2026) : reconnues à leur adresse de retour, nommées par elle.
// node --test connecteur-cloudflare/test/
import { test } from "node:test";
import assert from "node:assert/strict";
import { Registre, iaDuRetour } from "../src/index.js";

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
const GEMINI = "https://oauth-redirect.googleusercontent.com/r/user_bound_custom-mcp-000000000000000000000000";

test("chaque IA est reconnue à son adresse", () => {
  assert.equal(iaDuRetour("https://claude.ai/api/mcp/auth_callback"), "Claude");
  assert.equal(iaDuRetour("https://claude.com/api/mcp/auth_callback"), "Claude");
  assert.equal(iaDuRetour("https://chatgpt.com/connector_platform_oauth_redirect"), "ChatGPT");
  assert.equal(iaDuRetour("https://chatgpt.com/connector/oauth/Ab_9-x"), "ChatGPT");
  assert.equal(iaDuRetour(GEMINI), "Gemini");
  assert.equal(iaDuRetour("https://callback.mistral.ai/v1/integrations_auth/oauth2_callback"), "Le Chat");
});

test("les adresses qui leur ressemblent sont refusées", () => {
  for (const u of ["", null, "http://claude.ai/api/mcp/auth_callback", "https://claude.ai.pirate.fr/api/mcp/auth_callback",
    "https://claude.ai/api/mcp/auth_callback?x=1", "https://claude.ai/api/mcp/auth_callback/", "https://claudexai/api/mcp/auth_callback",
    "https://moi@chatgpt.com/connector_platform_oauth_redirect", "https://chatgpt.com:8443/connector/oauth/a", "https://chatgpt.com/connector/oauth/",
    "https://chatgpt.com/connector/oauth/../../x", "https://chatgpt.com/connector/oauth/a#b", "https://chatgpt.com/connector/oauth/a\nhttps://pirate.fr",
    GEMINI + "/x", GEMINI.replace("/r/", "/z/"), "https://googleusercontent.com/r/a", "https://callback.mistral.ai/autre"]) assert.equal(iaDuRetour(u), "", String(u));
});

test("le jeton garde l'IA à qui la personne a donné l'accès, même renouvelé ; l'appareil sait lesquelles sont reliées", async () => {
  const r = new Registre(etat());
  const a = await appel(r, "/inscrire", { genre: "telephone", nom: "A" }), app = { id: a.appareil_id, secret: a.secret };
  const relier = async (uri) => {
    const { code } = await appel(r, "/code", { ...app });
    const x = await appel(r, "/echanger_code", { client_id: "cli" + uri, redirect_uri: uri, challenge: "x", code, ip: "198.51.100.1" });
    return appel(r, "/jeton", { grant_type: "authorization_code", code: x.code_oauth, client_id: "cli" + uri, redirect_uri: uri, verif: "x" });
  };
  const j = await relier(GEMINI);
  assert.equal((await appel(r, "/acces", { jeton: j.access_token })).ia, "Gemini");
  const j2 = await appel(r, "/jeton", { grant_type: "refresh_token", refresh_token: j.refresh_token });
  assert.equal((await appel(r, "/acces", { jeton: j2.access_token })).ia, "Gemini");
  await relier("https://claude.ai/api/mcp/auth_callback");
  assert.deepEqual((await appel(r, "/comptes", { ...app })).ias.sort(), ["Claude", "Gemini"]);
});
