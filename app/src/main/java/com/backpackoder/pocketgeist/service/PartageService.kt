package com.backpackoder.pocketgeist.service

import android.app.Activity
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.projection.MediaProjectionManager
import android.os.IBinder
import com.backpackoder.pocketgeist.pocketgeist.Partage

/**
 * Le partage d'écran en cours (16/12/2026) : porte la notification « … voit cet écran » (avec « Arrêter ») et, quand la
 * personne a accepté la capture d'Android, la capture elle-même (Android l'exige d'un service au premier plan).
 */
class PartageService : Service() {
    companion object {
        const val INDICATEUR = "indicateur"
        const val PROJECTION = "projection"
        const val EXTRA_CODE = "code"
        const val EXTRA_DONNEES = "donnees"
    }

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, startId: Int): Int {
        val n = Partage.notificationEnCours(this)
        when (i?.action) {
            PROJECTION -> {
                try { startForeground(Partage.NOTIF_EN_COURS, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION) }
                catch (_: Exception) { Partage.repondreAccord(false); stopSelf(); return START_NOT_STICKY }
                @Suppress("DEPRECATION") val donnees: Intent? = i.getParcelableExtra(EXTRA_DONNEES)
                val mp = donnees?.let { getSystemService(MediaProjectionManager::class.java).getMediaProjection(i.getIntExtra(EXTRA_CODE, Activity.RESULT_CANCELED), it) }
                if (mp == null) { Partage.repondreAccord(false); stopSelf(); return START_NOT_STICKY }
                Partage.projectionPrete(applicationContext, mp)
                Partage.repondreAccord(true)
            }
            // capture d'Android en cours : le service est déjà au premier plan avec son type ; Android refuse de le
            // redéclarer sans un nouvel accord : seule la notification change
            else -> if (Partage.fluide()) getSystemService(android.app.NotificationManager::class.java).notify(Partage.NOTIF_EN_COURS, n)
                else try { startForeground(Partage.NOTIF_EN_COURS, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) }
                catch (_: Exception) { getSystemService(android.app.NotificationManager::class.java).notify(Partage.NOTIF_EN_COURS, n); stopSelf() }
        }
        return START_NOT_STICKY
    }
}
