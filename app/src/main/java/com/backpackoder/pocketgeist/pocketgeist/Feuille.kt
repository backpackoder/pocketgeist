package com.backpackoder.pocketgeist.pocketgeist

import android.app.Activity
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.backpackoder.pocketgeist.R
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.button.MaterialButton

/**
 * La feuille du bas de Pocketgeist : toutes les confirmations, explications et petites saisies de l'appli passent par
 * elle, jamais par une fenêtre Android standard (règle de design de ses applis, 27/11/2026).
 *
 * Un titre, un texte (défilable s'il est long), un contenu facultatif (champs), puis des boutons pleine largeur qui
 * commencent chacun par une icône ; le dernier, « Annuler » (ou « Fermer » pour une simple explication), referme la
 * feuille. Retour ou toucher à côté = annuler. Elle glisse depuis le bas, suit le clavier et la barre de gestes.
 */
object Feuille {
    private val ouvertes = java.util.concurrent.ConcurrentHashMap<String, java.lang.ref.WeakReference<Ouverte>>()

    enum class Genre { PRINCIPAL, SECONDAIRE, DANGER }

    /** Un bouton ; fermer=false : la feuille reste ouverte (l'action la fermera elle-même avec [Ouverte.fermer]). */
    class Action(val icone: String, val texte: String, val genre: Genre = Genre.PRINCIPAL, val fermer: Boolean = true,
                 val agir: () -> Unit)

    /** [boutons] : ceux des actions, dans l'ordre (sans « Annuler ») : pour en griser un pendant qu'il travaille. */
    class Ouverte(private val dialogue: BottomSheetDialog, val titre: TextView, val texte: TextView,
                  val boutons: List<MaterialButton> = emptyList()) {
        fun fermer() { if (dialogue.isShowing) dialogue.dismiss() }
        val ouverte get() = dialogue.isShowing
    }

    /**
     * Ouvre une feuille. [annuler] : libellé du bouton du bas (null : aucun) ; [surAbandon] : appelé quand la personne
     * annule (bouton, retour, toucher à côté), jamais après une action ; [surFermeture] : à chaque fermeture.
     */
    fun ouvrir(
        a: Activity,
        titre: CharSequence? = null,
        texte: CharSequence? = null,
        vue: View? = null,
        actions: List<Action> = emptyList(),
        annuler: String? = a.getString(R.string.pg_feuille_annuler),
        iconeAnnuler: String = "✕",
        surAbandon: (() -> Unit)? = null,
        surFermeture: (() -> Unit)? = null,
    ): Ouverte {
        // la même feuille déjà ouverte sur cet écran (double appui, double appel) : on ne l'empile pas une deuxième fois
        val cle = "${a.hashCode()}|$titre|$texte"
        ouvertes[cle]?.get()?.let { if (it.ouverte) return it }
        val d = a.resources.displayMetrics.density
        fun dp(v: Int) = (v * d).toInt()
        fun couleur(id: Int) = ContextCompat.getColor(a, id)

        val dialogue = BottomSheetDialog(a)
        var agi = false
        val racine = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(22), dp(10), dp(22), dp(16))
            background = GradientDrawable().apply {
                setColor(couleur(R.color.pg_carte))
                val r = dp(24).toFloat(); cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f)
            }
        }
        // poignée
        racine.addView(View(a).apply {
            background = GradientDrawable().apply { setColor(couleur(R.color.pg_bord)); cornerRadius = dp(3).toFloat() }
        }, LinearLayout.LayoutParams(dp(40), dp(5)).apply { gravity = Gravity.CENTER_HORIZONTAL; bottomMargin = dp(14) })

        val vueTitre = TextView(a).apply {
            text = titre; textSize = 18f; setTypeface(typeface, Typeface.BOLD); setTextColor(couleur(R.color.pg_texte))
            visibility = if (titre.isNullOrEmpty()) View.GONE else View.VISIBLE
            setPadding(0, 0, 0, dp(6))
        }
        racine.addView(vueTitre)
        val vueTexte = TextView(a).apply {
            text = texte; textSize = 15f; setTextColor(couleur(R.color.pg_texte_doux)); setLineSpacing(0f, 1.15f)
            visibility = if (texte.isNullOrEmpty()) View.GONE else View.VISIBLE
            setTextIsSelectable(false)
        }
        // un long texte défile ; les boutons restent visibles
        val hauteurMax = (a.resources.displayMetrics.heightPixels * 0.55).toInt()
        val defile = object : ScrollView(a) {
            override fun onMeasure(w: Int, h: Int) =
                super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(hauteurMax, View.MeasureSpec.AT_MOST))
        }.apply { addView(vueTexte); isVerticalScrollBarEnabled = true }
        racine.addView(defile)
        if (vue != null) {
            (vue.parent as? ViewGroup)?.removeView(vue)
            racine.addView(vue, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { topMargin = dp(10) })
        }

        fun bouton(icone: String, libelle: String, genre: Genre, clic: () -> Unit) = MaterialButton(a, null,
            if (genre == Genre.SECONDAIRE) com.google.android.material.R.attr.materialButtonOutlinedStyle
            else com.google.android.material.R.attr.materialButtonStyle).apply {
            isAllCaps = false; textSize = 15.5f; cornerRadius = dp(14); letterSpacing = 0f; insetTop = 0; insetBottom = 0 // sans les marges cachées de Material : des boutons proches
            maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
            when (genre) {
                Genre.PRINCIPAL -> { backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_accent)); setTextColor(couleur(R.color.pg_sur_bouton)) }
                Genre.DANGER -> { backgroundTintList = ColorStateList.valueOf(couleur(R.color.pg_alerte)); setTextColor(couleur(R.color.pg_sur_bouton)) }
                Genre.SECONDAIRE -> { strokeColor = ColorStateList.valueOf(couleur(R.color.pg_bord)); setTextColor(couleur(R.color.pg_accent)) }
            }
            Icones.poser(this, "$icone  $libelle")
            setOnClickListener { clic() }
            racine.addView(this, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(48)).apply { topMargin = dp(8) })
        }
        val premier = racine.childCount
        val boutons = actions.map { x -> bouton(x.icone, x.texte, x.genre) {
            if (x.fermer) { agi = true; dialogue.dismiss() }
            x.agir()
        } }
        if (annuler != null) bouton(iconeAnnuler, annuler, Genre.SECONDAIRE) { dialogue.cancel() }
        if (racine.childCount > premier) (racine.getChildAt(premier).layoutParams as LinearLayout.LayoutParams).topMargin = dp(if (vue != null) 6 else 14)

        dialogue.setOnCancelListener { if (!agi) surAbandon?.invoke() }
        dialogue.setContentView(racine)
        // fond transparent du conteneur Material : nos coins arrondis se voient ; barre de gestes respectée
        (racine.parent as? View)?.setBackgroundColor(android.graphics.Color.TRANSPARENT)
        val basInitial = racine.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(racine) { v, i ->
            val bas = i.getInsets(WindowInsetsCompat.Type.navigationBars()).bottom
            v.setPadding(v.paddingLeft, v.paddingTop, v.paddingRight, basInitial + bas); i
        }
        dialogue.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        dialogue.window?.navigationBarColor = couleur(R.color.pg_carte) // la barre de gestes prolonge la feuille
        dialogue.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        dialogue.behavior.skipCollapsed = true
        dialogue.show()
        return Ouverte(dialogue, vueTitre, vueTexte, boutons).also { o ->
            ouvertes[cle] = java.lang.ref.WeakReference(o)
            dialogue.setOnDismissListener { ouvertes.remove(cle); surFermeture?.invoke() }
        }
    }

    /** Une ligne d'un menu dans une feuille : son dessin, son nom, ce qu'elle fait. */
    class Ligne(val icone: Int, val nom: String, val sous: String? = null, val agir: () -> Unit)

    /** Un petit menu : des lignes serrées dans un seul cadre ; [haut] : ce qui passe avant (des interrupteurs). */
    fun menu(a: Activity, titre: CharSequence?, lignes: List<Ligne>, haut: View? = null, texte: CharSequence? = null): Ouverte {
        val e = Ecran(a); val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        lateinit var f: Ouverte
        if (haut != null) boite.addView(haut)
        if (lignes.isNotEmpty()) { val m = e.menu(boite); for (x in lignes) e.ligneMenu(m, x.icone, x.nom, sous = x.sous, fleche = false) { f.fermer(); x.agir() } }
        f = ouvrir(a, titre, texte, vue = boite, annuler = a.getString(R.string.pg_feuille_fermer))
        return f
    }

    /** Une simple explication : un texte et « Fermer » (et d'autres boutons au besoin). */
    fun expliquer(a: Activity, titre: CharSequence?, texte: CharSequence, actions: List<Action> = emptyList()) =
        ouvrir(a, titre, texte, actions = actions, annuler = a.getString(R.string.pg_feuille_fermer), iconeAnnuler = "✓")

    /** Un champ de saisie aux couleurs de l'appli, pour une feuille. */
    fun champ(a: Activity, indice: String, valeur: String = "", type: Int = android.text.InputType.TYPE_CLASS_TEXT) =
        android.widget.EditText(a).apply {
            hint = indice; setText(valeur); isSingleLine = true; inputType = type; textSize = 16f
            typeface = android.graphics.Typeface.DEFAULT // un champ mot de passe passe sinon l'indication en police à chasse fixe
            setTextColor(ContextCompat.getColor(a, R.color.pg_texte)); setHintTextColor(androidx.core.graphics.ColorUtils.setAlphaComponent(ContextCompat.getColor(a, R.color.pg_texte_doux), 130))
            backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(a, R.color.pg_accent))
        }

    /** Un contenu long dans une feuille : il défile, sur [part] de la hauteur de l'écran au plus. */
    fun defilant(a: Activity, contenu: View, part: Double = 0.5): ScrollView {
        val haut = (a.resources.displayMetrics.heightPixels * part).toInt()
        return object : ScrollView(a) {
            override fun onMeasure(w: Int, h: Int) = super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(haut, View.MeasureSpec.AT_MOST))
        }.apply { addView(contenu); isFocusable = false; defaultFocusHighlightEnabled = false }
    }

    /** Plusieurs champs les uns sous les autres. */
    fun champs(a: Activity, vararg vues: View) = LinearLayout(a).apply {
        orientation = LinearLayout.VERTICAL; vues.forEach { addView(it) }
    }

}
