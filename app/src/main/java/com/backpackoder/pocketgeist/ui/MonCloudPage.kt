package com.backpackoder.pocketgeist.ui

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.view.Gravity
import android.view.View
import android.webkit.CookieManager
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Distant
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.MonCloud

/**
 * L'onglet « Mon cloud » (01/12/2026) : pas de cloud relié → une explication et « Relier mon cloud » ; relié → la page
 * Mon cloud de son serveur, sur tout l'onglet (elle fait elle-même navigateur, téléphone, mains, écrans). La WebView
 * n'est créée qu'à la première visite de l'onglet ; la session de la page est ouverte avec le jeton avant de la charger.
 */
class MonCloudPage(private val a: Activity) {
    val vue = FrameLayout(a)
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)
    private val d = a.resources.displayMetrics.density
    private fun dp(v: Int) = (v * d).toInt()

    private val vide: View = construireVide()
    private val chargement: View
    private val erreur: LinearLayout
    private val erreurTitre: TextView
    private val erreurTexte: TextView
    private val erreurBoutons: LinearLayout
    private var page: WebView? = null
    private var adresseChargee = ""
    private var visible = false
    private var essai = 0 // chaque chargement a son numéro : une réponse en retard d'un essai d'avant est ignorée
    private var enChargement = false // l'état, pas la visibilité des caches (encore en fondu quand la page répond vite)

    init {
        vue.setBackgroundColor(couleur(R.color.pg_fond))
        vue.addView(vide, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        chargement = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setBackgroundColor(couleur(R.color.pg_fond)); visibility = View.GONE
            addView(ProgressBar(a).apply { indeterminateTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)) },
                LinearLayout.LayoutParams(dp(44), dp(44)))
            addView(TextView(a).apply {
                text = a.getString(R.string.pg_mc_chargement); textSize = 15f; gravity = Gravity.CENTER
                setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(14), 0, 0)
            })
        }
        vue.addView(chargement, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        erreur = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setBackgroundColor(couleur(R.color.pg_fond))
            setPadding(dp(28), dp(24), dp(28), dp(24)); visibility = View.GONE
        }
        erreur.addView(TextView(a).apply { text = "⚠"; textSize = 40f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_alerte)) })
        erreurTitre = TextView(a).apply {
            textSize = 20f; gravity = Gravity.CENTER; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
            setPadding(0, dp(10), 0, dp(6))
        }
        erreurTexte = TextView(a).apply { textSize = 15f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_texte_doux)); setLineSpacing(0f, 1.15f) }
        erreurBoutons = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        erreur.addView(erreurTitre); erreur.addView(erreurTexte)
        erreur.addView(erreurBoutons, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = dp(10) })
        vue.addView(erreur, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
    }

    /** Pas de cloud : le nuage, deux phrases, un bouton. */
    private fun construireVide(): View {
        val e = Ecran(a)
        e.colonne.gravity = Gravity.CENTER_VERTICAL
        e.colonne.setPadding(dp(24), dp(24), dp(24), dp(24))
        val rond = FrameLayout(a).apply {
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(couleur(R.color.pg_carte2)) }
            addView(ImageView(a).apply { setImageResource(R.drawable.ic_pg_nuage); imageTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)) },
                FrameLayout.LayoutParams(dp(48), dp(48), Gravity.CENTER))
        }
        e.colonne.addView(rond, LinearLayout.LayoutParams(dp(96), dp(96)).apply { gravity = Gravity.CENTER_HORIZONTAL; bottomMargin = dp(18) })
        e.colonne.addView(TextView(a).apply {
            text = a.getString(R.string.pg_mc_vide_titre); textSize = 22f; gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
        })
        e.colonne.addView(TextView(a).apply {
            text = a.getString(R.string.pg_mc_vide_texte); textSize = 15f; gravity = Gravity.CENTER; setLineSpacing(0f, 1.15f)
            setTextColor(couleur(R.color.pg_texte_doux)); setPadding(dp(4), dp(8), dp(4), dp(10))
        })
        e.bouton(e.colonne, "🔗  " + a.getString(R.string.pg_mc_relier), plein = true) { RelierCloud.ouvrir(a) { actualiser() } }
        return e.racine
    }

    private var ecranVoulu = "navigateur"

    /** L'écran à montrer (« navigateur » ou « telephone ») : la page déjà ouverte est rechargée s'il change. */
    fun demander(quoi: String?) {
        val q = quoi ?: return
        if (q != ecranVoulu && page != null) { ecranVoulu = q; if (MonCloud.relie(a)) charger() } else ecranVoulu = q
    }

    /** L'onglet devient visible. */
    fun montrer() { visible = true; actualiser(); page?.onResume() }

    /** L'onglet est quitté (ou l'appli passe derrière) : la page le sait (elle lâche la main au bout d'une minute). */
    fun cacher() { visible = false; page?.onPause(); CookieManager.getInstance().flush() }

    /** Retour d'Android : d'abord dans la page (ses feuilles s'y ferment, ses pages d'avant). */
    fun retour(): Boolean {
        val p = page ?: return false
        if (p.visibility == View.VISIBLE && p.canGoBack()) { p.goBack(); return true }
        return false
    }

    fun detruire() { page?.let { vue.removeView(it); it.destroy() }; page = null }

    /** Relié ou non, et l'adresse a-t-elle changé : l'onglet suit. */
    fun actualiser() {
        if (!MonCloud.relie(a)) {
            detruire(); adresseChargee = ""
            montrerSeul(vide); return
        }
        val adresse = MonCloud.adresse(a)
        if (page == null || adresse != adresseChargee) charger()
    }

    private fun montrerSeul(v: View) {
        for (x in listOf(vide, chargement, erreur)) if (x !== v && x.visibility == View.VISIBLE) {
            x.animate().cancel(); x.animate().alpha(0f).setDuration(160).withEndAction { x.visibility = View.GONE; x.alpha = 1f }.start()
        }
        if (v.visibility != View.VISIBLE) { v.alpha = 0f; v.visibility = View.VISIBLE; v.bringToFront(); v.animate().alpha(1f).setDuration(180).start() }
        else v.bringToFront()
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun creerPage(): WebView = WebView(a).apply {
        setBackgroundColor(couleur(R.color.pg_fond))
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.mediaPlaybackRequiresUserGesture = false // l'écran du navigateur et du téléphone est une vidéo
        CookieManager.getInstance().setAcceptCookie(true)
        webViewClient = object : WebViewClient() {
            // les liens vers un autre site s'ouvrent dans le navigateur du téléphone ; la page reste ici
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                val ici = Uri.parse(adresseChargee)
                if (r.url.scheme == ici.scheme && r.url.host == ici.host && r.url.port == ici.port) return false
                runCatching { a.startActivity(Intent(Intent.ACTION_VIEW, r.url)) }
                return true
            }
            override fun onPageFinished(v: WebView, url: String?) {
                if (enChargement) montrerPage()
            }
            override fun onReceivedError(v: WebView, r: WebResourceRequest, err: WebResourceError) {
                if (r.isForMainFrame) montrerErreur(MonCloud.Resultat.INJOIGNABLE)
            }
            override fun onReceivedHttpError(v: WebView, r: WebResourceRequest, rep: WebResourceResponse) {
                if (r.isForMainFrame && rep.statusCode >= 500) montrerErreur(MonCloud.Resultat.INJOIGNABLE)
            }
        }
    }

    private fun montrerPage() {
        val p = page ?: return
        enChargement = false
        p.visibility = View.VISIBLE
        for (x in listOf(vide, chargement, erreur)) if (x.visibility == View.VISIBLE)
            x.animate().alpha(0f).setDuration(200).withEndAction { x.visibility = View.GONE; x.alpha = 1f }.start()
    }

    /** Ouvre la session avec le jeton, puis charge la page (jamais sur le fil de l'écran). */
    fun charger() {
        val adresse = MonCloud.adresse(a)
        val n = ++essai
        if (page == null) {
            page = creerPage()
            vue.addView(page, 0, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        }
        page?.visibility = View.VISIBLE // sous le cache « Ouverture… » : la page se sait affichée dès le départ
        adresseChargee = adresse
        montrerSeul(chargement)
        enChargement = true
        // une page qui ne finit jamais de venir (relais coupé en route) : l'erreur, avec « Réessayer », au bout de 25 s
        vue.postDelayed({ if (n == essai && enChargement) montrerErreur(MonCloud.Resultat.INJOIGNABLE) }, 25_000)
        Thread {
            val r = MonCloud.ouvrirSession(a, adresse)
            a.runOnUiThread {
                if (n != essai || a.isDestroyed) return@runOnUiThread
                if (r == MonCloud.Resultat.OK) page?.loadUrl("$adresse/?vue=$ecranVoulu&theme=" + com.backpackoder.pocketgeist.pocketgeist.Apparence.choix(a)) else montrerErreur(r)
            }
        }.start()
    }

    private fun montrerErreur(r: MonCloud.Resultat) {
        enChargement = false
        page?.visibility = View.INVISIBLE
        val jeton = r == MonCloud.Resultat.JETON_REFUSE
        erreurTitre.text = a.getString(if (jeton) R.string.pg_mc_jeton_titre else R.string.pg_mc_erreur_titre)
        erreurTexte.text = a.getString(when (r) {
            MonCloud.Resultat.JETON_REFUSE -> R.string.pg_mc_jeton_refuse
            MonCloud.Resultat.PAS_MONCLOUD -> R.string.pg_mc_pas_moncloud
            else -> R.string.pg_mc_erreur_texte
        })
        erreurBoutons.removeAllViews()
        val e = Ecran(a)
        // jeton refusé : réessayer ne sert à rien, il faut se relier ; sinon, réessayer d'abord
        if (!jeton) e.bouton(erreurBoutons, "🔄  " + a.getString(R.string.pg_vue_reessayer), plein = true) { charger() }
        e.bouton(erreurBoutons, "🔗  " + a.getString(R.string.pg_mc_relier_encore), plein = jeton) { RelierCloud.ouvrir(a) { charger() } }
        montrerSeul(erreur)
    }
}

/**
 * La feuille « Relier mon cloud », la même partout (onglet Mon cloud, Réglages) : l'adresse de la page et le code de
 * l'installation ; « Autre façon » garde la saisie d'avant (adresse de Pocketgeist Distant et jeton) ; « Retirer ce cloud »
 * quand un cloud est relié.
 */
object RelierCloud {
    fun ouvrir(a: Activity, apres: () -> Unit) {
        val adresse = Feuille.champ(a, a.getString(R.string.pg_mc_adresse_indice), MonCloud.adresse(a),
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
        val code = Feuille.champ(a, a.getString(R.string.pg_mc_code_indice), "", android.text.InputType.TYPE_CLASS_NUMBER)
        code.filters = arrayOf(android.text.InputFilter.LengthFilter(7))
        val texteDepart = a.getString(R.string.pg_mc_feuille)
        lateinit var feuille: Feuille.Ouverte
        fun dire(id: Int) {
            feuille.texte.text = a.getString(id)
            feuille.texte.setTextColor(ContextCompat.getColor(a, R.color.pg_erreur))
        }
        val relier = Feuille.Action("🔗", a.getString(R.string.pg_mc_relier_bouton), fermer = false) {
            val adr = MonCloud.normaliser(adresse.text.toString())
            val c = MonCloud.code(code.text.toString())
            when {
                !MonCloud.adresseAdmise(adr) -> dire(R.string.pg_cloud_adresse_invalide)
                c == null -> dire(R.string.pg_mc_code_format)
                else -> {
                    val b = feuille.boutons.first()
                    b.isEnabled = false; b.alpha = 0.6f; b.text = "⏳  " + a.getString(R.string.pg_mc_liaison)
                    feuille.texte.text = texteDepart; feuille.texte.setTextColor(ContextCompat.getColor(a, R.color.pg_texte_doux))
                    Thread {
                        val r = MonCloud.appairer(a, adr, c)
                        a.runOnUiThread {
                            if (a.isDestroyed) return@runOnUiThread
                            b.isEnabled = true; b.alpha = 1f; b.text = "🔗  " + a.getString(R.string.pg_mc_relier_bouton)
                            when (r) {
                                MonCloud.Resultat.OK -> {
                                    feuille.fermer()
                                    Toast.makeText(a, a.getString(R.string.pg_cloud_relie, MonCloud.nom(a).ifBlank { adr }), Toast.LENGTH_LONG).show()
                                    apres()
                                }
                                MonCloud.Resultat.CODE_FAUX -> dire(R.string.pg_mc_code_faux)
                                MonCloud.Resultat.CODE_PERIME -> dire(R.string.pg_mc_code_perime)
                                MonCloud.Resultat.TROP_D_ESSAIS -> dire(R.string.pg_mc_trop)
                                MonCloud.Resultat.INJOIGNABLE -> dire(R.string.pg_mc_injoignable)
                                else -> dire(R.string.pg_mc_pas_moncloud)
                            }
                        }
                    }.start()
                }
            }
        }
        val actions = mutableListOf(relier,
            Feuille.Action("⌨", a.getString(R.string.pg_mc_autre), Feuille.Genre.SECONDAIRE) { autreFacon(a, apres) })
        if (MonCloud.relie(a) || Distant.adresseReglee(a).isNotBlank())
            actions += Feuille.Action("🗑", a.getString(R.string.pg_cloud_oublier), Feuille.Genre.DANGER) { retirer(a, apres) }
        feuille = Feuille.ouvrir(a, a.getString(R.string.pg_mc_relier), texteDepart, Feuille.champs(a, adresse, code), actions)
    }

    /** La saisie d'avant : l'adresse de Pocketgeist Distant et le jeton (la page Mon cloud suit l'adresse qu'il annonce). */
    fun autreFacon(a: Activity, apres: () -> Unit) {
        val adresse = Feuille.champ(a, a.getString(R.string.pg_cloud_adresse_indice), Distant.adresseReglee(a),
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
        val jeton = Feuille.champ(a, a.getString(R.string.pg_cloud_jeton_indice), "",
            android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD)
        lateinit var feuille: Feuille.Ouverte
        // la feuille reste ouverte tant que la saisie est refusée : rien de ce qui a été tapé n'est perdu
        val enregistrer = Feuille.Action("💾", a.getString(R.string.pg_enregistrer), fermer = false) {
            val adr = MonCloud.normaliser(adresse.text.toString()); val j = jeton.text.toString().trim()
            if (!MonCloud.adresseAdmise(adr)) Toast.makeText(a, R.string.pg_cloud_adresse_invalide, Toast.LENGTH_LONG).show()
            else if (j.length < 16) Toast.makeText(a, R.string.pg_cloud_jeton_invalide, Toast.LENGTH_LONG).show()
            else { Distant.regler(a, adr, j); feuille.fermer(); apres() }
        }
        feuille = Feuille.ouvrir(a, a.getString(R.string.pg_mc_autre), a.getString(R.string.pg_cloud_feuille),
            Feuille.champs(a, adresse, jeton), listOf(enregistrer))
    }

    private fun retirer(a: Activity, apres: () -> Unit) {
        Feuille.ouvrir(a, a.getString(R.string.pg_mc_retirer_titre), a.getString(R.string.pg_mc_retirer_texte),
            actions = listOf(Feuille.Action("🗑", a.getString(R.string.pg_cloud_oublier), Feuille.Genre.DANGER) { MonCloud.oublier(a); apres() }))
    }
}
