package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Défauts trouvés par le troisième audit (28/12/2026). */
class Audit3Test {
    private fun session(id: String) = Sessions.Session(id, 0L, "", Sessions.ETAT_EN_COURS, ArrayList())

    @Test fun `une conversation supprimee ne revient pas avec la reponse de l'IA`() {
        val a = session("a"); val b = session("b")
        val liste = mutableListOf(a, b)
        Sessions.remettreEnTete(liste, a); assertEquals(listOf("b", "a"), liste.map { it.id })
        liste.remove(a)
        Sessions.remettreEnTete(liste, a); assertEquals(listOf("b"), liste.map { it.id })
    }
    @Test fun `un modele Claude inconnu compte au tarif le plus cher`() {
        assertEquals(10.0, Conso.coutClaude("claude-nouveau-9", 1_000_000, 0, 0), 1e-9)
        assertEquals(4.0, Conso.coutClaude("claude-opus-5-6", 1_000_000, 0, 0), 1e-9)
        assertEquals(1.0, Conso.coutClaude("claude-haiku-4-5-20251001", 1_000_000, 0, 0), 1e-9)
    }
    @Test fun `Haiku coute plus cher au dela de cent mille tokens`() {
        assertEquals(0.009, Conso.coutClaude("claude-haiku-5-5", 90_000, 0, 0), 1e-9)
        assertEquals(0.055, Conso.coutClaude("claude-haiku-5-5", 110_000, 0, 0), 1e-9)
    }
    @Test fun `une autorisation deja posee ou pas encore lue n'est pas reposee`() {
        assertTrue(Regles.droitDejaPose("envoi_ia", null, true, "envoi_ia"))
        assertTrue(Regles.droitDejaPose(null, "envoi_ia", false, "envoi_ia"))
        assertFalse(Regles.droitDejaPose(null, "envoi_ia", true, "envoi_ia"))
        assertFalse(Regles.droitDejaPose("mdp_ia", "envoi_ia", false, "envoi_ia"))
    }

    @org.junit.Test
    fun `le dossier des applis est protege quelle que soit la casse`() {
        val r = "/storage/emulated/0"
        org.junit.Assert.assertTrue(Fichiers.dossierDesApplis(r, "$r/Android/media/x.db"))
        org.junit.Assert.assertTrue(Fichiers.dossierDesApplis(r, "$r/android/MEDIA/x.db"))
        org.junit.Assert.assertFalse(Fichiers.dossierDesApplis(r, "$r/Download/Android/x.db"))
    }

    @org.junit.Test
    fun `lister un dossier ne prend pas son voisin`() {
        org.junit.Assert.assertTrue(Fichiers.dansDossier("DCIM/Mes_photos/", "DCIM/Mes_photos"))
        org.junit.Assert.assertTrue(Fichiers.dansDossier("dcim/mes_photos/2026/", "/DCIM/Mes_photos/"))
        org.junit.Assert.assertFalse(Fichiers.dansDossier("DCIM/Mes photos/", "DCIM/Mes_photos"))
    }

    @org.junit.Test
    fun `une ligne d'en-tete sans fin est refusee`() {
        val flux = java.io.ByteArrayInputStream(ByteArray(40_000) { 65 })
        org.junit.Assert.assertThrows(IllegalArgumentException::class.java) { com.backpackoder.pocketgeist.service.LectureHttp.ligne(flux) }
    }

    @org.junit.Test
    fun `le code d'appairage reste en chiffres latins`() {
        val avant = java.util.Locale.getDefault()
        try {
            java.util.Locale.setDefault(java.util.Locale.forLanguageTag("ar-EG-u-nu-arab"))
            org.junit.Assert.assertTrue(java.lang.String.format("%06d", 1) != "000001") // la langue change bien les chiffres
            org.junit.Assert.assertTrue(Appairage.demarrer().all { it in '0'..'9' })
        } finally { java.util.Locale.setDefault(avant); Appairage.arreter() }
    }
}
