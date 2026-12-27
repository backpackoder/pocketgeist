package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PartageDirectTest {
    @Test fun `chaque morceau part de la fin du precedent`() {
        val t = TrajetDoigt(); t.poser(10f, 10f); t.bouger(10f, 40f); t.bouger(10f, 80f)
        val a = t.suivant(100)!!
        assertEquals(listOf(10f to 10f, 10f to 40f, 10f to 80f), a.points); assertFalse(a.fin)
        t.bouger(10f, 120f)
        val b = t.suivant(130)!!
        assertEquals(10f to 80f, b.points.first()); assertEquals(30L, b.dureeMs)
    }
    @Test fun `sans mouvement le doigt reste pose puis se leve`() {
        val t = TrajetDoigt(); t.poser(5f, 5f)
        assertEquals(1, t.suivant(10)!!.points.size); assertNull(t.suivant(26)); assertFalse(t.fini)   // rien à rejouer, toujours posé
        t.lever(); assertTrue(t.suivant(42)!!.fin); assertTrue(t.fini); assertNull(t.suivant(58))
    }
    @Test fun `un toucher bref garde son dernier mouvement`() {
        val t = TrajetDoigt(); t.poser(5f, 5f); t.bouger(5f, 90f); t.lever()
        val m = t.suivant(10)!!
        assertTrue(m.fin); assertEquals(5f to 90f, m.points.last())
    }
    @Test fun `le debit baisse vite et remonte doucement, entre ses bornes`() {
        val d = Debit(3_000_000)
        assertEquals(1_800_000, d.encombre(1_000)); assertEquals(1_800_000, d.calme(2_000)); assertEquals(2_160_000, d.calme(4_000))
        repeat(20) { d.encombre(5_000) }; assertEquals(Debit.MIN, d.valeur)
        for (i in 1..40) d.calme(5_000 + i * 3_000L); assertEquals(Debit.MAX, d.valeur)
    }
}
