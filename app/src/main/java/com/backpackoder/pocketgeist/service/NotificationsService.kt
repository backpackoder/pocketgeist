package com.backpackoder.pocketgeist.service

import android.app.ActivityOptions
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.os.Build
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import com.backpackoder.pocketgeist.pocketgeist.Journal
import com.backpackoder.pocketgeist.pocketgeist.Partage
import org.json.JSONArray
import org.json.JSONObject

/**
 * Les notifications de ce téléphone, pour la fenêtre de contrôle d'un autre appareil du compte (28/12/2026) : les Android
 * récents noircissent le volet pendant un partage d'écran, la page les montre donc en liste. Lues seulement quand la personne
 * l'a permis (Appareils, « ⋯ »), envoyées seulement à un appareil accepté qui ouvre la liste ; jamais gardées ni données à l'IA.
 */
class NotificationsService : NotificationListenerService() {
    override fun onListenerConnected() { instance = this; Partage.accesNotificationsChange() }
    override fun onListenerDisconnected() { instance = null; Partage.accesNotificationsChange() }
    override fun onNotificationPosted(n: StatusBarNotification?) = Partage.notificationsChangees()
    override fun onNotificationRemoved(n: StatusBarNotification?) = Partage.notificationsChangees()

    companion object {
        @Volatile private var instance: NotificationsService? = null
        private const val MAX = 50

        fun composant(c: Context) = ComponentName(c, NotificationsService::class.java)
        /** L'accès donné par la personne dans les réglages d'Android. */
        fun permis(c: Context) = c.getSystemService(NotificationManager::class.java).isNotificationListenerAccessGranted(composant(c))
        fun pret() = instance != null

        private fun actives(): List<StatusBarNotification> =
            try { instance?.activeNotifications?.toList().orEmpty() } catch (e: Exception) { Journal.ignoree("NotificationsService.actives", e); emptyList() }

        /** Les plus récentes d'abord, sans les résumés de groupe ni les nôtres. */
        fun liste(c: Context): JSONArray {
            val r = JSONArray()
            actives().filter { it.packageName != c.packageName && it.notification.flags and Notification.FLAG_GROUP_SUMMARY == 0 }
                .sortedByDescending { it.postTime }.forEach { n ->
                    if (r.length() >= MAX) return r
                    val x = n.notification.extras
                    val titre = x.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty().trim()
                    // une notification dessinée par son appli (un minuteur) n'a pas toujours de texte : le nom de l'appli suffit alors
                    val texte = (x.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: x.getCharSequence(Notification.EXTRA_TEXT)
                        ?: n.notification.tickerText.takeIf { titre.isEmpty() })?.toString().orEmpty().trim()
                    r.put(JSONObject().put("cle", n.key).put("appli", nomAppli(c, n.packageName)).put("titre", titre.take(150))
                        .put("texte", texte.take(500)).put("quand", n.postTime).put("ouvrable", n.notification.contentIntent != null)
                        .put("effacable", n.isClearable))
                }
            return r
        }

        private fun nomAppli(c: Context, paquet: String): String =
            try { c.packageManager.run { getApplicationLabel(getApplicationInfo(paquet, 0)).toString() } } catch (_: Exception) { paquet }

        /** Ouvre la notification sur ce téléphone, comme un appui dans le volet. */
        fun ouvrir(c: Context, cle: String) {
            val n = actives().firstOrNull { it.key == cle } ?: return
            val options = if (Build.VERSION.SDK_INT >= 34) ActivityOptions.makeBasic()
                .setPendingIntentBackgroundActivityStartMode(ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle() else null
            try { n.notification.contentIntent?.send(c, 0, null, null, null, null, options) }
            catch (e: PendingIntent.CanceledException) { Journal.ignoree("NotificationsService.ouvrir", e); return }
            if (n.notification.flags and Notification.FLAG_AUTO_CANCEL != 0) effacer(cle)
        }

        fun effacer(cle: String) {
            try { instance?.cancelNotification(cle) } catch (e: Exception) { Journal.ignoree("NotificationsService.effacer", e) }
        }
    }
}
