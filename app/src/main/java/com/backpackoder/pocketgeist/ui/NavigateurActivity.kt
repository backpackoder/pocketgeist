package com.backpackoder.pocketgeist.ui

import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.NavigateurFond
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
import com.backpackoder.pocketgeist.pocketgeist.PageNavigateur

/**
 * Le navigateur intégré de Pocketgeist (16/12/2026) : une séance (son profil à elle : cookies, connexions aux sites),
 * une barre en haut (retour, adresse), la page, et en bas les boutons, avec leur nom (Sessions, Recharger, Options).
 * L'IA le pilote comme n'importe quelle appli, avec les mêmes protections ; c'est le seul écran de Pocketgeist qu'elle a le droit de lire (Pilotage.ecranDePocketgeist).
 * Les fichiers téléchargés vont dans Téléchargements ; un site qui demande un fichier ouvre le sélecteur d'Android.
 */
class NavigateurActivity : AppCompatActivity(), PageNavigateur.Hote {
    companion object {
        const val EXTRA_SEANCE = "seance"
        const val EXTRA_ADRESSE = "adresse"
        /** L'écran du navigateur est au premier plan (l'IA peut le lire et y agir ; les autres écrans de Pocketgeist, non). */
        @Volatile var auPremierPlan = false
            private set
        /** Le navigateur gère-t-il un profil par séance (WebView récente) ? Sinon toutes les séances partagent le même. */
        fun profilsSepares() = PageNavigateur.profilsSepares()
    }

    /** La page de cette séance : la sienne, ou celle où l'IA travaille en arrière-plan (NavigateurFond), reprise telle quelle. */
    private var porteuse: PageNavigateur? = null
    private val page: WebView get() = (porteuse ?: reprendre()).vue
    private lateinit var cadre: FrameLayout
    private lateinit var adresse: EditText
    private lateinit var progression: ProgressBar
    private lateinit var seance: String
    private var choixFichier: ValueCallback<Array<Uri>>? = null
    private fun couleur(id: Int) = ContextCompat.getColor(this, id)
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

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
        cadre = FrameLayout(this)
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
        val demandee = intent.getStringExtra(EXTRA_ADRESSE)?.takeIf { it.isNotBlank() && savedInstanceState == null }
        val enFond = NavigateurFond.page(seance)
        if (enFond != null) { montrer(enFond); demandee?.let { page.loadUrl(it) } }
        else {
            val p = PageNavigateur(this, seance); montrer(p)
            if (savedInstanceState == null || p.vue.restoreState(savedInstanceState) == null) p.vue.loadUrl(demandee ?: s.adresse.ifBlank { NavigateurSeances.moteur(this).accueil })
        }
    }

    private fun montrer(p: PageNavigateur) {
        if (porteuse === p && p.vue.parent === cadre) return
        porteuse?.let { if (it !== p) { it.hote = null; it.fermer() } }
        porteuse = p
        p.detacher(); p.contexte.baseContext = this; p.hote = this
        cadre.addView(p.vue, 0, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        p.vue.onResume()
        p.vue.url?.let { adresse(it) }
    }

    /** Plus de page (rendue à l'IA puis fermée, ou perdue faute de mémoire) : une neuve, au même endroit. */
    private fun reprendre(): PageNavigateur = NavigateurFond.page(seance)?.also { montrer(it) } ?: PageNavigateur(this, seance).also {
        montrer(it); it.vue.loadUrl(NavigateurSeances.une(this, seance)?.adresse?.ifBlank { null } ?: NavigateurSeances.moteur(this).accueil)
    }

    override fun adresse(url: String) { if (!adresse.hasFocus()) adresse.setText(url) }
    override fun progression(p: Int) { progression.progress = p; progression.visibility = if (p in 1..99) View.VISIBLE else View.GONE }
    override fun choisirFichier(cb: ValueCallback<Array<Uri>>, p: WebChromeClient.FileChooserParams): Boolean {
        choixFichier?.onReceiveValue(null); choixFichier = cb
        return try { startActivityForResult(p.createIntent(), 4710); true } catch (_: Exception) { choixFichier = null; false }
    }
    override fun perdue() { porteuse = null; if (auPremierPlan) reprendre() }

    /** La personne touche la page elle-même : l'IA qui y travaille attend. */
    override fun dispatchTouchEvent(ev: android.view.MotionEvent): Boolean { NavigateurFond.toucheePar(seance); return super.dispatchTouchEvent(ev) }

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

    override fun onSaveInstanceState(outState: Bundle) { super.onSaveInstanceState(outState); porteuse?.vue?.saveState(outState) }
    override fun onResume() {
        super.onResume(); auPremierPlan = true
        // l'IA y a travaillé pendant que cet écran était caché : c'est sa page qui revient, là où elle en est
        NavigateurFond.page(seance)?.let { montrer(it) }
        page.onResume()
    }
    override fun onPause() {
        auPremierPlan = false
        porteuse?.let { if (!NavigateurFond.tient(it)) it.vue.onPause(); it.cookies().flush()
            it.image()?.let { i -> NavigateurSeances.noterApercu(applicationContext, seance, i) } }
        super.onPause()
    }
    /** Je suis passé à une autre appli : la page où l'IA travaille retourne en arrière-plan, sans s'arrêter. */
    override fun onStop() {
        porteuse?.let { if (NavigateurFond.tient(it)) { porteuse = null; if (it.hote === this) { it.hote = null; NavigateurFond.rendre(it) } } } // (déjà reprise par un écran neuf : à lui)
        super.onStop()
    }
    override fun onDestroy() { porteuse?.let { if (it.hote === this) { it.hote = null; if (NavigateurFond.tient(it)) NavigateurFond.rendre(it) else it.fermer() } }; porteuse = null; super.onDestroy() }
}
