package com.backpackoder.pocketgeist.api

/**
 * Forcer l'arrêt d'une appli par sa fiche dans les réglages d'Android : quels boutons ont le droit d'être touchés.
 *
 * Seulement sur un écran des réglages, et seulement le bouton qui porte exactement ce nom. Jamais un bouton choisi à sa
 * place (sur certains téléphones, le plus à droite efface les données de l'appli), jamais la fenêtre d'une autre appli
 * (sa question « Supprimer ? OK » se serait vue répondre oui).
 */
internal object ArretForce {
    /** Un élément de l'écran, réduit à ce qui compte ici. */
    data class Ligne(val paquet: String, val id: String, val texte: String, val description: String = "")

    private val LIBELLES = setOf("force stop", "force-stop", "forcer l'arrêt", "forzar detención", "forzar la detención", "forzar cierre", "forzar parada")
    private val IDS = setOf("force_stop", "force_stop_button", "button_force_stop", "forcestop")

    private fun simple(t: String) = t.trim().lowercase().replace('’', '\'').replace('\u00a0', ' ').replace('\u202f', ' ')

    /** Les noms possibles du bouton ; `duTelephone` : celui des réglages de ce téléphone, dans sa langue. */
    fun libelles(duTelephone: String?): Set<String> =
        duTelephone?.let(::simple)?.takeIf { it.isNotEmpty() }?.let { LIBELLES + it } ?: LIBELLES

    /** Le bouton « Forcer l'arrêt » de la fiche, ou null. */
    fun bouton(ecran: List<Ligne>, reglages: Set<String>, libelles: Set<String>): Int? {
        val permis = ecran.indices.filter { ecran[it].paquet in reglages }
        return permis.firstOrNull { ecran[it].id.substringAfterLast('/').lowercase() in IDS }
            ?: permis.firstOrNull { simple(ecran[it].texte) in libelles }
            ?: permis.firstOrNull { simple(ecran[it].description) in libelles }
    }

    /** Le « oui » de la confirmation des réglages (à ne demander qu'après avoir touché le bouton), ou null.
     *  Depuis Android 14, cette fenêtre n'a plus d'identifiants : elle se reconnaît à sa question exacte (« Forcer l'arrêt ? »). */
    fun confirmation(ecran: List<Ligne>, reglages: Set<String>, libelles: Set<String> = LIBELLES, ok: Set<String> = OUI): Int? {
        fun a(id: String) = ecran.indexOfFirst { it.paquet in reglages && it.id == id }
        if (a("android:id/message") >= 0 || a("android:id/alertTitle") >= 0 || a("com.android.settings:id/alertTitle") >= 0)
            a("android:id/button1").takeIf { it >= 0 }?.let { return it }
        val question = ecran.indexOfFirst {
            val t = simple(it.texte)
            it.paquet in reglages && t.endsWith("?") && t.trim('?', '¿', ' ') in libelles
        }
        if (question < 0) return null
        val oui = ecran.indices.filter { it > question && ecran[it].paquet in reglages && simple(ecran[it].texte) in ok }
        return oui.singleOrNull()
    }

    private val OUI = setOf("ok", "aceptar")

    /** Le « OK » d'Android dans la langue du téléphone, en plus de ceux connus. */
    fun oui(duTelephone: String?): Set<String> = duTelephone?.let(::simple)?.takeIf { it.isNotEmpty() }?.let { OUI + it } ?: OUI
}
