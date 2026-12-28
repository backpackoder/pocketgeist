package com.backpackoder.pocketgeist.service

import java.io.ByteArrayOutputStream
import java.io.EOFException
import java.io.InputStream
import java.net.URLDecoder
import org.json.JSONObject

/** Le corps d'une requête dépasse la taille permise (réponse 413). */
internal class CorpsTropGros(message: String) : IllegalArgumentException(message)

/**
 * Lecture des requêtes HTTP reçues par le serveur local du téléphone (Pocketgeist, 26/11/2026).
 * Le corps est lu octet par octet jusqu'à la longueur annoncée, puis décodé en UTF-8 ; les lignes d'en-tête
 * sont lues jusqu'au saut de ligne, sans le retour chariot.
 */
internal object LectureHttp {
    const val LIMITE_CORPS = 1 shl 20                 // 1 Mo pour une demande ordinaire
    const val LIMITE_ENVOI_FICHIER = 24 shl 20        // 24 Mo pour l'envoi d'un fichier

    const val LIMITE_LIGNE = 16 shl 10                // une ligne d'en-tête sans fin remplirait la mémoire
    const val LIGNES_MAX = 100

    /** La taille permise selon l'adresse demandée (l'envoi de fichier a droit à plus). */
    fun limitePour(chemin: String): Int {
        val action = chemin.substringBefore('?').trimStart('/').let { if (it.startsWith("action/")) it.drop(7) else it }
        return if (action == "files/upload") LIMITE_ENVOI_FICHIER else LIMITE_CORPS
    }

    /** La valeur d'un en-tête Content-Length, vérifiée (nombre entier, positif, sous la limite). */
    fun longueurAnnoncee(valeur: String, limite: Int = LIMITE_CORPS): Int {
        val n = valeur.trim().toLongOrNull()
        require(n != null && n >= 0) { "Invalid Content-Length" }
        if (n > limite) throw CorpsTropGros("HTTP POST body too large: $n bytes")
        return n.toInt()
    }

    fun motDuCode(code: Int): String = MOTS[code] ?: "Error"

    private val MOTS = mapOf(400 to "Bad Request", 401 to "Unauthorized", 413 to "Payload Too Large", 503 to "Service Unavailable")

    /** Une ligne de la requête, ou null si la connexion est déjà fermée. */
    fun ligne(flux: InputStream): String? {
        val tampon = ByteArrayOutputStream(128)
        while (true) {
            when (val octet = flux.read()) {
                -1 -> return if (tampon.size() == 0) null else String(tampon.toByteArray(), Charsets.ISO_8859_1)
                '\n'.code -> return String(tampon.toByteArray(), Charsets.ISO_8859_1)
                '\r'.code -> Unit
                else -> { if (tampon.size() >= LIMITE_LIGNE) throw CorpsTropGros("HTTP header line too long"); tampon.write(octet) }
            }
        }
    }

    /** Exactement [longueur] octets du corps, en texte UTF-8 ; une connexion coupée avant la fin est une erreur. */
    fun corps(flux: InputStream, longueur: Int, limite: Int = LIMITE_CORPS): String {
        if (longueur <= 0) return ""
        if (longueur > limite) throw CorpsTropGros("HTTP POST body too large: $longueur bytes")
        val octets = ByteArray(longueur)
        var lus = 0
        while (lus < longueur) {
            val n = flux.read(octets, lus, longueur - lus)
            if (n < 0) throw EOFException("Unexpected EOF while reading HTTP body: expected $longueur bytes, got $lus")
            lus += n
        }
        return String(octets, Charsets.UTF_8)
    }

    /** Un corps « a=1&b=deux » en paires clé, valeur (décodées). */
    fun formulaire(texte: String): List<Pair<String, String>> =
        if (texte.isBlank()) emptyList() else texte.split('&').filter { it.isNotEmpty() }.map { morceau ->
            val egal = morceau.indexOf('=')
            if (egal < 0) decoder(morceau) to "" else decoder(morceau.substring(0, egal)) to decoder(morceau.substring(egal + 1))
        }

    private fun decoder(s: String): String = URLDecoder.decode(s, "UTF-8")

    /** Une valeur JSON acceptée comme paramètre ; null est refusé. */
    fun valeurJson(cle: String, valeur: Any): Any {
        require(valeur != JSONObject.NULL) { "JSON null is not allowed for '$cle'" }
        return valeur
    }
}
