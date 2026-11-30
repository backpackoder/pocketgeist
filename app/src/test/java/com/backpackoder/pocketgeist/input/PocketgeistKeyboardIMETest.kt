package com.backpackoder.pocketgeist.input

import org.junit.Assert.assertEquals
import org.junit.Test

/** Le numéro du champ change à chaque champ ouvert ou fermé : une saisie commencée ne se poursuit jamais ailleurs. */
class PocketgeistKeyboardIMETest {
    private fun numero(ime: PocketgeistKeyboardIME): Long =
        PocketgeistKeyboardIME::class.java.getDeclaredField("numeroChamp").apply { isAccessible = true }.getLong(ime)

    /** Les méthodes d'Android ne sont pas disponibles hors du téléphone : seul notre compteur nous intéresse ici. */
    private fun sansAndroid(geste: () -> Unit) = try { geste() } catch (_: RuntimeException) { }

    @Test
    fun nouveauChamp_numeroSuivant() {
        val ime = PocketgeistKeyboardIME()
        val avant = numero(ime)
        sansAndroid { ime.onStartInput(null, false) }
        sansAndroid { ime.onStartInput(null, true) }
        assertEquals(avant + 2, numero(ime))
    }

    @Test
    fun champFerme_numeroSuivant() {
        val ime = PocketgeistKeyboardIME()
        val avant = numero(ime)
        sansAndroid { ime.onFinishInput() }
        assertEquals(avant + 1, numero(ime))
    }
}
