package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Bundle
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.graphics.ColorUtils
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.NavigateurFond
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.pocketgeist.Travaux

/**
 * Les sessions du navigateur de ce téléphone (27/12/2026) : la page qui s'ouvre d'abord, avant le navigateur, avec la même
 * allure que celle d'un cloud (moncloud/page.html, « page-sessions »). Toucher une session l'ouvre ; « ⋯ » : la renommer,
 * la supprimer. Le bouton « Sessions » du navigateur, en bas à gauche, y ramène.
 */
class SessionsActivity : AppCompatActivity() {
    private lateinit var e: Ecran

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NavigateurSeances.finirEffacements(this)
        e = Ecran(this)
        setContentView(e.racine)
        title = getString(R.string.pg_app_navigateur)
        e.entete(getString(R.string.pg_app_navigateur), Connecteur.nomDeCetAppareil(this)) { finish() }
    }

    override fun onResume() { super.onResume(); dessiner(); e.racine.post(suivre) }
    override fun onPause() { e.racine.removeCallbacks(suivre); super.onPause() }
    // le téléphone tourne : le nombre de cartes par rangée suit la nouvelle largeur
    override fun onConfigurationChanged(c: android.content.res.Configuration) { super.onConfigurationChanged(c); dessiner() }

    /** Les images qui changent pendant qu'on regarde : celle d'où l'on vient (elle finit de s'enregistrer), celle où l'IA travaille. */
    private val images = mutableMapOf<String, ImageView>()
    private val dates = mutableMapOf<String, Long>()
    private val suivre: Runnable = object : Runnable { override fun run() {
        NavigateurFond.noterApercu(this@SessionsActivity)
        for ((id, v) in images) poserImage(id, v)
        for ((id, v) in reperes) repere(id, v)
        e.racine.postDelayed(this, 1000)
    } }

    /** Sur la session où une IA travaille : qui a la main, aux couleurs de la barre sous la page. */
    private val reperes = mutableMapOf<String, TextView>()
    private fun repere(id: String, v: TextView) {
        val m = Pilotage.mainSurPage(id)
        if (m == null) { v.visibility = View.GONE; return }
        val ia = m.etat == Travaux.Main.IA
        val t = when (m.etat) {
            Travaux.Main.IA -> if (m.ia.isBlank()) getString(R.string.pg_main_ia) else getString(R.string.pg_main_ia_nom, m.ia)
            Travaux.Main.MOI -> getString(R.string.pg_main_moi); Travaux.Main.A_TOI -> getString(R.string.pg_main_a_toi)
            Travaux.Main.QUESTION -> getString(R.string.pg_main_question); Travaux.Main.ACCORD -> getString(R.string.pg_main_accord)
        }
        if (v.text.toString() != t) v.text = t
        v.backgroundTintList = ColorStateList.valueOf((if (ia) 0xFF6A48E8 else 0xFFB45309).toInt())
        if (v.visibility != View.VISIBLE) { v.alpha = 0f; v.visibility = View.VISIBLE; v.animate().alpha(1f).setDuration(180).start() }
    }

    private fun poserImage(id: String, v: ImageView) {
        val f = NavigateurSeances.apercu(this, id); val d = f.lastModified()
        if (d == 0L || d == dates[id]) return
        val b = BitmapFactory.decodeFile(f.path) ?: return
        val premiere = v.drawable == null
        dates[id] = d; v.setImageBitmap(b); cadrer(v)
        if (premiere) { v.alpha = 0f; v.animate().alpha(1f).setDuration(180).start() }
    }

    /** L'image prend toute la largeur ; ce qui dépasse en bas est coupé (le haut d'une page est ce qui la fait reconnaître). */
    private fun cadrer(v: ImageView) {
        val b = v.drawable ?: return
        if (v.width > 0) v.imageMatrix = Matrix().apply { val k = maxOf(v.width / b.intrinsicWidth.toFloat(), v.height / b.intrinsicHeight.toFloat()); setScale(k, k) }
    }

    private fun dessiner() {
        while (e.colonne.childCount > 1) e.colonne.removeViewAt(e.colonne.childCount - 1)
        images.clear(); dates.clear(); reperes.clear()
        val toutes = NavigateurSeances.toutes(this)
        val parLigne = (resources.configuration.screenWidthDp / 200).coerceIn(2, 5)
        val cartes = toutes.map { carte(it) }.toMutableList()
        // « Nouvelle session » finit la dernière rangée ; pleine largeur quand il n'y reste pas de place
        val aCote = cartes.size % parLigne != 0
        if (aCote) cartes += nouvelle()
        for (rang in cartes.chunked(parLigne)) {
            val l = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            for (k in 0 until parLigne) l.addView(rang.getOrNull(k) ?: View(this), LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f).apply { if (k > 0) leftMargin = e.dp(12) })
            e.colonne.addView(l, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, e.dp(256)).apply { bottomMargin = e.dp(12) })
        }
        if (!aCote) e.ligneMenu(e.menu(), R.drawable.ic_t_plus, getString(R.string.pg_app_nav_nouvelle), fleche = false) { creer() }
        e.ligneMenu(e.menu(), R.drawable.ic_t_loupe, getString(R.string.pg_nav_moteur), NavigateurSeances.moteur(this).nom) { choisirMoteur(this) { dessiner() } }
        if (!NavigateurActivity.profilsSepares()) e.explication(e.colonne, getString(R.string.pg_app_nav_detail_commun))
    }

    private fun couleur(id: Int) = ContextCompat.getColor(this, id)
    private fun fond(c: Int) = GradientDrawable().apply { cornerRadius = e.dp(20).toFloat(); setColor(couleur(c)) }
    private fun tuile(description: String, action: () -> Unit) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; clipToOutline = true; background = fond(R.color.pg_carte)
        val bord = GradientDrawable().apply { cornerRadius = e.dp(20).toFloat(); setColor(Color.TRANSPARENT); setStroke(e.dp(1), couleur(R.color.pg_bord)) }
        foreground = RippleDrawable(ColorStateList.valueOf(ColorUtils.setAlphaComponent(couleur(R.color.pg_accent), 50)), bord, fond(R.color.pg_carte))
        isClickable = true; isFocusable = true; contentDescription = description; setOnClickListener { action() }
    }

    /** Une session : son nom et « ⋯ », l'image de sa page, et le titre de la page. */
    private fun carte(x: NavigateurSeances.Seance): View {
        val titre = if (NavigateurSeances.accueilDUnMoteur(x.adresse)) NavigateurSeances.MOTEURS.firstOrNull { Uri.parse(it.accueil).host == Uri.parse(x.adresse).host }?.nom.orEmpty()
            else x.titre.ifBlank { Uri.parse(x.adresse).host ?: x.adresse }
        val t = tuile(listOf(x.nom, titre).filter { it.isNotBlank() }.joinToString(", ")) { ouvrir(x.id) }
        val tete = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(e.dp(14), 0, 0, 0) }
        tete.addView(TextView(this).apply { text = x.nom; textSize = 15f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte)); maxLines = 1; ellipsize = TextUtils.TruncateAt.END },
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        tete.addView(e.icone(R.drawable.ic_t_points, couleur(R.color.pg_texte_doux)).apply {
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES; contentDescription = getString(R.string.pg_app_nav_options, x.nom); setPadding(e.dp(11), e.dp(11), e.dp(11), e.dp(11))
            val f = TypedValue(); theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, f, true); setBackgroundResource(f.resourceId)
            isClickable = true; isFocusable = true; setOnClickListener { options(this@SessionsActivity, x) { dessiner() } }
        }, LinearLayout.LayoutParams(e.dp(46), e.dp(46)))
        t.addView(tete)
        // la page jamais ouverte depuis cette version n'a pas encore d'image : le globe, sur le fond
        val cadre = FrameLayout(this).apply { setBackgroundColor(couleur(R.color.pg_carte2)) }
        cadre.addView(e.icone(R.drawable.ic_t_globe, couleur(R.color.pg_texte_doux)).apply { alpha = 0.45f }, FrameLayout.LayoutParams(e.dp(40), e.dp(40), Gravity.CENTER))
        val v = ImageView(this).apply { scaleType = ImageView.ScaleType.MATRIX; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> cadrer(this) } }
        cadre.addView(v, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        val r = TextView(this).apply { textSize = 12.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(Color.WHITE); maxLines = 1; ellipsize = TextUtils.TruncateAt.END
            gravity = Gravity.CENTER; setPadding(e.dp(10), e.dp(6), e.dp(10), e.dp(6)); setBackgroundColor(Color.WHITE); visibility = View.GONE }
        cadre.addView(r, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM))
        reperes[x.id] = r; repere(x.id, r)
        fun trait() = t.addView(View(this).apply { setBackgroundColor(couleur(R.color.pg_bord)) }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, e.dp(1)))
        trait()   // une page blanche se confondrait avec la carte
        t.addView(cadre, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        trait()
        t.addView(TextView(this).apply { text = titre; textSize = 13f; setTextColor(couleur(R.color.pg_texte_doux)); maxLines = 1; ellipsize = TextUtils.TruncateAt.END; setPadding(e.dp(14), e.dp(9), e.dp(12), e.dp(11)) })
        images[x.id] = v; poserImage(x.id, v)
        return t
    }

    private fun nouvelle() = tuile(getString(R.string.pg_app_nav_nouvelle)) { creer() }.apply {
        gravity = Gravity.CENTER
        addView(e.icone(R.drawable.ic_t_plus, couleur(R.color.pg_accent)), LinearLayout.LayoutParams(e.dp(34), e.dp(34)))
        addView(TextView(context).apply { setText(R.string.pg_app_nav_nouvelle); textSize = 15f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_texte)); setPadding(e.dp(8), e.dp(10), e.dp(8), 0) })
    }

    private fun creer() = ouvrir(NavigateurSeances.creer(this, getString(R.string.pg_nav_seance)).id)

    private fun ouvrir(id: String) = startActivity(Intent(this, NavigateurActivity::class.java).putExtra(NavigateurActivity.EXTRA_SEANCE, id))

    companion object {
        /** Les options d'une session, les mêmes depuis la liste et depuis le navigateur ([enPlus] : celles de la page ouverte). */
        fun options(a: Activity, x: NavigateurSeances.Seance, enPlus: List<Feuille.Ligne> = emptyList(), supprimee: (() -> Unit)? = null, apres: () -> Unit) =
            Feuille.menu(a, x.nom, enPlus + listOf(
                Feuille.Ligne(R.drawable.ic_t_crayon, a.getString(R.string.pg_app_nav_renommer)) { renommer(a, x, apres) },
                Feuille.Ligne(R.drawable.ic_t_corbeille, a.getString(R.string.pg_app_nav_supprimer)) { supprimer(a, x, supprimee ?: apres) }))

        private fun renommer(a: Activity, x: NavigateurSeances.Seance, apres: () -> Unit) {
            val champ = Feuille.champ(a, a.getString(R.string.pg_app_nav_nom), x.nom)
            Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_renommer), null, vue = champ, actions = listOf(Feuille.Action("💾", a.getString(R.string.pg_app_nav_enregistrer)) {
                champ.text.toString().trim().takeIf { it.isNotEmpty() }?.let { NavigateurSeances.renommer(a, x.id, it) }; apres() }))
            champ.requestFocus()
        }

        private fun supprimer(a: Activity, x: NavigateurSeances.Seance, apres: () -> Unit) =
            Feuille.ouvrir(a, a.getString(R.string.pg_app_nav_supprimer_titre, x.nom), a.getString(R.string.pg_app_nav_supprimer_detail),
                actions = listOf(Feuille.Action("🗑", a.getString(R.string.pg_app_nav_supprimer), Feuille.Genre.DANGER) { NavigateurSeances.supprimer(a, x.id); apres() }))

        /** Le moteur de recherche : depuis les sessions, le navigateur ou les Réglages. */
        fun choisirMoteur(a: Activity, apres: () -> Unit) {
            val e = Ecran(a); val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
            lateinit var f: Feuille.Ouverte
            val m = e.menu(boite); val actuel = NavigateurSeances.moteur(a).id
            for (x in NavigateurSeances.MOTEURS) e.ligneMenu(m, if (x.id == actuel) R.drawable.ic_t_valider else R.drawable.ic_t_loupe, x.nom, fleche = false) {
                f.fermer(); if (x.id != actuel) { NavigateurSeances.choisirMoteur(a, x); apres() } }
            f = Feuille.ouvrir(a, a.getString(R.string.pg_nav_moteur), null, vue = Feuille.defilant(a, boite, 0.6), annuler = a.getString(R.string.pg_feuille_fermer))
        }
    }
}
