package com.backpackoder.pocketgeist.ui

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.webkit.ProfileStore
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances

/**
 * Le navigateur intégré de Pocketgeist (16/12/2026) : une séance (son profil à elle : cookies, connexions aux sites),
 * une barre en haut (retour, adresse), la page, et en bas les boutons, avec leur nom (Sessions, Recharger, Options).
 * L'IA le pilote comme n'importe quelle appli, avec les mêmes protections ; c'est le seul écran de Pocketgeist qu'elle a le droit de lire (Pilotage.ecranDePocketgeist).
 * Les fichiers téléchargés vont dans Téléchargements ; un site qui demande un fichier ouvre le sélecteur d'Android.
 */
class NavigateurActivity : AppCompatActivity() {
    companion object {
        const val EXTRA_SEANCE = "seance"
        const val EXTRA_ADRESSE = "adresse"
        /** L'écran du navigateur est au premier plan (l'IA peut le lire et y agir ; les autres écrans de Pocketgeist, non). */
        @Volatile var auPremierPlan = false
            private set
        /** Le navigateur gère-t-il un profil par séance (WebView récente) ? Sinon toutes les séances partagent le même. */
        fun profilsSepares() = WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)
    }

    private lateinit var page: WebView
    private lateinit var adresse: EditText
    private lateinit var progression: ProgressBar
    private lateinit var seance: String
    private var choixFichier: ValueCallback<Array<Uri>>? = null
    private fun couleur(id: Int) = ContextCompat.getColor(this, id)
    /** Les cookies de cette séance (son profil), ou ceux du navigateur intégré s'il n'a qu'un profil. */
    private fun cookies(): CookieManager = (if (profilsSepares()) try {
        ProfileStore.getInstance().getProfile(NavigateurSeances.profil(seance))?.cookieManager
    } catch (_: Exception) { null } else null) ?: CookieManager.getInstance()
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NavigateurSeances.finirEffacements(this)
        seance = intent.getStringExtra(EXTRA_SEANCE) ?: NavigateurSeances.toutes(this).firstOrNull()?.id
            ?: NavigateurSeances.creer(this, getString(R.string.pg_nav_seance)).id
        val s = NavigateurSeances.une(this, seance) ?: NavigateurSeances.creer(this, getString(R.string.pg_nav_seance)).also { seance = it.id }

        val racine = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(couleur(R.color.pg_fond)) }
        // la barre : ← (page d'avant, sinon les sessions) et l'adresse
        val barre = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(couleur(R.color.pg_carte)); setPadding(dp(6), dp(6), dp(6), dp(6))
        }
        fun bouton(image: Int, description: Int, action: () -> Unit) = android.widget.ImageView(this).apply {
            setImageResource(image); imageTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); setPadding(dp(11), dp(11), dp(11), dp(11))
            contentDescription = getString(description); isClickable = true; isFocusable = true
            val fond = android.util.TypedValue(); theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId); setOnClickListener { action() }
        }
        barre.addView(bouton(R.drawable.ic_t_retour, R.string.pg_nav_retour) { retour() }, LinearLayout.LayoutParams(dp(44), dp(44)))
        adresse = EditText(this).apply {
            isSingleLine = true; textSize = 15f; setTextColor(couleur(R.color.pg_texte)); setHintTextColor(couleur(R.color.pg_texte_doux))
            hint = getString(R.string.pg_nav_adresse); imeOptions = EditorInfo.IME_ACTION_GO
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI
            background = GradientDrawable().apply { cornerRadius = dp(20).toFloat(); setColor(couleur(R.color.pg_carte2)) }
            setPadding(dp(14), dp(8), dp(14), dp(8)); setSelectAllOnFocus(true)
            setOnEditorActionListener { _, a, ev ->
                if (a == EditorInfo.IME_ACTION_GO || ev?.keyCode == KeyEvent.KEYCODE_ENTER) { aller(text.toString()); true } else false
            }
        }
        barre.addView(adresse, LinearLayout.LayoutParams(0, dp(40), 1f).apply { marginStart = dp(4); marginEnd = dp(4) })
        racine.addView(barre)
        progression = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100; progressTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); visibility = View.GONE
        }
        val cadre = FrameLayout(this)
        page = WebView(this)
        // un profil par séance : ses cookies et ses connexions ne se mélangent pas aux autres séances
        if (profilsSepares()) try {
            ProfileStore.getInstance().getOrCreateProfile(NavigateurSeances.profil(seance))
            WebViewCompat.setProfile(page, NavigateurSeances.profil(seance))
        } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("NavigateurActivity.bouton", e) }
        page.settings.apply {
            javaScriptEnabled = true; domStorageEnabled = true; databaseEnabled = true
            loadWithOverviewMode = true; useWideViewPort = true; builtInZoomControls = true; displayZoomControls = false
            setSupportMultipleWindows(false); mediaPlaybackRequiresUserGesture = true
        }
        page.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                val u = r.url
                // http(s) reste ici ; les autres liens (mailto:, tel:, intent:, applis) s'ouvrent dans l'appli prévue
                if (u.scheme == "http" || u.scheme == "https") return false
                if (u.scheme.equals("pocketgeist", true)) return true // une page ne déclenche jamais Pocketgeist lui-même
                try { startActivity(Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("NavigateurActivity.shouldOverrideUrlLoading", e) }
                return true
            }
            override fun onPageStarted(v: WebView, url: String, favicon: Bitmap?) { if (!adresse.hasFocus()) adresse.setText(url) }
            override fun onPageFinished(v: WebView, url: String) {
                if (!adresse.hasFocus()) adresse.setText(url)
                NavigateurSeances.noterPage(this@NavigateurActivity, seance, url, v.title.orEmpty())
                cookies().flush()
            }
        }
        page.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(v: WebView, p: Int) {
                progression.progress = p; progression.visibility = if (p in 1..99) View.VISIBLE else View.GONE
            }
            override fun onShowFileChooser(v: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
                choixFichier?.onReceiveValue(null); choixFichier = cb
                return try { startActivityForResult(p.createIntent(), 4710); true } catch (_: Exception) { choixFichier = null; false }
            }
        }
        page.setDownloadListener { url, agent, disposition, type, _ ->
            try {
                val nom = URLUtil.guessFileName(url, disposition, type)
                val dm = getSystemService(DownloadManager::class.java)
                dm.enqueue(DownloadManager.Request(Uri.parse(url)).setMimeType(type).addRequestHeader("User-Agent", agent)
                    .addRequestHeader("Cookie", cookies().getCookie(url) ?: "")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, nom))
                android.widget.Toast.makeText(this, getString(R.string.pg_nav_telechargement, nom), android.widget.Toast.LENGTH_SHORT).show()
            } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("NavigateurActivity.onShowFileChooser", e) }
        }
        cadre.addView(page, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        cadre.addView(progression, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, dp(3), Gravity.TOP))
        racine.addView(cadre, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        val bas = barreDuBas()
        window.navigationBarColor = couleur(R.color.pg_carte)
        racine.addView(bas)
        setContentView(racine)
        // le clavier ouvert : sa place est prise sur la barre plutôt que sur la page (comme la barre d'onglets, MainActivity)
        racine.viewTreeObserver.addOnGlobalLayoutListener {
            val clavier = androidx.core.view.ViewCompat.getRootWindowInsets(racine)?.isVisible(androidx.core.view.WindowInsetsCompat.Type.ime()) == true
            val v = if (clavier) View.GONE else View.VISIBLE
            if (bas.visibility != v) bas.visibility = v
        }
        title = s.nom
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) { override fun handleOnBackPressed() = retour() })
        if (savedInstanceState != null) page.restoreState(savedInstanceState)
        else page.loadUrl(intent.getStringExtra(EXTRA_ADRESSE)?.takeIf { it.isNotBlank() } ?: s.adresse.ifBlank { NavigateurSeances.moteur(this).accueil })
    }

    /** Ce qui est tapé dans la barre : une adresse (avec ou sans https://) ou une recherche. */
    private fun aller(texte: String) {
        val t = texte.trim()
        if (t.isEmpty()) return
        val url = when {
            URLUtil.isNetworkUrl(t) -> t
            !t.contains(' ') && t.contains('.') -> "https://$t"
            else -> NavigateurSeances.moteur(this).recherche + Uri.encode(t)
        }
        page.loadUrl(url)
        adresse.clearFocus(); page.requestFocus()
        getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(adresse.windowToken, 0)
    }

    /** En bas, comme dans la session d'un cloud : « Sessions » à gauche, chaque bouton avec son nom. */
    private fun barreDuBas() = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; setBackgroundColor(couleur(R.color.pg_carte)); setPadding(dp(8), dp(6), dp(8), dp(6))
        fun bouton(image: Int, nom: Int, fort: Boolean, action: () -> Unit) {
            val teinte = couleur(if (fort) R.color.pg_accent else R.color.pg_texte_doux)
            val b = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; isClickable = true; isFocusable = true; contentDescription = getString(nom)
                val fond = GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(if (fort) androidx.core.graphics.ColorUtils.setAlphaComponent(teinte, 34) else android.graphics.Color.TRANSPARENT) }
                val masque = GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(android.graphics.Color.WHITE) }
                background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(androidx.core.graphics.ColorUtils.setAlphaComponent(teinte, 60)), fond, masque)
                setOnClickListener { action() }
            }
            b.addView(android.widget.ImageView(context).apply { setImageResource(image); imageTintList = ColorStateList.valueOf(teinte) }, LinearLayout.LayoutParams(dp(23), dp(23)))
            b.addView(android.widget.TextView(context).apply {
                setText(nom); textSize = 12f; gravity = Gravity.CENTER; setTextColor(teinte); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END; setPadding(0, dp(3), 0, 0)
                if (fort) setTypeface(typeface, android.graphics.Typeface.BOLD); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO })
            addView(b, LinearLayout.LayoutParams(0, dp(56), 1f).apply { if (childCount > 0) leftMargin = dp(4) })
        }
        bouton(R.drawable.ic_t_sessions, R.string.pg_nav_sessions, true) { sessions() }
        bouton(R.drawable.ic_t_actualiser, R.string.pg_nav_recharger, false) { page.reload() }
        bouton(R.drawable.ic_t_points, R.string.pg_nav_options, false) { options() }
    }

    /** La page des sessions : celle d'où l'on vient, ou une neuve (le navigateur ouvert par l'IA). */
    private fun sessions() {
        startActivity(Intent(this, SessionsActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)); finish()
    }

    private fun options() {
        val x = NavigateurSeances.une(this, seance) ?: return
        val url = page.url.orEmpty()
        SessionsActivity.options(this, x, listOfNotNull(
            Feuille.Ligne(R.drawable.ic_t_copier, getString(R.string.pg_nav_copier)) {
                getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(android.content.ClipData.newPlainText("", url)) }.takeIf { URLUtil.isNetworkUrl(url) },
            Feuille.Ligne(R.drawable.ic_t_sortie, getString(R.string.pg_nav_ailleurs)) {
                try { startActivity(Intent.createChooser(Intent(Intent.ACTION_VIEW, Uri.parse(url)), null)) }
                catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("NavigateurActivity.options", e) } }.takeIf { URLUtil.isNetworkUrl(url) },
            Feuille.Ligne(R.drawable.ic_t_loupe, getString(R.string.pg_nav_moteur), NavigateurSeances.moteur(this).nom) {
                SessionsActivity.choisirMoteur(this) { if (NavigateurSeances.accueilDUnMoteur(page.url.orEmpty())) page.loadUrl(NavigateurSeances.moteur(this).accueil) } }),
            supprimee = { page.stopLoading(); sessions() }) { title = NavigateurSeances.une(this, seance)?.nom }
    }

    private fun retour() { if (page.canGoBack()) page.goBack() else finish() }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 4710) { choixFichier?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data)); choixFichier = null }
    }

    override fun onSaveInstanceState(outState: Bundle) { super.onSaveInstanceState(outState); page.saveState(outState) }
    override fun onResume() { super.onResume(); auPremierPlan = true; page.onResume() }
    override fun onPause() { auPremierPlan = false; page.onPause(); cookies().flush(); super.onPause() }
    override fun onDestroy() { (page.parent as? FrameLayout)?.removeView(page); page.destroy(); super.onDestroy() }
}
