package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import com.anthropic.client.okhttp.AnthropicOkHttpClient
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Pocketgeist : l'IA que l'utilisateur branche dans l'appli (sa propre clé, son propre fournisseur).
 * - CLAUDE : bibliothèque officielle d'Anthropic ;
 * - OPENAI et COMPATIBLE : API « chat/completions » (OpenAI, OpenRouter, Mistral, Groq, Gemini, Ollama…).
 * La clé reste dans les réglages privés de l'appli (exclus des sauvegardes) et ne part que vers le fournisseur choisi.
 */
object FournisseurIA {
    /** SERVEUR : l'ordre part vers TON ordinateur ou serveur (relais Pocketgeist), où ton IA en ligne de commande
     *  (Claude Code, Codex…) l'exécute avec ton abonnement ; aucune clé d'API dans le téléphone. */
    enum class Type { SERVEUR, CLAUDE, OPENAI, COMPATIBLE }

    /** Famille de modèle déduite du choix de l'utilisateur (le relais en fait un modèle quand aucun n'est choisi). */
    enum class Mode { RAPIDE, EQUILIBRE, INTELLIGENT }

    /** modele : "" ou "auto" (anciens réglages) = celui par défaut, Sonnet pour Claude (27/12/2026) ; sinon un nom court (haiku, sonnet, opus, fable) ou l'identifiant exact. */
    data class Reglages(val type: Type, val adresse: String, val modele: String, val cle: String) {
        val parDefaut: Boolean get() = modele.isBlank() || modele.equals("auto", true)
        val mode: Mode get() = when {
            modele.contains("haiku", true) -> Mode.RAPIDE
            modele.contains("opus", true) || modele.contains("fable", true) -> Mode.INTELLIGENT
            else -> Mode.EQUILIBRE
        }
        val configure: Boolean get() = when (type) {
            Type.SERVEUR -> adresse.isNotBlank()
            Type.COMPATIBLE -> adresse.isNotBlank() && !parDefaut
            Type.CLAUDE -> cle.isNotBlank()
            Type.OPENAI -> !parDefaut && cle.isNotBlank()
        }
    }

    /** Modèles Claude connus (identifiants exacts de l'API, 10/2026) : proposés dans la liste, on peut en écrire un autre. */
    val MODELES_CLAUDE = listOf("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-1")
    val NOMS_COURTS = mapOf("haiku" to "claude-haiku-5-5", "sonnet" to "claude-sonnet-5-5", "opus" to "claude-opus-5-5", "fable" to "claude-fable-5-1")

    /** Le modèle de Claude par défaut : assez fiable pour piloter, assez rapide pour ne pas attendre. */
    const val MODELE_DEFAUT = "sonnet"

    /** L'identifiant exact du modèle choisi (ou de celui par défaut) : jamais un autre que celui affiché. */
    fun modeleClaude(r: Reglages): String = (if (r.parDefaut) MODELE_DEFAUT else r.modele).let { NOMS_COURTS[it.lowercase()] ?: it }

    /** Liste des modèles lue chez le fournisseur (OpenAI, compatible) au dernier test réussi. */
    fun modelesConnus(c: Context): List<String> =
        c.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).getString("modeles_connus", "")!!.split('\n').filter { it.isNotBlank() }

    /** Réponse de l'IA avec sa consommation (pour l'historique et les limites). */
    data class ReponseIA(val texte: String, val modele: String, val entree: Long, val sortie: Long, val cache: Long)

    fun limiteMinutes(contexte: Context): Int =
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).getInt("limite_minutes", 10).coerceIn(0, 120)

    fun enregistrerLimiteMinutes(contexte: Context, n: Int) {
        // 0 = sans limite de temps
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().putInt("limite_minutes", n.coerceIn(0, 120)).apply()
    }
    const val ADRESSE_OPENAI = "https://api.openai.com/v1"

    private const val FICHIER = "pg_ia"

    fun lire(contexte: Context): Reglages {
        val p = contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE)
        val type = try { Type.valueOf(p.getString("type", Type.CLAUDE.name)!!) } catch (_: Exception) { Type.CLAUDE }
        var modele = p.getString("modele", "") ?: ""
        if (p.getInt("version", 1) < 2) {
            // Réglages d'avant la 1.6 : le choix « mode » devient le modèle (le champ libre gardait l'ancien défaut).
            val ancienMode = p.getString("mode", "AUTO")
            if (type == Type.SERVEUR || (type == Type.CLAUDE && (modele.isBlank() || modele == "claude-opus-5-5"))) {
                modele = when (ancienMode) { "RAPIDE" -> "haiku"; "EQUILIBRE" -> "sonnet"; "INTELLIGENT" -> "opus"; else -> "" }
            }
            p.edit().putString("modele", modele).putInt("version", 2).remove("mode").apply()
        }
        return Reglages(type = type, adresse = p.getString("adresse", "") ?: "", modele = modele, cle = p.getString("cle", "") ?: "")
    }

    fun enregistrer(contexte: Context, r: Reglages) {
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit()
            .putString("type", r.type.name)
            .putString("adresse", r.adresse.trim().trimEnd('/'))
            .putString("modele", r.modele.trim())
            .putString("cle", r.cle.trim())
            .putInt("version", 2)
            .apply()
    }

    /** Le service d'une clé, d'après son début : type et adresse ; null si on ne le reconnaît pas (il faut son adresse). */
    fun reconnaitre(cle: String): Pair<Type, String>? = when {
        cle.startsWith("sk-ant-") -> Type.CLAUDE to ""
        cle.startsWith("sk-or-") -> Type.COMPATIBLE to "https://openrouter.ai/api/v1"
        cle.startsWith("gsk_") -> Type.COMPATIBLE to "https://api.groq.com/openai/v1"
        cle.startsWith("AIza") -> Type.COMPATIBLE to "https://generativelanguage.googleapis.com/v1beta/openai"
        cle.startsWith("xai-") -> Type.COMPATIBLE to "https://api.x.ai/v1"
        cle.startsWith("sk-") -> Type.OPENAI to ""
        else -> null
    }

    /** Le nom de l'IA connectée, à montrer dans l'appli : celui que donne la connexion, jamais un choix de la personne. */
    fun nomIA(c: Context): String {
        val r = lire(c)
        return when (r.type) {
            Type.CLAUDE -> "Claude"
            Type.OPENAI -> "ChatGPT"
            Type.SERVEUR -> c.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).getString("nom_serveur", "").orEmpty().ifBlank { c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_defini) }
            Type.COMPATIBLE -> Pilotage.nommer(r.modele + " " + r.adresse) ?: when {
                "groq" in r.adresse -> "Groq"; "openrouter" in r.adresse -> "OpenRouter"; "googleapis" in r.adresse -> "Gemini"; "x.ai" in r.adresse -> "Grok"
                else -> c.getString(com.backpackoder.pocketgeist.R.string.pg_ia_defini) }
        }
    }

    fun setNomServeur(c: Context, nom: String) = c.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().putString("nom_serveur", nom.take(30)).apply()

    /** L'IA que fait tourner le relais (GET /etat, « ia ») ; un relais plus ancien ne le dit pas : "". Erreur s'il ne répond pas. */
    fun nomDuServeur(r: Reglages): String = etatServeur(r).optString("ia")

    fun deconnecter(contexte: Context) {
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().remove("type").remove("adresse").remove("cle").remove("modele").remove("nom_serveur").apply()
    }

    const val ETAPES_DEFAUT = 30

    fun etapesMax(contexte: Context): Int =
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).getInt("etapes_max", ETAPES_DEFAUT).coerceIn(0, 100)

    fun enregistrerEtapesMax(contexte: Context, n: Int) {
        // 0 = illimité (le bouton Arrêter reste disponible)
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().putInt("etapes_max", n.coerceIn(0, 100)).apply()
    }

    fun oublierCle(contexte: Context) {
        contexte.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().remove("cle").apply()
    }

    /** [sansReponse] : le réseau ou le service, pas une erreur dite par l'IA (à montrer en mots, pas telle quelle). */
    class ErreurIA(message: String, val sansReponse: Boolean = false) : Exception(message)

    /** Envoie une consigne système et un message, renvoie la réponse et sa consommation. Appel bloquant (hors fil principal). */
    fun demander(r: Reglages, systeme: String, message: String): ReponseIA {
        if (!r.configure) throw ErreurIA("IA non configurée")
        return when (r.type) {
            Type.CLAUDE -> demanderClaude(r.copy(modele = modeleClaude(r)), systeme, message)
            Type.OPENAI -> demanderCompatible(r.copy(adresse = r.adresse.ifBlank { ADRESSE_OPENAI }), systeme, message)
            Type.COMPATIBLE -> demanderCompatible(r, systeme, message)
            Type.SERVEUR -> confierAuServeur(r, message, 10).let { ReponseIA(it.texte, it.modele, it.entree, it.sortie, it.cache) }
        }
    }

    /** Lit la liste des modèles chez un fournisseur compatible OpenAI (GET /models) et la garde pour la liste déroulante. */
    fun chargerModeles(c: Context, r: Reglages): List<String> {
        val adresse = (if (r.type == Type.OPENAI) r.adresse.ifBlank { ADRESSE_OPENAI } else r.adresse).trimEnd('/')
        val connexion = URL("$adresse/models").openConnection() as HttpURLConnection
        return try {
            connexion.connectTimeout = 10_000; connexion.readTimeout = 15_000
            if (r.cle.isNotBlank()) connexion.setRequestProperty("Authorization", "Bearer ${r.cle}")
            if (connexion.responseCode !in 200..299) return emptyList()
            val data = JSONObject(connexion.inputStream.bufferedReader().use { it.readText() }).optJSONArray("data") ?: JSONArray()
            val liste = (0 until data.length()).map { data.getJSONObject(it).optString("id") }.filter { it.isNotBlank() }.sorted()
            c.getSharedPreferences(FICHIER, Context.MODE_PRIVATE).edit().putString("modeles_connus", liste.joinToString("\n")).apply()
            liste
        } catch (_: Exception) { emptyList() } finally { connexion.disconnect() }
    }

    /** Demande au relais d'arrêter la tâche en cours (bouton Arrêter). */
    fun arreterServeur(r: Reglages) {
        try {
            val adresse = r.adresse.trimEnd('/').let { if (it.startsWith("http")) it else "http://$it" }
            val c = URL("$adresse/arreter").openConnection() as HttpURLConnection
            c.requestMethod = "POST"; c.connectTimeout = 5_000; c.readTimeout = 5_000; c.doOutput = true
            if (r.cle.isNotBlank()) c.setRequestProperty("Authorization", "Bearer ${r.cle}")
            c.outputStream.use { it.write("{}".toByteArray()) }
            c.responseCode; c.disconnect()
        } catch (e: Exception) { Journal.ignoree("FournisseurIA.arreterServeur", e) }
    }

    /** Test du relais sans lancer de tâche : GET /etat. */
    fun testerServeur(r: Reglages): String = if (etatServeur(r).optBoolean("libre", true)) "OK" else "OK (occupé)"

    internal fun etatServeur(r: Reglages): JSONObject {
        val adresse = r.adresse.trimEnd('/').let { if (it.startsWith("http")) it else "http://$it" }
        val connexion = URL("$adresse/etat").openConnection() as HttpURLConnection
        try {
            connexion.connectTimeout = 10_000; connexion.readTimeout = 10_000
            if (r.cle.isNotBlank()) connexion.setRequestProperty("Authorization", "Bearer ${r.cle}")
            val code = connexion.responseCode
            val texte = (if (code in 200..299) connexion.inputStream else connexion.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw ErreurIA(try { JSONObject(texte).optString("erreur", "HTTP $code") } catch (_: Exception) { "HTTP $code" })
            return JSONObject(texte)
        } catch (e: ErreurIA) { throw e } catch (e: Exception) { throw ErreurIA("${e.message ?: e.javaClass.simpleName}", e is java.io.IOException) }
        finally { connexion.disconnect() }
    }

    /** Réponse du relais : compte rendu, statut (OK, ECHEC, QUESTION), session de l'IA côté serveur, modèle utilisé. */
    data class ReponseServeur(val texte: String, val statut: String, val session: String, val modele: String,
                              val entree: Long = 0, val sortie: Long = 0, val cache: Long = 0, val coutUsd: Double = 0.0, val lieu: String = "")

    /**
     * Envoie la demande au relais Pocketgeist (ton serveur), qui la fait exécuter par ton IA.
     * session : identifiant renvoyé la fois précédente, pour que l'IA reprenne la même conversation ;
     * contexte : résumé des sessions précédentes (seulement au début d'une session).
     */
    fun confierAuServeur(r: Reglages, but: String, limiteMinutes: Int, session: String = "", contexte: String = "",
                         budgetUsd: Double = 0.0, plus: JSONObject = JSONObject()): ReponseServeur {
        val adresse = r.adresse.trimEnd('/').let { if (it.startsWith("http")) it else "http://$it" }
        val connexion = URL("$adresse/tache").openConnection() as HttpURLConnection
        try {
            connexion.requestMethod = "POST"
            connexion.connectTimeout = 15_000
            // le relais applique la limite de temps ; on attend un peu plus (2 h si « aucune limite »)
            connexion.readTimeout = ((if (limiteMinutes > 0) limiteMinutes else 120) * 60 + 60) * 1000
            connexion.doOutput = true
            connexion.setRequestProperty("Content-Type", "application/json")
            if (r.cle.isNotBlank()) connexion.setRequestProperty("Authorization", "Bearer ${r.cle}")
            val demande = JSONObject().put("but", but).put("mode", r.mode.name.lowercase()).put("escalade", false)
            if (!r.parDefaut) demande.put("modele", r.modele.trim())
            if (budgetUsd > 0) demande.put("budget_usd", budgetUsd)
            if (limiteMinutes > 0) demande.put("limite_minutes", limiteMinutes)
            if (session.isNotBlank()) demande.put("session", session)
            if (contexte.isNotBlank()) demande.put("contexte", contexte)
            for (k in plus.keys()) demande.put(k, plus.get(k))
            connexion.outputStream.use { it.write(demande.toString().toByteArray()) }
            val code = connexion.responseCode
            val texte = (if (code in 200..299) connexion.inputStream else connexion.errorStream)
                ?.bufferedReader()?.use { it.readText() } ?: ""
            val json = try { JSONObject(texte) } catch (_: Exception) { JSONObject() }
            if (code !in 200..299) throw ErreurIA(json.optString("erreur", "HTTP $code"))
            return ReponseServeur(json.optString("resultat", texte), json.optString("statut", "OK"),
                json.optString("session"), json.optString("modele"), json.optLong("tokens_entree"),
                json.optLong("tokens_sortie"), json.optLong("tokens_cache"), json.optDouble("cout_usd", 0.0).let { if (it.isNaN()) 0.0 else it }, json.optString("lieu"))
        } catch (e: ErreurIA) {
            throw e
        } catch (e: Exception) {
            throw ErreurIA("${e.message ?: e.javaClass.simpleName}", e is java.io.IOException)
        } finally {
            connexion.disconnect()
        }
    }

    /** Modèles qui acceptent le repli côté serveur « default » (référence Anthropic, 12/2026). */
    private val MODELES_AVEC_REPLI = setOf("claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-6", "claude-sonnet-5-5")

    private fun demanderClaude(r: Reglages, systeme: String, message: String): ReponseIA {
        val modele = r.modele
        val client = AnthropicOkHttpClient.builder()
            .apiKey(r.cle)
            .apply { if (r.adresse.isNotBlank()) baseUrl(r.adresse) }
            .build()
        try {
            // Repli côté serveur : si le modèle refuse par prudence, l'API relance la demande sur un autre modèle.
            // Seulement sur l'API d'Anthropic elle-même (pas derrière un relais) et pour les modèles qui l'acceptent.
            val repli = r.adresse.isBlank() && modele in MODELES_AVEC_REPLI
            val params = com.anthropic.models.beta.messages.MessageCreateParams.builder()
                .model(modele)
                .maxTokens(16_000L) // la réflexion compte dedans : à 4096, la réponse arrivait parfois coupée ou vide
                .system(systeme)
                .addUserMessage(message)
                .apply {
                    if (repli) {
                        addBeta("server-side-fallback-2026-07-01")
                        fallbacks(com.anthropic.models.beta.messages.BetaFallbacksParam.ofDefault())
                    }
                }
                .build()
            val reponse = client.beta().messages().create(params)
            if (reponse.stopReason().orElse(null) == com.anthropic.models.beta.messages.BetaStopReason.REFUSAL) {
                throw ErreurIA("Claude a refusé cette demande")
            }
            if (reponse.stopReason().orElse(null) == com.anthropic.models.beta.messages.BetaStopReason.MAX_TOKENS) {
                throw ErreurIA("Claude : réponse trop longue, coupée avant la fin")
            }
            val u = reponse.usage()
            return ReponseIA(reponse.content().mapNotNull { bloc -> bloc.text().orElse(null)?.text() }.joinToString(""),
                modele, u.inputTokens(), u.outputTokens(), u.cacheReadInputTokens().orElse(0L))
        } catch (e: ErreurIA) {
            throw e
        } catch (e: Exception) {
            throw ErreurIA("Claude : ${e.message ?: e.javaClass.simpleName}")
        } finally {
            client.close()
        }
    }

    private fun demanderCompatible(r: Reglages, systeme: String, message: String): ReponseIA {
        if (r.adresse.isBlank()) throw ErreurIA("Adresse du fournisseur manquante")
        val corps = JSONObject()
            .put("model", r.modele)
            .put("messages", JSONArray()
                .put(JSONObject().put("role", "system").put("content", systeme))
                .put(JSONObject().put("role", "user").put("content", message)))
        val connexion = URL("${r.adresse}/chat/completions").openConnection() as HttpURLConnection
        try {
            connexion.requestMethod = "POST"
            connexion.connectTimeout = 20_000
            connexion.readTimeout = 180_000
            connexion.doOutput = true
            connexion.setRequestProperty("Content-Type", "application/json")
            if (r.cle.isNotBlank()) connexion.setRequestProperty("Authorization", "Bearer ${r.cle}")
            connexion.outputStream.use { it.write(corps.toString().toByteArray()) }
            val code = connexion.responseCode
            val texte = (if (code in 200..299) connexion.inputStream else connexion.errorStream)
                ?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw ErreurIA("HTTP $code : ${texte.take(300)}")
            val json = JSONObject(texte)
            val u = json.optJSONObject("usage")
            return ReponseIA(json.getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content", ""),
                r.modele, u?.optLong("prompt_tokens") ?: 0, u?.optLong("completion_tokens") ?: 0, 0)
        } catch (e: ErreurIA) {
            throw e
        } catch (e: Exception) {
            throw ErreurIA("${e.message ?: e.javaClass.simpleName}", e is java.io.IOException)
        } finally {
            connexion.disconnect()
        }
    }
}
