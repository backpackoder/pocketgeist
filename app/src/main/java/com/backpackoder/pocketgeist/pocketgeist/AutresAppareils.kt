package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.os.SystemClock
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap

/**
 * Les IA qui travaillent sur les autres appareils du même compte (29/12/2026), par la liaison du connecteur : chacun dit ce que
 * fait la sienne (jamais son écran), et peut recevoir « pause », « arrêt » ou « non ». Rien ne part sans compte ni connecteur.
 */
object AutresAppareils {
    private const val OUBLI_MS = 5 * 60_000L
    private const val RAPPEL_MS = 2 * 60_000L
    private const val CADENCE_MS = 2_000L
    private const val CADENCE_TEXTE_MS = 5_000L   // seule la phrase a changé : moins pressé (offre gratuite du connecteur)
    private class Vu(val travaux: List<Travaux.Travail>, val a: Long)
    private val vus = ConcurrentHashMap<String, Vu>()
    private var dit = "[]"; private var ditA = 0L; private var ditEtats = ""

    fun travaux(): List<Travaux.Travail> {
        val t = SystemClock.elapsedRealtime()
        return vus.toSortedMap().values.filter { t - it.a < OUBLI_MS }.flatMap { it.travaux }
    }
    fun recevoir(p: JSONObject) {
        val a = p.optJSONObject("appareil") ?: return; val id = a.optString("id"); if (id.isBlank()) return
        val l = Travaux.desAutres(a, p.optJSONArray("travaux"))
        if (l.isEmpty()) vus.remove(id) else vus[id] = Vu(l, SystemClock.elapsedRealtime())
        Pilotage.travauxChanges()
    }
    /** La liaison vient de s'ouvrir : dire ce qui se passe ici, même rien (l'autre sait alors que je sais l'afficher). */
    fun bonjour() { vus.clear(); dit = ""; ditA = 0L; Pilotage.travauxChanges() }
    fun coupee() { vus.clear(); Pilotage.travauxChanges() }

    /** Fil principal, chaque seconde pendant une séance : n'envoie que ce qui a changé, sans dépasser une fois par 2 s (5 s pour une simple phrase). */
    fun dire(c: Context, ici: List<Travaux.Travail>) {
        if (!Connecteur.connecte || Connecteur.compte(c).isBlank()) return
        val t = SystemClock.elapsedRealtime(); val l = Travaux.pourLesAutres(ici); val texte = l.toString()
        if (texte == dit && (l.length() == 0 || t - ditA < RAPPEL_MS)) return
        val etats = Travaux.etats(ici)
        if (t - ditA < (if (etats == ditEtats) CADENCE_TEXTE_MS else CADENCE_MS) && ditA != 0L) { if (!plusTard) { plusTard = true; Pilotage.apres(CADENCE_MS) { plusTard = false; Pilotage.travauxChanges() } }; return }
        if (Connecteur.envoyer(JSONObject().put("travaux", l))) { dit = texte; ditA = t; ditEtats = etats }
    }
    private var plusTard = false

    /** [cle] : « appareil/travail ». */
    fun ordonner(cle: String, quoi: String) {
        Connecteur.envoyer(JSONObject().put("ordre", JSONObject().put("appareil", cle.substringBefore('/')).put("cle", cle.substringAfter('/')).put("quoi", quoi)))
    }
}
