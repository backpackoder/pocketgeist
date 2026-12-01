package com.backpackoder.pocketgeist.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Les thèmes : chaque palette donne toutes les couleurs, et le texte des boutons pleins se lit dans chacune. */
class PalettesTest {
    private val res = generateSequence(File("").absoluteFile) { it.parentFile }
        .map { File(it, "app/src/main/res").takeIf(File::isDirectory) ?: File(it, "src/main/res") }
        .first { it.isDirectory }
    private val xml = File(res, "values/pocketgeist.xml").readText()
    private val attributs = Regex("<attr name=\"(pg[A-Z][A-Za-z0-9]*)\"").findAll(File(res, "values/attrs.xml").readText()).map { it.groupValues[1] }.toSet()

    private fun couleur(nom: String): Int =
        Regex("<color name=\"$nom\">#([0-9A-Fa-f]{6})</color>").find(xml)!!.groupValues[1].toInt(16)

    private fun luminance(c: Int): Double {
        fun l(v: Int) = (v / 255.0).let { if (it <= 0.03928) it / 12.92 else Math.pow((it + 0.055) / 1.055, 2.4) }
        return 0.2126 * l(c shr 16 and 255) + 0.7152 * l(c shr 8 and 255) + 0.0722 * l(c and 255)
    }

    private fun contraste(a: Int, b: Int): Double {
        val (x, y) = listOf(luminance(a), luminance(b)).sortedDescending()
        return (x + 0.05) / (y + 0.05)
    }

    @Test
    fun chaquePalette_donneToutesLesCouleurs() {
        assertEquals(12, attributs.size)
        for (style in listOf("Theme.Pocketgeist", "PgPalette.Sombre", "PgPalette.Clair", "PgPalette.Nuit")) {
            val corps = Regex("<style name=\"${Regex.escape(style)}\".*?</style>", RegexOption.DOT_MATCHES_ALL).find(xml)!!.value
            val donnes = Regex("<item name=\"(pg[A-Z][A-Za-z0-9]*)\">").findAll(corps).map { it.groupValues[1] }.toSet()
            assertEquals("$style : couleurs manquantes", attributs, donnes)
        }
        // chaque @color/pg_* lu par le code renvoie à un attribut de palette
        for (n in listOf("fond", "carte", "carte2", "bord", "texte", "texte_doux", "accent", "accent_fonce", "ok", "alerte", "erreur", "sur_bouton"))
            assertTrue(n, File(res, "color/pg_$n.xml").readText().contains("?attr/pg"))
    }

    @Test
    fun texteDesBoutonsPleins_lisibleDansChaqueTheme() {
        for (p in listOf("sombre", "clair", "nuit")) {
            val sur = couleur("pg_${p}_sur_bouton")
            val accent = contraste(sur, couleur("pg_${p}_accent"))
            assertTrue("$p : texte sur accent $accent", accent >= 4.5)
            val alerte = contraste(sur, couleur("pg_${p}_alerte"))
            assertTrue("$p : texte sur alerte $alerte", alerte >= 3.0)
            assertTrue("$p : texte sur fond", contraste(couleur("pg_${p}_texte"), couleur("pg_${p}_fond")) >= 7.0)
        }
    }
}
