package com.backpackoder.pocketgeist.input

import android.view.inputmethod.ExtractedText
import android.view.inputmethod.InputConnection
import io.mockk.every
import io.mockk.mockk
import org.junit.Assert.assertEquals
import org.junit.Test

class SaisieClavierTest {
    /** Un faux champ : son texte, sa sélection ; il prend ce qu'on lui envoie comme un vrai champ. */
    private class Champ(var texte: String, var debut: Int = texte.length, var fin: Int = debut) {
        var lisible = true
        var compositionOk = true
        var envoiLeve = false
        var envoiRefuse = false
        var ajoutInvisible = ""
        var montrePartiel = false
        var envois = 0

        fun connexion(): InputConnection = mockk<InputConnection>(relaxed = true).also { c ->
            every { c.finishComposingText() } answers { compositionOk }
            every { c.getExtractedText(any(), any()) } answers {
                if (!lisible) null else ExtractedText().apply {
                    text = this@Champ.texte
                    startOffset = 0
                    partialStartOffset = if (montrePartiel) 0 else -1
                    selectionStart = debut
                    selectionEnd = fin
                }
            }
            every { c.getTextAfterCursor(any(), any()) } answers { texte.substring(maxOf(debut, fin)) }
            every { c.setSelection(any(), any()) } answers { debut = firstArg(); fin = secondArg(); true }
            every { c.commitText(any(), any()) } answers {
                envois++
                if (envoiLeve) throw IllegalStateException("champ parti")
                if (envoiRefuse) return@answers false
                val t = firstArg<CharSequence>().toString()
                texte = texte.replaceRange(minOf(debut, fin), maxOf(debut, fin), t) + ajoutInvisible
                debut = minOf(debut, fin) + t.length; fin = debut
                true
            }
        }
    }

    private fun saisie(champ: Champ, numero: () -> Long = { 1L }): SaisieClavier {
        val c = champ.connexion()
        return SaisieClavier(connexion = { c }, numeroDuChamp = numero, attendre = {})
    }

    @Test
    fun remplacerTout_verifie() {
        val champ = Champ("ancien texte")
        assertEquals(IssueSaisie.VERIFIEE, saisie(champ).ecrire("nouveau", remplacerTout = true))
        assertEquals("nouveau", champ.texte)
    }

    @Test
    fun ajouterAuCurseur_verifie() {
        val champ = Champ("Bonjour !", debut = 7)
        assertEquals(IssueSaisie.VERIFIEE, saisie(champ).ecrire(" Thomas", remplacerTout = false))
        assertEquals("Bonjour Thomas !", champ.texte)
    }

    @Test
    fun remplaceLaSelection() {
        val champ = Champ("un deux trois", debut = 3, fin = 7)
        assertEquals(IssueSaisie.VERIFIEE, saisie(champ).ecrire("2", remplacerTout = false))
        assertEquals("un 2 trois", champ.texte)
    }

    @Test
    fun effacer() {
        val champ = Champ("à effacer")
        assertEquals(IssueSaisie.VERIFIEE, saisie(champ).ecrire("", remplacerTout = true))
        assertEquals("", champ.texte)
    }

    @Test
    fun caracteresInvisiblesAjoutesParLeChamp_neComptentPas() {
        val champ = Champ("").apply { ajoutInvisible = "​" }
        assertEquals(IssueSaisie.VERIFIEE, saisie(champ).ecrire("salut", remplacerTout = true))
    }

    @Test
    fun champQuiChangePendantLaSaisie_onSArrete() {
        val champ = Champ("x")
        var n = 0L
        // le numéro change après la première lecture : la saisie s'arrête sans écrire
        assertEquals(IssueSaisie.CHAMP_CHANGE, saisie(champ) { n++ }.ecrire("texte", remplacerTout = true))
        assertEquals(0, champ.envois)
    }

    @Test
    fun envoiQuiEchoue_issueIncertaine_sansRetaper() {
        val champ = Champ("x").apply { envoiLeve = true }
        assertEquals(IssueSaisie.INCERTAINE, saisie(champ).ecrire("texte", remplacerTout = true))
        assertEquals(1, champ.envois)
    }

    @Test
    fun champIllisible_envoyeSansVerifier() {
        val champ = Champ("début ").apply { lisible = false }
        assertEquals(IssueSaisie.NON_VERIFIEE, saisie(champ).ecrire("fin", remplacerTout = false))
    }

    @Test
    fun remplacerToutSansVoirTouLeChamp_refuse_apresDeuxEssais() {
        val champ = Champ("long texte").apply { montrePartiel = true }
        assertEquals(IssueSaisie.REFUSEE, saisie(champ).ecrire("court", remplacerTout = true))
        assertEquals("long texte", champ.texte)
    }

    @Test
    fun compositionImpossible_etRemplacerTout_refuse() {
        val champ = Champ("x").apply { compositionOk = false }
        assertEquals(IssueSaisie.REFUSEE, saisie(champ).ecrire("y", remplacerTout = true))
        assertEquals(0, champ.envois)
    }

    @Test
    fun champQuiRefuse_deuxEssaisPuisRefuse() {
        val champ = Champ("x").apply { envoiRefuse = true }
        assertEquals(IssueSaisie.REFUSEE, saisie(champ).ecrire("y", remplacerTout = true))
        assertEquals(2, champ.envois)
    }

    @Test
    fun pasDeChamp_refuse() {
        val s = SaisieClavier(connexion = { null }, numeroDuChamp = { 1L }, attendre = {})
        assertEquals(IssueSaisie.REFUSEE, s.ecrire("y", remplacerTout = true))
    }
}
