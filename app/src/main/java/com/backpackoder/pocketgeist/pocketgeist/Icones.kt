package com.backpackoder.pocketgeist.pocketgeist

import com.backpackoder.pocketgeist.R

/**
 * Les icônes de l'appli : une seule famille dessinée au trait (ic_t_…, 27/12/2026), au lieu des emojis de chaque marque de
 * téléphone. Les boutons s'écrivent toujours « 🔗  Relier » dans le code ; [de] donne le dessin à montrer à la place.
 */
object Icones {
    private val DESSINS = mapOf(
        "🗑" to R.drawable.ic_t_corbeille, "💾" to R.drawable.ic_t_valider, "✓" to R.drawable.ic_t_valider, "🔗" to R.drawable.ic_t_lien,
        "✏" to R.drawable.ic_t_crayon, "⚠" to R.drawable.ic_t_alerte, "⚙" to R.drawable.ic_t_avance, "🔄" to R.drawable.ic_t_actualiser,
        "📄" to R.drawable.ic_t_document, "📖" to R.drawable.ic_t_document, "➕" to R.drawable.ic_t_plus, "➖" to R.drawable.ic_t_moins,
        "✕" to R.drawable.ic_t_fermer, "▶" to R.drawable.ic_t_lecture, "🚪" to R.drawable.ic_t_sortie, "🔌" to R.drawable.ic_t_sortie,
        "🕘" to R.drawable.ic_t_histo, "🕓" to R.drawable.ic_t_histo, "🔔" to R.drawable.ic_t_cloche, "🫧" to R.drawable.ic_t_bulle,
        "💬" to R.drawable.ic_t_bulle, "📱" to R.drawable.ic_t_tel, "☁" to R.drawable.ic_t_nas, "💻" to R.drawable.ic_t_pc,
        "🌐" to R.drawable.ic_t_globe, "✉" to R.drawable.ic_t_compte, "📋" to R.drawable.ic_t_copier, "📊" to R.drawable.ic_t_courbe,
        "⬇" to R.drawable.ic_t_telecharger, "↩" to R.drawable.ic_t_annuler, "⏹" to R.drawable.ic_t_stop, "⌨" to R.drawable.ic_t_cle,
        "🔑" to R.drawable.ic_t_cle, "🔢" to R.drawable.ic_t_cle, "🧪" to R.drawable.ic_t_valider, "♿" to R.drawable.ic_t_main, "👉" to R.drawable.ic_t_chevron,
        "☀" to R.drawable.ic_t_soleil, "🌙" to R.drawable.ic_t_lune, "✦" to R.drawable.ic_t_ia, "?" to R.drawable.ic_t_aide, "➤" to R.drawable.ic_t_envoyer,
    )

    /** Le dessin d'un emoji (sans sa variante de couleur), ou null s'il n'en a pas : l'emoji reste alors tel quel. */
    fun de(emoji: String): Int? = DESSINS[emoji.trim().removeSuffix("️")]

    /** « 🔗 Relier » → (dessin, « Relier ») ; sans dessin connu : (null, le texte entier). */
    fun separer(texte: String): Pair<Int?, String> {
        val i = texte.indexOf(' ')
        if (i in 1..4) de(texte.substring(0, i))?.let { return it to texte.substring(i).trim() }
        return null to texte
    }

    /** Pose [texte] sur un bouton : son dessin à gauche, à la couleur du texte. */
    fun poser(b: com.google.android.material.button.MaterialButton, texte: String) {
        val (dessin, reste) = separer(texte)
        b.text = reste
        if (dessin == null) { b.icon = null; return }
        val d = b.resources.displayMetrics.density
        b.setIconResource(dessin); b.iconSize = (21 * d).toInt(); b.iconPadding = (9 * d).toInt(); b.iconTint = b.textColors
        b.iconGravity = com.google.android.material.button.MaterialButton.ICON_GRAVITY_TEXT_START
    }
}
