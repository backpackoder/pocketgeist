package com.backpackoder.pocketgeist.pocketgeist

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import android.util.TypedValue
import com.backpackoder.pocketgeist.R
import java.lang.ref.WeakReference

/**
 * Le thème de l'appli (Réglages → Apparence) : Système (Clair ou Sombre, comme Android), Clair (lavande), Sombre ; choisis
 * le 09/12/2026, sans thème Nuit.
 * Les couleurs sont dans values/pocketgeist.xml (une palette par thème) ; ici, seulement le choix et sa pose sur chaque
 * écran, avant que ses vues soient construites. La bulle et la vue du navigateur gardent leurs couleurs sombres.
 */
object Apparence {
    const val SYSTEME = "systeme"
    const val CLAIR = "clair"
    const val SOMBRE = "sombre"
    val CHOIX = listOf(SYSTEME, CLAIR, SOMBRE)

    private const val PREFS = "pg_apparence"
    private val ecrans = mutableListOf<WeakReference<Activity>>()
    @Volatile private var fonduAttendu = false

    fun choix(c: Context): String =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("theme", SYSTEME)
            .let { if (it == "nuit") SOMBRE else it }.takeIf { it in CHOIX } ?: SYSTEME // « Nuit » retiré : le plus proche

    /** La palette à poser, d'après le choix et (pour Système) le mode d'Android de cet écran. */
    fun palette(choix: String, androidSombre: Boolean): Int = when (choix) {
        CLAIR -> R.style.PgPalette_Clair
        SOMBRE -> R.style.PgPalette_Sombre
        else -> if (androidSombre) R.style.PgPalette_Sombre else R.style.PgPalette_Clair
    }

    private fun androidSombre(c: Context) =
        (c.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    /** Appelé juste avant la création de chaque écran : seuls ceux au thème de Pocketgeist reçoivent la palette
     *  (les écrans transparents et la vue du navigateur gardent le leur). */
    fun appliquer(a: Activity) {
        val v = TypedValue()
        if (!a.theme.resolveAttribute(R.attr.pgFond, v, true)) return
        a.theme.applyStyle(palette(choix(a), androidSombre(a)), true)
        synchronized(ecrans) { ecrans.removeAll { it.get() == null }; ecrans.add(WeakReference(a)) }
    }

    /** Juste après la création : l'écran refait après un changement de thème apparaît en fondu (pas de saut). */
    fun apresCreation(a: Activity) {
        if (!fonduAttendu) return
        val decor = a.window?.decorView ?: return
        decor.alpha = 0f
        decor.animate().alpha(1f).setDuration(220).withEndAction { fonduAttendu = false }.start()
    }

    fun oublier(a: Activity) { synchronized(ecrans) { ecrans.removeAll { it.get() == null || it.get() === a } } }

    /** Nouveau choix : enregistré, puis chaque écran ouvert s'efface et se refait avec la nouvelle palette. */
    fun changer(a: Activity, nouveau: String) {
        if (nouveau !in CHOIX || nouveau == choix(a)) return
        a.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("theme", nouveau).apply()
        val ouverts = synchronized(ecrans) { ecrans.mapNotNull { it.get() }.filter { !it.isFinishing && !it.isDestroyed } }
        fonduAttendu = true
        val decor = a.window?.decorView
        if (decor == null) { ouverts.forEach { it.recreate() }; return }
        decor.animate().alpha(0f).setDuration(140).withEndAction { ouverts.forEach { it.recreate() } }.start()
    }
}
