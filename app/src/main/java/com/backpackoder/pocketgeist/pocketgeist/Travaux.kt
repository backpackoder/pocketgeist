package com.backpackoder.pocketgeist.pocketgeist

import org.json.JSONArray
import org.json.JSONObject

/**
 * Plusieurs IA en même temps (29/12/2026) : ce que chacune fait, où, et ce que je peux lui dire. Une seule bulle les montre
 * toutes (BulleTravaux). Logique pure, sans Android. Jamais deux IA sur le même écran : elles se gêneraient.
 */
object Travaux {
    enum class Etat { DEMANDE, A_TOI, QUESTION, PAUSE, TRAVAILLE }
    /** ECRAN et FOND : ce téléphone ; CLOUD : un navigateur de mon cloud ; TELEPHONE et PC : un autre appareil du compte. */
    enum class Lieu { ECRAN, FOND, CLOUD, TELEPHONE, PC }
    enum class Geste { VOIR, ACCEPTER, REFUSER, PAUSE, REPRENDRE, REPONDRE, ARRETER }

    data class Travail(val cle: String, val lieu: Lieu, val nomLieu: String = "", val ia: String = "", val texte: String = "",
                       val etat: Etat = Etat.TRAVAILLE, val principal: Boolean = false) {
        /** L'IA ne peut pas continuer sans moi. */
        val attend get() = etat == Etat.DEMANDE || etat == Etat.A_TOI || etat == Etat.QUESTION
        val ailleurs get() = lieu == Lieu.TELEPHONE || lieu == Lieu.PC
    }

    /** Les boutons d'une ligne. Sur un autre appareil, je peux seulement ralentir l'IA ou aller voir : ✓ et ▶ se touchent là où
     *  elle travaille, parce que je suis peut-être en train d'y taper quelque chose. */
    fun gestes(t: Travail): List<Geste> = if (t.ailleurs) when (t.etat) {
        Etat.DEMANDE -> listOf(Geste.VOIR, Geste.REFUSER)
        Etat.TRAVAILLE -> listOf(Geste.VOIR, Geste.PAUSE, Geste.ARRETER)
        else -> listOf(Geste.VOIR, Geste.ARRETER)
    } else {
        val voir = if (t.lieu == Lieu.ECRAN) emptyList() else listOf(Geste.VOIR)
        when (t.etat) {
            Etat.DEMANDE -> listOf(Geste.REFUSER, Geste.ACCEPTER)
            Etat.QUESTION -> listOf(Geste.REPONDRE, Geste.ARRETER)
            Etat.A_TOI, Etat.PAUSE -> voir + listOf(Geste.REPRENDRE, Geste.ARRETER)
            Etat.TRAVAILLE -> voir + listOf(Geste.PAUSE, Geste.ARRETER)
        }
    }

    /** Qui a la main sur la page où une IA travaille en arrière-plan, quand je la regarde (30/12/2026). */
    enum class Main { IA, MOI, A_TOI, QUESTION, ACCORD }
    fun main(enPause: Boolean, raison: String?, demande: Boolean): Main = when {
        demande -> Main.ACCORD
        !enPause -> Main.IA
        raison == "a_toi" -> Main.A_TOI
        raison == "question" -> Main.QUESTION
        else -> Main.MOI
    }

    /** L'état d'un navigateur du cloud (réponse de /suivre), ou null s'il est libre. */
    fun duCloud(cle: String, r: JSONObject?, nomParDefaut: String): Travail? {
        if (r == null) return null
        val pause = if (r.isNull("pause")) "" else r.optString("pause")
        val etat = when (r.optString("etat")) {
            "demande" -> Etat.DEMANDE
            "accepte" -> when (pause) { "" -> Etat.TRAVAILLE; "a_toi" -> Etat.A_TOI; "question" -> Etat.QUESTION; else -> Etat.PAUSE }
            else -> return null
        }
        val annonces = r.optJSONArray("annonces")
        val texte = when (etat) {
            Etat.DEMANDE -> r.optString("raison")
            Etat.A_TOI -> r.optString("a_toi")
            Etat.QUESTION -> r.optJSONObject("question")?.optString("texte").orEmpty()
            else -> if (annonces == null || annonces.length() == 0) "" else annonces.optString(annonces.length() - 1)
        }
        return Travail(cle, Lieu.CLOUD, r.optString("nom").trim().take(40).ifBlank { nomParDefaut }, r.optString("ia"), texte.trim().take(220), etat)
    }

    /** Ce que cet appareil dit aux autres du même compte : seulement ses propres travaux, jamais l'écran. */
    fun pourLesAutres(l: List<Travail>): JSONArray = JSONArray(l.filter { it.lieu == Lieu.ECRAN || it.lieu == Lieu.FOND }.map {
        JSONObject().put("cle", it.cle).put("lieu", if (it.lieu == Lieu.FOND) "fond" else "ecran").put("ia", it.ia)
            .put("texte", it.texte.take(220)).put("etat", it.etat.name.lowercase())
    })

    /** Qui travaille et dans quel état, sans les phrases : un changement ici se dit tout de suite. */
    fun etats(l: List<Travail>): String = l.joinToString("|") { it.cle + ":" + it.etat }

    /** Ce qu'un autre appareil du compte vient de dire. */
    fun desAutres(appareil: JSONObject, travaux: JSONArray?): List<Travail> {
        val id = appareil.optString("id"); if (id.isBlank() || travaux == null) return emptyList()
        val lieu = if (appareil.optString("genre") == "pc") Lieu.PC else Lieu.TELEPHONE
        return (0 until minOf(travaux.length(), 4)).mapNotNull { i ->
            val t = travaux.optJSONObject(i) ?: return@mapNotNull null
            val etat = Etat.entries.firstOrNull { it.name.lowercase() == t.optString("etat") } ?: return@mapNotNull null
            Travail("$id/${t.optString("cle")}", lieu, appareil.optString("nom").take(40), t.optString("ia").take(40), t.optString("texte").take(220), etat)
        }
    }
}
