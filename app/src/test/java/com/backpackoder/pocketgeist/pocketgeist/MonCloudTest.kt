package com.backpackoder.pocketgeist.pocketgeist

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Mon cloud : ce que la personne tape, et ce que répond /appairer. */
class MonCloudTest {
    @Test
    fun adresse_tapeeSansSchema_devientHttp() {
        assertEquals("http://100.64.0.1:8045", MonCloud.normaliser(" 100.64.0.1:8045/ "))
        assertEquals("https://cloud.exemple.fr", MonCloud.normaliser("https://cloud.exemple.fr/"))
        assertEquals("", MonCloud.normaliser("   "))
    }

    @Test
    fun adresse_httpSeulementVersUneAdressePrivee() {
        assertTrue(MonCloud.adresseAdmise("http://100.64.0.1:8045"))
        assertTrue(MonCloud.adresseAdmise("http://192.168.1.20:8045"))
        assertTrue(MonCloud.adresseAdmise("http://172.20.0.3:8043"))
        assertTrue(MonCloud.adresseAdmise("https://cloud.exemple.fr"))
        assertFalse(MonCloud.adresseAdmise("http://cloud.exemple.fr:8045"))
        assertFalse(MonCloud.adresseAdmise("http://100.exemple.fr"))
        assertFalse(MonCloud.adresseAdmise("http://8.8.8.8:8045"))
        assertFalse(MonCloud.adresseAdmise("ftp://100.64.0.1"))
    }

    @Test
    fun code_sixChiffres() {
        assertEquals("123456", MonCloud.code("123 456"))
        assertEquals("123456", MonCloud.code("123-456"))
        assertNull(MonCloud.code("12345"))
        assertNull(MonCloud.code("12a456"))
    }

    @Test
    fun pageMonCloud_tireeDeLAdresseDeLEcran() {
        assertEquals("http://100.64.0.1:8045", MonCloud.depuisVoir("http://100.64.0.1:8045/ecran"))
        assertEquals("http://100.64.0.1:8045", MonCloud.depuisVoir("http://100.64.0.1:8045/ecran/?v=main"))
        assertEquals("", MonCloud.depuisVoir("https://bureau.exemple.fr/"))
        assertEquals("", MonCloud.depuisVoir(""))
    }

    @Test
    fun reponseAppairage_lue() {
        val jeton = "a".repeat(64)
        assertEquals(MonCloud.Resultat.OK, MonCloud.lireAppairage(200, """{"adresse":"http://x:8045","distant":"http://x:8043","jeton":"$jeton","nom":"NAS"}"""))
        assertEquals(MonCloud.Resultat.PAS_MONCLOUD, MonCloud.lireAppairage(200, "<html>"))
        assertEquals(MonCloud.Resultat.CODE_FAUX, MonCloud.lireAppairage(401, """{"erreur":"code_faux"}"""))
        assertEquals(MonCloud.Resultat.CODE_PERIME, MonCloud.lireAppairage(401, """{"erreur":"pas_de_code"}"""))
        assertEquals(MonCloud.Resultat.TROP_D_ESSAIS, MonCloud.lireAppairage(429, """{"erreur":"trop_d_essais"}"""))
        assertEquals(MonCloud.Resultat.PAS_MONCLOUD, MonCloud.lireAppairage(404, "introuvable"))
    }
}
