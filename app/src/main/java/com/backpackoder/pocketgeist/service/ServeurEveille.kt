package com.backpackoder.pocketgeist.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.ui.MainActivity

/**
 * Garde Pocketgeist éveillé tant que son serveur local tourne (Pocketgeist, 26/11/2026) : sans service au premier plan,
 * certains téléphones gèlent l'appli en arrière-plan et son serveur ne répond plus. Une notification discrète l'indique.
 */
class ServeurEveille : Service() {

    companion object {
        private const val CANAL = "pg_serveur"
        private const val NUMERO = 3003
        private const val ARRET = "com.backpackoder.pocketgeist.action.SERVEUR_EVEILLE_ARRET"

        private var demande = false // lu et écrit sur le fil principal seulement

        /** Allume ou éteint le service selon que le serveur tourne ; à appeler sur le fil principal. */
        fun suivre(contexte: Context, serveurAllume: Boolean) {
            if (serveurAllume == demande) return
            demande = serveurAllume
            // l'arrêt passe aussi par un démarrage : il arrive forcément après un démarrage encore en route
            // (arrêter directement un service qui n'est pas encore au premier plan fait planter l'appli)
            val intention = Intent(contexte, ServeurEveille::class.java).apply { if (!serveurAllume) action = ARRET }
            try {
                contexte.startForegroundService(intention)
            } catch (e: IllegalStateException) {
                Log.w("ServeurEveille", "Démarrage refusé par Android : ${e.message}")
                if (serveurAllume) demande = false else contexte.stopService(Intent(contexte, ServeurEveille::class.java))
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NUMERO, notification())
        if (intent?.action == ARRET) stopSelf(startId)
        return START_NOT_STICKY // le service d'accessibilité le relance quand le serveur redémarre
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun notification() = NotificationCompat.Builder(this, canal())
        .setContentTitle(getString(R.string.pg_serveur_titre))
        .setContentText(getString(R.string.pg_serveur_texte))
        .setSmallIcon(android.R.drawable.stat_notify_sync)
        .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        .setPriority(NotificationCompat.PRIORITY_LOW)
        .setOngoing(true)
        .build()

    private fun canal(): String {
        getSystemService(NotificationManager::class.java)?.createNotificationChannel(
            NotificationChannel(CANAL, getString(R.string.pg_serveur_canal), NotificationManager.IMPORTANCE_LOW))
        return CANAL
    }
}
