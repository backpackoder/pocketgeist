package com.backpackoder.pocketgeist.pocketgeist

import android.accessibilityservice.AccessibilityService
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.view.Display
import android.view.WindowManager
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.service.GestureController
import com.backpackoder.pocketgeist.service.NotificationsService
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import org.java_websocket.client.WebSocketClient
import org.java_websocket.handshake.ServerHandshake
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.URI
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * Voir et piloter cet appareil depuis un autre appareil du même compte Pocketgeist (16/12/2026).
 *
 * Quand la personne le permet (Appareils → Compte), ce téléphone garde un tunnel ouvert vers le connecteur, comme un cloud
 * (Pocketgeist pour Linux) : ses autres appareils ouvrent https://…/c/<cet appareil>/ et le connecteur relaie. Ici, pas de
 * serveur local : chaque requête du tunnel reçoit sa réponse directement (la page « visionneuse.html », commune à toutes les
 * versions, et le WebSocket « flux » : vidéo H.264 (PartageVideo.kt), ou photos JPEG une à une pour qui ne sait pas la lire ; gestes en retour).
 *
 * Accord : une demande s'affiche ici à chaque ouverture (notification : Accepter, Refuser) ; accepter lance aussi la capture
 * d'écran d'Android (image fluide). Réglage « Sans demander » : pour piloter cet appareil quand personne n'est devant ;
 * l'image passe alors par l'accessibilité (environ une par seconde), Android ne permettant pas la capture fluide sans un
 * appui sur cet appareil. Tant que quelqu'un regarde, une notification le dit, avec « Arrêter ».
 */
object Partage {
    private const val PREFS = "pg_partage"
    const val CANAL_DEMANDE = "pg_partage_demande"
    const val CANAL_EN_COURS = "pg_partage_actif"   // importance normale (silencieuse) : visible en haut de la liste
    const val NOTIF_DEMANDE = 7201
    const val NOTIF_EN_COURS = 7202
    private const val COTE_MAX = 1280          // plus grand côté des images envoyées (pixels)
    private const val EN_VOL_VIDEO = 15   // vidéo : environ une demi-seconde d'images en route, au plus
    private const val QUALITE = 70             // JPEG
    private const val ATTENTE_ACCORD_S = 90L
    private const val MEMOIRE_ACCORD_MS = 10 * 60_000L   // un appareil accepté il y a moins de 10 min n'est pas redemandé
    private const val GARDE_MS = 60_000L   // liaison perdue : la capture d'Android attend le retour de l'appareil
    private const val EN_VOL = 2   // images envoyées pas encore affichées, au plus : la suivante part pendant le trajet de l'autre

    // trames du tunnel (mêmes numéros que le connecteur et Pocketgeist pour Linux)
    private const val REQ = 1; private const val REQ_MORCEAU = 2; private const val REQ_FIN = 3
    private const val REP = 11; private const val REP_MORCEAU = 12; private const val REP_FIN = 13
    private const val WS_OUVRIR = 21; private const val WS_OK = 22; private const val WS_REFUS = 23
    private const val WS_TEXTE = 24; private const val WS_BINAIRE = 25; private const val WS_FERMER = 26

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    fun actif(c: Context) = prefs(c).getBoolean("actif", false)
    fun sansDemander(c: Context) = prefs(c).getBoolean("sans_demander", false)

    /** Montrer les notifications en liste dans la fenêtre de contrôle : le choix de la personne et l'accès donné dans Android. */
    fun notifications(c: Context) = prefs(c).getBoolean("notifications", false) && NotificationsService.permis(c)
    fun reglerNotifications(c: Context, oui: Boolean) {
        prefs(c).edit().putBoolean("notifications", oui).apply()
        accesNotificationsChange()
    }
    /** Réglage changé, ou accès donné ou retiré dans Android : les pages ouvertes l'apprennent. */
    fun accesNotificationsChange() {
        val c = appli ?: return
        travail.execute { spectateurs.values.filter { it.accepte }.forEach { envoyerTexte(it.id, info(c)) } }
    }

    /** Une notification est arrivée ou partie : ceux qui ont la liste ouverte la reçoivent (au plus toutes les 300 ms). */
    fun notificationsChangees() {
        if (spectateurs.values.none { it.voitNotifs }) return
        minuteur.removeCallbacks(envoiNotifs); minuteur.postDelayed(envoiNotifs, 300)
    }
    private val envoiNotifs = Runnable { travail.execute { spectateurs.values.filter { it.voitNotifs }.forEach { envoyerNotifs(it) } } }
    private fun envoyerNotifs(s: Spectateur) {
        val c = appli ?: return
        if (s.accepte && notifications(c)) envoyerTexte(s.id, JSONObject().put("type", "notifs").put("liste", NotificationsService.liste(c)))
    }

    fun regler(c: Context, actif: Boolean? = null, sansDemander: Boolean? = null) {
        prefs(c).edit().apply { actif?.let { putBoolean("actif", it) }; sansDemander?.let { putBoolean("sans_demander", it) } }.apply()
        if (actif(c)) demarrer(c) else arreter()
    }

    @Volatile private var appli: Context? = null
    @Volatile private var ws: WebSocketClient? = null
    @Volatile private var voulu = false
    private val travail = Executors.newCachedThreadPool()
    private val liaison = Executors.newSingleThreadExecutor()   // une seule tentative de connexion à la fois
    private val minuteur = Handler(android.os.Looper.getMainLooper())
    private var attenteReconnexion = 5_000L
    private val requetes = ConcurrentHashMap<Int, Pair<JSONObject, ByteArrayOutputStream>>()

    /** Ouvre le tunnel si le partage est permis et que cet appareil est dans un compte ; sinon ne fait rien. */
    fun demarrer(c0: Context) {
        val c = c0.applicationContext
        appli = c
        if (!actif(c) || Connecteur.compte(c).isBlank() || Connecteur.identite(c) == null) return
        voulu = true
        liaison.execute { if (ws == null) connecter(c) }
    }

    fun arreter() {
        voulu = false
        minuteur.removeCallbacksAndMessages(null)
        arreterTout(false)
        try { ws?.close() } catch (_: Exception) { }
        ws = null
    }

    private fun connecter(c: Context) {
        val (id, secret) = Connecteur.identite(c) ?: return
        val url = URI(Connecteur.adresse(c).replaceFirst("https://", "wss://").replaceFirst("http://", "ws://") + "/tunnel/source")
        val cl = object : WebSocketClient(url, mapOf("Authorization" to "Bearer $id:$secret", "User-Agent" to "Pocketgeist-Android")) {
            override fun onOpen(h: ServerHandshake?) {
                if (ws !== this) { close(); return } // partage coupé pendant la connexion
                attenteReconnexion = 5_000L; garderEnVie(this)
            }
            override fun onMessage(message: String?) { }
            override fun onMessage(b: ByteBuffer) { try { trame(this, b) } catch (e: Exception) { Journal.note("partage_erreur", "erreur" to (e.message ?: "")) } }
            override fun onClose(code: Int, raison: String?, distant: Boolean) {
                android.util.Log.w("PgPartage", "tunnel fermé : $code $raison (distant=$distant, le mien=${ws === this})")
                if (ws !== this) return
                ws = null
                requetes.clear()
                spectateurs.keys.toList().forEach { retirer(it, envoyerFin = false, perdu = true) }
                // une autre installation avec la même identité (appareil cloné ou restauré) a pris le tunnel : on ne
                // se le dispute pas toutes les 5 s
                if (raison == "remplacé") attenteReconnexion = maxOf(attenteReconnexion, 60_000L)
                reessayer(c)
            }
            override fun onError(ex: Exception?) { android.util.Log.w("PgPartage", "tunnel : " + ex?.toString()) }
        }
        if (url.scheme == "wss") cl.setSocketFactory(javax.net.ssl.SSLSocketFactory.getDefault())
        ws = cl
        if (!voulu) { ws = null; return } // coupé juste avant
        val ouvert = try { cl.connectBlocking(20, TimeUnit.SECONDS) } catch (_: Exception) { false }
        // réseau mort : la tentative n'a pas fini d'échouer, « onClose » ne la comptera plus (elle n'était jamais refaite, 28/12/2026)
        if (!ouvert && ws === cl) { ws = null; reessayer(c) }
        if (!ouvert) try { cl.close() } catch (_: Exception) { }
    }

    private fun reessayer(c: Context) {
        if (!voulu) return
        minuteur.postDelayed({ if (voulu) liaison.execute { if (ws == null) connecter(c) } }, attenteReconnexion)
        attenteReconnexion = (attenteReconnexion * 2).coerceAtMost(300_000L)
    }

    private fun garderEnVie(cl: WebSocketClient) {
        minuteur.postDelayed({ if (ws === cl && cl.isOpen) { try { cl.send("ping") } catch (e: Exception) { Journal.ignoree("Partage.garderEnVie", e) }; garderEnVie(cl) } }, 30_000L)
    }

    private fun envoyer(genre: Int, id: Int, contenu: ByteArray = ByteArray(0)) {
        val b = ByteBuffer.allocate(5 + contenu.size).order(ByteOrder.LITTLE_ENDIAN)
        b.put(genre.toByte()); b.putInt(id); b.put(contenu); b.flip()
        try { ws?.send(b) } catch (e: Exception) { Journal.ignoree("Partage.envoyer", e) }
    }
    private fun envoyerTexte(id: Int, o: JSONObject) = envoyer(WS_TEXTE, id, o.toString().toByteArray())

    private fun trame(cl: WebSocketClient, b: ByteBuffer) {
        if (ws !== cl || b.remaining() < 5) return
        b.order(ByteOrder.LITTLE_ENDIAN)
        val genre = b.get().toInt() and 0xFF
        val id = b.getInt()
        val contenu = ByteArray(b.remaining()).also { b.get(it) }
        when (genre) {
            REQ -> requetes[id] = JSONObject(String(contenu)) to ByteArrayOutputStream()
            REQ_MORCEAU -> requetes[id]?.second?.write(contenu)
            REQ_FIN -> requetes.remove(id)?.let { (meta, _) -> travail.execute { repondre(id, meta) } }
            WS_OUVRIR -> { val meta = JSONObject(String(contenu)); travail.execute { ouvrirFlux(id, meta) } }
            WS_TEXTE -> spectateurs[id]?.let { s -> try { s.messages.execute { recevoir(s, String(contenu)) } } catch (_: java.util.concurrent.RejectedExecutionException) { } }
            WS_FERMER -> retirer(id, envoyerFin = false, perdu = true)
        }
    }

    /** Les requêtes HTTP : la page, rien d'autre. */
    private fun repondre(id: Int, meta: JSONObject) {
        val c = appli ?: return
        val chemin = meta.optString("chemin", "/").substringBefore('?')
        if (meta.optString("methode", "GET") == "GET" && (chemin == "/" || chemin == "/index.html")) {
            val page = c.assets.open("visionneuse.html").use { it.readBytes() }
            envoyer(REP, id, JSONObject().put("statut", 200).put("entetes", JSONObject()
                .put("Content-Type", "text/html; charset=utf-8").put("Cache-Control", "no-store")).toString().toByteArray())
            envoyer(REP_MORCEAU, id, page)
        } else {
            envoyer(REP, id, JSONObject().put("statut", 404).put("entetes", JSONObject().put("Content-Type", "text/plain; charset=utf-8")).toString().toByteArray())
            envoyer(REP_MORCEAU, id, "introuvable".toByteArray())
        }
        envoyer(REP_FIN, id)
    }

    // ---- Les spectateurs ----------------------------------------------------------------------------------------

    private class Spectateur(val id: Int, val de: String) {
        @Volatile var accepte = false
        @Volatile var arrete = false     // il a touché « Arrêter » : la capture ne l'attend pas
        val enVol = java.util.concurrent.atomic.AtomicInteger()   // images envoyées, pas encore reçues (accusé « ok »)
        @Volatile var envoyeA = 0L
        @Volatile var h264 = false       // sa page sait lire la vidéo
        @Volatile var attendCle = true   // vidéo : la suite n'a de sens qu'après une image clé
        val messages: java.util.concurrent.ExecutorService = Executors.newSingleThreadExecutor()   // ses gestes, dans l'ordre
        var doigt: DoigtDirect? = null
        @Volatile var voitNotifs = false   // la liste des notifications est ouverte chez lui
        val pret get() = enVol.get() < EN_VOL
    }
    private val spectateurs = ConcurrentHashMap<Int, Spectateur>()
    private val acceptes = ConcurrentHashMap<String, Long>()   // appareil → heure de son dernier accord

    private fun ouvrirFlux(id: Int, meta: JSONObject) {
        val c = appli ?: return
        if (meta.optString("chemin").substringBefore('?') != "/flux") { envoyer(WS_REFUS, id); return }
        val de = try { java.net.URLDecoder.decode(meta.optJSONObject("entetes")?.optString("x-pg-appareil").orEmpty(), "UTF-8") } catch (_: Exception) { "" }
        val s = Spectateur(id, de.ifBlank { c.getString(R.string.pg_partage_autre_appareil) })
        spectateurs[id] = s
        envoyer(WS_OK, id, "{\"protocole\":\"\"}".toByteArray())
        val sansDemander = sansDemander(c)
        val recent = (acceptes[s.de] ?: 0L) > SystemClock.elapsedRealtime() - MEMOIRE_ACCORD_MS
        val oui = when {
            sansDemander || recent -> true   // un autre appareil, même pendant un partage en cours, est toujours demandé
            else -> { envoyerTexte(id, JSONObject().put("type", "attente")); demanderAccord(c, s.de) { spectateurs[id] === s } }
        }
        if (spectateurs[id] !== s) return   // parti pendant la demande
        if (oui != true) {
            envoyerTexte(id, JSONObject().put("type", "refus").put("raison", if (oui == null) "sans_reponse" else "refus"))
            retirer(id, envoyerFin = false); envoyer(WS_FERMER, id); return
        }
        if (projection == null && !capturePossible()) {   // ni capture d'écran d'Android, ni accessibilité : rien à montrer
            envoyerTexte(id, JSONObject().put("type", "fin")); retirer(id, envoyerFin = false); envoyer(WS_FERMER, id); return
        }
        acceptes[s.de] = SystemClock.elapsedRealtime()
        s.accepte = true
        envoyerTexte(id, info(c))
        indicateur(c)
        lancerCapture(c)
        // accepté il y a peu, mais la capture d'Android est finie : l'image lente arrive tout de suite, et la confirmation
        // d'Android s'ouvre ici pour repasser à l'image fluide (« Sans demander » : personne n'est devant, rien ne s'ouvre)
        if (recent && !sansDemander && projection == null) demanderReprise(c)
    }

    /** Quelqu'un regarde en image lente : la confirmation d'Android servirait encore. */
    fun repriseUtile() = projection == null && spectateurs.values.any { it.accepte }

    private fun demanderReprise(c: Context) {
        try {
            c.startActivity(Intent(c, com.backpackoder.pocketgeist.ui.PartageAccordActivity::class.java)
                .putExtra(com.backpackoder.pocketgeist.ui.PartageAccordActivity.EXTRA_REPRISE, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: Exception) { Journal.ignoree("Partage.demanderReprise", e) }
    }

    private fun info(c: Context) = JSONObject().put("type", "info").put("nom", Connecteur.nomDeCetAppareil(c))
        .put("mode", if (projection != null) "fluide" else "lent")
        .put("pilotage", PocketgeistAccessibilityService.getInstance() != null)
        .put("notifs", notifications(c) && NotificationsService.pret())
        .put("direct", true)   // les gestes sont suivis pendant que le doigt bouge

    /** [perdu] : la liaison de cet appareil est tombée sans « Arrêter » ; s'il revient vite, rien n'est à confirmer. */
    private fun retirer(id: Int, envoyerFin: Boolean, perdu: Boolean = false) {
        val s = spectateurs[id] ?: return
        if (perdu && s.accepte && !s.arrete && projection != null) {
            gardeJusqua = SystemClock.elapsedRealtime() + GARDE_MS
            if (s.arrete) gardeJusqua = 0L   // « Arrêter » lu pendant ce temps, sur l'autre fil
        }
        if (spectateurs.remove(id) == null) return
        s.messages.shutdown(); s.doigt?.lever()
        if (envoyerFin) { envoyerTexte(id, JSONObject().put("type", "fin")); envoyer(WS_FERMER, id) }
        if (s.de.isNotBlank() && attente?.de == s.de && spectateurs.values.none { it.de == s.de }) repondreAccord(false)
        appli?.let { indicateur(it) }
    }

    /** « Arrêter » (notification ici, ou réglage coupé) : tous les spectateurs partent, la capture s'arrête. */
    fun arreterTout(envoyerFin: Boolean = true) {
        spectateurs.keys.toList().forEach { retirer(it, envoyerFin) }
        gardeJusqua = 0L
        acceptes.clear()
        finProjection()
    }

    private fun recevoir(s: Spectateur, texte: String) {
        val m = try { JSONObject(texte) } catch (_: Exception) { return }
        if (m.optString("type") == "capacites") { s.h264 = m.optBoolean("h264"); s.attendCle = true; return }
        if (!s.accepte) return
        val svc = PocketgeistAccessibilityService.getInstance()
        val (l, h) = tailleEcran()
        fun px(v: Double, max: Int) = (v.coerceIn(0.0, 1.0) * (max - 1)).toInt()
        when (m.optString("type")) {
            "ok" -> s.enVol.updateAndGet { maxOf(0, it - 1) }
            "doigt" -> {
                val x = px(m.optDouble("x"), l).toFloat(); val y = px(m.optDouble("y"), h).toFloat()
                when (m.optString("phase")) {
                    "bas" -> if (svc != null) { s.doigt = DoigtDirect(svc); s.doigt?.poser(x, y) }
                    "bouge" -> s.doigt?.bouger(x, y)
                    "leve" -> { s.doigt?.bouger(x, y); s.doigt?.lever() }
                    "annule" -> s.doigt?.lever()
                }
            }
            "arreter" -> { s.arrete = true; gardeJusqua = 0L; retirer(s.id, envoyerFin = false) }
            "toucher" -> GestureController.tap(px(m.optDouble("x"), l), px(m.optDouble("y"), h))
            "appui_long" -> { val x = px(m.optDouble("x"), l); val y = px(m.optDouble("y"), h); GestureController.swipe(x, y, x, y, 650) }
            "glisser" -> GestureController.swipe(px(m.optDouble("x1"), l), px(m.optDouble("y1"), h), px(m.optDouble("x2"), l), px(m.optDouble("y2"), h),
                m.optInt("ms", 300).coerceIn(80, 3000))
            "touche" -> svc?.performGlobalAction(when (m.optString("nom")) {
                "retour" -> AccessibilityService.GLOBAL_ACTION_BACK
                "accueil" -> AccessibilityService.GLOBAL_ACTION_HOME
                "recents" -> AccessibilityService.GLOBAL_ACTION_RECENTS
                "notifications" -> AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS
                else -> return
            })
            "notifs" -> { s.voitNotifs = m.optBoolean("voir"); if (s.voitNotifs) envoyerNotifs(s) }
            "notif_ouvrir" -> appli?.let { if (notifications(it)) NotificationsService.ouvrir(it, m.optString("cle")) }
            "notif_effacer" -> appli?.let { if (notifications(it)) NotificationsService.effacer(m.optString("cle")) }
            "texte" -> svc?.inputText(m.optString("texte").take(5000), false)
        }
    }

    private fun tailleEcran(): Pair<Int, Int> {
        val c = appli ?: return 1080 to 2400
        val b = c.getSystemService(WindowManager::class.java).maximumWindowMetrics.bounds
        return b.width() to b.height()
    }

    // ---- L'accord -----------------------------------------------------------------------------------------------

    private class Demande(val de: String) { val fin = CountDownLatch(1); @Volatile var oui = false; @Volatile var repondu = false }
    @Volatile private var attente: Demande? = null
    private val verrouAccord = Any()

    /** Demande l'accord ici (feuille et notification) ; bloque jusqu'à la réponse (90 s au plus). Une demande à la fois.
     *  Renvoie null sans réponse. */
    private fun demanderAccord(c: Context, de: String, encore: () -> Boolean): Boolean? {
        val d = synchronized(verrouAccord) {
            attente?.takeIf { it.de == de } ?: run {
                attente?.let { it.fin.await(ATTENTE_ACCORD_S, TimeUnit.SECONDS) }
                if (!encore()) return null   // parti pendant la demande d'un autre : rien à montrer
                Demande(de).also { attente = it; notifierDemande(c, de) }
            }
        }
        d.fin.await(ATTENTE_ACCORD_S, TimeUnit.SECONDS)
        synchronized(verrouAccord) { if (attente === d) { attente = null; c.getSystemService(NotificationManager::class.java).cancel(NOTIF_DEMANDE) } }
        return if (d.repondu) d.oui else null
    }

    /** La réponse de la personne (notification ou écran d'accord). Accepter avec la capture d'Android : [projection] est déjà là. */
    fun repondreAccord(oui: Boolean) {
        val d = attente ?: return
        d.oui = oui; d.repondu = true
        d.fin.countDown()
        appli?.getSystemService(NotificationManager::class.java)?.cancel(NOTIF_DEMANDE)
    }

    fun demandeEnCours(): String? = attente?.de

    private fun canaux(c: Context) {
        val nm = c.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CANAL_DEMANDE, c.getString(R.string.pg_partage_canal_demande), NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CANAL_EN_COURS, c.getString(R.string.pg_partage_canal_en_cours), NotificationManager.IMPORTANCE_DEFAULT)
            .apply { setSound(null, null); enableVibration(false) })
    }

    private fun notifierDemande(c: Context, de: String) {
        canaux(c)
        val ouvrir = PendingIntent.getActivity(c, 1, Intent(c, com.backpackoder.pocketgeist.ui.PartageAccordActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val accepter = PendingIntent.getActivity(c, 2, Intent(c, com.backpackoder.pocketgeist.ui.PartageAccordActivity::class.java)
            .putExtra(com.backpackoder.pocketgeist.ui.PartageAccordActivity.EXTRA_ACCEPTER, true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val refuser = PendingIntent.getBroadcast(c, 3, Intent(c, PartageRecepteur::class.java).setAction(PartageRecepteur.REFUSER),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(c, CANAL_DEMANDE)
            .setSmallIcon(R.drawable.ic_pg_appareils)
            .setContentTitle(c.getString(R.string.pg_partage_demande_titre, de))
            .setContentText(c.getString(R.string.pg_partage_demande_detail))
            .setPriority(NotificationCompat.PRIORITY_HIGH).setCategory(NotificationCompat.CATEGORY_CALL)
            .setContentIntent(ouvrir).setAutoCancel(true).setTimeoutAfter(ATTENTE_ACCORD_S * 1000).setGroup("pg_partage")
            .addAction(0, "✓ " + c.getString(R.string.pg_partage_accepter), accepter)
            .addAction(0, "✕ " + c.getString(R.string.pg_partage_refuser), refuser)
            .build()
        try { c.getSystemService(NotificationManager::class.java).notify(NOTIF_DEMANDE, n) } catch (e: SecurityException) { Journal.ignoree("Partage.notifierDemande", e) }
        // la feuille d'accord s'ouvre aussi tout de suite (permis à Pocketgeist, qui peut s'afficher par-dessus les autres
        // applis) ; sinon la notification reste le moyen de répondre
        try { c.startActivity(Intent(c, com.backpackoder.pocketgeist.ui.PartageAccordActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (e: Exception) { Journal.ignoree("Partage.notifierDemande", e) }
    }

    /** La notification « … voit cet écran » (avec « Arrêter ») tant que quelqu'un regarde ; le service la porte. */
    private fun indicateur(c: Context) {
        val noms = spectateurs.values.filter { it.accepte }.map { it.de }.distinct()
        if (noms.isEmpty() && projection != null && SystemClock.elapsedRealtime() < gardeJusqua) {   // en attente de son retour : « Arrêter » reste à portée
            c.getSystemService(NotificationManager::class.java).notify(NOTIF_EN_COURS, notificationEnCours(c)); return
        }
        if (noms.isEmpty()) {
            c.getSystemService(NotificationManager::class.java).cancel(NOTIF_EN_COURS)
            if (projection == null) try { c.stopService(Intent(c, com.backpackoder.pocketgeist.service.PartageService::class.java)) } catch (_: Exception) { }
            return
        }
        canaux(c)
        // capture d'Android en cours : son service est déjà au premier plan, seule la notification change
        if (projection != null) { c.getSystemService(NotificationManager::class.java).notify(NOTIF_EN_COURS, notificationEnCours(c)); return }
        try {
            c.startForegroundService(Intent(c, com.backpackoder.pocketgeist.service.PartageService::class.java)
                .setAction(com.backpackoder.pocketgeist.service.PartageService.INDICATEUR))
        } catch (_: Exception) { c.getSystemService(NotificationManager::class.java).notify(NOTIF_EN_COURS, notificationEnCours(c)) }
    }

    fun notificationEnCours(c: Context): android.app.Notification {
        canaux(c)
        val noms = spectateurs.values.filter { it.accepte }.map { it.de }.distinct().ifEmpty { listOf(c.getString(R.string.pg_partage_autre_appareil)) }
        val attend = spectateurs.values.none { it.accepte } && SystemClock.elapsedRealtime() < gardeJusqua
        val arreter = PendingIntent.getBroadcast(c, 4, Intent(c, PartageRecepteur::class.java).setAction(PartageRecepteur.ARRETER),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(c, CANAL_EN_COURS)
            .setSmallIcon(R.drawable.ic_pg_appareils)
            .setContentTitle(if (attend) c.getString(R.string.pg_partage_attente_titre) else if (noms.size == 1) c.getString(R.string.pg_partage_en_cours_titre, noms[0])
                else c.getString(R.string.pg_partage_en_cours_titre_plusieurs, noms.joinToString(c.getString(R.string.pg_partage_separateur)) { c.getString(R.string.pg_partage_nom_cite, it) }))
            .setContentText(c.getString(if (attend) R.string.pg_partage_attente_detail else if (projection != null) R.string.pg_partage_en_cours_fluide else R.string.pg_partage_en_cours_lent))
            .setOngoing(true).setOnlyAlertOnce(true).setSilent(true).setGroup("pg_partage_actif")
            .addAction(0, "■ " + c.getString(R.string.pg_partage_arreter), arreter)
            .build()
    }

    // ---- La capture ---------------------------------------------------------------------------------------------

    @Volatile private var projection: MediaProjection? = null
    private var affichage: VirtualDisplay? = null
    private var lecteur: ImageReader? = null
    private var filImages: HandlerThread? = null
    @Volatile private var capture: Thread? = null

    private fun capturePossible() = PocketgeistAccessibilityService.getInstance() != null
    fun fluide() = projection != null

    /** La capture d'écran d'Android vient d'être accordée (PartageService l'a obtenue) : image fluide dès maintenant. */
    fun projectionPrete(c: Context, mp: MediaProjection) {
        finProjection(service = false)   // le service vient de démarrer pour cette capture
        projection = mp
        mp.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { if (projection === mp) { projection = null; libererAffichage(); appli?.let { c2 -> spectateurs.values.filter { it.accepte }.forEach { envoyerTexte(it.id, info(c2)) } } } }
        }, Handler(android.os.Looper.getMainLooper()))
        filImages = HandlerThread("pg-partage-images").also { it.start() }
        preparerAffichage(c)
        spectateurs.values.filter { it.accepte }.forEach { envoyerTexte(it.id, info(c)) }
        // celui qui demandait est peut-être parti pendant la confirmation d'Android : sans personne d'ici 15 s, la capture
        // s'arrête (elle restait allumée sans fin ; audit du 28/12/2026)
        gardeJusqua = maxOf(gardeJusqua, SystemClock.elapsedRealtime() + 15_000)
        lancerCapture(c)
    }

    private fun dimensions(multiple: Int = 2): Triple<Int, Int, Int> {
        val (l, h) = tailleEcran()
        val f = (COTE_MAX.toDouble() / maxOf(l, h)).coerceAtMost(1.0)
        val dpi = appli?.resources?.displayMetrics?.densityDpi ?: 320
        return Triple((l * f).toInt() / multiple * multiple, (h * f).toInt() / multiple * multiple, (dpi * f).toInt().coerceAtLeast(120))
    }

    private fun preparerAffichage(c: Context) = synchronized(verrouAffichage) {
        val mp = projection ?: return@synchronized
        val (l, h, dpi) = dimensions()
        val r = ImageReader.newInstance(l, h, PixelFormat.RGBA_8888, 2)
        val ancien = lecteur
        lecteur = r
        val va = affichage
        if (va == null) {
            affichage = mp.createVirtualDisplay("pocketgeist-partage", l, h, dpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                r.surface, null, filImages?.let { Handler(it.looper) })
        } else { va.resize(l, h, dpi); va.surface = r.surface }
        ancien?.close()
    }

    private fun libererAffichage(): Unit = synchronized(verrouAffichage) {
        try { affichage?.release() } catch (_: Exception) { }
        affichage = null
        try { lecteur?.close() } catch (_: Exception) { }
        lecteur = null
        filImages?.quitSafely(); filImages = null
        dernierePrise = null   // l'écran d'un partage fini n'est pas montré au suivant
    }

    private fun finProjection(service: Boolean = true) {
        val mp = projection
        projection = null
        libererAffichage()
        try { mp?.stop() } catch (_: Exception) { }
        if (service) appli?.let { c -> try { c.stopService(Intent(c, com.backpackoder.pocketgeist.service.PartageService::class.java)) } catch (_: Exception) { } }
    }

    private fun lancerCapture(c: Context) {
        synchronized(this) {
            if (capture?.isAlive == true) return
            capture = Thread({ boucleCapture(c) }, "pg-partage-capture").apply { isDaemon = true; start() }
        }
    }

    /** Une image dès qu'un spectateur est prêt (il a affiché la précédente) et que l'écran a changé (ou toutes les 2 s). */
    private fun boucleCapture(c: Context) {
        var signature = 0L; var dernierEnvoi = 0L; var orientation = -1
        while (true) {
            if (spectateurs.values.none { it.accepte }) {
                // liaison perdue : la capture reste prête un moment, sans rien envoyer
                if (projection == null || SystemClock.elapsedRealtime() >= gardeJusqua) break
                Thread.sleep(200); continue
            }
            if (projection != null && !videoEnPanne && spectateurs.values.filter { it.accepte }.all { it.h264 }) {
                try { boucleVideo() } catch (e: Exception) { videoEnPanne = true; Journal.note("partage_video", "erreur" to (e.message ?: e.javaClass.simpleName)) }
                if (projection != null) preparerAffichage(c)   // l'affichage revient aux photos, ou attend la vidéo suivante
                signature = 0L
                continue
            }
            val maintenant = SystemClock.elapsedRealtime()
            // un spectateur qui n'a pas répondu depuis 5 s : l'image s'est perdue, on lui en renvoie une
            spectateurs.values.forEach { if (it.enVol.get() > 0 && maintenant - it.envoyeA > 5_000) it.enVol.set(0) }
            val prets = spectateurs.values.filter { it.accepte && it.pret }
            val fluide = projection != null
            if (prets.isEmpty()) { Thread.sleep(if (fluide) 15 else 100); continue }
            if (fluide) {   // l'écran a tourné : l'affichage virtuel suit
                val (l, h) = tailleEcran(); val o = if (l > h) 1 else 0
                if (orientation != -1 && o != orientation) preparerAffichage(c)
                orientation = o
            }
            val image = try { if (fluide) imageProjection() else imageAccessibilite() } catch (_: Exception) { null }
            if (image == null) { Thread.sleep(if (fluide) 30 else 400); continue }
            val sig = signatureDe(image)
            if (sig == signature && maintenant - dernierEnvoi < 2_000 && prets.none { it.envoyeA == 0L })   // le nouveau venu voit tout de suite
                { image.recycle(); Thread.sleep(if (fluide) 40 else 350); continue }
            val jpeg = ByteArrayOutputStream().also { image.compress(Bitmap.CompressFormat.JPEG, QUALITE, it) }.toByteArray()
            image.recycle()
            signature = sig; dernierEnvoi = maintenant
            for (s in prets) { s.enVol.incrementAndGet(); s.envoyeA = maintenant; envoyer(WS_BINAIRE, s.id, jpeg) }
            if (!fluide) Thread.sleep(350)   // l'accessibilité limite les captures (environ 3 par seconde)
        }
        finProjection()
        synchronized(this) { capture = null }
        indicateur(c)
        if (spectateurs.values.any { it.accepte }) lancerCapture(c)   // quelqu'un est arrivé pendant la fermeture
    }

    @Volatile private var gardeJusqua = 0L   // fin de l'attente d'un appareil dont la liaison est tombée
    @Volatile private var videoEnPanne = false   // l'encodeur de cet appareil ne marche pas : photos

    /** La vidéo, tant que tous ceux qui regardent savent la lire. Rend la main quand il faut repartir de zéro (écran tourné,
     *  image clé introuvable sur un écran immobile) ou passer aux photos. */
    private fun boucleVideo() {
        val taille = tailleEcran()
        val (l, h, dpi) = dimensions(8)
        val debit = Debit()
        val enc = EncodeurVideo(l, h, debit.valeur)
        try {
            synchronized(verrouAffichage) { val va = affichage ?: return; va.resize(l, h, dpi); va.surface = enc.surface }
            spectateurs.values.forEach { it.attendCle = true }
            val debut = SystemClock.elapsedRealtime()
            var premiere = false; var cleDemandee = 0L
            while (projection != null) {
                val la = spectateurs.values.filter { it.accepte }
                if (la.isEmpty() || la.any { !it.h264 } || tailleEcran() != taille) return
                val image = enc.prochaine(20)
                val maintenant = SystemClock.elapsedRealtime()
                la.forEach { if (it.enVol.get() > 0 && maintenant - it.envoyeA > 5_000) { it.enVol.set(0); it.attendCle = true } }
                if (image != null) {
                    val cle = image[0] == EncodeurVideo.CLE
                    if (cle) { premiere = true; cleDemandee = 0L }
                    for (s in la) {
                        if (s.attendCle && !(cle && s.enVol.get() <= EN_VOL_VIDEO / 3)) continue
                        if (s.enVol.get() >= EN_VOL_VIDEO) { s.attendCle = true; enc.regler(debit.encombre(maintenant)); continue }
                        s.attendCle = false
                        s.enVol.incrementAndGet(); s.envoyeA = maintenant
                        envoyer(WS_BINAIRE, s.id, image)
                    }
                }
                if (!premiere) { check(maintenant - debut < 4_000) { "aucune image" }; continue }
                if (la.none { it.attendCle }) enc.regler(debit.calme(maintenant))
                else if (la.any { it.attendCle && it.enVol.get() <= EN_VOL_VIDEO / 3 }) {
                    if (cleDemandee == 0L) { enc.demanderCle(); cleDemandee = maintenant }
                    else if (maintenant - cleDemandee > 600) return   // écran immobile : l'encodeur ne reçoit plus rien, on le relance
                }
            }
        } finally {
            synchronized(verrouAffichage) { try { affichage?.surface = null } catch (_: Exception) { } }
            enc.fermer()
        }
    }
    private val verrouAffichage = Any()

    private fun imageProjection(): Bitmap? {
        val r = lecteur ?: return null
        val img = r.acquireLatestImage() ?: return dernierePrise?.let { it.copy(Bitmap.Config.ARGB_8888, false) }
        try {
            val p = img.planes[0]
            val largeurLigne = p.rowStride / p.pixelStride
            val b = Bitmap.createBitmap(largeurLigne, img.height, Bitmap.Config.ARGB_8888)
            b.copyPixelsFromBuffer(p.buffer)
            val net = if (largeurLigne != img.width) Bitmap.createBitmap(b, 0, 0, img.width, img.height).also { b.recycle() } else b
            dernierePrise?.recycle(); dernierePrise = net.copy(Bitmap.Config.ARGB_8888, false)
            return net
        } finally { img.close() }
    }
    @Volatile private var dernierePrise: Bitmap? = null

    private fun imageAccessibilite(): Bitmap? {
        val svc = PocketgeistAccessibilityService.getInstance() ?: return null
        val fin = CountDownLatch(1)
        var resultat: Bitmap? = null
        svc.takeScreenshot(Display.DEFAULT_DISPLAY, travail, object : AccessibilityService.TakeScreenshotCallback {
            override fun onSuccess(s: AccessibilityService.ScreenshotResult) {
                try {
                    val hw = Bitmap.wrapHardwareBuffer(s.hardwareBuffer, s.colorSpace)
                    if (hw != null) {
                        val f = (COTE_MAX.toDouble() / maxOf(hw.width, hw.height)).coerceAtMost(1.0)
                        val logiciel = hw.copy(Bitmap.Config.ARGB_8888, false)
                        resultat = if (f < 1.0) Bitmap.createScaledBitmap(logiciel, (hw.width * f).toInt(), (hw.height * f).toInt(), true).also { logiciel.recycle() } else logiciel
                        hw.recycle()
                    }
                } finally { s.hardwareBuffer.close(); fin.countDown() }
            }
            override fun onFailure(code: Int) { fin.countDown() }
        })
        fin.await(3, TimeUnit.SECONDS)
        return resultat
    }

    /** Une empreinte de l'image entière (une grille de 24 × 24 points ratait un petit changement : une lettre, l'heure) : sert seulement à ne pas renvoyer la même. */
    private fun signatureDe(b: Bitmap): Long {
        val points = IntArray(b.width * b.height)
        b.getPixels(points, 0, b.width, 0, 0, b.width, b.height)
        return points.contentHashCode().toLong()
    }
}
