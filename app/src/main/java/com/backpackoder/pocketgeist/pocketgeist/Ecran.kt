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

/** Pocketgeist : petits outils pour construire les écrans (thème sombre, cartes), sans fichier de mise en page. */
class Ecran(private val activite: Activity) {
    companion object {
        const val ETAT_ETEINT = 0
        const val ETAT_OK = 1
        const val ETAT_ALERTE = 2
    }

    private val densite = activite.resources.displayMetrics.density
    fun dp(v: Int) = (v * densite).toInt()
    private fun couleur(id: Int) = ContextCompat.getColor(activite, id)
    fun texteDe(id: Int, vararg args: Any) = activite.getString(id, *args)

    val colonne = LinearLayout(activite).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(18), dp(28), dp(18), dp(28))
    }
    val racine = ScrollView(activite).apply {
        setBackgroundColor(couleur(R.color.pg_fond))
        isFillViewport = true
        addView(colonne)
    }

    /** En-tête : le fantôme, le nom, une phrase ; à droite, un bouton (Réglages) si demandé. */
    fun entete(titre: String, sousTitre: String?, action: (() -> Unit)? = null) {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(4), 0, 0, dp(18))
        }
        val icone = ImageView(activite).apply {
            setImageResource(R.drawable.ic_pocketgeist_foreground)
            background = ContextCompat.getDrawable(activite, R.drawable.ic_pocketgeist_background)
            clipToOutline = true
            outlineProvider = object : android.view.ViewOutlineProvider() {
                override fun getOutline(v: View, o: android.graphics.Outline) {
                    o.setRoundRect(0, 0, v.width, v.height, dp(18).toFloat())
                }
            }
        }
        ligne.addView(icone, LinearLayout.LayoutParams(dp(64), dp(64)))
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), 0, 0, 0) }
        textes.addView(TextView(activite).apply {
            text = titre; textSize = 26f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
        })
        if (sousTitre != null) textes.addView(TextView(activite).apply {
            text = sousTitre; textSize = 13.5f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(2), 0, 0)
        })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        if (action != null) ligne.addView(ImageView(activite).apply {
            setImageResource(R.drawable.ic_pg_reglages); setColorFilter(couleur(R.color.pg_accent))
            contentDescription = activite.getString(R.string.pg_reglages); setPadding(dp(10), dp(10), dp(10), dp(10))
            val fond = android.util.TypedValue()
            activite.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
            setBackgroundResource(fond.resourceId)
            setOnClickListener { action() }
        }, LinearLayout.LayoutParams(dp(48), dp(48)))
        colonne.addView(ligne)
    }

    /** Cartes repliables (écran des réglages) : seul le titre est visible, un appui l'ouvre ; état retenu. */
    var repliable = false
    private val prefsCartes = activite.getSharedPreferences("pg_cartes", android.content.Context.MODE_PRIVATE)

    /** Petit « ? » : un appui montre ou cache l'explication (au lieu d'un texte toujours affiché). */
    fun boutonAide(explication: TextView) = TextView(activite).apply {
        text = "?"; textSize = 12f; gravity = Gravity.CENTER; setTypeface(typeface, Typeface.BOLD)
        setTextColor(couleur(R.color.pg_accent)); contentDescription = activite.getString(R.string.pg_aide)
        background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setStroke(dp(1), couleur(R.color.pg_accent)) }
        setOnClickListener { explication.visibility = if (explication.visibility == View.VISIBLE) View.GONE else View.VISIBLE }
    }

    private fun ajouterAide(ligne: LinearLayout, explication: TextView) {
        ligne.addView(boutonAide(explication), LinearLayout.LayoutParams(dp(22), dp(22)).apply { leftMargin = dp(8); rightMargin = dp(8) })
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
        val explication = detail?.let {
            TextView(activite).apply {
                text = it; textSize = 13f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(4), 0, dp(4))
            }
        }
        var contenu = interieur
        if (titre != null) {
            val ligne = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            ligne.addView(TextView(activite).apply {
                text = titre.uppercase(); textSize = 11.5f; letterSpacing = 0.12f
                setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_accent))
            })
            interieur.addView(ligne)
            if (explication != null) interieur.addView(explication)
            if (repliable) {
                contenu = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
                val cle = "ouverte_$titre"
                val chevron = TextView(activite).apply { textSize = 16f; setTextColor(couleur(R.color.pg_texte_doux)) }
                ligne.addView(View(activite), LinearLayout.LayoutParams(0, 1, 1f))
                ligne.addView(chevron)
                fun maj() {
                    val ouverte = prefsCartes.getBoolean(cle, false)
                    contenu.visibility = if (ouverte) View.VISIBLE else View.GONE
                    chevron.text = if (ouverte) "▾" else "▸"
                }
                ligne.setPadding(0, dp(4), 0, dp(4))
                ligne.setOnClickListener { prefsCartes.edit().putBoolean(cle, !prefsCartes.getBoolean(cle, false)).apply(); maj() }
                interieur.addView(contenu)
                maj()
            }
        } else if (explication != null) {
            explication.visibility = View.VISIBLE
            interieur.addView(explication)
        }
        c.addView(interieur)
        colonne.addView(c, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(12)
        })
        return contenu
    }

    /** Grande carte d'état : pastille, titre et explication, mis à jour par [EtatVue.montrer]. */
    inner class EtatVue(dans: LinearLayout) {
        private val pastille = View(activite)
        private val titre = TextView(activite).apply { textSize = 22f; setTypeface(typeface, Typeface.BOLD) }
        private val detail = TextView(activite).apply { textSize = 14f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(6), 0, 0) }
        init {
            val ligne = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            ligne.addView(pastille, LinearLayout.LayoutParams(dp(14), dp(14)).apply { rightMargin = dp(12) })
            ligne.addView(titre)
            dans.addView(ligne); dans.addView(detail)
        }
        fun montrer(ok: Boolean, t: String, d: String) {
            val c = couleur(if (ok) R.color.pg_ok else R.color.pg_alerte)
            pastille.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(c) }
            titre.text = t; titre.setTextColor(c); detail.text = d
        }
    }

    /** Ligne d'état : pastille + libellé à gauche, valeur à droite. Renvoie une fonction de mise à jour
     *  (état : [ETAT_ETEINT] gris, [ETAT_OK] vert, [ETAT_ALERTE] orange). */
    fun ligneEtat(dans: LinearLayout, libelle: String): (Int, String) -> Unit {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(10), 0, dp(2))
        }
        val pastille = View(activite)
        ligne.addView(pastille, LinearLayout.LayoutParams(dp(9), dp(9)).apply { rightMargin = dp(10) })
        ligne.addView(TextView(activite).apply { text = libelle; textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)) },
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        val valeur = TextView(activite).apply { textSize = 14f }
        ligne.addView(valeur)
        dans.addView(ligne)
        return { etat, texte ->
            val c = couleur(when (etat) { ETAT_OK -> R.color.pg_ok; ETAT_ALERTE -> R.color.pg_alerte; else -> R.color.pg_texte_doux })
            pastille.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(c) }
            valeur.text = texte; valeur.setTextColor(c)
        }
    }

    /** Le haut de la carte d'un appareil : son icône, son nom, et son état ou « Ce téléphone ». */
    fun titreAppareil(dans: LinearLayout, icone: String, nom: String, sous: String?, etat: Int) {
        val ligne = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, 0, 0, dp(6)) }
        ligne.addView(TextView(activite).apply { text = icone; textSize = 24f }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(12) })
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
        textes.addView(TextView(activite).apply {
            text = nom; textSize = 18f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
            maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
        })
        if (sous != null) textes.addView(TextView(activite).apply {
            text = sous; textSize = 13f; setTextColor(couleur(if (etat == ETAT_OK) R.color.pg_ok else R.color.pg_texte_doux))
        })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        dans.addView(ligne)
    }

    /**
     * Une ligne à action : icône, nom (et détail sur une ligne), le bouton [bouton] qui lance [action], et « ⋯ » quand il y
     * a des [options] (sa description pour l'accessibilité, ce qu'il ouvre). Toute la ligne se touche comme le bouton.
     */
    fun ligneAction(dans: LinearLayout, icone: String, nom: String, detail: String?, bouton: String?,
                    options: Pair<String, () -> Unit>? = null, action: () -> Unit = options?.second ?: {}) {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(56); setPadding(0, dp(4), 0, dp(4))
            isClickable = true; isFocusable = true
            val fond = android.util.TypedValue(); activite.theme.resolveAttribute(android.R.attr.selectableItemBackground, fond, true)
            setBackgroundResource(fond.resourceId); setOnClickListener { action() }
        }
        ligne.addView(TextView(activite).apply { text = icone; textSize = 20f; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO },
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(12) })
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
        textes.addView(TextView(activite).apply {
            text = nom; textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
        })
        if (!detail.isNullOrBlank()) textes.addView(TextView(activite).apply {
            text = detail; textSize = 12.5f; setTextColor(couleur(R.color.pg_texte_doux)); maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END
        })
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { rightMargin = dp(8) })
        if (bouton != null) ligne.addView(MaterialButton(activite).apply {
            text = bouton; isAllCaps = false; textSize = 14f; cornerRadius = dp(12); letterSpacing = 0f; maxLines = 1; contentDescription = "$bouton : $nom"
            backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); setTextColor(couleur(R.color.pg_sur_bouton))
            setOnClickListener { action() }
        }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(48)))
        if (options != null) ligne.addView(TextView(activite).apply {
            text = "⋯"; textSize = 22f; gravity = Gravity.CENTER; setTextColor(couleur(R.color.pg_accent)); contentDescription = options.first
            val cadre = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(couleur(R.color.pg_carte2)) }
            background = android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(couleur(R.color.pg_bord)), cadre, null)
            setOnClickListener { options.second() }
        }, LinearLayout.LayoutParams(dp(44), dp(40)).apply { leftMargin = dp(8) })
        dans.addView(ligne)
    }

    /** Une phrase dans une carte, alignée sur le bord. */
    fun explication(dans: LinearLayout, texte: String) = TextView(activite).apply {
        text = texte; textSize = 13.5f; setTextColor(couleur(R.color.pg_texte_doux)); setLineSpacing(0f, 1.1f); setPadding(0, dp(4), 0, dp(4))
        dans.addView(this)
    }

    fun note(dans: LinearLayout, texte: String) = TextView(activite).apply {
        text = texte; textSize = 12.5f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(dp(19), 0, 0, dp(4))
        dans.addView(this)
    }

    fun bouton(dans: LinearLayout, texte: String, plein: Boolean = false, action: () -> Unit) =
        MaterialButton(activite, null, if (plein) com.google.android.material.R.attr.materialButtonStyle
                                          else com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            text = texte; isAllCaps = false; textSize = 15f; cornerRadius = dp(14); letterSpacing = 0f
            // une seule ligne : le texte rétrécit un peu, puis se coupe par « … » ; jamais hors du bouton (27/11/2026)
            maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
            androidx.core.widget.TextViewCompat.setAutoSizeTextTypeUniformWithConfiguration(this, 11, 15, 1, android.util.TypedValue.COMPLEX_UNIT_SP)
            if (plein) {
                backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); setTextColor(couleur(R.color.pg_sur_bouton))
            } else {
                strokeColor = ColorStateList.valueOf(couleur(R.color.pg_bord)); setTextColor(couleur(R.color.pg_accent))
            }
            setOnClickListener { action() }
            dans.addView(this, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(52)).apply { topMargin = dp(10) })
        }

    fun interrupteur(dans: LinearLayout, libelle: String, detail: String? = null): SwitchMaterial {
        val ligne = LinearLayout(activite).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(10), 0, dp(10))
        }
        val textes = LinearLayout(activite).apply { orientation = LinearLayout.VERTICAL }
        val haut = LinearLayout(activite).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        haut.addView(TextView(activite).apply { text = libelle; textSize = 15.5f; setTextColor(couleur(R.color.pg_texte)) },
            LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { weight = 0f; width = LinearLayout.LayoutParams.WRAP_CONTENT })
        textes.addView(haut)
        if (detail != null) {
            textes.addView(TextView(activite).apply {
                text = detail; textSize = 12.5f; setTextColor(couleur(R.color.pg_texte_doux)); setPadding(0, dp(2), dp(8), 0)
            })
        }
        ligne.addView(textes, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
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
