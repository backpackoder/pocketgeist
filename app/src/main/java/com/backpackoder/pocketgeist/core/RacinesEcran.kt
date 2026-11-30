package com.backpackoder.pocketgeist.core

import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService

/**
 * Les fenêtres à lire pour décrire l'écran (Pocketgeist, 26/11/2026).
 *
 * D'abord la fenêtre active ; puis les fenêtres d'appli posées par-dessus (menu déroulant, fenêtre surgissante, liste
 * de suggestions), qu'Android ne compte pas dans la fenêtre active. S'il n'y a pas de fenêtre active (écran en train de
 * changer), on prend les fenêtres d'appli puis celles du système, de la plus haute à la plus basse.
 * Chaque racine rendue doit être libérée par l'appelant ; les fenêtres sont libérées ici.
 */
internal object RacinesEcran {
    private const val SANS_ID = -1

    internal data class Racine(val noeud: AccessibilityNodeInfo, val fenetre: Int, val couche: Int)

    private class Fenetre(val info: AccessibilityWindowInfo, val id: Int, val couche: Int, val appli: Boolean, val systeme: Boolean)

    fun lire(service: PocketgeistAccessibilityService): List<Racine> {
        val active = sur { service.rootInActiveWindow }
        val idActive = active?.let { r -> sur { r.windowId } } ?: SANS_ID
        val infos = sur { service.windows } ?: return listOfNotNull(active?.let { Racine(it, idActive, 0) })
        try {
            val fenetres = infos.mapNotNull { f ->
                sur {
                    Fenetre(f, f.id, f.layer, f.type == AccessibilityWindowInfo.TYPE_APPLICATION, f.type == AccessibilityWindowInfo.TYPE_SYSTEM)
                }
            }
            val racines = ArrayList<Racine>()
            val vues = HashSet<Int>()
            val retenir = { r: Racine -> racines += r; if (r.fenetre != SANS_ID) vues += r.fenetre }

            val aLire: List<Fenetre>
            if (active != null) {
                // la couche de la fenêtre active ; introuvable (liste déjà changée) : la fenêtre active seule
                val coucheActive = fenetres.singleOrNull { idActive != SANS_ID && it.id == idActive }?.couche
                    ?: return listOf(Racine(active, idActive, 0))
                retenir(Racine(active, idActive, coucheActive))
                aLire = fenetres.filter { it.appli && it.couche > coucheActive }.sortedWith(ORDRE)
            } else {
                aLire = fenetres.filter { it.appli || it.systeme }.sortedWith(ORDRE)
            }

            for (f in aLire) {
                if (f.id != SANS_ID && f.id in vues) continue
                val noeud = sur { f.info.root } ?: continue
                val id = if (f.id != SANS_ID) f.id else (sur { noeud.windowId } ?: SANS_ID)
                // même fenêtre déjà retenue (par son numéro, ou le même nœud quand le numéro manque) : pas deux fois
                val dejaLa = (id != SANS_ID && id in vues) || racines.any { r ->
                    r.noeud === noeud || ((id == SANS_ID || r.fenetre == SANS_ID) && r.noeud == noeud)
                }
                if (dejaLa) {
                    // la fenêtre active lue sans numéro : elle prend celui-ci et sa couche
                    val i = racines.indexOfFirst { it.noeud === active && it.fenetre == SANS_ID && (it.noeud === noeud || it.noeud == noeud) }
                    if (i >= 0) {
                        racines[i] = racines[i].copy(fenetre = id, couche = f.couche)
                        if (id != SANS_ID) vues += id
                    }
                    if (racines.none { it.noeud === noeud }) sur { noeud.recycle() }
                    continue
                }
                retenir(Racine(noeud, id, f.couche))
            }
            return racines
        } finally {
            infos.forEach { f -> sur { f.recycle() } }
        }
    }

    /** Les fenêtres d'appli avant celles du système, puis de la plus haute à la plus basse. */
    private val ORDRE = compareBy<Fenetre> { if (it.appli) 0 else 1 }.thenByDescending { it.couche }.thenBy { it.id }

    /** Android lève parfois une erreur quand une fenêtre disparaît pendant la lecture : on la saute. */
    private inline fun <T> sur(lire: () -> T?): T? = try { lire() } catch (_: RuntimeException) { null }
}
