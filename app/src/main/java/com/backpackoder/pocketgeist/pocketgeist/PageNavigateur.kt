package com.backpackoder.pocketgeist.pocketgeist

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.content.MutableContextWrapper
import android.graphics.Bitmap
import android.net.Uri
import android.os.Environment
import android.os.SystemClock
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JsPromptResult
import android.webkit.JsResult
import android.webkit.RenderProcessGoneDetail
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.ProfileStore
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.backpackoder.pocketgeist.R

/**
 * Une page du navigateur intégré (29/12/2026) : la WebView d'une session, avec son profil (cookies, connexions aux sites).
 * Elle vit dans l'écran du navigateur (NavigateurActivity), ou dans une fenêtre que personne ne voit quand l'IA y travaille
 * pendant que la personne se sert de son téléphone (NavigateurFond) ; elle passe de l'un à l'autre sans se recharger.
 */
@SuppressLint("SetJavaScriptEnabled")
class PageNavigateur(contexte: Context, val seance: String) {
    /** L'écran qui montre la page ; null : personne ne la voit (rien ne s'ouvre alors par-dessus ce que fait la personne). */
    interface Hote {
        fun adresse(url: String)
        fun progression(p: Int)
        fun choisirFichier(cb: ValueCallback<Array<Uri>>, p: WebChromeClient.FileChooserParams): Boolean
        fun perdue()
    }

    companion object {
        /** Le navigateur gère-t-il un profil par séance (WebView récente) ? Sinon toutes les séances partagent le même. */
        private val vivantes = java.util.Collections.synchronizedMap(java.util.WeakHashMap<PageNavigateur, Boolean>())
        /** Le téléphone a figé le moteur d'une page, et tout Pocketgeist attend sa réponse (30/12/2026) : ce moteur est arrêté, la page
         *  se rouvre toute seule (onRenderProcessGone). Appelé par VeilleurFil, hors du fil principal puisque c'est lui qui est figé. */
        fun couperMoteurs(): Int = (synchronized(vivantes) { vivantes.keys.toList() }.mapNotNull { it?.moteur } + synchronized(autres) { autres.values.toList() }).distinct()
            .count { try { it.terminate() } catch (e: Exception) { Journal.ignoree("PageNavigateur.couperMoteurs", e); false } }
        /** Les pages des autres écrans (cloud) : leur moteur peut figer Pocketgeist pareil. Fil principal. */
        private val autres = java.util.Collections.synchronizedMap(java.util.WeakHashMap<WebView, android.webkit.WebViewRenderProcess>())
        fun suivreMoteur(v: WebView) { v.webViewRenderProcess?.let { autres[v] = it } }
        /** [v] n'a plus de moteur. true : c'est déjà arrivé il y a peu ; la même page ne se relance pas sans fin. */
        fun rechute(v: WebView): Boolean { autres.remove(v); return rechutes.encore(SystemClock.elapsedRealtime()) }
        private val rechutes = Rechutes()
        fun profilsSepares() = WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)
    }

    private val appli: Context = contexte.applicationContext
    val contexte = MutableContextWrapper(contexte)
    val vue = WebView(this.contexte)
    @Volatile var hote: Hote? = null
    @Volatile private var moteur: android.webkit.WebViewRenderProcess? = null
    @Volatile var charge = false
        private set
    @Volatile var morte = false
        private set
    /** Ce qui s'est passé pendant que personne ne voyait la page (message, fichier, lien refusé) : dit à l'IA avec la page. */
    private val notes = java.util.ArrayDeque<String>()
    private fun noter(t: String) = synchronized(notes) { if (notes.size >= 10) notes.pollFirst(); notes.addLast(t.take(400)) }
    /** Quelque chose à dire à l'IA avec sa prochaine lecture. */
    fun dire(t: String) = noter(t)
    fun prendreNotes(): List<String> = synchronized(notes) { notes.toList().also { notes.clear() } }

    /** Les cookies de cette séance (son profil), ou ceux du navigateur intégré s'il n'a qu'un profil. */
    fun cookies(): CookieManager = (if (profilsSepares()) try {
        ProfileStore.getInstance().getProfile(NavigateurSeances.profil(seance))?.cookieManager
    } catch (_: Exception) { null } else null) ?: CookieManager.getInstance()

    init {
        vivantes[this] = true
        // un profil par séance : ses cookies et ses connexions ne se mélangent pas aux autres séances
        if (profilsSepares()) try {
            ProfileStore.getInstance().getOrCreateProfile(NavigateurSeances.profil(seance))
            WebViewCompat.setProfile(vue, NavigateurSeances.profil(seance))
        } catch (e: Exception) { Journal.ignoree("PageNavigateur.profil", e) }
        vue.settings.apply {
            javaScriptEnabled = true; domStorageEnabled = true; databaseEnabled = true
            loadWithOverviewMode = true; useWideViewPort = true; builtInZoomControls = true; displayZoomControls = false
            setSupportMultipleWindows(false); mediaPlaybackRequiresUserGesture = true
        }
        vue.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                val u = r.url
                // http(s) reste ici ; les autres liens (mailto:, tel:, intent:, applis) s'ouvrent dans l'appli prévue
                if (u.scheme == "http" || u.scheme == "https") return false
                if (u.scheme.equals("pocketgeist", true)) return true // une page ne déclenche jamais Pocketgeist lui-même
                if (hote == null) { noter("La page voulait ouvrir une appli (${u.scheme}:) : pas ouverte, la personne se sert de son téléphone."); return true }
                try { this@PageNavigateur.contexte.startActivity(Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                catch (e: Exception) { Journal.ignoree("PageNavigateur.lien", e) }
                return true
            }
            override fun onPageStarted(v: WebView, url: String, favicon: Bitmap?) { charge = true; moteur = v.webViewRenderProcess; hote?.adresse(url) }
            override fun onPageFinished(v: WebView, url: String) {
                charge = false; moteur = v.webViewRenderProcess; hote?.adresse(url)
                NavigateurSeances.noterPage(appli, seance, url, v.title.orEmpty())
                cookies().flush()
            }
            // la page a manqué de mémoire ou planté : elle seule est perdue, pas Pocketgeist
            override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean {
                Journal.note("navigateur_page_perdue", "plante" to d.didCrash())
                morte = true; charge = false; moteur = null
                val h = hote; val adresse = v.url.orEmpty(); fermer()
                // la page de l'IA renaît tout de suite au même endroit : sinon elle n'y travaille plus, et la barre « qui a la main » disparaît
                NavigateurFond.perdue(this@PageNavigateur, adresse); h?.perdue()
                return true
            }
        }
        vue.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(v: WebView, p: Int) { hote?.progression(p) }
            override fun onShowFileChooser(v: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
                val h = hote
                if (h != null) return h.choisirFichier(cb, p)
                noter("La page demande de choisir un fichier : montre-la à la personne (montrer), c'est à elle de le faire.")
                cb.onReceiveValue(null); return true
            }
            // une fenêtre de message ne peut pas s'afficher sans écran (elle ferait planter l'appli) : dite à l'IA
            override fun onJsAlert(v: WebView, url: String, message: String?, r: JsResult): Boolean {
                if (hote != null) return false
                noter("Message de la page : « ${message.orEmpty()} »"); r.confirm(); return true
            }
            override fun onJsConfirm(v: WebView, url: String, message: String?, r: JsResult): Boolean {
                if (hote != null) return false
                noter("La page demandait « ${message.orEmpty()} » : répondu Annuler. Si la réponse doit être OK, montre la page à la personne."); r.cancel(); return true
            }
            override fun onJsPrompt(v: WebView, url: String, message: String?, defaut: String?, r: JsPromptResult): Boolean {
                if (hote != null) return false
                noter("La page demandait un texte (« ${message.orEmpty()} ») : annulé."); r.cancel(); return true
            }
            override fun onJsBeforeUnload(v: WebView, url: String, message: String?, r: JsResult): Boolean {
                if (hote != null) return false
                r.confirm(); return true
            }
        }
        vue.setDownloadListener { url, agent, disposition, type, _ ->
            try {
                val nom = URLUtil.guessFileName(url, disposition, type)
                appli.getSystemService(DownloadManager::class.java).enqueue(DownloadManager.Request(Uri.parse(url)).setMimeType(type).addRequestHeader("User-Agent", agent)
                    .addRequestHeader("Cookie", cookies().getCookie(url) ?: "")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, nom))
                if (hote == null) noter("Fichier en cours de téléchargement, dans Téléchargements : $nom")
                else android.widget.Toast.makeText(appli, appli.getString(R.string.pg_nav_telechargement, nom), android.widget.Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                Journal.ignoree("PageNavigateur.telecharger", e)
                if (hote == null) noter("La page propose un fichier que le navigateur n'a pas pu télécharger.")
            }
        }
    }

    /** Ce que la page montre en ce moment, réduit de moitié ; null si elle n'a pas encore de place. */
    fun image(): Bitmap? {
        if (morte || vue.width < 2 || vue.height < 2) return null
        return try {
            Bitmap.createBitmap(vue.width / 2, vue.height / 2, Bitmap.Config.ARGB_8888).also {
                vue.draw(android.graphics.Canvas(it).apply { scale(0.5f, 0.5f); translate(-vue.scrollX.toFloat(), -vue.scrollY.toFloat()) }) }
        } catch (e: Exception) { Journal.ignoree("PageNavigateur.image", e); null }
    }

    /** Deux pertes en moins de 10 s : la page est trop lourde pour ce téléphone. */
    internal class Rechutes { private var derniere: Long? = null
        fun encore(t: Long): Boolean = (derniere?.let { t - it < 10_000 } == true).also { derniere = t } }

    fun detacher() { (vue.parent as? ViewGroup)?.removeView(vue) }

    fun fermer() {
        hote = null; detacher()
        try { cookies().flush() } catch (e: Exception) { Journal.ignoree("PageNavigateur.fermer", e) }
        moteur = null; vivantes.remove(this); vue.destroy(); morte = true
    }
}
