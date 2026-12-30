package com.backpackoder.pocketgeist.ui

import android.animation.ArgbEvaluator
import android.animation.ValueAnimator
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.text.TextUtils
import android.transition.AutoTransition
import android.transition.TransitionManager
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.MotionEvent
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.pocketgeist.Sons
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Main

/**
 * Sous la page où une IA travaille : qui a la main, et le bouton pour la prendre ou la rendre (30/12/2026). Mêmes couleurs que
 * le halo : violet, l'IA travaille ; orange, c'est à moi. Aucune IA dans cette page : la barre n'existe pas.
 *
 * Pour l'IA de la bulle, une deuxième rangée porte les boutons de la bulle, qui se cache pendant que je regarde la page : ce que
 * l'IA a fait (la liste se déplie ici, en direct), lui écrire, le son, arrêter ; ou, quand elle demande une autorisation, la réponse.
 */
class BarreMain(c: Context, private val prendre: () -> Unit, private val rendre: () -> Unit) : LinearLayout(c) {
    private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()
    private val image = ImageView(c)
    private val titre = TextView(c).apply { textSize = 15f; setTextColor(-1); setTypeface(typeface, android.graphics.Typeface.BOLD); maxLines = 1; ellipsize = TextUtils.TruncateAt.END }
    private val detail = TextView(c).apply { textSize = 13f; setTextColor(0xE6FFFFFF.toInt()); ellipsize = TextUtils.TruncateAt.END }
    private val icone = ImageView(c)
    private val nom = TextView(c).apply { textSize = 14f; setTypeface(typeface, android.graphics.Typeface.BOLD); maxLines = 1 }
    private val bouton = LinearLayout(c).apply {
        gravity = Gravity.CENTER; setPadding(dp(12), 0, dp(14), 0); minimumHeight = dp(44); isClickable = true; isFocusable = true
        background = RippleDrawable(ColorStateList.valueOf(0x33000000), GradientDrawable().apply { cornerRadius = dp(22).toFloat(); setColor(-1) }, null)
        addView(icone, LayoutParams(dp(20), dp(20)).apply { marginEnd = dp(6) }); addView(nom)
    }
    private val liste = LinearLayout(c).apply { orientation = VERTICAL; setPadding(dp(14), dp(10), dp(14), dp(10)) }
    /** Ce que l'IA a fait : au plus un tiers de l'écran, la page reste visible. */
    private val etapes = object : ScrollView(c) {
        override fun onMeasure(w: Int, h: Int) = super.onMeasure(w, MeasureSpec.makeMeasureSpec(if (couchee()) dp(80) else minOf(dp(220), resources.displayMetrics.heightPixels / 3), MeasureSpec.AT_MOST))
    }.apply { addView(liste); visibility = View.GONE; background = GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(0x40000000) } }
    private var etapesVues: List<String>? = null

    private inner class Outil(val image: Int, val nom: Int, rouge: Boolean = false, val agir: () -> Unit) {
        val fond = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(if (rouge) ROUGE else CLAIR) }
        val dessin = ImageView(context).apply { setImageResource(image); imageTintList = ColorStateList.valueOf(-1) }
        val texte = TextView(context).apply { setText(nom); textSize = 12f; setTextColor(-1); gravity = Gravity.CENTER; maxLines = 1; ellipsize = TextUtils.TruncateAt.END; importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO }
        val vue = LinearLayout(context).apply {
            orientation = VERTICAL; gravity = Gravity.CENTER; setPadding(dp(4), 0, dp(4), 0); isClickable = true; isFocusable = true; contentDescription = context.getString(nom)
            background = RippleDrawable(ColorStateList.valueOf(0x55FFFFFF), fond, null)
            addView(dessin, LayoutParams(dp(20), dp(20))); addView(texte)
            setOnClickListener { if (deMoi()) agir() }
        }
    }
    private val activite = Outil(R.drawable.ic_t_histo, R.string.pg_main_activite) { deplier(etapes.visibility != View.VISIBLE) }
    private val ecrire = Outil(R.drawable.ic_t_bulle, R.string.pg_main_ecrire) { Pilotage.ouvrirEchanges() }
    private val son = Outil(R.drawable.ic_pg_son, R.string.pg_main_son) { Sons.setActifs(context, !Sons.actifs(context)); Pilotage.sonsChanges(); majSon() }
    private val annuler = Outil(R.drawable.ic_pg_annuler, R.string.pg_annuler) { com.backpackoder.pocketgeist.pocketgeist.AgentIA.annuler(context) }
    private val arreter = Outil(R.drawable.ic_t_stop, R.string.pg_agent_arreter, rouge = true) { Pilotage.arreterTout("arret") }
    private val refuser = Outil(R.drawable.ic_t_fermer, R.string.pg_bulle_refuser, rouge = true) { Pilotage.droitSurPage(context, "non") }
    private val toujours = Outil(R.drawable.ic_pg_toujours, R.string.pg_bulle_toujours) { Pilotage.droitSurPage(context, "toujours") }
    private val autoriser = Outil(R.drawable.ic_t_valider, R.string.pg_bulle_autoriser) { Pilotage.droitSurPage(context, "seance") }.apply { fond.setColor(VERT) }
    private val rangee = LinearLayout(c).apply { visibility = View.GONE }
    private var poses: List<Outil> = emptyList()
    private val ligne = LinearLayout(c)
    /** Téléphone couché : peu de hauteur, les boutons passent sur la première ligne et la page garde sa place. */
    private fun couchee() = resources.configuration.screenHeightDp < 480
    private fun placerRangee() {
        (rangee.parent as? ViewGroup)?.removeView(rangee)
        if (couchee()) ligne.addView(rangee, 2, LayoutParams(0, dp(44), 1.6f).apply { rightMargin = dp(8) })
        else addView(rangee, LayoutParams(LayoutParams.MATCH_PARENT, dp(50)).apply { topMargin = dp(8) })
    }
    override fun onConfigurationChanged(n: android.content.res.Configuration?) { super.onConfigurationChanged(n); placerRangee() }

    private var couleur = VIOLET
    private var etat: Main? = null
    private var serree = false
    private var page: Pilotage.MainPage? = null
    private var appui = false       // un doigt est sur la barre (ou vient de la quitter)
    private var appuiIA = false     // et c'est celui de l'IA
    private val finAppui = Runnable { appui = false }

    init {
        orientation = VERTICAL; setPadding(dp(10), dp(8), dp(10), dp(8)); setBackgroundColor(couleur); visibility = View.GONE
        image.imageTintList = ColorStateList.valueOf(-1)
        addView(etapes, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) })
        addView(ligne.apply {
            gravity = Gravity.CENTER_VERTICAL; setPadding(dp(4), 0, 0, 0)
            addView(image, LayoutParams(dp(24), dp(24)))
            addView(LinearLayout(c).apply { orientation = VERTICAL; setPadding(dp(12), 0, dp(10), 0); addView(titre); addView(detail) }, LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(bouton)
        })
        placerRangee()
        bouton.setOnClickListener { if (deMoi()) { if (etat == Main.IA) prendre() else rendre() } }
    }

    /** L'IA qui se sert de l'écran voit cette barre : un appui simulé juste après une de ses actions ne compte jamais (elle s'autoriserait elle-même). */
    private fun deMoi() = if (appui) !appuiIA else !Pilotage.gesteIARecent()
    /** Qui touche se décide quand le doigt se pose : un appui long de l'IA finit bien après son action. */
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> { removeCallbacks(finAppui); appui = true; appuiIA = ev.deviceId <= 0 && Pilotage.gesteIARecent() }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> postDelayed(finAppui, 300)
        }
        return super.dispatchTouchEvent(ev)
    }
    /** Ce toucher est pour la barre. */
    fun touchee(ev: MotionEvent): Boolean {
        if (visibility != View.VISIBLE) return false
        val p = IntArray(2); getLocationOnScreen(p)
        return ev.rawY >= p[1] && ev.rawY < p[1] + height
    }
    /** Le clavier est ouvert : une seule ligne, la page garde sa place. */
    fun serree(oui: Boolean) { if (serree != oui) { serree = oui; ranger() } }

    private fun animer() { (parent as? ViewGroup)?.let { TransitionManager.beginDelayedTransition(it, AutoTransition().setDuration(180).excludeChildren(android.webkit.WebView::class.java, true)) } }

    fun montrer(m: Pilotage.MainPage?) {
        page = m
        if (m?.etat != etat) {
            animer()
            etat = m?.etat
            visibility = if (m == null) View.GONE else View.VISIBLE
            if (m != null) habiller(m.etat) else { etapes.visibility = View.GONE; etapesVues = null }
        }
        if (m == null) return
        ranger()
        val t = when (m.etat) {
            Main.IA -> if (m.ia.isBlank()) context.getString(R.string.pg_main_ia) else context.getString(R.string.pg_main_ia_nom, m.ia)
            Main.MOI -> context.getString(R.string.pg_main_moi)
            Main.A_TOI -> context.getString(R.string.pg_main_a_toi)
            Main.QUESTION -> context.getString(R.string.pg_main_question)
            Main.ACCORD -> context.getString(R.string.pg_main_accord)
        }
        val d = if (m.etat == Main.MOI) context.getString(R.string.pg_main_moi_detail) else m.texte
        if (titre.text.toString() != t) titre.text = t
        if (detail.text.toString() != d) detail.text = d
        detail.visibility = if (d.isBlank()) View.GONE else View.VISIBLE
        detail.maxLines = when (m.etat) { Main.IA -> 2; Main.ACCORD -> 6; else -> 3 }
        majSon(); majEtapes()
    }

    /** Les boutons utiles en ce moment, tous de la même largeur, sans trou. */
    private fun ranger() {
        val m = page
        val l = when {
            m == null || !m.outils -> emptyList()
            m.etat == Main.ACCORD -> listOf(refuser, toujours, autoriser)
            serree -> emptyList()
            else -> listOfNotNull(activite, ecrire, son, annuler.takeIf { Pilotage.annulerPossible(context) }, arreter)
        }
        if (etapes.visibility == View.VISIBLE && activite !in l) { etapes.visibility = View.GONE; activite.fond.setColor(CLAIR) }
        if (l == poses) return
        poses = l; rangee.removeAllViews()
        l.forEachIndexed { i, o -> rangee.addView(o.vue, LayoutParams(0, LayoutParams.MATCH_PARENT, 1f).apply { if (i > 0) leftMargin = dp(6) }) }
        rangee.visibility = if (l.isEmpty()) View.GONE else View.VISIBLE
    }

    private fun majSon() {
        val actifs = Sons.actifs(context)
        son.dessin.setImageResource(if (actifs) R.drawable.ic_pg_son else R.drawable.ic_pg_son_coupe)
        son.vue.contentDescription = context.getString(if (actifs) R.string.pg_son_couper else R.string.pg_son_remettre)
    }

    private fun deplier(oui: Boolean) {
        animer(); etapesVues = null
        etapes.visibility = if (oui) View.VISIBLE else View.GONE
        activite.fond.setColor(if (oui) 0x80000000.toInt() else CLAIR)
        majEtapes()
    }
    /** La liste suit en direct ; elle ne redescend que si j'étais déjà en bas (remonter relire ne me ramène pas à la fin). */
    private fun majEtapes() {
        if (etapes.visibility != View.VISIBLE) return
        val l = Pilotage.etapesSeance()
        if (l == etapesVues) return
        val enBas = etapesVues == null || etapes.scrollY + etapes.height >= liste.height - dp(16)
        etapesVues = l; liste.removeAllViews()
        fun ligne(t: String, derniere: Boolean) = liste.addView(TextView(context).apply {
            text = t; textSize = 14f; setTextColor(if (derniere) -1 else 0xCCFFFFFF.toInt())
            if (derniere) setTypeface(typeface, android.graphics.Typeface.BOLD)
            if (liste.childCount > 0) setPadding(0, dp(6), 0, 0)
        })
        if (l.isEmpty()) ligne(context.getString(R.string.pg_silence_reflechit, page?.ia?.ifBlank { null } ?: context.getString(R.string.pg_ia_defini)), true)
        else l.forEachIndexed { i, t -> ligne(t, i == l.lastIndex) }
        if (enBas) etapes.post { etapes.scrollTo(0, liste.height) }
    }

    private fun habiller(e: Main) {
        val vers = if (e == Main.IA) VIOLET else ORANGE
        ValueAnimator.ofObject(ArgbEvaluator(), couleur, vers).apply { duration = 180; addUpdateListener { setBackgroundColor(it.animatedValue as Int) }; start() }
        couleur = vers
        image.setImageResource(when (e) { Main.IA -> R.drawable.ic_t_ia; Main.QUESTION -> R.drawable.ic_t_aide; Main.ACCORD -> R.drawable.ic_t_bouclier; else -> R.drawable.ic_t_main })
        val (i, n) = when (e) {
            Main.IA -> R.drawable.ic_t_main to R.string.pg_main_prendre
            Main.A_TOI -> R.drawable.ic_t_valider to R.string.pg_bulle_fini
            Main.QUESTION -> R.drawable.ic_t_bulle to R.string.pg_bulle_repondre
            else -> R.drawable.ic_t_lecture to R.string.pg_main_rendre
        }
        icone.setImageResource(i); icone.imageTintList = ColorStateList.valueOf(vers); nom.setText(n); nom.setTextColor(vers); bouton.contentDescription = context.getString(n)
        bouton.visibility = if (e == Main.ACCORD) View.GONE else View.VISIBLE   // la réponse est dans la rangée du dessous
    }

    private companion object { val VIOLET = 0xFF6A48E8.toInt(); val ORANGE = 0xFFB45309.toInt()
        const val CLAIR = 0x33FFFFFF; val ROUGE = 0xFFC93338.toInt(); val VERT = 0xFF1F7A45.toInt() }
}
