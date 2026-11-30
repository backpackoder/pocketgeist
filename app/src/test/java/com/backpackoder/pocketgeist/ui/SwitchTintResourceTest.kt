package com.backpackoder.pocketgeist.ui

import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test

/** Les interrupteurs se lisent : allumé et éteint n'ont pas la même couleur, de jour comme de nuit. */
class SwitchTintResourceTest {
    private val res = generateSequence(File("").absoluteFile) { it.parentFile }
        .map { File(it, "app/src/main/res").takeIf(File::isDirectory) ?: File(it, "src/main/res") }
        .first { it.isDirectory }

    @Test
    fun interrupteurs_couleursDistinctesSelonLEtat() {
        val theme = File(res, "values/themes.xml").readText()
        assertTrue(theme.contains("@color/pgt_switch_thumb_tint") && theme.contains("@color/pgt_switch_track_tint"))
        val piste = File(res, "color/pgt_switch_track_tint.xml").readText()
        // l'état « coché » a sa propre couleur, différente de l'état ordinaire
        val couleurs = Regex("android:color=\"(@color/[a-z_]+)\"").findAll(piste).map { it.groupValues[1] }.toSet()
        assertTrue(piste.contains("android:state_checked=\"true\"") && couleurs.size >= 2)
    }
}
