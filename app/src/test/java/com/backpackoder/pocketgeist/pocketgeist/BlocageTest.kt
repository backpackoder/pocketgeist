package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Test

class BlocageTest {
    @Test fun filPrincipalDansUneTrace() {
        val trace = listOf("----- pid 12 -----", "\"Signal Catcher\" daemon prio=10", "  at x.Y.z(Y.kt:1)", "", "\"main\" prio=5 tid=1 Blocked", "  | group=\"main\" sCount=1",
            "  at a.B.c(B.kt:9)", "  - waiting to lock <0x1> held by thread 7", "", "\"autre\" prio=5", "  at d.E.f(E.kt:2)")
        assertEquals(listOf("\"main\" prio=5 tid=1 Blocked", "at a.B.c(B.kt:9)", "- waiting to lock <0x1> held by thread 7"), Coupures.filPrincipal(trace.asSequence()))
        assertEquals(emptyList<String>(), Coupures.filPrincipal(sequenceOf("rien")))
    }
    @Test fun pileCourte() = assertEquals(listOf("B.c:9"), VeilleurFil.resume(arrayOf(StackTraceElement("a.B", "c", "B.kt", 9))))
    @Test fun seulementUnePageWebFigee() {
        fun e(c: String, natif: Boolean = false) = StackTraceElement(c, "m", null, if (natif) -2 else 1)
        assertEquals(true, VeilleurFil.attendUnePage(arrayOf(e("J.N", true), e("org.chromium.viz.X"), e("android.view.Choreographer"))))
        assertEquals(false, VeilleurFil.attendUnePage(arrayOf(e("android.os.BinderProxy", true), e("android.view.X"))))
        assertEquals(false, VeilleurFil.attendUnePage(arrayOf(e("org.chromium.viz.X"))))   // il travaille, il n'attend pas
        assertEquals(false, VeilleurFil.attendUnePage(emptyArray()))
    }
    @Test fun unePageTropLourdeNeSeRelancePasSansFin() {
        val r = PageNavigateur.Rechutes()
        assertEquals(listOf(false, true, true, false), listOf(1_000L, 5_000L, 14_000L, 30_000L).map(r::encore))
    }
}
