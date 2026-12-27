package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context

/** L'ordre choisi par la personne pour les cartes des « Autres appareils » (27/12/2026) ; gardé sur ce téléphone, pas dans le compte. */
object OrdreAppareils {
    private const val PREFS = "pg_appareils"
    private const val CLE = "ordre_appareils"
    private const val MAX = 100

    fun lire(c: Context): List<String> =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(CLE, "").orEmpty().split('\n').filter { it.isNotBlank() }

    /** Garde l'ordre [visibles] ; les appareils absents de l'écran gardent leur rang pour leur retour. */
    fun garder(c: Context, visibles: List<String>) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(CLE, fusionner(visibles, lire(c)).joinToString("\n")).apply()

    /** [cles] dans l'ordre voulu ; sans ordre choisi, tel quel ; un appareil inconnu de l'ordre va à la fin. */
    fun ranger(cles: List<String>, ordre: List<String>): List<String> = ordre.filter { it in cles } + cles.filter { it !in ordre }

    /** Le nouvel ordre à garder : [visibles], et chaque absent de [avant] juste après celui qu'il suivait. */
    fun fusionner(visibles: List<String>, avant: List<String>): List<String> {
        val r = visibles.toMutableList()
        for ((i, cle) in avant.withIndex()) if (cle !in r) r.add(if (i == 0) 0 else r.indexOf(avant[i - 1]) + 1, cle)
        return r.take(MAX)
    }
}
