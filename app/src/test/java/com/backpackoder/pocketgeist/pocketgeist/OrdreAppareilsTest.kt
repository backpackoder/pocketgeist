package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Test

class OrdreAppareilsTest {
    @Test
    fun sansOrdre_rienNeBouge() = assertEquals(listOf("a", "b"), OrdreAppareils.ranger(listOf("a", "b"), emptyList()))

    @Test
    fun nouvelAppareil_aLaFin() = assertEquals(listOf("c", "a", "neuf"), OrdreAppareils.ranger(listOf("neuf", "a", "c"), listOf("c", "a")))

    @Test
    fun appareilRetire_ignore() = assertEquals(listOf("c", "a"), OrdreAppareils.ranger(listOf("a", "c"), listOf("c", "parti", "a")))

    @Test
    fun appareilAbsent_retrouveSaPlace() {
        val garde = OrdreAppareils.fusionner(listOf("c", "a"), listOf("a", "absent", "c"))
        assertEquals(listOf("c", "a", "absent"), garde)
        assertEquals(listOf("premier", "a"), OrdreAppareils.fusionner(listOf("a"), listOf("premier", "a")))
    }
}
