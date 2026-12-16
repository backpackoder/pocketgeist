package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.MonCloud
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
import com.backpackoder.pocketgeist.ui.settings.CarteCompte

/**
 * L'onglet « Appareils » (16/12/2026) : tout ce que l'IA (et la personne) peut utiliser, au même endroit.
 *  - Le navigateur de ce téléphone : ses séances (chacune ses connexions aux sites), en ouvrir une, en créer une vierge.
 *  - Mon cloud : le navigateur et le téléphone hébergés sur son serveur (la page Mon cloud s'ouvre dans l'onglet).
 *  - Mes autres appareils : ceux du compte Pocketgeist (téléphones, PC, cloud).
 */
class AppareilsPage(private val a: Activity) {
    val vue = FrameLayout(a)
    private val e = Ecran(a)
    private val nuage = MonCloudPage(a)
    private val listeSeances = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
    private val carteNuage: LinearLayout
    private val nuageContenu = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
    private var compte: CarteCompte? = null
    private var dansLeNuage = false
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)
    private fun dp(v: Int) = (v * a.resources.displayMetrics.density).toInt()

    init {
        vue.setBackgroundColor(couleur(R.color.pg_fond))
        e.entete(a.getString(R.string.pg_onglet_appareils), a.getString(R.string.pg_app_sous_titre))
        val nav = e.carte(a.getString(R.string.pg_app_nav_titre), a.getString(
            if (NavigateurActivity.profilsSepares()) R.string.pg_app_nav_detail else R.string.pg_app_nav_detail_commun))
        nav.addView(listeSeances)
        e.bouton(nav, "➕  " + a.getString(R.string.pg_app_nav_nouvelle)) {
            ouvrirSeance(NavigateurSeances.creer(a, a.getString(R.string.pg_nav_seance)).id)
        }
        carteNuage = e.carte(a.getString(R.string.pg_app_cloud_titre), a.getString(R.string.pg_app_cloud_detail))
        carteNuage.addView(nuageContenu)
        compte = CarteCompte(a, e)
        vue.addView(e.racine, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        vue.addView(nuage.vue.apply { visibility = View.GONE }, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
    }

    private fun ouvrirSeance(id: String) =
        a.startActivity(Intent(a, NavigateurActivity::class.java).putExtra(NavigateurActivity.EXTRA_SEANCE, id))

    /** Les séances, la dernière utilisée en premier : une ligne chacune (icône, nom, dernière page, « ⋯ »). */
    private fun dessinerSeances() {
        listeSeances.removeAllViews()
        val seances = NavigateurSeances.toutes(a)
        if (seances.isEmpty()) { e.note(listeSeances, a.getString(R.string.pg_app_nav_aucune)); return }
        for (s in seances) {
            val ligne = LinearLayout(a).apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, dp(8))
                isClickable = true; isFocusable = true
                val fond = android.util.TypedValue(); a.theme.resolveAttribute(android.R.attr.selectableItemBackground, fond, true)
                setBackgroundResource(fond.resourceId); setOnClickListener { ouvrirSeance(s.id) }
            }
            ligne.addView(TextView(a).apply { text = "🌐"; textSize = 20f }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(12) })
            val textes = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
            textes.addView(TextView(a).apply { text = s.nom; textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)); maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.END })
            textes.addView(TextView(a).apply {
                text = s.titre.ifBlank { android.net.Uri.parse(s.adresse).host ?: s.adresse }; textSize = 12.5f; maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.END; setTextColor(couleur(R.color.pg_texte_doux))
            })
            ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            ligne.addView(TextView(a).apply {
                text = "⋯"; textSize = 22f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_accent))
                contentDescription = a.getString(R.string.pg_app_nav_options, s.nom)
                background = android.graphics.drawable.GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(couleur(R.color.pg_carte2)) }
                setOnClickListener { optionsSeance(s) }
            }, LinearLayout.LayoutParams(dp(44), dp(40)))
            listeSeances.addView(ligne)
        }
    }

    private fun optionsSeance(s: NavigateurSeances.Seance) {
        Feuille.ouvrir(a, s.nom, null, actions = listOf(
            Feuille.Action("🌐", a.getString(R.string.pg_app_nav_ouvrir)) { ouvrirSeance(s.id) },
            Feuille.Action("✏️", a.getString(R.string.pg_app_nav_renommer), Feuille.Genre.SECONDAIRE) { renommer(s) },
            Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.SECONDAIRE) { confirmerSuppression(s) },
        ))
    }

    private fun renommer(s: NavigateurSeances.Seance) {
        val champ = Feuille.champ(a, a.getString(R.string.pg_app_nav_nom), s.nom)
        Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_renommer), null, vue = champ, actions = listOf(
            Feuille.Action("💾", a.getString(R.string.pg_app_nav_enregistrer)) {
                champ.text.toString().trim().takeIf { it.isNotEmpty() }?.let { NavigateurSeances.renommer(a, s.id, it) }; dessinerSeances()
            }))
        champ.requestFocus()
    }

    private fun confirmerSuppression(s: NavigateurSeances.Seance) {
        Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_supprimer_titre, s.nom), a.getString(R.string.pg_app_nav_supprimer_detail), actions = listOf(
            Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.DANGER) { NavigateurSeances.supprimer(a, s.id); dessinerSeances() }))
    }

    /** Mon cloud : relié → une ligne qui l'ouvre dans l'onglet ; sinon le bouton pour le relier. */
    private fun dessinerNuage() {
        nuageContenu.removeAllViews()
        if (MonCloud.relie(a)) {
            e.bouton(nuageContenu, "☁️  " + a.getString(R.string.pg_app_cloud_ouvrir, MonCloud.nom(a).ifBlank { MonCloud.adresse(a) }), plein = true) { versLeNuage(true) }
        } else {
            e.bouton(nuageContenu, "🔗  " + a.getString(R.string.pg_mc_relier)) { RelierCloud.ouvrir(a) { dessinerNuage() } }
        }
    }

    private fun versLeNuage(oui: Boolean) {
        dansLeNuage = oui
        val entre = if (oui) nuage.vue else e.racine
        val sort = if (oui) e.racine else nuage.vue
        if (oui) nuage.montrer() else nuage.cacher()
        entre.alpha = 0f; entre.visibility = View.VISIBLE
        entre.animate().alpha(1f).setDuration(180).start()
        sort.animate().alpha(0f).setDuration(140).withEndAction { sort.visibility = View.GONE; sort.alpha = 1f }.start()
    }

    /** L'onglet devient visible : la liste à jour (séances, cloud, appareils du compte). */
    fun montrer() {
        if (dansLeNuage) { nuage.montrer(); return }
        dessinerSeances(); dessinerNuage(); compte?.afficher()
    }

    fun cacher() = nuage.cacher()

    /** Retour d'Android : dans la page Mon cloud d'abord, puis de Mon cloud à la liste. */
    fun retour(): Boolean {
        if (!dansLeNuage) return false
        if (!nuage.retour()) { versLeNuage(false); montrer() }
        return true
    }

    fun detruire() = nuage.detruire()

    /** Ouvrir Mon cloud directement (bouton de l'accueil). */
    fun ouvrirNuage() { if (MonCloud.relie(a)) versLeNuage(true) }
}
