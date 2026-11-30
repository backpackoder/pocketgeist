package com.backpackoder.pocketgeist.core

import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import io.mockk.every
import io.mockk.mockk
import io.mockk.mockkObject
import io.mockk.unmockkObject
import io.mockk.verify
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** L'état de l'écran lu par l'IA : sans service d'accessibilité, et avec des fenêtres posées par-dessus. */
class StateRepositoryHeadlessTest {
    @Test
    fun sansService_rienNeSeLitNiNeSEcrit() {
        val r = StateRepository(service = null)
        assertFalse(r.hasAccessibilityService)
        assertFalse(r.hasActiveRoot())
        assertTrue(r.getVisibleElements().isEmpty())
        assertNull(r.getFullTree(filter = true))
        assertFalse(r.inputText("bonjour", clear = true))
        assertNull(r.getPhoneState().packageName)
    }

    private fun noeud(fenetre: Int) = mockk<AccessibilityNodeInfo>(relaxed = true).also { every { it.windowId } returns fenetre }

    private fun fenetre(id: Int, couche: Int, racine: AccessibilityNodeInfo) = mockk<AccessibilityWindowInfo>(relaxed = true).also {
        every { it.id } returns id; every { it.layer } returns couche
        every { it.type } returns AccessibilityWindowInfo.TYPE_APPLICATION; every { it.root } returns racine
    }

    private fun service(active: AccessibilityNodeInfo, fenetres: List<AccessibilityWindowInfo>) =
        mockk<PocketgeistAccessibilityService>(relaxed = true).also {
            every { it.rootInActiveWindow } returns active; every { it.windows } returns fenetres
        }

    @Test
    fun arbreComplet_menuParDessusAjouteCommeEnfant() {
        val appli = noeud(1); val menu = noeud(2)
        mockkObject(AccessibilityTreeBuilder)
        try {
            every { AccessibilityTreeBuilder.buildFullAccessibilityTreeJson(appli, any()) } returns JSONObject().put("nom", "appli")
            every { AccessibilityTreeBuilder.buildFullAccessibilityTreeJson(menu, any()) } returns JSONObject().put("nom", "menu")
            val arbre = StateRepository(service(appli, listOf(fenetre(1, 3, appli), fenetre(2, 7, menu)))).getFullTree(filter = false)!!
            assertEquals("appli", arbre.getString("nom"))
            assertEquals("menu", arbre.getJSONArray("children").getJSONObject(0).getString("nom"))
        } finally {
            unmockkObject(AccessibilityTreeBuilder)
        }
    }

    @Test
    fun fenetreActive_presente_etLiberee() {
        val appli = noeud(1)
        assertTrue(StateRepository(service(appli, listOf(fenetre(1, 3, appli)))).hasActiveRoot())
        verify { appli.recycle() }
    }
}
