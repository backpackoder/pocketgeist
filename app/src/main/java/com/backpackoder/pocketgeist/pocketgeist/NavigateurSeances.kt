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

    /** Les moteurs de recherche au choix (27/12/2026) : leur page d'accueil, et ce qui précède les mots cherchés. */
    class Moteur(val id: String, val nom: String, val accueil: String, val recherche: String)
    val MOTEURS = listOf(
        Moteur("duckduckgo", "DuckDuckGo", "https://duckduckgo.com/", "https://duckduckgo.com/?q="),
        Moteur("google", "Google", "https://www.google.com/", "https://www.google.com/search?q="),
        Moteur("bing", "Bing", "https://www.bing.com/", "https://www.bing.com/search?q="),
        Moteur("brave", "Brave Search", "https://search.brave.com/", "https://search.brave.com/search?q="),
        Moteur("ecosia", "Ecosia", "https://www.ecosia.org/", "https://www.ecosia.org/search?q="),
        Moteur("qwant", "Qwant", "https://www.qwant.com/", "https://www.qwant.com/?q="),
        Moteur("startpage", "Startpage", "https://www.startpage.com/", "https://www.startpage.com/do/search?q="),
    )
    fun moteur(c: Context): Moteur = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("moteur", "").let { id -> MOTEURS.firstOrNull { it.id == id } ?: MOTEURS[0] }

    /** Changer de moteur : les sessions restées sur la page d'accueil d'un moteur passent à celle du nouveau. */
    fun choisirMoteur(c: Context, m: Moteur) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("moteur", m.id).apply()
        for (s in toutes(c)) if (accueilDUnMoteur(s.adresse)) modifier(c, s.id) { it.put("adresse", m.accueil).put("titre", "") }
    }

    /** Une page d'accueil de moteur (avec ou sans « / » final ni petits paramètres), pas une recherche. */
    fun accueilDUnMoteur(adresse: String): Boolean {
        val a = adresse.substringBefore('#').trimEnd('/')
        return MOTEURS.any { m -> val h = m.accueil.trimEnd('/'); a == h || (a.startsWith("$h/?") || a.startsWith("$h?")) && !Regex("[?&]q=").containsMatchIn(a) }
    }

    data class Seance(val id: String, val nom: String, val adresse: String, val titre: String, val vue: Long)

    private fun lire(c: Context): JSONArray = try {
        JSONArray(c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("seances", "[]"))
    } catch (_: Exception) { JSONArray() }

    private fun ecrire(c: Context, a: JSONArray) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("seances", a.toString()).apply()

    private fun deJson(o: JSONObject) = Seance(o.optString("id"), o.optString("nom").replace(Regex("^Séance (?=[0-9]+$)"), "Session "), o.optString("adresse"), o.optString("titre"), o.optLong("vue"))

    /** Les séances, la plus récemment utilisée d'abord. */
    fun toutes(c: Context): List<Seance> { val a = lire(c); return (0 until a.length()).map { deJson(a.getJSONObject(it)) }.sortedByDescending { it.vue } }

    fun une(c: Context, id: String) = toutes(c).firstOrNull { it.id == id }

    /** Une nouvelle séance vierge ; son nom : « Session 1 », « Session 2 »… (le premier numéro libre). */
    fun creer(c: Context, nomDeBase: String): Seance {
        val a = lire(c)
        val pris = (0 until a.length()).map { deJson(a.getJSONObject(it)).nom }.toSet()
        val nom = generateSequence(1) { it + 1 }.map { "$nomDeBase $it" }.first { it !in pris }
        val s = Seance("s" + System.currentTimeMillis().toString(36) + (100..999).random(), nom, moteur(c).accueil, "", System.currentTimeMillis())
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

    /** L'image de la page, montrée dans la liste des sessions (29/12/2026) : dans le téléphone seulement, jamais sauvegardée ailleurs. */
    fun apercu(c: Context, id: String) = java.io.File(java.io.File(c.noBackupFilesDir, "apercus").apply { mkdirs() }, "$id.jpg")
    private val images = java.util.concurrent.Executors.newSingleThreadExecutor()
    fun noterApercu(c: Context, id: String, image: android.graphics.Bitmap) = images.execute {
        try {
            if (une(c, id) == null) return@execute   // supprimée entre-temps
            val l = 540; val p = android.graphics.Bitmap.createScaledBitmap(image, l, (image.height * l.toLong() / image.width).toInt().coerceAtLeast(1), true)
            val f = apercu(c, id); val neuf = java.io.File(f.path + ".neuf")
            neuf.outputStream().use { p.compress(android.graphics.Bitmap.CompressFormat.JPEG, 82, it) }
            neuf.renameTo(f)
            if (une(c, id) == null) f.delete()
        } catch (e: Exception) { Journal.ignoree("NavigateurSeances.noterApercu", e) }
    }

    /** Supprime la session et son profil (cookies, connexions, historique). Un profil encore en mémoire ne s'efface pas : il
     *  est alors vidé tout de suite, et supprimé à la prochaine ouverture du navigateur. */
    fun supprimer(c: Context, id: String) {
        NavigateurFond.oublier(id)
        if (!effacerProfil(id)) {
            try {
                androidx.webkit.ProfileStore.getInstance().getProfile(profil(id))?.let { it.cookieManager.removeAllCookies(null); it.cookieManager.flush(); it.webStorage.deleteAllData() }
            } catch (e: Exception) { Journal.ignoree("NavigateurSeances.supprimer", e) }
            val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            p.edit().putStringSet("a_effacer", p.getStringSet("a_effacer", emptySet())!! + id).apply()
        }
        val a = lire(c); val b = JSONArray()
        for (i in 0 until a.length()) if (a.getJSONObject(i).optString("id") != id) b.put(a.getJSONObject(i))
        ecrire(c, b)
        apercu(c, id).delete()
    }

    /** Le nom du profil WebView de la séance (un profil par séance). */
    fun profil(id: String) = "seance-$id"

    private fun effacerProfil(id: String): Boolean {
        if (!androidx.webkit.WebViewFeature.isFeatureSupported(androidx.webkit.WebViewFeature.MULTI_PROFILE)) return true
        return try { androidx.webkit.ProfileStore.getInstance().deleteProfile(profil(id)); true } catch (_: Exception) { false }
    }

    /** Les profils de sessions déjà supprimées, qui étaient en mémoire à ce moment-là : effacés avant d'ouvrir une page. */
    fun finirEffacements(c: Context) {
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val reste = p.getStringSet("a_effacer", emptySet())!!
        if (reste.isNotEmpty()) p.edit().putStringSet("a_effacer", reste.filterNot { effacerProfil(it) }.toSet()).apply()
    }
}
