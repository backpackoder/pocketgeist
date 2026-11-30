package com.backpackoder.pocketgeist.pocketgeist

import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Journal de diagnostic des séances (décidé le 05/11/2026) : chaque action d'une IA (nom, durée, réussite ou erreur),
 * les pauses, reprises, accords et refus. Jamais le contenu de l'écran ni le texte tapé. Gardé sur le téléphone
 * seulement (fichier de l'appli, 2 Mo au plus) ; lisible par l'action « journal » de l'API locale (avec son jeton),
 * pour que le serveur de la personne, si elle en a un, repère les échecs.
 */
object Journal {
    private const val FICHIER = "journal-diagnostic.jsonl"
    private const val MAX = 2_000_000L
    private val verrou = Any()

    private fun fichier(): File? = Pilotage.contexte()?.filesDir?.let { File(it, FICHIER) }

    private val fil = java.util.concurrent.Executors.newSingleThreadExecutor() // jamais d'écriture sur le fil de l'écran

    fun note(type: String, vararg champs: Pair<String, Any?>) {
        val t = System.currentTimeMillis()
        fil.execute {
            try {
                val o = JSONObject().put("t", t).put("type", type)
                for ((k, v) in champs) if (v != null) o.put(k, if (v is String) v.take(400) else v)
                val f = fichier() ?: return@execute
                synchronized(verrou) {
                    f.appendText(o.toString() + "\n")
                    if (f.length() > MAX) { // on garde la moitié la plus récente
                        val lignes = f.readLines()
                        f.writeText(lignes.drop(lignes.size / 2).joinToString("\n", postfix = "\n"))
                    }
                }
            } catch (_: Exception) {}
        }
    }

    /** Entrées depuis [depuis] (millisecondes), 2000 au plus. */
    fun lire(depuis: Long): JSONObject {
        val sortie = JSONArray()
        try {
            val f = fichier()
            if (f != null && f.exists()) synchronized(verrou) {
                for (l in f.readLines()) {
                    val o = try { JSONObject(l) } catch (_: Exception) { continue }
                    if (o.optLong("t") > depuis) sortie.put(o)
                }
            }
        } catch (_: Exception) {}
        val n = sortie.length()
        val fin = JSONArray()
        for (i in maxOf(0, n - 2000) until n) fin.put(sortie.get(i))
        return JSONObject().put("entrees", fin).put("tronque", n > 2000)
    }
}
