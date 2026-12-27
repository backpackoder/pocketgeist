package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NavigateurSeancesTest {
    @Test fun uneSessionRestéeSurUnAccueilSuitLeMoteurPasUneRecherche() {
        for (a in listOf("https://duckduckgo.com/", "https://duckduckgo.com", "https://www.google.com/?gws_rd=ssl", "https://www.qwant.com/")) assertTrue(a, NavigateurSeances.accueilDUnMoteur(a))
        for (a in listOf("https://duckduckgo.com/?q=chat", "https://www.google.com/search?q=chat", "https://www.google.com/maps", "https://exemple.fr/", "", "https://duckduckgo.com.exemple.fr/"))
            assertFalse(a, NavigateurSeances.accueilDUnMoteur(a))
    }

    @Test fun chaqueMoteurEnHttpsEtUnSeulIdentifiant() {
        val m = NavigateurSeances.MOTEURS
        assertEquals(m.size, m.map { it.id }.toSet().size)
        for (x in m) { assertTrue(x.accueil.startsWith("https://")); assertTrue(x.recherche.endsWith("q=")) }
    }
}
