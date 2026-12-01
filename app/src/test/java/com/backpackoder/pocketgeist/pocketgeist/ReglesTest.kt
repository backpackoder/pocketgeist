package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Les règles de la séance de Pocketgeist (lot 4 de l'évaluation du 14/11/2026). */
class ReglesTest {
    private val t0 = 1_000_000L

    @Test fun ecranTenuCinqSecondesApresUneActionAEcran() {
        assertFalse("rien fait à l'écran : il reste à moi", Regles.ecranPris(false, t0, t0))
        assertTrue(Regles.ecranPris(true, t0, t0 + 4_000))
        assertFalse(Regles.ecranPris(true, t0, t0 + 5_000))
    }

    @Test fun mesGestesNeMettentEnPauseQueSiLIaTientLEcran() {
        assertFalse(Regles.gesteMetEnPause(distant = false, pris = false))
        assertTrue(Regles.gesteMetEnPause(distant = false, pris = true))
        assertFalse("séance sur le NAS : mon téléphone est libre", Regles.gesteMetEnPause(distant = true, pris = true))
    }

    @Test fun lIaMeRedemandeLaMainSiJeMeSersDeLEcran() {
        assertTrue(Regles.redemanderEcran(pris = false, seanceOuverte = true, enPause = false, dernierGeste = t0, maintenant = t0 + 2_000))
        assertFalse("geste trop ancien", Regles.redemanderEcran(false, true, false, t0, t0 + 6_000))
        assertFalse("elle tient déjà l'écran", Regles.redemanderEcran(true, true, false, t0, t0 + 1_000))
        assertFalse("pas de séance", Regles.redemanderEcran(false, false, false, t0, t0 + 1_000))
        assertFalse("aucun geste", Regles.redemanderEcran(false, true, false, null, t0))
    }

    @Test fun seanceFinieApresTroisMinutesSansSigneDeVie() {
        assertFalse(Regles.seanceExpiree(true, false, 170_000, false, null))
        assertTrue(Regles.seanceExpiree(true, false, 181_000, false, null))
        assertFalse("une tâche de l'assistant tourne", Regles.seanceExpiree(true, true, 999_000, false, null))
    }

    @Test fun unePauseQuiAttendLaPersonneDurePlusLongtemps() {
        assertFalse(Regles.seanceExpiree(true, false, 300_000, true, "a_toi"))
        assertTrue(Regles.seanceExpiree(true, false, 601_000, true, "a_toi"))
        assertFalse("■ est déjà une fin", Regles.seanceExpiree(true, false, 999_000, true, "arret"))
    }

    @Test fun reconnexionsEspaceesDeQuinzeSecondesACinqMinutes() {
        assertEquals(30_000L, Regles.prochaineAttente(15_000))
        assertEquals(300_000L, Regles.prochaineAttente(200_000))
        assertEquals(300_000L, Regles.prochaineAttente(300_000))
        assertEquals(15_000L, Regles.prochaineAttente(1_000))
    }

    @Test fun leToucherQuiDonneLAccordOuReprendNeRedemandePasLEcran() {
        // j'appuie sur « Autoriser » ou ▶ à 10 000 ms, l'accord est donné à 10 050 ms : l'IA agit à 11 000 ms, pas de pause
        assertFalse(Regles.redemanderEcran(false, true, false, 10_000L, 11_000L, 10_050L))
        // un vrai geste ensuite (10 900 ms) : la main m'est redemandée
        assertTrue(Regles.redemanderEcran(false, true, false, 10_900L, 11_000L, 10_050L))
    }

    @Test
    fun boutonsSensibles() {
        for (x in listOf("Envoyer", "Send", "Enviar", "Payer", "Pay now", "Comprar", "Commander", "Supprimer", "Delete forever",
                "Publier.", "Post", "Transférer", "Confirmer le paiement", "Vider la corbeille"))
            org.junit.Assert.assertTrue(x, Regles.libelleSensible(x))
        for (x in listOf("", "Lire la suite", "Envoyer un message à Paul", "Order history", "Paramètres", "Rechercher"))
            org.junit.Assert.assertFalse(x, Regles.libelleSensible(x))
        org.junit.Assert.assertFalse(Regles.libelleSensible(null))
    }
}
