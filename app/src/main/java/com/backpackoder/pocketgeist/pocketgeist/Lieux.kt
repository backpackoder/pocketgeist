package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import com.backpackoder.pocketgeist.R
import org.json.JSONArray

/**
 * Où l'IA travaille pour une demande écrite dans Pocketgeist (27/12/2026) : ce téléphone, un navigateur du cloud de la
 * personne, ou son PC (par son serveur). Par défaut, l'IA choisit d'après la demande ; la personne peut fixer l'endroit
 * pour la conversation. Les noms sont ceux de la page Appareils.
 */
object Lieux {
    /** L'IA choisit d'après la demande. */
    const val AUTO = ""
    const val ICI = "telephone"
    const val NAV = "nav:"
    const val PC = "pc:"

    class Lieu(val id: String, val nom: String, val icone: Int, val enLigne: Boolean)

    private class Vu(val id: String, val nom: String)
    @Volatile private var navigateurs: List<Vu> = emptyList()
    @Volatile private var cloudRepond = true
    @Volatile private var ordinateurs: List<Pair<Vu, Boolean>> = emptyList()

    fun navigateur(lieu: String): String? = lieu.takeIf { it.startsWith(NAV) }?.removePrefix(NAV)

    /** Les endroits possibles, celui-ci d'abord ; le PC seulement si c'est le serveur de la personne qui fait travailler l'IA. */
    fun liste(c: Context): List<Lieu> {
        val l = arrayListOf(Lieu(ICI, c.getString(R.string.pg_lieu_ici), R.drawable.ic_t_tel, true))
        if (Distant.relie(c)) {
            val cloud = MonCloud.nom(c).ifBlank { c.getString(R.string.pg_app_cloud_titre) }
            l += Lieu(NAV + "navigateur", c.getString(R.string.pg_lieu_navigateur, cloud), R.drawable.ic_t_globe, cloudRepond)
            for (n in navigateurs) if (n.id != "navigateur") l += Lieu(NAV + n.id, "$cloud · " + n.nom.ifBlank { n.id }, R.drawable.ic_t_globe, cloudRepond)
        }
        if (FournisseurIA.lire(c).type == FournisseurIA.Type.SERVEUR)
            for ((o, enLigne) in ordinateurs) l += Lieu(o.id, o.nom, R.drawable.ic_t_pc, enLigne)
        return l
    }

    fun trouver(c: Context, id: String): Lieu? = liste(c).firstOrNull { it.id == id }
    fun nom(c: Context, id: String): String = if (id == AUTO) c.getString(R.string.pg_lieu_auto) else trouver(c, id)?.nom ?: id.substringAfter(':')

    /** Relit ce qui est allumé (réseau : jamais sur le fil de l'écran). Vrai si la liste a changé. */
    fun relire(c: Context): Boolean {
        val avant = liste(c).map { it.id to (it.nom to it.enLigne) }
        if (Distant.relie(c)) {
            val r = Distant.navigateursCloud(c)
            cloudRepond = !r.has("erreur")
            r.optJSONArray("navigateurs")?.let { t -> navigateurs = objets(t).map { Vu(it.optString("navigateur"), it.optString("nom")) } }
        }
        val r = FournisseurIA.lire(c)
        if (r.type == FournisseurIA.Type.SERVEUR && r.configure) {
            // un serveur qui ne répond pas : la liste connue reste, éteinte
            val e = runCatching { FournisseurIA.etatServeur(r) }.getOrNull()
            ordinateurs = if (e == null) ordinateurs.map { it.first to false } else lireOrdinateurs(e.optJSONArray("lieux"))
        }
        return avant != liste(c).map { it.id to (it.nom to it.enLigne) }
    }

    private fun objets(t: JSONArray) = (0 until t.length()).mapNotNull { t.optJSONObject(it) }
    private fun lireOrdinateurs(t: JSONArray?) = objets(t ?: JSONArray()).filter { it.optString("id").startsWith(PC) }
        .map { Vu(it.optString("id"), it.optString("nom").ifBlank { it.optString("id").removePrefix(PC) }) to it.optBoolean("en_ligne") }
}
