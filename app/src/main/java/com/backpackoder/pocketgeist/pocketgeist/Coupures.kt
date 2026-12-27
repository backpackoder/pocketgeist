package com.backpackoder.pocketgeist.pocketgeist

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService

/**
 * Certains téléphones retirent l'accessibilité à l'appli sans prévenir : un arrêt forcé (nettoyage de la mémoire,
 * économie de batterie du fabricant) la retire de la liste d'Android. Ici : la cause est notée au journal, la personne
 * est prévenue une fois, et l'accueil propose le réglage « démarrage automatique » du fabricant quand il existe.
 */
object Coupures {
    const val PREFS = "pg_local" // propre à ce téléphone : jamais dans la sauvegarde d'Android (sinon fausse coupure sur un téléphone neuf)
    private const val ACTIF = "service_actif"          // le service tournait la dernière fois
    private const val COUPE = "service_coupe_le"       // dernière coupure subie, tant que son étape n'est pas faite
    private const val CANAL = "pg_coupure"
    private const val NOTIF = 4252

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun serviceActive(c: Context): Boolean {
        val actifs = Settings.Secure.getString(c.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
        val nous = ComponentName(c, PocketgeistAccessibilityService::class.java)
        return actifs.split(':').any { ComponentName.unflattenFromString(it) == nous }
    }

    /** Pourquoi Android a terminé l'appli la dernière fois (nom court pour le journal). */
    internal fun nomFin(raison: Int): String = when (raison) {
        ApplicationExitInfo.REASON_USER_REQUESTED -> "arret_force"
        ApplicationExitInfo.REASON_USER_STOPPED -> "utilisateur_arrete"
        ApplicationExitInfo.REASON_LOW_MEMORY -> "memoire"
        ApplicationExitInfo.REASON_CRASH, ApplicationExitInfo.REASON_CRASH_NATIVE -> "plantage"
        ApplicationExitInfo.REASON_ANR -> "blocage"
        ApplicationExitInfo.REASON_SIGNALED -> "tuee"
        ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE -> "trop_gourmande"
        ApplicationExitInfo.REASON_PERMISSION_CHANGE -> "permission_changee"
        else -> "autre_$raison"
    }

    private fun derniereFin(c: Context): ApplicationExitInfo? = runCatching {
        c.getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, 1).firstOrNull()
    }.getOrNull()

    fun serviceDemarre(c: Context) {
        val fin = derniereFin(c)
        Journal.note("service_demarre", "fin_precedente" to fin?.let { nomFin(it.reason) }, "fin_le" to fin?.timestamp)
        prefs(c).edit().putBoolean(ACTIF, true).apply()
        if (demarrageAuto(c) == null) demarrageAutoVu(c) // rien à proposer sur ce téléphone
        c.getSystemService(NotificationManager::class.java)?.cancel(NOTIF)
    }

    /** Android détache le service. [parLaPersonne] : elle est dans les réglages, c'est elle qui l'a coupé. */
    fun serviceDetache(c: Context, parLaPersonne: Boolean) {
        val encoreActive = serviceActive(c)
        Journal.note("service_detache", "active" to encoreActive, "personne" to parLaPersonne)
        if (encoreActive) return // mise à jour ou redémarrage : Android le relance
        prefs(c).edit().putBoolean(ACTIF, false).apply()
        if (parLaPersonne) demarrageAutoVu(c) else { retenir(c); prevenir(c) }
    }

    /** Au démarrage de l'appli : le service tournait et Android ne l'a plus dans sa liste, il a donc été coupé sans elle. */
    fun verifier(c: Context) {
        if (!prefs(c).getBoolean(ACTIF, false) || serviceActive(c)) return
        prefs(c).edit().putBoolean(ACTIF, false).apply()
        val fin = derniereFin(c)
        Journal.note("service_coupe", "cause" to fin?.let { nomFin(it.reason) }, "fin_le" to fin?.timestamp)
        retenir(c)
    }

    private fun retenir(c: Context) = prefs(c).edit().putLong(COUPE, System.currentTimeMillis()).remove("a11y_essai").apply()

    /** Écran « démarrage automatique » du fabricant, s'il existe sur ce téléphone. */
    private val ECRANS = listOf(
        ComponentName("com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"),
        ComponentName("com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"),
        ComponentName("com.oplus.safecenter", "com.oplus.safecenter.permission.startup.StartupAppListActivity"),
        ComponentName("com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
        ComponentName("com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
    )

    /** L'écran à ouvrir après une coupure subie ; null : pas de coupure, déjà fait, ou pas d'écran de ce genre. */
    fun demarrageAuto(c: Context): Intent? {
        if (prefs(c).getLong(COUPE, 0L) == 0L) return null
        return ECRANS.map { Intent().setComponent(it).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) }
            .firstOrNull { i -> c.packageManager.resolveActivity(i, 0)?.activityInfo?.let { x ->
                x.exported && (x.permission == null || c.checkSelfPermission(x.permission) == android.content.pm.PackageManager.PERMISSION_GRANTED) } == true }
    }

    /** Le téléphone a coupé le service et il n'est pas revenu : ce n'est plus une première installation. */
    fun enCours(c: Context) = prefs(c).getLong(COUPE, 0L) != 0L && !serviceActive(c)

    fun demarrageAutoVu(c: Context) = prefs(c).edit().remove(COUPE).apply()

    private fun prevenir(c: Context) {
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        nm.createNotificationChannel(NotificationChannel(CANAL, c.getString(R.string.pg_coupure_canal), NotificationManager.IMPORTANCE_DEFAULT))
        val ouvrir = PendingIntent.getActivity(c, NOTIF, Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(c, CANAL).setSmallIcon(R.drawable.ic_pocketgeist_monochrome)
            .setContentTitle(c.getString(R.string.pg_coupure_titre)).setContentText(c.getString(R.string.pg_coupure_texte))
            .setContentIntent(ouvrir).setAutoCancel(true).build()
        try { nm.notify(NOTIF, n) } catch (e: SecurityException) { Journal.ignoree("Coupures.prevenir", e) }
    }
}
