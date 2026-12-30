package com.backpackoder.pocketgeist.ui

import android.app.Activity
import android.content.Intent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.pocketgeist.Apparence
import com.backpackoder.pocketgeist.pocketgeist.BulleTravaux
import com.backpackoder.pocketgeist.pocketgeist.Connecteur
import com.backpackoder.pocketgeist.pocketgeist.Distant
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille
import com.backpackoder.pocketgeist.pocketgeist.MonCloud
import com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances
import com.backpackoder.pocketgeist.pocketgeist.OrdreAppareils
import com.backpackoder.pocketgeist.pocketgeist.Partage
import com.backpackoder.pocketgeist.pocketgeist.Pilotage
import com.backpackoder.pocketgeist.pocketgeist.Travaux
import com.backpackoder.pocketgeist.ui.settings.CompteFeuilles
import org.json.JSONObject

/**
 * L'onglet « Appareils » (redessiné le 27/12/2026) : « Cet appareil », puis « Autres appareils » ;
 * une carte de couleur par appareil, avec un bouton par chose qui s'ouvre, et rien d'autre autour (navigateur ou téléphone
 * d'un cloud, écran d'un téléphone ou d'un PC). Aucune phrase dans les cartes : ce qui manque se dit au toucher, les réglages sont sous « ⋯ ».
 * Le compte (adresse, noms, retirer, se déconnecter) se gère dans les Réglages.
 */
class AppareilsPage(private val a: Activity) {
    val vue = FrameLayout(a)
    private val e = Ecran(a)
    private val compte = CompteFeuilles(a)
    private var visible = false
    private var dessine = "" // ce qui est à l'écran : redessiné seulement quand quelque chose a changé
    private fun couleur(id: Int) = ContextCompat.getColor(a, id)

    init {
        vue.setBackgroundColor(couleur(R.color.pg_fond))
        e.entete(a.getString(R.string.pg_onglet_appareils))
        val plein = { FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT) }
        vue.addView(e.racine, plein())
    }

    // ---- la liste ----

    /** La dernière liste connue s'affiche tout de suite ; la fraîche la remplace quand elle arrive. */
    private fun dessiner() {
        if (glisse.enCours) return // une carte est sous le doigt : la liste se redessine quand elle est posée
        val email = Connecteur.compte(a)
        val connus = if (email.isBlank()) null else Connecteur.derniersAppareils(a)
        val autres = ArrayList<JSONObject>()
        var moi: JSONObject? = null
        if (connus != null) for (i in 0 until connus.length()) connus.getJSONObject(i).let { if (it.optBoolean("moi")) moi = it else autres += it }
        val nomIA = if (Distant.pret() && MonCloud.depuisVoir(Distant.adresseVoir()).isBlank()) Distant.nom.ifBlank { a.getString(R.string.pg_app_cloud_titre) } else ""
        val direct = MonCloud.relie(a)
        val sessions = NavigateurSeances.toutes(a).size
        enCours = Pilotage.tousLesTravaux(a)
        val signature = listOf(email, connus, nomIA, Distant.occupe, direct, MonCloud.nom(a), Partage.actif(a), Partage.sansDemander(a), OrdreAppareils.lire(a), sessions, enCours).joinToString("|")
        if (signature == dessine) return
        dessine = signature
        while (e.colonne.childCount > 1) e.colonne.removeViewAt(e.colonne.childCount - 1)

        e.section(a.getString(R.string.pg_app_cet_appareil))
        val monNom = moi?.optString("nom").orEmpty().ifBlank { Connecteur.nomDeCetAppareil(a) }
        // son écran, on l'a en main ; son navigateur s'ouvre comme celui des autres appareils, sur la page de ses sessions
        carte("telephone", monNom, null, true, listOf(Ecran.BoutonAppareil(R.drawable.ic_t_globe, a.getString(R.string.pg_app_navigateur) + if (sessions > 1) " · $sessions" else "") {
            a.startActivity(Intent(a, SessionsActivity::class.java)) }), moi?.let { m -> { optionsIci(m) } },
            enCours.filter { it.lieu == Travaux.Lieu.ECRAN || it.lieu == Travaux.Lieu.FOND })

        e.section(a.getString(R.string.pg_app_autres_appareils))
        val avant = e.colonne.childCount
        val nuages = autres.filter { it.optString("genre") == "cloud" }
        val memeNom = { x: JSONObject, nom: String -> x.optString("nom").equals(nom, ignoreCase = true) }
        // le cloud relié par code et celui du compte sont souvent le même : une seule carte ; le navigateur de l'IA y va aussi
        val directSeul = direct && nuages.none { memeNom(it, MonCloud.nom(a)) }
        val cartes = LinkedHashMap<String, () -> LinearLayout>() // clé gardée dans l'ordre choisi → la carte
        for (x in nuages) cartes[x.optString("id")] = { carteCloud(x.optString("nom"), x, direct && memeNom(x, MonCloud.nom(a)), nomIA.isNotBlank() && memeNom(x, nomIA)) }
        if (directSeul) cartes[CLE_DIRECT] = { carteCloud(MonCloud.nom(a), null, true, nomIA.isNotBlank() && nomIA.equals(MonCloud.nom(a), ignoreCase = true)) }
        val iaRangee = nuages.any { memeNom(it, nomIA) } || (directSeul && nomIA.equals(MonCloud.nom(a), ignoreCase = true))
        if (nomIA.isNotBlank() && !iaRangee) cartes[CLE_IA] = { carteCloud(nomIA, null, false, true) }
        for (x in autres.filter { it.optString("genre") != "cloud" }.sortedByDescending { it.optBoolean("en_ligne") }) cartes[x.optString("id")] = { carteAppareil(x) }
        // l'ordre choisi par la personne ; un nouvel appareil arrive à la fin
        rangees = OrdreAppareils.ranger(cartes.keys.toList(), OrdreAppareils.lire(a))
        val vues = rangees.map { cle -> cartes.getValue(cle)().also { it.tag = cle } }
        glisse.preparer(vues)

        val aucun = e.colonne.childCount == avant
        if (email.isNotBlank() && connus == null) { e.explication(e.colonne, a.getString(R.string.pg_compte_chargement)); return }
        val m = e.menu()
        if (email.isBlank()) e.ligneMenu(m, R.drawable.ic_t_compte, a.getString(R.string.pg_app_connecter_titre)) { compte.connexion { rafraichir() } }
        else e.ligneMenu(m, R.drawable.ic_t_plus, a.getString(R.string.pg_app_ajouter)) {
            Feuille.expliquer(a, a.getString(R.string.pg_app_ajouter), a.getString(R.string.pg_app_ajouter_detail, email)) }
        // « Relier mon cloud » : seulement quand aucun n'est là
        if (nuages.isEmpty() && !direct && nomIA.isBlank() && !Distant.relie(a) && (aucun || email.isBlank()))
            e.ligneMenu(m, R.drawable.ic_t_nas, a.getString(R.string.pg_mc_relier)) { RelierCloud.ouvrir(a) { rafraichir() } }
    }

    /** Une couleur par genre d'appareil, la même partout ; gris quand il est hors ligne. */
    private fun carte(genre: String, nom: String, etat: String?, enLigne: Boolean, boutons: List<Ecran.BoutonAppareil>, options: (() -> Unit)?,
                      travaux: List<Travaux.Travail> = emptyList()): LinearLayout {
        val (haut, bas) = when {
            !enLigne -> 0xFF8F87A8 to 0xFF766E90
            genre == "cloud" -> 0xFF3A5BD9 to 0xFF2B3FA8
            genre == "pc" -> 0xFF17806F to 0xFF0F5F5A
            else -> 0xFF7C5CFA to 0xFF5B3FD6
        }
        return e.carteAppareil(when (genre) { "cloud" -> R.drawable.ic_t_nas; "pc" -> R.drawable.ic_t_pc; else -> R.drawable.ic_t_tel }, nom, etat, haut.toInt(), bas.toInt(), boutons, options, travaux.map(::ligne))
    }

    // ---- les IA au travail (30/12/2026) : sur la carte de l'appareil où elles sont ; toucher la ligne y mène ----
    private var enCours: List<Travaux.Travail> = emptyList()
    private fun ligne(t: Travaux.Travail): Ecran.TravailAppareil {
        val ia = t.ia.ifBlank { a.getString(R.string.pg_travail_ia) }
        val etat = when (t.etat) {
            Travaux.Etat.DEMANDE -> "$ia · " + a.getString(R.string.pg_travail_demande)
            Travaux.Etat.A_TOI -> "$ia · " + a.getString(R.string.pg_travail_a_toi)
            Travaux.Etat.QUESTION -> "$ia · " + a.getString(R.string.pg_travail_question)
            Travaux.Etat.PAUSE -> "$ia · " + a.getString(R.string.pg_travail_pause)
            Travaux.Etat.TRAVAILLE -> if (t.ia.isBlank()) a.getString(R.string.pg_main_ia) else a.getString(R.string.pg_main_ia_nom, t.ia)
        }
        val icone = when (t.lieu) { Travaux.Lieu.FOND, Travaux.Lieu.CLOUD -> R.drawable.ic_t_globe; else -> R.drawable.ic_t_ecran }
        // « Travaille dans le navigateur, en arrière-plan » ne dirait rien de plus que la ligne
        val detail = t.texte.takeIf { a.getString(R.string.pg_annonce_nav_fond) !in it }.orEmpty()
        return Ecran.TravailAppareil(icone, if (t.lieu == Travaux.Lieu.FOND) a.getString(R.string.pg_travail_fond) + " · " + etat else etat, detail, t.attend) {
            if (t.lieu == Travaux.Lieu.ECRAN) Pilotage.ouvrirBoutons() else BulleTravaux.voir(a, t)
        }
    }
    fun travauxChanges() { if (visible && Pilotage.tousLesTravaux(a) != enCours) dessiner() }

    /** Un cloud : par le tunnel du compte quand il est en ligne (de n'importe où), sinon par sa liaison directe. */
    private fun carteCloud(nom: String, duCompte: JSONObject?, direct: Boolean, navigateurIA: Boolean): LinearLayout {
        val enLigne = duCompte == null || duCompte.optBoolean("en_ligne")
        val boutons = ArrayList<Ecran.BoutonAppareil>()
        if (duCompte != null || direct) for ((icone, texte, quoi) in listOf(
                Triple(R.drawable.ic_t_globe, R.string.pg_app_navigateur, "navigateur"), Triple(R.drawable.ic_t_tel, R.string.pg_app_telephone, "telephone")))
            boutons += Ecran.BoutonAppareil(icone, a.getString(texte)) {
                if (direct && (duCompte == null || !enLigne)) ouvrirDirect(quoi) else ouvrirAppareil(duCompte!!, quoi)
            }
        if (navigateurIA) boutons += Ecran.BoutonAppareil(R.drawable.ic_t_ia, a.getString(R.string.pg_navigateur_titre)) {
            a.startActivity(Intent(a, VoirActivity::class.java).putExtra(VoirActivity.ADRESSE, Distant.voir(a)).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        }
        return carte("cloud", nom.ifBlank { a.getString(R.string.pg_app_cloud_titre) }, if (enLigne) null else a.getString(R.string.pg_compte_hors_ligne), enLigne || direct, boutons,
            travaux = if (navigateurIA) enCours.filter { it.lieu == Travaux.Lieu.CLOUD } else emptyList(), options = if (duCompte != null) ({ compte.options(duCompte, listOf(Feuille.Ligne(R.drawable.ic_t_lien, a.getString(R.string.pg_app_liaison),
                a.getString(if (direct) R.string.pg_app_liaison_oui else R.string.pg_app_liaison_non)) { RelierCloud.ouvrir(a) { rafraichir() } }) + deplacer(duCompte.optString("id"))) { rafraichir() } }) else if (direct) ({ RelierCloud.ouvrir(a) { rafraichir() } }) else null)
    }

    /** Un autre téléphone ou PC du compte : son écran ; ce qui manque pour l'ouvrir se dit au toucher. */
    private fun carteAppareil(x: JSONObject): LinearLayout {
        val pc = x.optString("genre") == "pc"; val enLigne = x.optBoolean("en_ligne")
        return carte(x.optString("genre"), x.optString("nom").ifBlank { a.getString(R.string.pg_compte_sans_nom) }, if (enLigne) null else a.getString(R.string.pg_compte_hors_ligne), enLigne,
            listOf(Ecran.BoutonAppareil(R.drawable.ic_t_ecran, a.getString(R.string.pg_app_ecran)) {
                when {
                    x.optBoolean("partage") -> ouvrirAppareil(x, null)
                    !enLigne -> Feuille.expliquer(a, null, a.getString(R.string.pg_compte_appareil_hors_ligne))
                    else -> Feuille.expliquer(a, a.getString(R.string.pg_app_a_autoriser), a.getString(if (pc) R.string.pg_app_pas_partage_pc else R.string.pg_app_pas_partage_tel))
                }
            }), { compte.options(x, deplacer(x.optString("id"))) { rafraichir() } }, enCours.filter { it.cle.startsWith(x.optString("id") + "/") })
    }

    // ---- l'ordre des cartes : appui long puis glisser, ou « Monter » et « Descendre » sous « ⋯ » ----

    private var rangees: List<String> = emptyList()
    private val glisse = GlisserCartes(e.racine, e.colonne) { cles -> if (cles != rangees) OrdreAppareils.garder(a, cles); dessiner() }

    private fun deplacer(cle: String): List<Feuille.Ligne> {
        val i = rangees.indexOf(cle)
        fun ligne(icone: Int, texte: Int, vers: Int) = if (i < 0 || vers !in rangees.indices) null else
            Feuille.Ligne(icone, a.getString(texte)) { OrdreAppareils.garder(a, rangees.toMutableList().apply { add(vers, removeAt(i)) }); dessiner() }
        return listOfNotNull(ligne(R.drawable.ic_t_haut, R.string.pg_app_monter, i - 1), ligne(R.drawable.ic_t_bas, R.string.pg_app_descendre, i + 1))
    }

    companion object {
        private const val CLE_DIRECT = "cloud-direct"; private const val CLE_IA = "navigateur-ia"
        /** La page est à l'écran (fil principal). */
        var affichee: AppareilsPage? = null; private set
    }

    private var ouvertureEnCours = false

    /** La page d'un appareil du compte, par le tunnel du connecteur ; [quoi] : l'écran d'un cloud à montrer d'abord. */
    private fun ouvrirAppareil(x: JSONObject, quoi: String?) {
        if (ouvertureEnCours) return
        ouvertureEnCours = true
        compte.enFond({ Connecteur.compteOuvrir(a, x.optString("id")) }) { r ->
            ouvertureEnCours = false
            if (r.has("url")) a.startActivity(Intent(a, CloudCompteActivity::class.java).putExtra(CloudCompteActivity.EXTRA_ADRESSE,
                r.optString("url") + if (quoi != null) "&" + ecranSeul(quoi) else ""))
            else { Feuille.expliquer(a, null, if (r.optString("erreur") == "hors_ligne") a.getString(R.string.pg_compte_appareil_hors_ligne) else compte.erreur(r)); rafraichir() }
        }
    }

    /** Un seul écran du cloud, sans rien autour : le navigateur, ou le téléphone. */
    private fun ecranSeul(quoi: String) = "vue=$quoi&seul=1&theme=" + Apparence.choix(a)

    /** Un cloud relié par code, sans le compte (ou quand son tunnel est coupé) : par son adresse. */
    private fun ouvrirDirect(quoi: String) {
        if (ouvertureEnCours) return
        ouvertureEnCours = true
        val adresse = MonCloud.adresse(a)
        compte.enFond({ JSONObject().put("r", MonCloud.ouvrirSession(a, adresse).name) }) { r ->
            ouvertureEnCours = false
            when (r.optString("r")) {
                MonCloud.Resultat.OK.name -> a.startActivity(Intent(a, CloudCompteActivity::class.java).putExtra(CloudCompteActivity.EXTRA_ADRESSE, "$adresse/?" + ecranSeul(quoi)))
                MonCloud.Resultat.JETON_REFUSE.name -> Feuille.expliquer(a, a.getString(R.string.pg_mc_jeton_titre), a.getString(R.string.pg_mc_jeton_refuse),
                    listOf(Feuille.Action("🔗", a.getString(R.string.pg_mc_relier_encore)) { RelierCloud.ouvrir(a) { rafraichir() } }))
                else -> Feuille.expliquer(a, a.getString(R.string.pg_mc_erreur_titre), a.getString(R.string.pg_mc_erreur_texte))
            }
        }
    }

    /** « ⋯ » de cet appareil : qui peut le piloter, et son nom. */
    private fun optionsIci(moi: JSONObject) {
        val haut = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        reglagesPartage(e.menu(haut))
        compte.options(moi, haut = haut) { rafraichir() }
    }

    /** Le droit de piloter ce téléphone depuis les autres appareils du compte, avec ou sans demande à chaque fois. */
    private fun reglagesPartage(dans: LinearLayout) {
        val permis = e.interrupteurMenu(dans, a.getString(R.string.pg_partage_reglage), a.getString(R.string.pg_partage_reglage_detail))
        val sousBoite = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        dans.addView(sousBoite)
        val sans = e.interrupteurMenu(sousBoite, a.getString(R.string.pg_partage_sans_demander), a.getString(R.string.pg_partage_sans_demander_detail))
        permis.isChecked = Partage.actif(a); sans.isChecked = Partage.sansDemander(a)
        sousBoite.visibility = if (permis.isChecked) View.VISIBLE else View.GONE
        permis.setOnCheckedChangeListener { _, oui ->
            Partage.regler(a, actif = oui)
            if (oui) { sousBoite.alpha = 0f; sousBoite.visibility = View.VISIBLE; sousBoite.animate().alpha(1f).setDuration(180).start() }
            else sousBoite.animate().alpha(0f).setDuration(140).withEndAction { sousBoite.visibility = View.GONE }.start()
        }
        // le risque se dit au moment de l'activer (comme les protections)
        var retour = false
        sans.setOnCheckedChangeListener { _, oui ->
            if (retour) { retour = false; return@setOnCheckedChangeListener }
            if (!oui) { Partage.regler(a, sansDemander = false); return@setOnCheckedChangeListener }
            Feuille.ouvrir(a, a.getString(R.string.pg_avert_titre), a.getString(R.string.pg_avert_partage_sans),
                actions = listOf(Feuille.Action("⚠", a.getString(R.string.pg_avert_activer), Feuille.Genre.DANGER) { Partage.regler(a, sansDemander = true) }),
                surAbandon = { retour = true; sans.isChecked = false })
        }
        val notifs = e.interrupteurMenu(sousBoite, a.getString(R.string.pg_partage_notifs), a.getString(R.string.pg_partage_notifs_detail))
        notifs.isChecked = Partage.notifications(a)
        var retourNotifs = false
        notifs.setOnCheckedChangeListener { _, oui ->
            if (retourNotifs) { retourNotifs = false; return@setOnCheckedChangeListener }
            if (!oui) { Partage.reglerNotifications(a, false); return@setOnCheckedChangeListener }
            Feuille.ouvrir(a, a.getString(R.string.pg_avert_titre), a.getString(R.string.pg_avert_partage_notifs),
                actions = listOf(Feuille.Action("⚠", a.getString(R.string.pg_avert_activer), Feuille.Genre.DANGER) {
                    Partage.reglerNotifications(a, true)
                    if (!com.backpackoder.pocketgeist.service.NotificationsService.permis(a)) ouvrirAccesNotifications()
                }),
                surAbandon = { retourNotifs = true; notifs.isChecked = false })
        }
    }

    /** L'accès aux notifications se donne dans les réglages d'Android : sa page pour Pocketgeist, sinon la liste des applis. */
    private fun ouvrirAccesNotifications() {
        val page = android.content.Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(android.provider.Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, com.backpackoder.pocketgeist.service.NotificationsService.composant(a).flattenToString())
        try { a.startActivity(page) } catch (_: Exception) {
            try { a.startActivity(android.content.Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) } catch (_: Exception) { }
        }
    }

    // ---- la vie de l'onglet ----

    /** Relit la liste du compte (en fond), puis redessine ; tant que l'onglet est visible, toutes les 30 s. */
    private val relire = object : Runnable {
        override fun run() {
            if (!visible) return
            vue.removeCallbacks(this)
            if (Connecteur.compte(a).isNotBlank()) compte.enFond({ Connecteur.compteAppareils(a) }) { dessiner() }
            vue.postDelayed(this, 30_000L)
        }
    }

    private fun rafraichir() { dessiner(); relire.run() }

    fun montrer() {
        visible = true; affichee = this
        rafraichir()
    }

    fun cacher() { visible = false; if (affichee === this) affichee = null; vue.removeCallbacks(relire) }

    /** L'onglet touché de nouveau : en haut de la liste. */
    fun enHaut() = e.racine.smoothScrollTo(0, 0)

    fun detruire() { cacher(); compte.fermer() }
}
