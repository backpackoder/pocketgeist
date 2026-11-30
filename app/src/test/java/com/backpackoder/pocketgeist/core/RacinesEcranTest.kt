package com.backpackoder.pocketgeist.core

import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import org.junit.Assert.assertEquals
import org.junit.Test

class RacinesEcranTest {
    private val APPLI = AccessibilityWindowInfo.TYPE_APPLICATION
    private val SYSTEME = AccessibilityWindowInfo.TYPE_SYSTEM
    private val CLAVIER = AccessibilityWindowInfo.TYPE_INPUT_METHOD

    private fun noeud(fenetre: Int) = mockk<AccessibilityNodeInfo>(relaxed = true).also { every { it.windowId } returns fenetre }

    private fun fenetre(id: Int, couche: Int, type: Int, racine: AccessibilityNodeInfo?) =
        mockk<AccessibilityWindowInfo>(relaxed = true).also {
            every { it.id } returns id
            every { it.layer } returns couche
            every { it.type } returns type
            every { it.root } returns racine
        }

    private fun service(active: AccessibilityNodeInfo?, fenetres: List<AccessibilityWindowInfo>?) =
        mockk<PocketgeistAccessibilityService>(relaxed = true).also {
            every { it.rootInActiveWindow } returns active
            every { it.windows } returns fenetres
        }

    @Test
    fun fenetreActive_puisLesFenetresDAppliAuDessus() {
        val active = noeud(1)
        val menu = noeud(2)
        val clavier = noeud(3)
        val dessous = noeud(4)
        val fenetres = listOf(
            fenetre(1, 5, APPLI, active),
            fenetre(2, 8, APPLI, menu),
            fenetre(3, 9, CLAVIER, clavier),     // pas une fenêtre d'appli : pas lue
            fenetre(4, 2, APPLI, dessous),       // sous la fenêtre active : pas lue
        )
        val r = RacinesEcran.lire(service(active, fenetres))
        assertEquals(listOf(1 to 5, 2 to 8), r.map { it.fenetre to it.couche })
        fenetres.forEach { verify { it.recycle() } }
    }

    @Test
    fun sansFenetreActive_lesApplisAvantLeSysteme_deHautEnBas() {
        val fenetres = listOf(
            fenetre(10, 3, SYSTEME, noeud(10)),
            fenetre(11, 1, APPLI, noeud(11)),
            fenetre(12, 4, APPLI, noeud(12)),
            fenetre(13, 7, CLAVIER, noeud(13)),
        )
        val r = RacinesEcran.lire(service(null, fenetres))
        assertEquals(listOf(12, 11, 10), r.map { it.fenetre })
    }

    @Test
    fun coucheDeLaFenetreActiveIntrouvable_laFenetreActiveSeule() {
        val active = noeud(1)
        val r = RacinesEcran.lire(service(active, listOf(fenetre(2, 8, APPLI, noeud(2)))))
        assertEquals(listOf(1), r.map { it.fenetre })
    }

    @Test
    fun listeDesFenetresIllisible_laFenetreActiveSeule() {
        val active = noeud(1)
        val svc = service(active, null)
        assertEquals(listOf(1), RacinesEcran.lire(svc).map { it.fenetre })
        val svc2 = mockk<PocketgeistAccessibilityService>(relaxed = true)
        every { svc2.rootInActiveWindow } returns active
        every { svc2.windows } throws IllegalStateException("fenêtres en cours de changement")
        assertEquals(listOf(1), RacinesEcran.lire(svc2).map { it.fenetre })
    }

    @Test
    fun memeFenetreDeuxFois_luUneSeuleFois_etLeDoubleLibere() {
        val active = noeud(1)
        val double = noeud(2)
        val fenetres = listOf(fenetre(1, 5, APPLI, active), fenetre(2, 8, APPLI, noeud(2)), fenetre(2, 8, APPLI, double))
        val r = RacinesEcran.lire(service(active, fenetres))
        assertEquals(listOf(1, 2), r.map { it.fenetre })
    }

    @Test
    fun fenetreQuiDisparaitPendantLaLecture_sautee() {
        val active = noeud(1)
        val partie = mockk<AccessibilityWindowInfo>(relaxed = true)
        every { partie.id } throws IllegalStateException("disparue")
        val r = RacinesEcran.lire(service(active, listOf(fenetre(1, 5, APPLI, active), partie, fenetre(3, 6, APPLI, noeud(3)))))
        assertEquals(listOf(1, 3), r.map { it.fenetre })
    }
}
