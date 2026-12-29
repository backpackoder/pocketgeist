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
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Main

/**
 * Sous la page où une IA travaille : qui a la main, et le bouton pour la prendre ou la rendre (30/12/2026). Mêmes couleurs que
 * le halo : violet, l'IA travaille ; orange, c'est à moi. Aucune IA dans cette page : la barre n'existe pas.
 */
class BarreMain(c: Context, prendre: () -> Unit, rendre: () -> Unit) : LinearLayout(c) {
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
    private var couleur = VIOLET
    private var etat: Main? = null

    init {
        gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), dp(8), dp(10), dp(8)); setBackgroundColor(couleur); visibility = View.GONE
        image.imageTintList = ColorStateList.valueOf(-1)
        addView(image, LayoutParams(dp(24), dp(24)))
        addView(LinearLayout(c).apply { orientation = VERTICAL; setPadding(dp(12), 0, dp(10), 0); addView(titre); addView(detail) }, LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addView(bouton)
        bouton.setOnClickListener { if (etat == Main.IA) prendre() else rendre() }
    }

    fun montrer(m: Pilotage.MainPage?) {
        if (m?.etat != etat) {
            (parent as? ViewGroup)?.let { TransitionManager.beginDelayedTransition(it, AutoTransition().setDuration(180).excludeChildren(android.webkit.WebView::class.java, true)) }
            etat = m?.etat
            visibility = if (m == null) View.GONE else View.VISIBLE
            if (m != null) habiller(m.etat)
        }
        if (m == null) return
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
        detail.maxLines = if (m.etat == Main.IA) 1 else 3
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
        bouton.visibility = if (e == Main.ACCORD) View.GONE else View.VISIBLE   // l'accord se donne dans la bulle
    }

    private companion object { val VIOLET = 0xFF6A48E8.toInt(); val ORANGE = 0xFFB45309.toInt() }
}
