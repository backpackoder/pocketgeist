package com.backpackoder.pocketgeist.service

import java.io.ByteArrayInputStream
import java.io.EOFException
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class LectureHttpTest {
    private fun flux(texte: String) = ByteArrayInputStream(texte.toByteArray(Charsets.UTF_8))

    @Test
    fun limite_plusGrandePourLEnvoiDeFichier() {
        assertEquals(LectureHttp.LIMITE_ENVOI_FICHIER, LectureHttp.limitePour("/files/upload"))
        assertEquals(LectureHttp.LIMITE_ENVOI_FICHIER, LectureHttp.limitePour("/action/files/upload?x=1"))
        assertEquals(LectureHttp.LIMITE_CORPS, LectureHttp.limitePour("/tap"))
        assertEquals(LectureHttp.LIMITE_CORPS, LectureHttp.limitePour("/files/upload/autre"))
    }

    @Test
    fun longueurAnnoncee_verifiee() {
        assertEquals(42, LectureHttp.longueurAnnoncee(" 42 "))
        assertEquals(0, LectureHttp.longueurAnnoncee("0"))
        assertThrows(IllegalArgumentException::class.java) { LectureHttp.longueurAnnoncee("douze") }
        assertThrows(IllegalArgumentException::class.java) { LectureHttp.longueurAnnoncee("-1") }
        assertThrows(CorpsTropGros::class.java) { LectureHttp.longueurAnnoncee("11", limite = 10) }
    }

    @Test
    fun ligne_sansRetourChariot_etNullEnFin() {
        val f = flux("GET /ping HTTP/1.1\r\nHost: x\n\r\n")
        assertEquals("GET /ping HTTP/1.1", LectureHttp.ligne(f))
        assertEquals("Host: x", LectureHttp.ligne(f))
        assertEquals("", LectureHttp.ligne(f))
        assertNull(LectureHttp.ligne(f))
        assertEquals("fin sans saut", LectureHttp.ligne(flux("fin sans saut")))
    }

    @Test
    fun corps_luEnEntier_enUtf8() {
        val texte = "{\"texte\":\"élève 🙂\"}"
        val octets = texte.toByteArray(Charsets.UTF_8)
        // un flux qui ne rend que quelques octets à la fois : le corps est quand même lu en entier
        val lent = object : java.io.InputStream() {
            var i = 0
            override fun read(): Int = if (i < octets.size) octets[i++].toInt() and 0xFF else -1
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                if (i >= octets.size) return -1
                val n = minOf(len, 3, octets.size - i)
                System.arraycopy(octets, i, b, off, n); i += n; return n
            }
        }
        assertEquals(texte, LectureHttp.corps(lent, octets.size))
        assertEquals("", LectureHttp.corps(flux("abc"), 0))
    }

    @Test
    fun corps_couperAvantLaFin_estUneErreur() {
        assertThrows(EOFException::class.java) { LectureHttp.corps(flux("abc"), 10) }
        assertThrows(CorpsTropGros::class.java) { LectureHttp.corps(flux("abc"), 3, limite = 2) }
    }

    @Test
    fun formulaire_decode() {
        assertEquals(listOf("code" to "123 456", "vide" to "", "a" to "b=c"), LectureHttp.formulaire("code=123+456&vide&&a=b%3Dc"))
        assertEquals(emptyList<Pair<String, String>>(), LectureHttp.formulaire("  "))
    }

    @Test
    fun valeurJson_refuseNull() {
        assertEquals(3, LectureHttp.valeurJson("n", 3))
        assertThrows(IllegalArgumentException::class.java) { LectureHttp.valeurJson("n", JSONObject.NULL) }
    }

    @Test
    fun motDuCode() {
        assertEquals("Payload Too Large", LectureHttp.motDuCode(413))
        assertEquals("Error", LectureHttp.motDuCode(418))
    }
}
