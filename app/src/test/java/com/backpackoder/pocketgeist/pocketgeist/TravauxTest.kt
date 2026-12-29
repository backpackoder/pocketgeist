package com.backpackoder.pocketgeist.pocketgeist

import com.backpackoder.pocketgeist.pocketgeist.Travaux.Etat
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Geste
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Lieu
import com.backpackoder.pocketgeist.pocketgeist.Travaux.Travail
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class TravauxTest {
    @Test fun `une phrase qui change n'est pas un changement d'etat`() {
        val t = Travaux.Travail("p-1", Travaux.Lieu.ECRAN, texte = "a")
        org.junit.Assert.assertEquals(Travaux.etats(listOf(t)), Travaux.etats(listOf(t.copy(texte = "b"))))
        org.junit.Assert.assertNotEquals(Travaux.etats(listOf(t)), Travaux.etats(listOf(t.copy(etat = Travaux.Etat.DEMANDE))))
    }
    private fun t(lieu: Lieu, etat: Etat) = Travail("x", lieu, etat = etat)

    @Test fun surUnAutreAppareilOnNePeutQueRalentir() {
        for (l in listOf(Lieu.TELEPHONE, Lieu.PC)) for (e in Etat.entries) {
            val g = Travaux.gestes(t(l, e))
            assertFalse("$l $e", Geste.ACCEPTER in g || Geste.REPRENDRE in g || Geste.REPONDRE in g)
            assertTrue(Geste.VOIR in g)
        }
    }
    @Test fun chaqueTravailPeutEtreArreteOuRefuse() {
        for (l in Lieu.entries) for (e in Etat.entries) assertTrue("$l $e", Travaux.gestes(t(l, e)).any { it == Geste.ARRETER || it == Geste.REFUSER })
    }
    @Test fun leCloudDitSonEtat() {
        fun e(s: String) = Travaux.duCloud("cloud", JSONObject(s), "Cloud")
        assertNull(e("""{"etat":"libre"}""")); assertNull(Travaux.duCloud("cloud", null, "Cloud"))
        assertEquals(Etat.DEMANDE, e("""{"etat":"demande","raison":"Comparer"}""")!!.etat)
        val x = e("""{"etat":"accepte","pause":null,"annonces":["a","b"],"nom":"Salon"}""")!!
        assertEquals(Etat.TRAVAILLE, x.etat); assertEquals("b", x.texte); assertEquals("Salon", x.nomLieu)
        assertEquals("Cloud", e("""{"etat":"accepte","pause":"a_toi","a_toi":"Tape le code"}""")!!.nomLieu)
        assertEquals(Etat.QUESTION, e("""{"etat":"accepte","pause":"question","question":{"texte":"Lequel ?"}}""")!!.etat)
    }
    @Test fun seulsLesTravauxDIciPartentAuxAutres() {
        val l = listOf(t(Lieu.ECRAN, Etat.TRAVAILLE), t(Lieu.FOND, Etat.PAUSE), t(Lieu.CLOUD, Etat.TRAVAILLE), t(Lieu.PC, Etat.DEMANDE))
        assertEquals(2, Travaux.pourLesAutres(l).length())
    }
    @Test fun allerRetourEntreAppareils() {
        val parti = Travaux.pourLesAutres(listOf(Travail("p-1", Lieu.FOND, ia = "Claude", texte = "Compare", etat = Etat.A_TOI)))
        val a = Travaux.desAutres(JSONObject("""{"id":"abc","genre":"pc","nom":"Bureau"}"""), parti).single()
        assertEquals("abc/p-1", a.cle); assertEquals(Lieu.PC, a.lieu); assertEquals("Bureau", a.nomLieu); assertTrue(a.attend)
        assertTrue(Travaux.desAutres(JSONObject("""{"id":""}"""), parti).isEmpty())
        assertTrue(Travaux.desAutres(JSONObject("""{"id":"abc"}"""), JSONArray("""[{"cle":"p","etat":"nimporte"}]""")).isEmpty())
    }
    @Test fun quiALaMainSurLaPage() {
        assertEquals(Travaux.Main.IA, Travaux.main(false, null, false))
        for (r in listOf("manuelle", "utilisateur", "ecran", null)) assertEquals(Travaux.Main.MOI, Travaux.main(true, r, false))
        assertEquals(Travaux.Main.A_TOI, Travaux.main(true, "a_toi", false)); assertEquals(Travaux.Main.QUESTION, Travaux.main(true, "question", false))
        assertEquals(Travaux.Main.ACCORD, Travaux.main(false, null, true))
    }
}
