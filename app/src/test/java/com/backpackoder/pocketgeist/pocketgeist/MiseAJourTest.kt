package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MiseAJourTest {
    private val sha = "a".repeat(64)
    private fun json(adresse: String = "pocketgeist-1.49.0.apk", empreinte: String = sha, code: Int = 167) =
        """{"android":{"code":$code,"nom":"1.49.0","adresse":"$adresse","sha256":"$empreinte","taille":7000000}}"""

    @Test
    fun adresseRelative_completeeParLeSite() {
        val v = MiseAJour.lireVersions(json(), "https://pocketgeist.pages.dev")!!
        assertEquals("https://pocketgeist.pages.dev/pocketgeist-1.49.0.apk", v.adresse)
        assertEquals(167, v.code)
    }

    @Test
    fun adresseNonChiffree_refusee() = assertNull(MiseAJour.lireVersions(json("http://exemple.org/a.apk"), "https://pocketgeist.pages.dev"))

    @Test
    fun empreinteInvalide_refusee() = assertNull(MiseAJour.lireVersions(json(empreinte = "xyz"), "https://pocketgeist.pages.dev"))

    @Test
    fun fichierIllisible_null() {
        assertNull(MiseAJour.lireVersions("pas du json", "https://pocketgeist.pages.dev"))
        assertNull(MiseAJour.lireVersions("""{"pc":{}}""", "https://pocketgeist.pages.dev"))
    }

    @Test
    fun seulementUneVersionPlusRecente() {
        val v = MiseAJour.lireVersions(json(), "https://pocketgeist.pages.dev")
        assertEquals(167, MiseAJour.plusRecente(v, 166)?.code)
        assertNull(MiseAJour.plusRecente(v, 167))
        assertNull(MiseAJour.plusRecente(v, 200))
    }
}
