package com.backpackoder.pocketgeist.core

import android.accessibilityservice.AccessibilityService
import android.graphics.Rect
import android.text.InputType
import android.view.accessibility.AccessibilityNodeInfo

/**
 * Les mots de passe ne partent jamais vers l'IA (29/12/2026) : ni leur texte (ni leur longueur), ni leur image. Vaut aussi quand
 * la personne a touché « afficher le mot de passe », si l'appli déclare encore un mot de passe ou si le champ en porte le nom.
 */
object ChampSecret {
    const val MASQUE = "••••"

    /** Le type de saisie déclare un mot de passe ou un code secret, même affiché en clair. */
    fun typeSecret(type: Int): Boolean {
        val v = type and InputType.TYPE_MASK_VARIATION
        return when (type and InputType.TYPE_MASK_CLASS) {
            InputType.TYPE_CLASS_TEXT -> v == InputType.TYPE_TEXT_VARIATION_PASSWORD || v == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD ||
                v == InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD
            InputType.TYPE_CLASS_NUMBER -> v == InputType.TYPE_NUMBER_VARIATION_PASSWORD
            else -> false
        }
    }
    /** Affiché en clair par un site, le champ ne se dit plus mot de passe : reste son nom, dans la page ou à l'écran. */
    fun nomSecret(vararg noms: CharSequence?): Boolean = noms.any { it != null && it.length <= 120 && NOM_SECRET.containsMatchIn(it) }
    private val NOM_SECRET = Regex("passw|passwd|pwd|mot.?de.?passe|contrase", RegexOption.IGNORE_CASE)
    fun est(n: AccessibilityNodeInfo): Boolean = n.isPassword || n.isEditable && (typeSecret(n.inputType) ||
        nomSecret(n.viewIdResourceName?.substringAfterLast('/'), n.hintText, n.contentDescription))
    fun texte(n: AccessibilityNodeInfo): String {
        val t = n.text?.toString() ?: ""
        return if (t.isEmpty() || !est(n) || n.isShowingHintText) t else MASQUE
    }

    /** Où sont les champs secrets remplis, sur tout l'écran : noircis dans les captures destinées à l'IA. */
    fun zones(s: AccessibilityService): List<Rect> {
        val r = ArrayList<Rect>(); var vus = 0
        fun parcours(n: AccessibilityNodeInfo?, prof: Int) {
            if (n == null || prof > 60 || vus++ > 4000) return
            if (n.isVisibleToUser && est(n) && !n.isShowingHintText && !n.text.isNullOrEmpty()) r += Rect().also { n.getBoundsInScreen(it) }
            for (i in 0 until n.childCount) parcours(n.getChild(i), prof + 1)
        }
        try { s.windows.forEach { parcours(it.root, 0) }; if (vus == 0) parcours(s.rootInActiveWindow, 0) } catch (_: Exception) { }
        return r
    }
}
