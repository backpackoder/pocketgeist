package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.DateFormat
import java.util.Date
import java.util.UUID

/**
 * Pocketgeist : sessions de l'assistant, comme une conversation. Chaque demande s'ajoute à la session en cours ;
 * l'IA répond dans la même session (compte rendu, ou question si elle a besoin d'une décision), et l'utilisateur
 * peut lui répondre : elle garde le fil. « Nouvelle session » repart de zéro, « Historique » rouvre une ancienne.
 * À chaque demande, l'IA reçoit la conversation de la session et un résumé des sessions précédentes.
 * Stockage : fichier privé de l'appli (pg_sessions.json), exclu des sauvegardes ; 200 sessions au plus.
 */
object Sessions {
    private const val FICHIER = "pg_sessions.json"
    private const val MAX_SESSIONS = 200

    const val MOI = "moi"
    const val IA = "ia"
    const val ETAT_EN_COURS = "en_cours"
    const val ETAT_QUESTION = "question"
    const val ETAT_FINIE = "finie"

    /** details : ce que l'IA a fait (actions), non affiché, donné à l'IA pour le contexte et pour pouvoir annuler. */
    class Message(val role: String, val texte: String, val date: Long, val details: String = "")
    /** lieu : où l'IA travaille (Lieux), choisi par la personne pour cette conversation ; vide = l'IA choisit. */
    class Session(val id: String, val debut: Long, var serveurId: String, var etat: String, val messages: MutableList<Message>, var lieu: String = "") {
        val titre: String get() = messages.firstOrNull { it.role == MOI }?.texte?.take(80) ?: ""
    }

    private var cache: MutableList<Session>? = null
    private var courante: String? = null
    var surChangement: (() -> Unit)? = null

    @Synchronized
    private fun toutes(c: Context): MutableList<Session> {
        cache?.let { return it }
        val liste = ArrayList<Session>()
        val f = File(c.filesDir, FICHIER)
        if (f.exists()) try {
            val racine = JSONObject(f.readText())
            courante = racine.optString("courante").ifBlank { null }
            val tab = racine.optJSONArray("sessions") ?: JSONArray()
            for (i in 0 until tab.length()) {
                val s = tab.getJSONObject(i)
                val msgs = java.util.concurrent.CopyOnWriteArrayList<Message>() // lue par l'écran pendant que l'IA écrit
                val m = s.optJSONArray("messages") ?: JSONArray()
                for (j in 0 until m.length()) m.getJSONObject(j).let { msgs.add(Message(it.optString("role"), it.optString("texte"), it.optLong("date"), it.optString("details"))) }
                liste.add(Session(s.optString("id"), s.optLong("debut"), s.optString("serveur"), s.optString("etat"), msgs, s.optString("lieu")))
            }
        } catch (e: Exception) { Journal.ignoree("Sessions.toutes", e) }
        cache = liste
        return liste
    }

    @Synchronized
    private fun enregistrer(c: Context) {
        val liste = toutes(c)
        while (liste.size > MAX_SESSIONS) liste.removeAt(0)
        val tab = JSONArray()
        liste.forEach { s ->
            val m = JSONArray()
            s.messages.forEach { m.put(JSONObject().put("role", it.role).put("texte", it.texte).put("date", it.date).put("details", it.details)) }
            tab.put(JSONObject().put("id", s.id).put("debut", s.debut).put("serveur", s.serveurId).put("etat", s.etat).put("lieu", s.lieu).put("messages", m))
        }
        val f = File(c.filesDir, FICHIER)
        val tmp = File(c.filesDir, "$FICHIER.tmp")
        tmp.writeText(JSONObject().put("courante", courante ?: "").put("sessions", tab).toString())
        tmp.renameTo(f)
    }

    @Synchronized
    fun courante(c: Context): Session? = toutes(c).firstOrNull { it.id == courante }

    @Synchronized
    fun nouvelle(c: Context) { toutes(c); courante = null; lieuSuivant = Lieux.AUTO; enregistrer(c); surChangement?.invoke() }

    /** L'endroit choisi avant le premier message : il ira à la conversation que ce message commence. */
    private var lieuSuivant = Lieux.AUTO

    @Synchronized
    fun lieu(c: Context): String = courante(c)?.lieu ?: lieuSuivant

    /** Le choix vaut pour la conversation ; le serveur repart avec le contexte (l'IA d'un autre endroit a d'autres outils). */
    @Synchronized
    fun choisirLieu(c: Context, id: String, dans: Session? = null) {
        val s = dans ?: courante(c)
        if (s == null) lieuSuivant = id else if (s.lieu != id) { s.lieu = id; s.serveurId = ""; enregistrer(c) }
        surChangement?.invoke()
    }

    /** Efface une session de l'historique (si c'est la session ouverte, on repart sur une nouvelle). */
    @Synchronized
    fun supprimer(c: Context, id: String) {
        toutes(c).removeAll { it.id == id }
        if (courante == id) courante = null
        enregistrer(c); surChangement?.invoke()
    }

    /** Efface tout l'historique de l'assistant. */
    @Synchronized
    fun toutSupprimer(c: Context) { toutes(c).clear(); courante = null; enregistrer(c); surChangement?.invoke() }

    @Synchronized
    fun ouvrir(c: Context, id: String) { toutes(c); courante = id; enregistrer(c); surChangement?.invoke() }

    /** Liste, la plus récente d'abord. */
    @Synchronized
    fun liste(c: Context): List<Session> = toutes(c).filter { it.messages.isNotEmpty() }.reversed()

    /** Remet la conversation [s] en tête, seulement si elle est encore là : supprimée pendant que l'IA travaillait, sa réponse
     *  ne la fait pas revenir dans l'historique (audit du 28/12/2026). */
    internal fun remettreEnTete(liste: MutableList<Session>, s: Session) { if (liste.remove(s)) liste.add(s) }

    /** Ajoute un message à la session en cours (la crée au premier message). */
    @Synchronized
    fun ajouter(c: Context, role: String, texte: String, etat: String? = null, dans: Session? = null, details: String = ""): Session {
        val liste = toutes(c)
        var s = dans ?: courante(c)
        if (s == null) {
            s = Session(UUID.randomUUID().toString(), System.currentTimeMillis(), "", ETAT_EN_COURS, java.util.concurrent.CopyOnWriteArrayList(), lieuSuivant)
            lieuSuivant = Lieux.AUTO
            liste.add(s)
            courante = s.id
        } else {
            remettreEnTete(liste, s) // la session active passe en tête de l'historique
            if (dans == null) courante = s.id
        }
        s.messages.add(Message(role, texte, System.currentTimeMillis(), details))
        if (etat != null) s.etat = etat
        enregistrer(c)
        surChangement?.invoke()
        return s
    }

    @Synchronized
    fun setServeurId(c: Context, s: Session, id: String) { s.serveurId = id; enregistrer(c) }

    /** Conversation de la session (pour l'IA qui n'a pas de mémoire propre). */
    fun conversation(s: Session?, saufDernier: Boolean = true): String {
        val msgs = s?.messages?.let { if (saufDernier) it.dropLast(1) else it } ?: return ""
        return msgs.takeLast(20).joinToString("\n") {
            (if (it.role == MOI) "Propriétaire : " else "Toi (IA) : ") + it.texte.take(600) +
                if (it.details.isNotBlank()) "\n  (actions faites : ${it.details.take(1500)})" else ""
        }
    }

    /** Résumé des sessions précédentes : date, demande, dernière réponse. */
    fun precedentes(c: Context, sauf: Session?, nombre: Int = 10): String {
        val format = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
        return liste(c).filter { it.id != sauf?.id }.take(nombre).joinToString("\n") { s ->
            val reponse = s.messages.lastOrNull { it.role == IA }?.texte?.take(200) ?: "(sans réponse)"
            "- ${format.format(Date(s.debut))} : « ${s.titre} » → $reponse"
        }
    }
}
