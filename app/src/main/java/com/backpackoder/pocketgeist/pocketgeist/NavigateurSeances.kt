package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/**
 * Le navigateur intégré de Pocketgeist (16/12/2026) : ses séances. Chaque séance a son propre profil (cookies,
 * connexions aux sites, historique), séparé des autres et du navigateur du téléphone : se connecter à un compte dans
 * une séance ne connecte pas les autres. Une séance vierge part de zéro. Rangées dans les préférences privées de l'appli.
 */
object NavigateurSeances {
    private const val PREFS = "pg_navigateur"
    const val ACCUEIL = "https://duckduckgo.com/"

    data class Seance(val id: String, val nom: String, val adresse: String, val titre: String, val vue: Long)

    private fun lire(c: Context): JSONArray = try {
        JSONArray(c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("seances", "[]"))
    } catch (_: Exception) { JSONArray() }

    private fun ecrire(c: Context, a: JSONArray) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("seances", a.toString()).apply()

    private fun deJson(o: JSONObject) = Seance(o.optString("id"), o.optString("nom"), o.optString("adresse", ACCUEIL), o.optString("titre"), o.optLong("vue"))

    /** Les séances, la plus récemment utilisée d'abord. */
    fun toutes(c: Context): List<Seance> { val a = lire(c); return (0 until a.length()).map { deJson(a.getJSONObject(it)) }.sortedByDescending { it.vue } }

    fun une(c: Context, id: String) = toutes(c).firstOrNull { it.id == id }

    /** Une nouvelle séance vierge ; son nom : « Séance 1 », « Séance 2 »… (le premier numéro libre). */
    fun creer(c: Context, nomDeBase: String): Seance {
        val a = lire(c)
        val pris = (0 until a.length()).map { a.getJSONObject(it).optString("nom") }.toSet()
        val nom = generateSequence(1) { it + 1 }.map { "$nomDeBase $it" }.first { it !in pris }
        val s = Seance("s" + System.currentTimeMillis().toString(36) + (100..999).random(), nom, ACCUEIL, "", System.currentTimeMillis())
        a.put(JSONObject().put("id", s.id).put("nom", s.nom).put("adresse", s.adresse).put("titre", "").put("vue", s.vue))
        ecrire(c, a)
        return s
    }

    private fun modifier(c: Context, id: String, f: (JSONObject) -> Unit) {
        val a = lire(c)
        for (i in 0 until a.length()) if (a.getJSONObject(i).optString("id") == id) { f(a.getJSONObject(i)); break }
        ecrire(c, a)
    }

    fun renommer(c: Context, id: String, nom: String) = modifier(c, id) { it.put("nom", nom.trim().take(40)) }

    /** La page en cours de la séance, gardée pour la rouvrir au même endroit. */
    fun noterPage(c: Context, id: String, adresse: String, titre: String) =
        modifier(c, id) { it.put("adresse", adresse.take(2000)).put("titre", titre.take(200)).put("vue", System.currentTimeMillis()) }

    /** Supprime la séance et son profil (cookies, connexions, historique). */
    fun supprimer(c: Context, id: String) {
        if (androidx.webkit.WebViewFeature.isFeatureSupported(androidx.webkit.WebViewFeature.MULTI_PROFILE))
            try { androidx.webkit.ProfileStore.getInstance().deleteProfile(profil(id)) } catch (_: Exception) { }
        val a = lire(c); val b = JSONArray()
        for (i in 0 until a.length()) if (a.getJSONObject(i).optString("id") != id) b.put(a.getJSONObject(i))
        ecrire(c, b)
    }

    /** Le nom du profil WebView de la séance (un profil par séance). */
    fun profil(id: String) = "seance-$id"
}
