package com.backpackoder.pocketgeist.pocketgeist

import android.app.Activity
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.switchmaterial.SwitchMaterial
import com.backpackoder.pocketgeist.R

/** Pocketgeist : petits outils pour construire les écrans (cartes, menus, boutons), sans fichier de mise en page. */
class Ecran(private val activite: Activity) {
    private val densite = activite.resources.displayMetrics.density
    fun dp(v: Int) = (v * densite).toInt()
    private fun couleur(id: Int) = ContextCompat.getColor(activite, id)
    fun texteDe(id: Int, vararg args: Any) = activite.getString(id, *args)

    val colonne = LinearLayout(activite).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(18), dp(18), dp(18), dp(24))
    }
    val racine = ScrollView(activite).apply {
        setBackgroundColor(couleur(R.color.pg_fond))
        isFillViewport = true
        addView(colonne)
    }

    /** En-tête : le titre, rien d'autre (27/12/2026 : plus de logo ni de slogan) ; [retour] : la flèche des pages du dessous ;
     *  [sousTitre] : seulement un état utile. */
    fun entete(titre: String, sousTitre: String? = null, retour: (() -> Unit)? = null) {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(2), 0, 0, dp(16))
        }
        if (retour != null) ligne.addView(boutonIcone(R.drawable.ic_t_retour, activite.getString(R.string.pg_retour)) { retour() },
            LinearLayout.LayoutParams(dp(42), dp(42)).apply { rightMargin = dp(12) })
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
        textes.addView(TextView(activite).apply {
            text = titre; textSize = if (retour != null) 23f else 28f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
        })
        if (sousTitre != null) textes.addView(TextView(activite).apply {
            text = sousTitre; textSize = 13.5f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(2), 0, 0)
        })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        colonne.addView(ligne)
    }

    /** Une icône au trait de l'appli (ic_t_…), à sa couleur. */
    fun icone(image: Int, teinte: Int) = ImageView(activite).apply {
        setImageResource(image); imageTintList = ColorStateList.valueOf(teinte); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    /** Un bouton carré arrondi avec une icône. */
    fun boutonIcone(image: Int, description: String, action: () -> Unit) = ImageView(activite).apply {
        setImageResource(image); imageTintList = ColorStateList.valueOf(couleur(R.color.pg_texte_doux)); contentDescription = description
        setPadding(dp(10), dp(10), dp(10), dp(10)); isClickable = true; isFocusable = true
        background = avecEffet(GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(couleur(R.color.pg_carte)); setStroke(dp(1), couleur(R.color.pg_bord)) })
        setOnClickListener { action() }
    }

    /** Le fond [d], qui réagit au toucher. */
    fun avecEffet(d: android.graphics.drawable.Drawable) =
        android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(couleur(R.color.pg_bord)), d, d)

    /** « ? » : l'explication s'ouvre dans une feuille, au lieu d'un texte toujours affiché. */
    fun boutonAide(titre: String, explication: String) = ImageView(activite).apply {
        setImageResource(R.drawable.ic_t_aide); imageTintList = ColorStateList.valueOf(couleur(R.color.pg_texte_doux))
        contentDescription = activite.getString(R.string.pg_aide) + " : " + titre; setPadding(dp(8), dp(8), dp(8), dp(8)); alpha = 0.75f
        val fond = android.util.TypedValue(); activite.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
        setBackgroundResource(fond.resourceId)
        setOnClickListener { Feuille.expliquer(activite, titre.trim(), explication) }
    }

    /** Une carte arrondie ; renvoie la colonne intérieure. */
    fun carte(titre: String? = null, detail: String? = null): LinearLayout {
        val c = MaterialCardView(activite).apply {
            radius = dp(20).toFloat(); cardElevation = 0f
            setCardBackgroundColor(couleur(R.color.pg_carte))
            strokeColor = couleur(R.color.pg_bord); strokeWidth = dp(1)
        }
        val interieur = LinearLayout(activite).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(18), dp(16), dp(18), dp(16))
        }
        if (titre != null) {
            val ligne = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            ligne.addView(TextView(activite).apply {
                text = titre; textSize = 17f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            if (detail != null) ligne.addView(boutonAide(titre, detail), LinearLayout.LayoutParams(dp(36), dp(36)))
            interieur.addView(ligne)
        } else if (detail != null) explication(interieur, detail)
        c.addView(interieur)
        colonne.addView(c, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(12)
        })
        return interieur
    }

    /** Le titre d'un groupe (« Cet appareil », « Autres appareils ») ; [detail] : son explication, derrière un « ? ». */
    fun section(titre: String, detail: String? = null) {
        val t = TextView(activite).apply { text = titre; textSize = 15f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte_doux)) }
        val l = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(4), dp(if (colonne.childCount > 1) 14 else 0), 0, dp(10)) }
        l.addView(t, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        if (detail != null) { l.addView(boutonAide(titre, detail), LinearLayout.LayoutParams(dp(38), dp(38))); l.setPadding(dp(4), if (l.paddingTop > 0) dp(6) else 0, dp(10), dp(2)) }
        colonne.addView(l)
    }

    /** Une IA au travail sur cet appareil : ce qu'elle fait, et y aller. */
    class TravailAppareil(val icone: Int, val titre: String, val detail: String, val attend: Boolean, val action: () -> Unit)
    class BoutonAppareil(val icone: Int, val texte: String, val action: () -> Unit)

    /** La carte de couleur d'un appareil : son icône, son nom, un état court, « ⋯ », et ses boutons sur toute la largeur. */
    fun carteAppareil(icone: Int, nom: String, etat: String?, haut: Int, bas: Int, boutons: List<BoutonAppareil>, options: (() -> Unit)?, travaux: List<TravailAppareil> = emptyList()): LinearLayout {
        val blanc = android.graphics.Color.WHITE
        val c = LinearLayout(activite).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(12), dp(16), dp(16))
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(haut, bas)).apply { cornerRadius = dp(24).toFloat() }
        }
        val tete = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(44) }
        tete.addView(icone(icone, blanc), LinearLayout.LayoutParams(dp(26), dp(26)).apply { rightMargin = dp(11) })
        tete.addView(TextView(activite).apply {
            text = nom; textSize = 19f; setTypeface(typeface, Typeface.BOLD); setTextColor(blanc); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
        }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        if (etat != null) tete.addView(TextView(activite).apply { text = etat; textSize = 13f; setTextColor(blanc); alpha = 0.9f; maxLines = 1; setPadding(dp(8), 0, dp(4), 0) })
        if (options != null) tete.addView(ImageView(activite).apply {
            setImageResource(R.drawable.ic_t_points); imageTintList = ColorStateList.valueOf(blanc); setPadding(dp(9), dp(9), dp(9), dp(9))
            contentDescription = activite.getString(R.string.pg_compte_options, nom)
            val fond = android.util.TypedValue(); activite.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId); setOnClickListener { options() }
        }, LinearLayout.LayoutParams(dp(42), dp(42)).apply { rightMargin = -dp(8) })
        c.addView(tete)
        for (t in travaux) {
            val encre = (if (t.attend) 0xFFB45309 else 0xFF4C2FC4).toInt()
            val l = LinearLayout(activite).apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(56); setPadding(dp(14), dp(8), dp(10), dp(8))
                isClickable = true; isFocusable = true; contentDescription = listOf(t.titre, t.detail, nom).filter { it.isNotBlank() }.joinToString(", ")
                val d = GradientDrawable().apply { cornerRadius = dp(16).toFloat(); setColor(0xF2FFFFFF.toInt()) }
                background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(0x33000000), d, d); setOnClickListener { t.action() }
            }
            l.addView(icone(t.icone, encre), LinearLayout.LayoutParams(dp(22), dp(22)))
            l.addView(LinearLayout(activite).apply {
                orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(8), 0)
                addView(TextView(activite).apply { text = t.titre; textSize = 14.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(encre); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
                if (t.detail.isNotBlank()) addView(TextView(activite).apply { text = t.detail; textSize = 13f; setTextColor(0xFF3B3552.toInt()); maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END })
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            l.addView(icone(R.drawable.ic_t_chevron, encre), LinearLayout.LayoutParams(dp(18), dp(18)))
            c.addView(l, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) })
        }
        for (rang in boutons.chunked(2)) {
            val ligne = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL }
            rang.forEachIndexed { i, b ->
                val v = LinearLayout(activite).apply {
                    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; isClickable = true; isFocusable = true; contentDescription = b.texte + ", " + nom
                    val d = GradientDrawable().apply { cornerRadius = dp(16).toFloat(); setColor(0x30FFFFFF) }
                    background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(0x55FFFFFF), d, d); setPadding(dp(8), 0, dp(8), 0)
                    setOnClickListener { b.action() }
                }
                v.addView(icone(b.icone, blanc), LinearLayout.LayoutParams(dp(22), dp(22)).apply { rightMargin = dp(9) })
                v.addView(TextView(activite).apply { text = b.texte; textSize = 15.5f; setTypeface(typeface, Typeface.BOLD); setTextColor(blanc); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
                ligne.addView(v, LinearLayout.LayoutParams(0, dp(52), 1f).apply { if (i > 0) leftMargin = dp(9) })
            }
            c.addView(ligne, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(9) })
        }
        colonne.addView(c, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(12) })
        return c
    }

    /** Un groupe de lignes qui mènent quelque part (la liste des Réglages, les façons de connecter son IA…). */
    fun menu(dans: LinearLayout = colonne): LinearLayout {
        // un simple fond arrondi : la carte de Material se grisait en entier dans une feuille (27/12/2026)
        val l = LinearLayout(activite).apply {
            orientation = LinearLayout.VERTICAL; clipToOutline = true
            background = GradientDrawable().apply { cornerRadius = dp(20).toFloat(); setColor(couleur(R.color.pg_carte)) }
            foreground = GradientDrawable().apply { cornerRadius = dp(20).toFloat(); setColor(android.graphics.Color.TRANSPARENT); setStroke(dp(1), couleur(R.color.pg_bord)) }
        }
        dans.addView(l, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(14) })
        return l
    }

    /** Une ligne de menu : icône, nom, valeur courte, et « › » (sauf [fleche] = false, un choix ; ou [fin] : une autre icône à droite, avec son action). */
    fun ligneMenu(dans: LinearLayout, icone: Int, nom: String, valeur: String? = null, sous: String? = null, fin: Triple<Int, String, () -> Unit>? = null,
                  fleche: Boolean = true, action: (() -> Unit)?): TextView {
        if (dans.childCount > 0) dans.addView(View(activite).apply { setBackgroundColor(couleur(R.color.pg_bord)); alpha = 0.6f },
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, maxOf(1, dp(1))).apply { leftMargin = dp(54) })
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(58); setPadding(dp(16), dp(8), dp(if (fin != null) 6 else 12), dp(8))
            if (action != null) {
                isClickable = true; isFocusable = true
                val fond = android.util.TypedValue(); activite.theme.resolveAttribute(android.R.attr.selectableItemBackground, fond, true)
                setBackgroundResource(fond.resourceId); defaultFocusHighlightEnabled = false; setOnClickListener { action() }
            }
        }
        ligne.addView(icone(icone, couleur(R.color.pg_accent)), LinearLayout.LayoutParams(dp(24), dp(24)).apply { rightMargin = dp(14) })
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
        textes.addView(TextView(activite).apply { text = nom; textSize = 16f; setTextColor(couleur(R.color.pg_texte)); maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END })
        if (!sous.isNullOrBlank()) textes.addView(TextView(activite).apply { text = sous; textSize = 13f; setTextColor(couleur(R.color.pg_texte_doux)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val v = TextView(activite).apply { text = valeur.orEmpty(); textSize = 14f; setTextColor(couleur(R.color.pg_texte_doux)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
            maxWidth = dp(150); setPadding(dp(8), 0, dp(6), 0) }
        ligne.addView(v)
        if (fin != null) ligne.addView(icone(fin.first, couleur(R.color.pg_texte_doux)).apply {
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES; contentDescription = fin.second; setPadding(dp(10), dp(10), dp(10), dp(10)); isClickable = true
            val fond = android.util.TypedValue(); activite.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId); setOnClickListener { fin.third() }
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        else if (action != null && fleche) ligne.addView(icone(R.drawable.ic_t_chevron, couleur(R.color.pg_texte_doux)).apply { alpha = 0.6f }, LinearLayout.LayoutParams(dp(18), dp(18)))
        dans.addView(ligne)
        return v
    }

    /** Une phrase dans une carte, alignée sur le bord. */
    fun explication(dans: LinearLayout, texte: String) = TextView(activite).apply {
        text = texte; textSize = 13.5f; setTextColor(couleur(R.color.pg_texte_doux)); setLineSpacing(0f, 1.1f); setPadding(0, dp(4), 0, dp(4))
        dans.addView(this)
    }

    fun note(dans: LinearLayout, texte: String) = TextView(activite).apply {
        text = texte; textSize = 12.5f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(2), 0, dp(4))
        dans.addView(this)
    }

    fun bouton(dans: LinearLayout, texte: String, plein: Boolean = false, action: () -> Unit) =
        MaterialButton(activite, null, if (plein) com.google.android.material.R.attr.materialButtonStyle
                                          else com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            isAllCaps = false; textSize = 15f; cornerRadius = dp(14); letterSpacing = 0f; insetTop = 0; insetBottom = 0
            // une seule ligne : le texte rétrécit un peu, puis se coupe par « … » ; jamais hors du bouton (27/11/2026)
            maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
            androidx.core.widget.TextViewCompat.setAutoSizeTextTypeUniformWithConfiguration(this, 11, 15, 1, android.util.TypedValue.COMPLEX_UNIT_SP)
            if (plein) {
                backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); setTextColor(couleur(R.color.pg_sur_bouton))
            } else {
                strokeColor = ColorStateList.valueOf(couleur(R.color.pg_bord)); setTextColor(couleur(R.color.pg_accent))
            }
            Icones.poser(this, texte)
            setOnClickListener { action() }
            dans.addView(this, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(46)).apply { topMargin = dp(10) })
        }

    fun interrupteur(dans: LinearLayout, libelle: String, detail: String? = null): SwitchMaterial {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(6), 0, dp(6)); minimumHeight = dp(52)
        }
        ligne.addView(TextView(activite).apply { text = libelle; textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)) },
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        if (detail != null) ligne.addView(boutonAide(libelle, detail), LinearLayout.LayoutParams(dp(36), dp(36)).apply { leftMargin = dp(4); rightMargin = dp(6) })
        val sw = SwitchMaterial(activite).apply {
            thumbTintList = ColorStateList(arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()),
                intArrayOf(couleur(R.color.pg_accent), couleur(R.color.pg_texte_doux)))
            trackTintList = ColorStateList(arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()),
                intArrayOf(couleur(R.color.pg_accent_fonce), couleur(R.color.pg_bord)))
        }
        ligne.addView(sw)
        dans.addView(ligne)
        return sw
    }

    /** Un interrupteur sur une ligne de [menu] : mêmes marges et même trait que les autres lignes. */
    fun interrupteurMenu(dans: LinearLayout, libelle: String, detail: String? = null): SwitchMaterial {
        if (dans.childCount > 0) dans.addView(View(activite).apply { setBackgroundColor(couleur(R.color.pg_bord)); alpha = 0.6f },
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, maxOf(1, dp(1))).apply { leftMargin = dp(16) })
        return interrupteur(dans, libelle, detail).also { (it.parent as View).setPadding(dp(16), dp(4), dp(12), dp(4)) }
    }

    fun champPort(dans: LinearLayout, valeur: Int, quandValide: (Int) -> Unit) = EditText(activite).apply {
        setText(valeur.toString()); inputType = InputType.TYPE_CLASS_NUMBER; textSize = 14f
        setTextColor(couleur(R.color.pg_texte)); backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_bord))
        setOnFocusChangeListener { _, focus ->
            if (!focus) {
                val p = text.toString().toIntOrNull()
                if (p != null && p in 1024..65535) quandValide(p) else error = activite.getString(R.string.pg_port_invalide)
            }
        }
        dans.addView(this, LinearLayout.LayoutParams(dp(110), LinearLayout.LayoutParams.WRAP_CONTENT))
    }

    fun piedDePage(texte: String) = TextView(activite).apply {
        text = texte; textSize = 12f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_texte_doux))
        setPadding(0, dp(14), 0, 0); colonne.addView(this)
    }
}
