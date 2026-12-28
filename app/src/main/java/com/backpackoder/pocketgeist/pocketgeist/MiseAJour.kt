package com.backpackoder.pocketgeist.pocketgeist

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.BuildConfig
import com.backpackoder.pocketgeist.R
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Mises à jour de Pocketgeist sans Play Store (27/11/2026).
 *
 * Le site de Pocketgeist publie `versions.json` : pour Android, le numéro de version, le nom, le fichier APK, son
 * empreinte SHA-256 et sa taille. Toutes les 6 heures (et quand on le demande dans Réglages → À propos), l'appli lit
 * ce fichier ; si une version plus récente existe, elle télécharge l'APK, vérifie taille, empreinte, nom du paquet et
 * signature (la même que l'appli installée), puis l'installe, jamais pendant une séance ou une demande d'accord.
 * Android l'installe sans rien demander quand il le permet ; sinon une notification « Mise à jour prête » ouvre la
 * confirmation d'Android.
 */
object MiseAJour {
    private const val TAG = "MiseAJour"
    private const val PREFS = "pg_mise_a_jour"
    private const val INTERVALLE = 6 * 3600_000L
    private const val PREMIERE = 2 * 60_000L
    private const val CANAL = "pg_mise_a_jour"
    private const val NOTIF = 4251
    private const val TAILLE_MAX = 200L * 1024 * 1024
    const val ACTION_RESULTAT = "com.backpackoder.pocketgeist.MISE_A_JOUR_RESULTAT"

    data class Version(val code: Int, val nom: String, val adresse: String, val sha256: String, val taille: Long)

    /** Ce que la page À propos affiche. */
    enum class Etat { INCONNU, A_JOUR, DISPONIBLE, TELECHARGEMENT, INSTALLATION, ERREUR }

    @Volatile var etat = Etat.INCONNU; private set
    @Volatile var disponible: Version? = null; private set
    @Volatile var ecouteur: (() -> Unit)? = null
    /** Une vérification à la fois : prise et rendue d'un seul geste (deux appels simultanés passaient le test avant). */
    private val enCours = java.util.concurrent.atomic.AtomicBoolean(false)
    private val principal by lazy { Handler(Looper.getMainLooper()) }
    @Volatile private var planifie = false

    /** Lit la partie Android de versions.json ; null si le fichier est illisible ou incomplet. */
    internal fun lireVersions(json: String, base: String): Version? = runCatching {
        val a = JSONObject(json).getJSONObject("android")
        val fichier = a.getString("adresse")
        val sha = a.getString("sha256").lowercase()
        require(sha.matches(Regex("[0-9a-f]{64}")))
        // un nom de fichier (pris sur le site) ou une adresse https complète ; rien d'autre
        val adresse = when {
            fichier.startsWith("https://") -> fichier
            fichier.contains(':') || fichier.contains("..") -> error("adresse refusée")
            else -> base.trimEnd('/') + "/" + fichier.trimStart('/')
        }
        require(adresse.startsWith("https://"))
        Version(a.getInt("code"), a.getString("nom"), adresse, sha, a.getLong("taille"))
    }.getOrNull()

    internal fun plusRecente(v: Version?, codeInstalle: Long): Version? = v?.takeIf { it.code > codeInstalle && it.taille in 1..TAILLE_MAX }

    /** Les magasins d'applis qui mettent Pocketgeist à jour eux-mêmes : l'appli n'a alors rien à chercher de son côté. */
    private val MAGASINS = mapOf("org.fdroid.fdroid" to "F-Droid", "org.fdroid.basic" to "F-Droid", "com.machiav3lli.fdroid" to "Neo Store",
        "com.looker.droidify" to "Droid-ify", "com.aurora.store" to "Aurora Store", "dev.imranr.obtainium" to "Obtainium", "com.android.vending" to "Google Play")

    /** Le magasin qui a installé cette version, ou null (téléchargée sur le site). */
    fun magasin(c: Context): String? = runCatching {
        val i = c.packageManager.getInstallSourceInfo(c.packageName)
        MAGASINS[i.installingPackageName] ?: MAGASINS[i.initiatingPackageName]
    }.getOrNull()

    fun automatique(c: Context) = magasin(c) == null && c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("auto", true)
    fun setAutomatique(c: Context, oui: Boolean) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("auto", oui).apply()

    fun derniereErreur(c: Context): String = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("erreur", "") ?: ""

    private fun codeInstalle(c: Context): Long =
        runCatching { c.packageManager.getPackageInfo(c.packageName, 0).longVersionCode }.getOrDefault(Long.MAX_VALUE)

    /** Démarre la vérification régulière (appelé au démarrage du service d'accessibilité). */
    fun planifier(c: Context) {
        if (planifie) return
        planifie = true
        val app = c.applicationContext
        val tour = object : Runnable {
            override fun run() {
                if (automatique(app)) Thread { verifier(app, installer = true) }.start()
                principal.postDelayed(this, INTERVALLE)
            }
        }
        principal.postDelayed(tour, PREMIERE)
    }

    /** Vérifie s'il y a une nouvelle version ; avec installer=true, la télécharge et l'installe (hors séance). */
    fun verifier(c: Context, installer: Boolean) {
        if (!enCours.compareAndSet(false, true)) return
        try {
            val base = BuildConfig.SITE_POCKETGEIST
            val texte = lireTexte(c, "$base/versions.json")
            val v = plusRecente(lireVersions(texte, base), codeInstalle(c))
            disponible = v
            Journal.note("maj_verification", "trouvee" to v?.nom, "installer" to installer)
            if (v == null) { changer(Etat.A_JOUR); effacerErreur(c); return }
            changer(Etat.DISPONIBLE)
            if (!installer) return
            if (Pilotage.occupe()) { Journal.note("maj_remise", "raison" to "seance"); return }
            changer(Etat.TELECHARGEMENT)
            val apk = telecharger(c, v)
            if (Pilotage.occupe()) { changer(Etat.DISPONIBLE); return }
            changer(Etat.INSTALLATION)
            Journal.note("maj_installation", "version" to v.nom)
            installerApk(c, apk)
        } catch (e: Exception) {
            Log.w(TAG, "mise à jour impossible", e)
            Journal.note("maj_erreur", "erreur" to (e.message ?: e.javaClass.simpleName).take(120))
            noterErreur(c, e.message ?: e.javaClass.simpleName)
            changer(if (disponible != null) Etat.ERREUR else Etat.INCONNU)
        } finally {
            enCours.set(false)
        }
    }

    private fun changer(e: Etat) { etat = e; ecouteur?.let { principal.post(it) } }

    private fun noterErreur(c: Context, m: String) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("erreur", m.take(200)).apply()

    private fun effacerErreur(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove("erreur").apply()

    private fun connexion(adresse: String): HttpURLConnection =
        (URL(adresse).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15_000; readTimeout = 30_000; instanceFollowRedirects = true
            setRequestProperty("User-Agent", "Pocketgeist/${BuildConfig.VERSION_NAME}")
        }

    private fun lireTexte(ctx: Context, adresse: String): String {
        val c = connexion(adresse)
        try {
            if (c.responseCode != 200) error(ctx.getString(R.string.pg_maj_err_http, c.responseCode))
            return c.inputStream.use { it.readBytes().toString(Charsets.UTF_8) }
        } finally { c.disconnect() }
    }

    private fun telecharger(c: Context, v: Version): File {
        val dossier = File(c.cacheDir, "mise-a-jour").apply { mkdirs() }
        dossier.listFiles()?.forEach { if (it.name != "pocketgeist-${v.code}.apk") it.delete() }
        val f = File(dossier, "pocketgeist-${v.code}.apk")
        if (!(f.length() == v.taille && sha256(f) == v.sha256)) {
            val cx = connexion(v.adresse)
            try {
                if (cx.responseCode != 200) error(c.getString(R.string.pg_maj_err_http, cx.responseCode))
                cx.inputStream.use { entree ->
                    f.outputStream().use { sortie ->
                        val tampon = ByteArray(65536); var total = 0L
                        while (true) {
                            val n = entree.read(tampon); if (n < 0) break
                            total += n; if (total > v.taille) error(c.getString(R.string.pg_maj_err_trop_gros))
                            sortie.write(tampon, 0, n)
                        }
                    }
                }
            } finally { cx.disconnect() }
            if (f.length() != v.taille || sha256(f) != v.sha256) { f.delete(); error(c.getString(R.string.pg_maj_err_abime)) }
        }
        verifierPaquet(c, f)
        return f
    }

    /** Même nom de paquet et même signature que l'appli installée (Android le refuserait de toute façon). */
    private fun verifierPaquet(c: Context, f: File) {
        val pm = c.packageManager
        val info = pm.getPackageArchiveInfo(f.path, PackageManager.GET_SIGNING_CERTIFICATES) ?: error(c.getString(R.string.pg_maj_err_illisible))
        if (info.packageName != c.packageName) error(c.getString(R.string.pg_maj_err_autre_appli))
        // pas de signature lisible : on n'installe pas (avant, on passait sans vérifier ; relecture du 01/12/2026)
        val signataires = info.signingInfo?.apkContentsSigners?.takeIf { it.isNotEmpty() } ?: error(c.getString(R.string.pg_maj_err_sans_signature))
        if (signataires.none { pm.hasSigningCertificate(c.packageName, it.toByteArray(), PackageManager.CERT_INPUT_RAW_X509) }) {
            error(c.getString(R.string.pg_maj_err_signature))
        }
    }

    internal fun sha256(f: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        f.inputStream().use { e -> val t = ByteArray(65536); while (true) { val n = e.read(t); if (n < 0) break; md.update(t, 0, n) } }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    private fun installerApk(c: Context, f: File) {
        val installateur = c.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(c.packageName)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        }
        val id = installateur.createSession(params)
        try { installateur.openSession(id).use { s ->
            s.openWrite("base.apk", 0, f.length()).use { sortie -> f.inputStream().use { it.copyTo(sortie, 65536) }; s.fsync(sortie) }
            val retour = Intent(c, Resultat::class.java).setAction(ACTION_RESULTAT)
            val pi = PendingIntent.getBroadcast(c, id, retour,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE)
            s.commit(pi.intentSender)
        } } catch (e: Exception) { runCatching { installateur.abandonSession(id) }; throw e } // rien ne reste à moitié copié
    }

    /** Réponse d'Android à l'installation. */
    class Resultat : BroadcastReceiver() {
        override fun onReceive(c: Context, intent: Intent) {
            val statut = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)
            Journal.note("maj_reponse", "statut" to statut, "message" to intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)?.take(120))
            when (statut) {
                PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                    @Suppress("DEPRECATION")
                    val confirmer = (if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                        else intent.getParcelableExtra(Intent.EXTRA_INTENT)) ?: return
                    // Android demande une confirmation (première mise à jour d'une appli installée par un autre moyen) :
                    // l'appli est ouverte → la confirmation s'affiche tout de suite ; sinon une notification
                    val ouverte = com.backpackoder.pocketgeist.state.AppVisibilityTracker.isInForeground() &&
                        runCatching { c.startActivity(confirmer.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.isSuccess
                    if (!ouverte) notifierPrete(c, confirmer)
                    changer(Etat.DISPONIBLE)
                }
                PackageInstaller.STATUS_SUCCESS -> { effacerErreur(c); changer(Etat.A_JOUR) }
                else -> {
                    val m = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "code $statut"
                    noterErreur(c, m); changer(Etat.ERREUR)
                }
            }
        }
    }

    private fun notifierPrete(c: Context, confirmer: Intent) {
        val nm = c.getSystemService(NotificationManager::class.java) ?: return
        nm.createNotificationChannel(NotificationChannel(CANAL, c.getString(R.string.pg_maj_canal), NotificationManager.IMPORTANCE_DEFAULT))
        val pi = PendingIntent.getActivity(c, NOTIF, confirmer.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val v = disponible?.nom.orEmpty()
        // déjà proposée puis effacée par la personne : elle ne revient pas toutes les 6 heures (la page À propos la garde)
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (prefs.getString("proposee", "") == v && nm.activeNotifications.none { it.id == NOTIF }) return
        prefs.edit().putString("proposee", v).apply()
        nm.notify(NOTIF, NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(android.R.drawable.stat_sys_download_done)
            .setContentTitle(c.getString(R.string.pg_maj_prete_titre, v))
            .setContentText(c.getString(R.string.pg_maj_prete_texte))
            .setContentIntent(pi).setAutoCancel(true).setOnlyAlertOnce(true).build())
    }
}
