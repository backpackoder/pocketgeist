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

    /** Donné au démarrage de l'appli : une coupure du service se note aussi quand il ne tourne pas. */
    @Volatile var appli: android.content.Context? = null
    private fun fichier(): File? = (appli ?: Pilotage.contexte())?.filesDir?.let { File(it, FICHIER) }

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

    // ---- Erreurs sans conséquence immédiate : notées une fois par heure et par endroit, avec leur nombre ----
    private const val UNE_HEURE = 3_600_000L
    private class Vue(var le: Long, var nombre: Int)
    private val vues = HashMap<String, Vue>()

    /** Nombre d'erreurs à noter maintenant (0 : déjà notée il y a moins d'une heure). */
    internal fun aNoter(cle: String, maintenant: Long): Int = synchronized(vues) {
        val v = vues.getOrPut(cle) { Vue(-UNE_HEURE, 0) }
        v.nombre++
        if (maintenant - v.le < UNE_HEURE) 0 else v.nombre.also { v.le = maintenant; v.nombre = 0 }
    }

    /** Une erreur que l'appli surmonte : l'endroit et son type, jamais son message (il peut citer l'écran ou un texte). */
    fun ignoree(ou: String, e: Throwable) {
        val quoi = e.javaClass.simpleName
        val n = aNoter("$ou $quoi", android.os.SystemClock.elapsedRealtime())
        if (n > 0) note("ignoree", "ou" to ou, "quoi" to quoi, "nombre" to n)
    }

    // ---- Une IA qui attend rappelle la même action toutes les 2 s : une ligne au début, une à la fin avec le nombre ----
    private var attendue = ""; private var rappels = 0; private var attendueLe = 0L

    /** true : même action, même attente que la précédente, il y a moins d'une minute (elle est comptée, pas notée). */
    @Synchronized
    fun memeAttente(action: String, session: String?, erreur: String?, maintenant: Long): Boolean {
        val cle = if (erreur?.startsWith("PAUSE") == true) "$action|$session|$erreur" else ""
        if (cle.isNotEmpty() && cle == attendue && maintenant - attendueLe < 60_000L) { rappels++; attendueLe = maintenant; return true }
        if (rappels > 0) note("attente_repetee", "action" to attendue.substringBefore('|'), "rappels" to rappels)
        attendue = cle; rappels = 0; attendueLe = maintenant
        return false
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
