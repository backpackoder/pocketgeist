package com.backpackoder.pocketgeist.pocketgeist

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.os.Handler
import android.os.Looper
import android.os.SystemClock

/** Le trajet reçu du doigt distant, découpé en petits morceaux à rejouer l'un après l'autre. Sans Android : testé à part. */
internal class TrajetDoigt {
    class Morceau(val points: List<Pair<Float, Float>>, val dureeMs: Long, val fin: Boolean)

    private val attente = ArrayList<Pair<Float, Float>>()
    private var dernier: Pair<Float, Float>? = null
    private var leve = false
    private var dernierDepart = 0L

    fun poser(x: Float, y: Float) { attente.clear(); dernier = x to y; leve = false; dernierDepart = 0L }
    fun bouger(x: Float, y: Float) { if (dernier != null && !leve) attente += x to y }
    fun lever() { leve = true }

    /** Le geste est fini (doigt levé, dernier morceau rendu). */
    val fini get() = dernier == null

    /** Le morceau suivant : il part toujours de la fin du précédent. Null tant que le doigt ne bouge pas : Android refuse un
     *  morceau sans mouvement, et le doigt reste posé tout seul en attendant. */
    fun suivant(maintenant: Long): Morceau? {
        val depart = dernier ?: return null
        val nouveaux = attente.filter { it != depart || attente.size > 1 }
        attente.clear()
        if (nouveaux.isEmpty() && !leve && dernierDepart != 0L) return null
        // la durée suit le temps réel : la vitesse du doigt est gardée, donc aussi l'élan d'un défilement
        val ecoule = if (dernierDepart == 0L) PAS_MS else (maintenant - dernierDepart).coerceIn(PAS_MS, 60)
        dernierDepart = maintenant
        nouveaux.lastOrNull()?.let { dernier = it }
        val m = Morceau(listOf(depart) + nouveaux, if (nouveaux.isEmpty()) PAS_MS else ecoule, leve)
        if (leve) dernier = null
        return m
    }

    companion object { const val PAS_MS = 16L }
}

/** Rejoue le doigt de l'autre appareil pendant qu'il bouge, au lieu d'attendre qu'il se lève (27/12/2026). */
internal class DoigtDirect(private val service: AccessibilityService) {
    private val fil = Handler(Looper.getMainLooper())
    private val trajet = TrajetDoigt()
    private var trait: GestureDescription.StrokeDescription? = null
    private var actif = false
    private var recuA = 0L

    fun poser(x: Float, y: Float) { fil.post { if (!actif) { trajet.poser(x, y); trait = null; actif = true; recuA = SystemClock.uptimeMillis(); continuer() } } }
    fun bouger(x: Float, y: Float) { fil.post { recuA = SystemClock.uptimeMillis(); trajet.bouger(x, y) } }
    fun lever() { fil.post { trajet.lever() } }

    private fun continuer() {
        val maintenant = SystemClock.uptimeMillis()
        if (maintenant - recuA > SILENCE_MS) trajet.lever()   // liaison coupée : le doigt ne reste jamais posé tout seul
        val m = trajet.suivant(maintenant) ?: run { if (trajet.fini) actif = false else fil.postDelayed({ continuer() }, 8); return }
        val chemin = Path().apply {
            moveTo(m.points[0].first, m.points[0].second)
            m.points.drop(1).forEach { (x, y) -> lineTo(x, y) }
        }
        try {
            val t = trait?.continueStroke(chemin, 0, m.dureeMs, !m.fin) ?: GestureDescription.StrokeDescription(chemin, 0, m.dureeMs, !m.fin)
            trait = t
            val parti = service.dispatchGesture(GestureDescription.Builder().addStroke(t).build(), object : AccessibilityService.GestureResultCallback() {
                override fun onCompleted(g: GestureDescription?) { if (m.fin) actif = false else continuer() }
                override fun onCancelled(g: GestureDescription?) { actif = false }   // la personne a touché son écran : il lui revient
            }, fil)
            if (!parti) actif = false
        } catch (e: Exception) { actif = false; Journal.ignoree("DoigtDirect", e) }
    }

    private companion object { const val SILENCE_MS = 10_000L }
}
