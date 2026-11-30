package com.backpackoder.pocketgeist.input

import android.view.inputmethod.ExtractedTextRequest
import android.view.inputmethod.InputConnection

/** Ce qu'est devenu le texte envoyé au champ. */
internal enum class IssueSaisie {
    VERIFIEE,       // le champ contient exactement ce qui était voulu
    REFUSEE,        // le champ n'a pas pris le texte (rien n'a changé) : on peut essayer autrement
    NON_VERIFIEE,   // le champ a pris le texte mais on ne peut pas relire le résultat
    INCERTAINE,     // l'envoi a échoué en cours de route : le texte est peut-être arrivé
    CHAMP_CHANGE,   // la personne ou l'appli est passée à un autre champ pendant la saisie
}

/**
 * Le texte tapé par le clavier de Pocketgeist dans le champ qui a le focus (Pocketgeist, 26/11/2026).
 *
 * On lit le champ, on place la sélection (tout le champ pour remplacer, sinon la sélection ou le curseur), on envoie le
 * texte, puis on relit le champ pour vérifier. Deux essais au plus quand le champ ne répond pas. Si le champ change
 * pendant la saisie (numéro de champ différent), on s'arrête aussitôt : écrire ailleurs serait pire que ne rien écrire.
 */
internal class SaisieClavier(
    private val connexion: () -> InputConnection?,
    private val numeroDuChamp: () -> Long,
    private val attendre: (Long) -> Unit,
    private val delai: Long = 100L,
) {
    private class Etat(
        val texte: String,
        val decalage: Int,          // position du texte lu dans le champ
        val partiel: Int,           // -1 : le champ a rendu tout ce qu'il contient
        val selDebut: Int,
        val selFin: Int,
        val finConfirmee: Boolean,  // rien après ce qui a été lu (nécessaire pour tout remplacer)
    ) {
        val complet get() = partiel == -1
        val champEntier get() = decalage == 0 && complet && finConfirmee
        val selMin get() = minOf(selDebut, selFin)
        val selMax get() = maxOf(selDebut, selFin)
    }

    fun ecrire(texte: String, remplacerTout: Boolean): IssueSaisie {
        val champ = numeroDuChamp()
        repeat(ESSAIS) { n ->
            essayer(texte, remplacerTout, champ)?.let { return it }
            if (n < ESSAIS - 1) attendre(delai)
        }
        return IssueSaisie.REFUSEE
    }

    /** Un essai ; null : le champ n'a pas répondu, on peut réessayer. */
    private fun essayer(texte: String, remplacerTout: Boolean, champ: Long): IssueSaisie? {
        val change = { numeroDuChamp() != champ }
        if (change()) return IssueSaisie.CHAMP_CHANGE
        val c = sur { connexion() } ?: return null
        if (change()) return IssueSaisie.CHAMP_CHANGE

        // une saisie en cours de composition (prédiction) est d'abord validée telle quelle
        if (sur { c.finishComposingText() } != true) {
            return if (!remplacerTout) envoyerSansRelire(c, texte, change) else if (change()) IssueSaisie.CHAMP_CHANGE else null
        }
        if (change()) return IssueSaisie.CHAMP_CHANGE

        val avant = lire(c, remplacerTout)
            ?: return if (!remplacerTout) envoyerSansRelire(c, texte, change) else null
        if (remplacerTout && !avant.champEntier) return null // pas sûr de tout voir : on ne remplace pas à l'aveugle

        val debut = avant.decalage + if (remplacerTout) 0 else avant.selMin
        val fin = avant.decalage + if (remplacerTout) avant.texte.length else avant.selMax
        val attendu = if (remplacerTout) texte else avant.texte.replaceRange(avant.selMin, avant.selMax, texte)
        if (sur { c.setSelection(debut, fin) } != true) return if (change()) IssueSaisie.CHAMP_CHANGE else null
        if (change()) return IssueSaisie.CHAMP_CHANGE

        val pris = try {
            c.commitText(texte, 1)
        } catch (_: Exception) {
            return if (change()) IssueSaisie.CHAMP_CHANGE else IssueSaisie.INCERTAINE
        }
        if (!pris) return if (change()) IssueSaisie.CHAMP_CHANGE else null

        attendre(delai) // le champ met à jour son contenu
        if (change()) return IssueSaisie.CHAMP_CHANGE
        val apres = sur { connexion() }?.let { lire(it, remplacerTout) }
        if (change()) return IssueSaisie.CHAMP_CHANGE
        val relisible = apres != null &&
            (if (remplacerTout) apres.champEntier else avant.complet && apres.complet && avant.decalage == apres.decalage)
        return if (relisible && pareil(apres!!.texte, attendu, texte)) IssueSaisie.VERIFIEE else IssueSaisie.NON_VERIFIEE
    }

    /** Le champ ne se laisse pas lire : on envoie le texte tel quel, sans pouvoir vérifier. */
    private fun envoyerSansRelire(c: InputConnection, texte: String, change: () -> Boolean): IssueSaisie? {
        if (change()) return IssueSaisie.CHAMP_CHANGE
        val pris = try {
            c.commitText(texte, 1)
        } catch (_: Exception) {
            return if (change()) IssueSaisie.CHAMP_CHANGE else IssueSaisie.INCERTAINE
        }
        if (change()) return IssueSaisie.CHAMP_CHANGE
        return if (pris) IssueSaisie.NON_VERIFIEE else null
    }

    private fun lire(c: InputConnection, finNecessaire: Boolean): Etat? = sur {
        val x = c.getExtractedText(ExtractedTextRequest(), 0) ?: return@sur null
        val t = x.text?.toString() ?: ""
        if (x.selectionStart !in 0..t.length || x.selectionEnd !in 0..t.length) return@sur null
        val fin = !finNecessaire || (x.startOffset == 0 && x.partialStartOffset == -1 && rienApres(c, t, maxOf(x.selectionStart, x.selectionEnd)))
        Etat(t, x.startOffset, x.partialStartOffset, x.selectionStart, x.selectionEnd, fin)
    }

    /** Ce qui suit le curseur dans le champ est bien la fin de ce qu'on a lu (le champ n'est pas plus long). */
    private fun rienApres(c: InputConnection, t: String, curseur: Int): Boolean {
        val lu = t.substring(curseur)
        val reel = c.getTextAfterCursor(lu.length + 1, 0)?.toString() ?: return false
        return reel == lu
    }

    /** Les caractères invisibles qu'ajoutent certains champs ne comptent pas, sauf si on les a tapés exprès. */
    private fun pareil(reel: String, attendu: String, tape: String): Boolean =
        if (tape.any { it in INVISIBLES }) reel == attendu else reel.filterNot { it in INVISIBLES } == attendu.filterNot { it in INVISIBLES }

    private inline fun <T> sur(lire: () -> T?): T? = try { lire() } catch (_: Exception) { null }

    private companion object {
        const val ESSAIS = 2
        val INVISIBLES = setOf('​', '﻿')
    }
}
