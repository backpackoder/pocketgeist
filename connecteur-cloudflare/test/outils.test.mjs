// Écrire à la suite d'un texte, ouvrir la bonne appli (audit du 28/12/2026)
import { test } from "node:test";
import assert from "node:assert/strict";
import { ecrire, paquetDe } from "../src/index.js";

function appareil(erreurs = {}) {
  const vus = [];
  return { vus, fetch: async (u, o) => {
    const d = JSON.parse(o?.body || "{}"); const params = d.params || d;
    vus.push([d.methode || d.method || d.action || new URL(typeof u === "string" ? u : u.url).pathname, params]);
    return Response.json({ result: "ok", status: "success" });
  } };
}
const noms = (a) => JSON.stringify(a.vus);

test("ajouter au texte n'efface jamais le champ", async () => {
  for (const champ of [undefined, "Message"]) {
    const a = appareil();
    await ecrire(a, { texte: " suite", effacer: false, champ });
    assert.ok(!noms(a).includes("set_text"), noms(a));
    assert.ok(noms(a).includes("keyboard/input"));
    assert.ok(noms(a).includes('"clear":false'));
    assert.equal(noms(a).includes("click"), !!champ);
  }
});
test("remplacer passe toujours par le champ", async () => {
  const a = appareil(); await ecrire(a, { texte: "x" });
  assert.ok(noms(a).includes("set_text"));
});
test("une appli au nom avec un point, et jamais au hasard entre deux", () => {
  const p = [{ label: "Booking.com", packageName: "com.booking" }, { label: "Google Maps", packageName: "com.maps" }, { label: "Google Agenda", packageName: "com.cal" }];
  assert.equal(paquetDe(p, "Booking.com"), "com.booking");
  assert.equal(paquetDe(p, "com.booking"), "com.booking");
  assert.equal(paquetDe(p, "agenda"), "com.cal");
  assert.equal(paquetDe(p, "com.sans.icone"), "com.sans.icone");
  assert.throws(() => paquetDe(p, "google"), /Plusieurs/);
  assert.throws(() => paquetDe(p, "Inconnue"), /Aucune/);
});
