package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Calendar

/**
 * Pocketgeist : ce que l'assistant consomme, et les limites que l'utilisateur fixe.
 * Chaque tâche est notée (date, fournisseur, modèle, tokens, coût). Coût :
 * - Claude avec une clé d'API : estimé avec les prix publics d'Anthropic (ci-dessous) ;
 * - Mon serveur (abonnement) : chiffre donné par Claude Code, en « équivalent API » (l'abonnement ne le facture pas) ;
 * - OpenAI ou compatible : estimé seulement si l'utilisateur a saisi les prix de son fournisseur.
 * Limites (0 = aucune) en tokens et en dollars, par tâche, par jour, par semaine (7 jours) et par mois (30 jours).
 */
object Conso {
    private const val FICHIER = "pg_conso.json"
    private const val PREFS = "pg_conso"
    private const val MAX_LIGNES = 2000

    /** Prix publics Anthropic en dollars par million de tokens : entrée, sortie, lecture du cache (12/2026). */
    private val PRIX_CLAUDE = mapOf(
        "claude-haiku-5-5" to Triple(0.10, 0.50, 0.01),
        "claude-haiku-4-5" to Triple(1.0, 5.0, 0.10),
        "claude-sonnet-5-6" to Triple(2.0, 10.0, 0.10),
        "claude-sonnet-5-5" to Triple(2.0, 10.0, 0.10),
        "claude-sonnet-5" to Triple(2.0, 10.0, 0.20),
        "claude-sonnet-4-6" to Triple(3.0, 15.0, 0.30),
        "claude-opus-5-6" to Triple(4.0, 20.0, 0.20),
        "claude-opus-5-5" to Triple(4.0, 20.0, 0.20),
        "claude-opus-5" to Triple(5.0, 25.0, 0.50),
        "claude-opus-4-8" to Triple(5.0, 25.0, 0.50),
        "claude-opus-4-7" to Triple(5.0, 25.0, 0.50),
        "claude-opus-4-6" to Triple(5.0, 25.0, 0.50),
        "claude-fable-5-2" to Triple(8.0, 40.0, 0.20),
        "claude-fable-5-1" to Triple(10.0, 50.0, 0.25),
        "claude-fable-5" to Triple(10.0, 50.0, 1.0),
    )
    /** Haiku 5.5 coûte cinq fois plus au-delà de 100 000 tokens d'entrée. */
    private val HAIKU_LONG = Triple(0.50, 2.50, 0.05)
    /** Un modèle Claude sorti après cette version : compté au tarif le plus cher. Sans prix, la limite en dollars ne
     *  s'appliquait pas du tout, sans rien dire (audit du 28/12/2026). */
    private val PRIX_INCONNU = Triple(10.0, 50.0, 1.0)

    internal fun coutClaude(modele: String, entree: Long, sortie: Long, cache: Long): Double {
        val m = modele.trim().lowercase()
        val p = if (m.startsWith("claude-haiku-5-5") && entree + cache > 100_000) HAIKU_LONG
            else PRIX_CLAUDE[m] ?: PRIX_CLAUDE[m.replace(Regex("-\\d{8}$"), "")] ?: PRIX_INCONNU
        return (entree * p.first + sortie * p.second + cache * p.third) / 1_000_000.0
    }

    class Ligne(val date: Long, val fournisseur: String, val modele: String, val entree: Long, val sortie: Long,
                val cache: Long, val coutUsd: Double?, val abonnement: Boolean, val demande: String) {
        val tokens: Long get() = entree + sortie + cache
    }

    enum class Periode(val jours: Int) { TACHE(0), JOUR(1), SEMAINE(7), MOIS(30) }

    // ---- Prix ---------------------------------------------------------------------------------------------------
    fun prixPerso(c: Context): Pair<Double, Double> {
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return p.getFloat("prix_entree", 0f).toDouble() to p.getFloat("prix_sortie", 0f).toDouble()
    }
    fun setPrixPerso(c: Context, entree: Double, sortie: Double) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putFloat("prix_entree", entree.toFloat()).putFloat("prix_sortie", sortie.toFloat()).apply()

    /** Coût estimé d'un appel, ou null si on ne connaît pas les prix. */
    fun estimer(c: Context, type: FournisseurIA.Type, modele: String, entree: Long, sortie: Long, cache: Long): Double? {
        if (type == FournisseurIA.Type.CLAUDE) return coutClaude(modele, entree, sortie, cache)
        val (pe, ps) = prixPerso(c)
        if (pe <= 0 && ps <= 0) return null
        return ((entree + cache) * pe + sortie * ps) / 1_000_000.0
    }

    // ---- Limites ------------------------------------------------------------------------------------------------
    fun limiteTokens(c: Context, p: Periode): Long = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getLong("tokens_${p.name}", 0)
    fun limiteUsd(c: Context, p: Periode): Double = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getFloat("usd_${p.name}", 0f).toDouble()
    fun setLimites(c: Context, p: Periode, tokens: Long, usd: Double) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putLong("tokens_${p.name}", tokens.coerceAtLeast(0)).putFloat("usd_${p.name}", usd.coerceAtLeast(0.0).toFloat()).apply()

    /** Message si une limite par jour, semaine ou mois est déjà atteinte (la tâche ne démarre pas). */
    fun limiteAtteinte(c: Context): String? {
        for (p in listOf(Periode.JOUR, Periode.SEMAINE, Periode.MOIS)) {
            val (tokens, usd) = total(c, p)
            val lt = limiteTokens(c, p); val lu = limiteUsd(c, p)
            if (lt > 0 && tokens >= lt) return "${p.name.lowercase()}: $tokens / $lt tokens"
            if (lu > 0 && usd >= lu) return "${p.name.lowercase()}: ${"%.2f".format(usd)} / ${"%.2f".format(lu)} $"
        }
        return null
    }

    /** Ce qu'une tâche peut encore dépenser : (tokens, dollars), 0 = sans limite. */
    fun resteTache(c: Context): Pair<Long, Double> {
        var tokens = limiteTokens(c, Periode.TACHE)
        var usd = limiteUsd(c, Periode.TACHE)
        for (p in listOf(Periode.JOUR, Periode.SEMAINE, Periode.MOIS)) {
            val (t, u) = total(c, p)
            val lt = limiteTokens(c, p); val lu = limiteUsd(c, p)
            if (lt > 0) tokens = if (tokens == 0L) (lt - t).coerceAtLeast(1) else minOf(tokens, (lt - t).coerceAtLeast(1))
            if (lu > 0) usd = if (usd == 0.0) (lu - u).coerceAtLeast(0.01) else minOf(usd, (lu - u).coerceAtLeast(0.01))
        }
        return tokens to usd
    }

    // ---- Historique ---------------------------------------------------------------------------------------------
    private var cache: MutableList<Ligne>? = null

    @Synchronized
    fun lignes(c: Context): MutableList<Ligne> {
        cache?.let { return it }
        val l = ArrayList<Ligne>()
        val f = File(c.filesDir, FICHIER)
        if (f.exists()) try {
            val t = JSONArray(f.readText())
            for (i in 0 until t.length()) t.getJSONObject(i).let {
                l.add(Ligne(it.optLong("date"), it.optString("fournisseur"), it.optString("modele"), it.optLong("entree"),
                    it.optLong("sortie"), it.optLong("cache"), if (it.has("cout")) it.optDouble("cout") else null,
                    it.optBoolean("abonnement"), it.optString("demande")))
            }
        } catch (e: Exception) { Journal.ignoree("Conso.lignes", e) }
        cache = l
        return l
    }

    @Synchronized
    fun noter(c: Context, ligne: Ligne) {
        val l = lignes(c)
        l.add(ligne)
        while (l.size > MAX_LIGNES) l.removeAt(0)
        val t = JSONArray()
        l.forEach {
            t.put(JSONObject().put("date", it.date).put("fournisseur", it.fournisseur).put("modele", it.modele)
                .put("entree", it.entree).put("sortie", it.sortie).put("cache", it.cache).put("abonnement", it.abonnement)
                .put("demande", it.demande).apply { it.coutUsd?.let { c -> put("cout", c) } })
        }
        val f = File(c.filesDir, "$FICHIER.tmp")
        f.writeText(t.toString())
        f.renameTo(File(c.filesDir, FICHIER))
    }

    /** Total (tokens, dollars estimés) sur la période ; « jour » = depuis minuit. */
    @Synchronized
    fun total(c: Context, p: Periode): Pair<Long, Double> {
        val depuis = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
            add(Calendar.DAY_OF_YEAR, -(p.jours - 1).coerceAtLeast(0))
        }.timeInMillis
        var tokens = 0L; var usd = 0.0
        lignes(c).filter { it.date >= depuis }.forEach { tokens += it.tokens; usd += it.coutUsd ?: 0.0 }
        return tokens to usd
    }
}
