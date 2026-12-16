package com.backpackoder.pocketgeist.pocketgeist

import android.app.Activity
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R

/**
 * La barre d'onglets du bas (01/12/2026) : Accueil, Mon cloud, Réglages. La même barre, construite ici, sur l'accueil
 * (MainActivity : Accueil et Mon cloud) et sur les Réglages (SettingsActivity, un écran à part, ouvert en fondu).
 * Retour : d'abord la feuille ouverte, puis la page, puis le premier onglet ; sur Accueil, l'appli passe derrière.
 */
object Onglets {
    const val ACCUEIL = 0
    const val MONCLOUD = 1
    const val REGLAGES = 2
    const val EXTRA = "pg_onglet"

    class Barre(val vue: View, private val montrer: (Int, Boolean) -> Unit) {
        var actif = -1
            private set
        /** Marque [onglet] comme choisi ; [anime] : la pastille apparaît en douceur. */
        fun choisir(onglet: Int, anime: Boolean = true) { if (onglet != actif) { actif = onglet; montrer(onglet, anime) } }
    }

    /** La barre ; [surChoix] reçoit l'onglet touché (même celui déjà choisi : à l'écran de décider). */
    fun barre(a: Activity, actif: Int, surChoix: (Int) -> Unit): Barre {
        val d = a.resources.displayMetrics.density
        fun dp(v: Int) = (v * d).toInt()
        fun couleur(id: Int) = ContextCompat.getColor(a, id)
        val ligne = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(couleur(R.color.pg_carte)); setPadding(dp(6), dp(6), dp(6), dp(8))
        }
        val elements = listOf(
            Triple(ACCUEIL, R.drawable.ic_pg_accueil, R.string.pg_onglet_accueil),
            Triple(MONCLOUD, R.drawable.ic_pg_appareils, R.string.pg_onglet_appareils), // « Appareils » : navigateur, Mon cloud, autres appareils (16/12/2026)
            Triple(REGLAGES, R.drawable.ic_pg_reglages, R.string.pg_reglages),
        )
        val pastilles = ArrayList<View>(); val icones = ArrayList<ImageView>(); val libelles = ArrayList<TextView>()
        for ((onglet, icone, texte) in elements) {
            val bouton = LinearLayout(a).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; minimumHeight = dp(56)
                setPadding(0, dp(2), 0, dp(2)); isClickable = true; isFocusable = true
                contentDescription = a.getString(texte)
                val fond = android.util.TypedValue()
                a.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
                setBackgroundResource(fond.resourceId)
                setOnClickListener { surChoix(onglet) }
            }
            // la pastille derrière l'icône de l'onglet choisi (comme les barres d'Android)
            val cadre = FrameLayout(a)
            val pastille = View(a).apply {
                background = GradientDrawable().apply { cornerRadius = dp(16).toFloat(); setColor(couleur(R.color.pg_carte2)) }
                alpha = 0f
            }
            cadre.addView(pastille, FrameLayout.LayoutParams(dp(60), dp(32), Gravity.CENTER))
            val image = ImageView(a).apply { setImageResource(icone); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }
            cadre.addView(image, FrameLayout.LayoutParams(dp(24), dp(24), Gravity.CENTER))
            bouton.addView(cadre, LinearLayout.LayoutParams(dp(64), dp(32)))
            val libelle = TextView(a).apply {
                text = a.getString(texte); textSize = 12.5f; gravity = Gravity.CENTER; maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.END; setPadding(dp(2), dp(4), dp(2), 0)
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }
            bouton.addView(libelle, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            ligne.addView(bouton, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            pastilles += pastille; icones += image; libelles += libelle
        }
        val barre = Barre(ligne) { choisi, anime ->
            elements.forEachIndexed { i, (onglet, _, _) ->
                val oui = onglet == choisi
                val c = couleur(if (oui) R.color.pg_accent else R.color.pg_texte_doux)
                icones[i].imageTintList = ColorStateList.valueOf(c)
                libelles[i].setTextColor(couleur(if (oui) R.color.pg_texte else R.color.pg_texte_doux))
                libelles[i].setTypeface(Typeface.DEFAULT, if (oui) Typeface.BOLD else Typeface.NORMAL)
                (libelles[i].parent as View).isSelected = oui
                val p = pastilles[i]
                p.animate().cancel()
                if (anime) {
                    if (oui) { p.scaleX = 0.6f; p.animate().alpha(1f).scaleX(1f).setDuration(180).start() }
                    else p.animate().alpha(0f).setDuration(140).start()
                } else { p.alpha = if (oui) 1f else 0f; p.scaleX = 1f }
            }
        }
        barre.choisir(actif, false)
        return barre
    }

    /** L'écran entier : [contenu] au-dessus, la barre (avec un trait fin) en bas ; la barre de gestes prend sa couleur. */
    fun habiller(a: Activity, contenu: View, barre: Barre): LinearLayout {
        val d = a.resources.displayMetrics.density
        a.window?.navigationBarColor = ContextCompat.getColor(a, R.color.pg_carte)
        return LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            addView(contenu, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
            addView(View(a).apply { setBackgroundColor(ContextCompat.getColor(a, R.color.pg_bord)) },
                LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, maxOf(1, (d * 1).toInt())))
            addView(barre.vue, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        }
    }

    /** Depuis un écran à part (Réglages) : revenir à l'accueil, sur [onglet], en fondu. */
    @Suppress("DEPRECATION")
    fun revenir(a: Activity, onglet: Int) {
        a.startActivity(Intent(a, com.backpackoder.pocketgeist.ui.MainActivity::class.java).putExtra(EXTRA, onglet)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        a.finish()
        a.overridePendingTransition(R.anim.pg_reste, R.anim.pg_fondu_sortie)
    }

    /** Ouvrir les Réglages (l'onglet est un écran à part), en fondu. */
    @Suppress("DEPRECATION")
    fun ouvrirReglages(a: Activity) {
        a.startActivity(Intent(a, com.backpackoder.pocketgeist.ui.settings.SettingsActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        a.overridePendingTransition(R.anim.pg_fondu_entree, R.anim.pg_reste)
    }
}
