package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class JournalTest {
    private val attente = Pilotage.ATTENTE_ACCORD

    @Test fun `une erreur repetee est notee une fois par heure avec son nombre`() {
        assertEquals(1, Journal.aNoter("A.b X", 0))
        assertEquals(0, Journal.aNoter("A.b X", 10_000))
        assertEquals(0, Journal.aNoter("A.b X", 20_000))
        assertEquals(1, Journal.aNoter("A.c X", 20_000))
        assertEquals(3, Journal.aNoter("A.b X", 3_600_001))
    }

    @Test fun `la meme attente est comptee, pas notee`() {
        assertFalse(Journal.memeAttente("app", "s1", attente, 0))
        assertTrue(Journal.memeAttente("app", "s1", attente, 2_000))
        assertFalse(Journal.memeAttente("app", "s2", attente, 4_000)) // une autre session
        assertFalse(Journal.memeAttente("app", "s2", null, 6_000))    // l'accord est donné
        assertFalse(Journal.memeAttente("app", "s2", null, 8_000))    // une action réussie est toujours notée
        assertFalse(Journal.memeAttente("app", "s2", "Click: non cliquable", 9_000))
        assertFalse(Journal.memeAttente("app", "s2", "Click: non cliquable", 9_500))
    }
}
