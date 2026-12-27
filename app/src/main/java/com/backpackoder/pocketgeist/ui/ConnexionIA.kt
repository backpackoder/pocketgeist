package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.text.InputType
import android.view.View
import android.widget.LinearLayout
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA
import com.backpackoder.pocketgeist.pocketgeist.FournisseurIA.Type
import com.backpackoder.pocketgeist.ui.settings.SettingsActivity

/**
 * Parler à son IA (27/12/2026) : trois façons, dites avec des mots simples. On ne demande jamais laquelle, la connexion le dit.
 *  - Depuis son appli (Claude, ChatGPT, Gemini, Le Chat) : la personne écrit là-bas, l'IA agit ici, par le connecteur.
 *  - Ici, avec son abonnement : l'IA en ligne de commande de son ordinateur ou de son serveur (relais Pocketgeist).
 *  - Ici, avec une clé d'API : le début de la clé dit de quel service elle vient ; une clé inconnue demande l'adresse du service.
 * Les mêmes lignes sur l'Accueil (tant que rien n'est connecté) et dans Réglages → IA.
 */
class ConnexionIA(private val a: Activity, private val apres: () -> Unit) {
    private fun s(id: Int, vararg x: Any) = a.getString(id, *x)

    /** [ici] : seulement les deux façons d'écrire dans Pocketgeist (l'appli de l'IA est déjà reliée). */
    fun lignes(e: Ecran, dans: LinearLayout, ici: Boolean = false) {
        val m = e.menu(dans)
        if (!ici) e.ligneMenu(m, R.drawable.ic_t_bulle, s(R.string.pg_cia_appli), sous = s(R.string.pg_cia_appli_sous)) { SettingsActivity.ouvrir(a, SettingsActivity.APPLIS) }
        e.ligneMenu(m, R.drawable.ic_t_compte, s(R.string.pg_cia_abonnement), sous = s(R.string.pg_cia_abonnement_sous)) { abonnement() }
        e.ligneMenu(m, R.drawable.ic_t_cle, s(R.string.pg_cia_cle), sous = s(R.string.pg_cia_cle_sous)) { cle() }
    }

    /** Ouvre l'appli de cette IA sur le téléphone, ou son site si elle n'y est pas. */
    fun ouvrirAppli(ia: String) {
        val (paquet, site) = APPLIS_IA[ia] ?: return
        val i = a.packageManager.getLaunchIntentForPackage(paquet) ?: android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(site))
        try { a.startActivity(i) } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("ConnexionIA.ouvrirAppli", e) }
    }

    companion object {
        /** L'appli de chaque IA qui peut se relier, et son site. */
        val APPLIS_IA = linkedMapOf("Claude" to ("com.anthropic.claude" to "https://claude.ai"), "ChatGPT" to ("com.openai.chatgpt" to "https://chatgpt.com"),
            "Gemini" to ("com.google.android.apps.bard" to "https://gemini.google.com/app"), "Le Chat" to ("ai.mistral.chat" to "https://chat.mistral.ai"))
        /** Comment y ajouter un connecteur : la page d'aide de chacune (leurs menus changent souvent). */
        val AIDES_IA = mapOf("Claude" to "https://support.claude.com/en/articles/11175166", "ChatGPT" to "https://developers.openai.com/apps-sdk/deploy/connect-chatgpt",
            "Gemini" to "https://support.google.com/gemini/answer/17209137", "Le Chat" to "https://docs.mistral.ai/le-chat/knowledge-integrations/connectors/mcp-connectors")
    }

    private fun occuper(f: Feuille.Ouverte, oui: Boolean) { f.boutons.firstOrNull()?.let { it.isEnabled = !oui; it.alpha = if (oui) 0.6f else 1f } }
    private fun dire(f: Feuille.Ouverte, texte: String) {
        f.texte.text = texte; f.texte.visibility = View.VISIBLE
        f.texte.setTextColor(androidx.core.content.ContextCompat.getColor(a, R.color.pg_erreur))
    }

    /** Un appel au réseau, puis la suite sur l'écran (rien si l'écran n'est plus là). */
    private fun <T> enFond(agir: () -> T, ensuite: (Result<T>) -> Unit) = Thread {
        val r = runCatching(agir)
        a.runOnUiThread { if (!a.isDestroyed && !a.isFinishing) ensuite(r) }
    }.start()

    // ---- avec mon abonnement ----

    fun abonnement() {
        val avant = FournisseurIA.lire(a)
        val champ = Feuille.champ(a, "100.64.0.1:8790", if (avant.type == Type.SERVEUR) avant.adresse else "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, s(R.string.pg_cia_abonnement), s(R.string.pg_cia_abonnement_detail), vue = champ, actions = listOf(
            Feuille.Action("🔗", s(R.string.pg_cia_connecter), fermer = false) {
                val r = FournisseurIA.Reglages(Type.SERVEUR, champ.text.toString().trim(), "", "")
                if (!r.configure) return@Action
                occuper(f, true)
                enFond({ FournisseurIA.nomDuServeur(r) }) { res ->
                    occuper(f, false)
                    res.onSuccess { nom -> FournisseurIA.enregistrer(a, r); FournisseurIA.setNomServeur(a, nom); f.fermer(); connectee() }
                        .onFailure { dire(f, s(R.string.pg_cia_serveur_injoignable)) }
                }
            },
            Feuille.Action("📖", s(R.string.pg_ia_comment_installer), Feuille.Genre.SECONDAIRE) {
                Feuille.expliquer(a, s(R.string.pg_ia_comment_installer), s(R.string.pg_ia_aide_relais_etapes)) },
        ))
    }

    // ---- avec une clé d'API ----

    fun cle() {
        val champ = Feuille.champ(a, s(R.string.pg_ia_cle), "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
        val adresse = Feuille.champ(a, "https://…/v1", "", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI).apply { visibility = View.GONE }
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(a, s(R.string.pg_cia_cle), s(R.string.pg_cia_cle_detail), vue = Feuille.champs(a, champ, adresse), actions = listOf(
            Feuille.Action("🔗", s(R.string.pg_cia_connecter), fermer = false) {
                val c = champ.text.toString().trim(); val adr = adresse.text.toString().trim().trimEnd('/')
                if (c.isEmpty()) return@Action
                val service = FournisseurIA.reconnaitre(c)
                if (service == null && adr.isEmpty()) { adresse.visibility = View.VISIBLE; adresse.requestFocus(); dire(f, s(R.string.pg_cia_cle_inconnue)); return@Action }
                val type = service?.first ?: Type.COMPATIBLE
                val r = FournisseurIA.Reglages(type, service?.second ?: adr, "", c)
                occuper(f, true)
                enFond({ if (type == Type.CLAUDE) { FournisseurIA.demander(r, "Reply with the single word OK.", "Test"); emptyList() } else FournisseurIA.chargerModeles(a, r).ifEmpty { throw FournisseurIA.ErreurIA("") } }) { res ->
                    occuper(f, false)
                    res.onSuccess { modeles ->
                        f.fermer()
                        if (type == Type.CLAUDE) { FournisseurIA.enregistrer(a, r); connectee() }
                        else choisirModele(modeles) { m -> FournisseurIA.enregistrer(a, r.copy(modele = m)); connectee() }
                    }.onFailure { dire(f, s(R.string.pg_cia_cle_refusee)) }
                }
            }))
        champ.requestFocus()
    }

    private fun connectee() {
        android.widget.Toast.makeText(a, s(R.string.pg_cia_connectee, FournisseurIA.nomIA(a)), android.widget.Toast.LENGTH_SHORT).show()
        apres()
    }

    // ---- le modèle ----

    /** Le nom court d'un modèle, pour l'écran : « Sonnet », ou son identifiant chez les autres services. */
    fun nomModele(m: String) = (if (m.isBlank() || m.equals("auto", true)) FournisseurIA.MODELE_DEFAUT else m)
        .let { x -> CLAUDE.keys.firstOrNull { x.contains(it, true) }?.replaceFirstChar { it.uppercase() } ?: x }

    /** Ce que chaque modèle de Claude donne pour piloter, du plus rapide au plus puissant. */
    private val CLAUDE = linkedMapOf("haiku" to R.string.pg_mod_haiku, "sonnet" to R.string.pg_mod_sonnet, "opus" to R.string.pg_mod_opus, "fable" to R.string.pg_mod_fable)

    /** L'IA connectée a-t-elle des modèles à choisir ? Une autre IA par abonnement garde le sien. */
    fun aDesModeles(): Boolean { val r = FournisseurIA.lire(a); return r.configure && (r.type != Type.SERVEUR || FournisseurIA.nomIA(a) == "Claude") }

    /** Changer de modèle : ceux que l'IA connectée propose. */
    fun modele() {
        if (!aDesModeles()) return
        val r = FournisseurIA.lire(a)
        val claude = r.type == Type.CLAUDE || r.type == Type.SERVEUR
        choisirModele(if (claude) CLAUDE.keys.toList() else FournisseurIA.modelesConnus(a).ifEmpty { listOf(r.modele) }, r.modele) { FournisseurIA.enregistrer(a, r.copy(modele = it)); apres() }
    }

    private fun aide() = Feuille.expliquer(a, s(R.string.pg_mod_aide_titre), s(R.string.pg_mod_aide))

    private fun choisirModele(modeles: List<String>, actuel: String? = null, choisi: (String) -> Unit) {
        val e = Ecran(a)
        val boite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        val m = e.menu(boite)
        lateinit var f: Feuille.Ouverte
        for (x in modeles) {
            val oui = actuel != null && nomModele(x) == nomModele(actuel)
            e.ligneMenu(m, if (oui) R.drawable.ic_t_valider else R.drawable.ic_t_ia, nomModele(x), sous = CLAUDE[x]?.let { s(it) }, fleche = false) { f.fermer(); choisi(x) }
        }
        val defile = Feuille.defilant(a, boite, 0.5)
        f = Feuille.ouvrir(a, s(R.string.pg_ia_modele_titre), null, vue = defile,
            actions = listOf(Feuille.Action("?", s(R.string.pg_mod_aide_titre), Feuille.Genre.SECONDAIRE, fermer = false) { aide() }))
    }
}
