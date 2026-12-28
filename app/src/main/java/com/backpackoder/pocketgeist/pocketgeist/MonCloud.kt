package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Mon cloud (étape 3, 01/12/2026) : la page du kit cloud (navigateur et téléphone virtuel sur le serveur de la personne),
 * montrée dans l'onglet « Mon cloud ». Ce téléphone s'y relie par le code à 6 chiffres de l'installation :
 * POST <adresse>/appairer {code} → {adresse, distant, jeton, nom}. Le jeton et l'adresse de Pocketgeist Distant vont là
 * où Distant les range (l'IA s'en sert comme avant) ; ici, seulement l'adresse de la page et le nom du cloud.
 * La page veut une session (cookie pg_moncloud, HttpOnly) : l'appli l'ouvre avec le jeton (POST /api/connexion) et la
 * donne à la WebView ; la page et la vue du navigateur de l'IA l'utilisent toutes les deux.
 */
object MonCloud {
    private const val PREFS = "pg_moncloud"
    private const val COOKIE = "pg_moncloud"

    enum class Resultat { OK, CODE_FAUX, CODE_PERIME, TROP_D_ESSAIS, JETON_REFUSE, PAS_MONCLOUD, INJOIGNABLE }

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** L'adresse de la page : celle de la liaison par code ; sinon celle qu'annonce Pocketgeist Distant (<Mon cloud>/ecran). */
    fun adresse(c: Context): String =
        prefs(c).getString("adresse", "").orEmpty().ifBlank { depuisVoir(Distant.adresseVoir()) }

    fun nom(c: Context): String = prefs(c).getString("nom", "").orEmpty().ifBlank { Distant.nom }

    /** Relié : une adresse de page et le jeton du cloud. */
    fun relie(c: Context) = adresse(c).isNotBlank() && Distant.jetonRegle(c).isNotBlank()

    /** « Autre façon » : l'adresse du navigateur de l'IA et la clé. La page d'un cloud relié par code ne vaut plus (elle
     *  recevait la clé du nouveau, 28/12/2026) : elle se redéduit de ce que ce navigateur annonce. */
    fun reglerALaMain(c: Context, distant: String, jeton: String) {
        oublier(c)
        Distant.regler(c, distant, jeton)
    }

    /** Plus de cloud : la page, Distant (adresse et jeton) et la session de la WebView sont oubliés. */
    fun oublier(c: Context) {
        val a = adresse(c)
        prefs(c).edit().clear().apply()
        Distant.oublier(c)
        if (a.isNotBlank()) runCatching {
            android.webkit.CookieManager.getInstance().apply { setCookie(a, "$COOKIE=; Path=/; Max-Age=0"); flush() }
        }
    }

    // ---------- logique pure (tests : MonCloudTest) ----------

    /** Ce que la personne a tapé : espaces retirés, « http:// » ajouté s'il manque, sans « / » final. */
    fun normaliser(saisie: String): String {
        val a = saisie.trim().replace(" ", "").trimEnd('/')
        if (a.isEmpty()) return ""
        return if (Regex("^[a-zA-Z][a-zA-Z0-9+.-]*://").containsMatchIn(a)) a else "http://$a"
    }

    /** https://, ou http:// seulement vers une adresse privée (Tailscale, réseau de la maison) : la même règle partout. */
    fun adresseAdmise(a: String): Boolean =
        Regex("^https://[^/\\s]+").containsMatchIn(a) ||
            Regex("^http://(100|10|192\\.168|172\\.(1[6-9]|2[0-9]|3[01]))\\.[0-9.]+(:[0-9]{1,5})?(/.*)?$").matches(a)

    /** Le code à 6 chiffres (espaces et tirets permis entre les chiffres) ; null s'il n'en est pas un. */
    fun code(saisie: String): String? = saisie.replace(Regex("[\\s-]"), "").takeIf { it.matches(Regex("[0-9]{6}")) }

    /** « http://h:8045/ecran » (l'écran sous Mon cloud) → « http://h:8045 » ; toute autre adresse → "". */
    fun depuisVoir(voir: String): String {
        val v = voir.split("#")[0].split("?")[0].trimEnd('/')
        return if (v.endsWith("/ecran") && v.contains("://")) v.removeSuffix("/ecran") else ""
    }

    /** La réponse de /appairer, en résultat. */
    fun lireAppairage(code: Int, corps: String): Resultat {
        if (code == 200) return try { JSONObject(corps).let { if (it.optString("jeton").length >= 16) Resultat.OK else Resultat.PAS_MONCLOUD } }
            catch (_: Exception) { Resultat.PAS_MONCLOUD }
        val erreur = try { JSONObject(corps).optString("erreur") } catch (_: Exception) { "" }
        return when {
            code == 429 -> Resultat.TROP_D_ESSAIS
            erreur == "code_faux" -> Resultat.CODE_FAUX
            erreur == "pas_de_code" -> Resultat.CODE_PERIME
            else -> Resultat.PAS_MONCLOUD
        }
    }

    // ---------- réseau (jamais sur le fil de l'écran) ----------

    private fun poster(url: String, corps: JSONObject, jeton: String? = null): Triple<Int, String, List<String>> {
        val x = URL(url).openConnection() as HttpURLConnection
        try {
            x.requestMethod = "POST"; x.doOutput = true; x.connectTimeout = 10_000; x.readTimeout = 15_000
            x.instanceFollowRedirects = false
            x.setRequestProperty("Content-Type", "application/json")
            if (jeton != null) x.setRequestProperty("Authorization", "Bearer $jeton")
            x.outputStream.use { it.write(corps.toString().toByteArray()) }
            val code = x.responseCode
            val texte = (if (code in 200..299) x.inputStream else x.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            val cookies = x.headerFields.entries.filter { it.key.equals("Set-Cookie", true) }.flatMap { it.value }
            return Triple(code, texte, cookies)
        } finally { x.disconnect() }
    }

    /** La session de la page, donnée à la WebView (même stockage pour toutes les WebView de l'appli, gardé sur le disque). */
    private fun poserSession(adresse: String, cookies: List<String>) {
        val m = android.webkit.CookieManager.getInstance()
        m.setAcceptCookie(true)
        cookies.filter { it.trimStart().startsWith("$COOKIE=") }.forEach { m.setCookie(adresse, it) }
        m.flush()
    }

    /** Se relier par le code de l'installation. [adresse] : déjà normalisée et admise. */
    fun appairer(c: Context, adresse: String, code: String): Resultat {
        val (http, corps, cookies) = try { poster("$adresse/appairer", JSONObject().put("code", code)) }
            catch (_: Exception) { return Resultat.INJOIGNABLE }
        val r = lireAppairage(http, corps)
        if (r != Resultat.OK) return r
        val j = JSONObject(corps)
        // la page : l'adresse tapée (elle répond depuis ce téléphone) ; l'IA : l'adresse de Distant donnée par le serveur
        prefs(c).edit().clear().apply()   // l'ancienne page d'abord : elle ne reçoit jamais la clé du nouveau cloud
        Distant.regler(c, j.optString("distant"), j.optString("jeton"))
        prefs(c).edit().putString("adresse", adresse).putString("nom", j.optString("nom").trim().take(40)).apply()
        poserSession(adresse, cookies)
        return Resultat.OK
    }

    /** Ouvrir (ou rouvrir) la session de la page [adresse] avec le jeton du cloud. */
    fun ouvrirSession(c: Context, adresse: String = adresse(c)): Resultat {
        val jeton = Distant.jetonRegle(c)
        if (adresse.isBlank() || jeton.isBlank()) return Resultat.JETON_REFUSE
        val (http, _, cookies) = try { poster("$adresse/api/connexion", JSONObject(), jeton) }
            catch (_: Exception) { return Resultat.INJOIGNABLE }
        return when (http) {
            200 -> { poserSession(adresse, cookies); Resultat.OK }
            401 -> Resultat.JETON_REFUSE
            else -> Resultat.PAS_MONCLOUD
        }
    }
}
