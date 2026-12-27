package com.backpackoder.pocketgeist.pocketgeist

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService

/** Ce qu'il manque pour que l'IA puisse piloter ce téléphone, chacun avec le geste à faire. Vide : tout est prêt. */
object Etapes {
    class Etape(val texte: String, val bouton: String, val agir: () -> Unit)

    fun accessibiliteActive(a: Activity): Boolean {
        val actives = Settings.Secure.getString(a.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
        val nom = "${a.packageName}/${PocketgeistAccessibilityService::class.java.name}"
        return actives.split(':').any { it.equals(nom, true) } || PocketgeistAccessibilityService.getInstance() != null
    }

    /** Android 13+ : les paramètres restreints de l'appli sont encore bloqués (appli installée depuis un navigateur). */
    fun parametresRestreints(a: Activity): Boolean {
        if (android.os.Build.VERSION.SDK_INT < 33) return false
        return try {
            a.getSystemService(android.app.AppOpsManager::class.java)?.unsafeCheckOpNoThrow("android:access_restricted_settings",
                a.applicationInfo.uid, a.packageName).let { it != null && it != android.app.AppOpsManager.MODE_ALLOWED }
        } catch (_: Exception) {
            // l'opération n'est pas lisible : on montre l'étape pour une appli qui ne vient pas du Play Store
            val source = runCatching { a.packageManager.getInstallSourceInfo(a.packageName).installingPackageName }.getOrNull()
            source != "com.android.vending"
        }
    }

    private fun fiche(a: Activity) = a.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${a.packageName}")))

    /** [essai] : 0 rien encore, 1 l'accessibilité vient d'être ouverte, 2 la fiche de l'appli vient d'être ouverte. */
    internal fun <T> ordreAccessibilite(essai: Int, restreint: Boolean, activer: T, debloquer: T): List<T> = when {
        !restreint || essai == 0 -> listOf(activer)
        essai == 1 -> listOf(debloquer, activer)
        else -> listOf(activer, debloquer)
    }

    /** [demanderNotifs] : la demande d'autorisation d'Android (elle appartient à l'écran). */
    fun manquantes(a: Activity, demanderNotifs: () -> Unit): List<Etape> {
        val l = ArrayList<Etape>()
        fun s(id: Int) = a.getString(id)
        val a11y = accessibiliteActive(a)
        val prefs = a.getSharedPreferences(Coupures.PREFS, android.content.Context.MODE_PRIVATE)
        fun essai(n: Int) = prefs.edit().putInt("a11y_essai", n).apply()
        // appli téléchargée depuis un navigateur : Android grise l'accessibilité (« Paramètre restreint ») et n'ajoute
        // « Autoriser les paramètres restreints » à la fiche de l'appli qu'APRÈS ce premier refus (vérifié le 27/11/2026). Il ne
        // dit pas à l'appli si c'est levé : l'ordre suit donc ce que la personne vient de faire (27/12/2026). D'abord
        // l'accessibilité seule ; revenue sans l'avoir activée, la fiche passe devant ; la fiche ouverte, l'accessibilité repasse devant.
        if (!a11y) {
            val coupure = Coupures.enCours(a)
            val activer = Etape(s(if (coupure) R.string.pg_coupure_remettre else R.string.pg_guide_a11y), "♿  " + s(R.string.pg_guide_a11y_bouton)) {
                essai(1); a.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
            val debloquer = Etape(s(R.string.pg_guide_restreint_etape), "📱  " + s(R.string.pg_guide_restreint_bouton)) { essai(2); fiche(a) }
            l += ordreAccessibilite(prefs.getInt("a11y_essai", 0), parametresRestreints(a), activer, debloquer)
        }
        // le téléphone a déjà coupé l'appli : le réglage du fabricant qui l'évite (une fois ouvert, l'étape disparaît)
        Coupures.demarrageAuto(a)?.let { i -> l += Etape(s(R.string.pg_coupure_etape), "✓  " + s(R.string.pg_guide_autoriser)) {
            try { a.startActivity(i); Coupures.demarrageAutoVu(a) } catch (e: Exception) { Journal.ignoree("Etapes.demarrageAuto", e); fiche(a) } } }
        val pm = a.getSystemService(android.os.PowerManager::class.java)
        if (pm != null && !pm.isIgnoringBatteryOptimizations(a.packageName)) l += Etape(s(R.string.pg_guide_batterie), "✓  " + s(R.string.pg_guide_autoriser)) {
            try { a.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${a.packageName}"))) }
            catch (_: Exception) { a.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }
        if (!androidx.core.app.NotificationManagerCompat.from(a).areNotificationsEnabled()) l += Etape(s(R.string.pg_guide_notifs), "✓  " + s(R.string.pg_guide_autoriser)) {
            if (android.os.Build.VERSION.SDK_INT >= 33) demanderNotifs()
            else a.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, a.packageName))
        }
        return l
    }
}
