package com.backpackoder.pocketgeist.ui.settings

import com.backpackoder.pocketgeist.pocketgeist.MiseAJour
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.switchmaterial.SwitchMaterial
import com.backpackoder.pocketgeist.R
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.events.model.EventType
import com.backpackoder.pocketgeist.pocketgeist.AccesClient
import com.backpackoder.pocketgeist.pocketgeist.Appairage
import com.backpackoder.pocketgeist.pocketgeist.Ecran
import com.backpackoder.pocketgeist.pocketgeist.Feuille

/** Pocketgeist : réglages, sans cloud. Les autorisations système s'ouvrent dans Android. */
class SettingsActivity : AppCompatActivity(), ConfigManager.ConfigChangeListener {

    private lateinit var config: ConfigManager
    private lateinit var http: SwitchMaterial
    private lateinit var ws: SwitchMaterial
    private lateinit var batterie: SwitchMaterial
    private lateinit var installer: SwitchMaterial
    private lateinit var notifAffichage: SwitchMaterial
    private var miseAJourEnCours = false
    private lateinit var listeAppareils: android.widget.LinearLayout
    private val minuterie = android.os.Handler(android.os.Looper.getMainLooper())

    private val demandeNotif = registerForActivityResult(ActivityResultContracts.RequestPermission()) { rafraichir() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        config = ConfigManager.getInstance(this)
        e = Ecran(this)


        val appareils = e.carte(getString(R.string.pg_section_appareils), getString(R.string.pg_appareils_detail))
        listeAppareils = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL }
        appareils.addView(listeAppareils)
        afficherAppareils()
        e.bouton(appareils, "🔗  " + getString(R.string.pg_appairer), plein = true) { appairer() }
        e.note(appareils, getString(R.string.pg_mes_adresses, adressesDuTelephone().joinToString(", ").ifEmpty { "?" }))

        val serveurs = e.carte(getString(R.string.pg_section_serveurs), getString(R.string.pg_serveurs_detail))
        http = e.interrupteur(serveurs, getString(R.string.pg_serveur_http), getString(R.string.pg_http_detail))
        http.setOnCheckedChangeListener { _, c -> if (!miseAJourEnCours) config.setSocketServerEnabledWithNotification(c) }
        ws = e.interrupteur(serveurs, getString(R.string.pg_serveur_ws), getString(R.string.pg_ws_detail))
        ws.setOnCheckedChangeListener { _, c -> if (!miseAJourEnCours) config.setWebSocketEnabledWithNotification(c) }
        // Ports : rarement utiles, cachés derrière « Avancé »
        val ports = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; visibility = android.view.View.GONE }
        val lienPorts = android.widget.TextView(this).apply {
            text = getString(R.string.pg_ports_avance); textSize = 14f; setPadding(0, e.dp(12), 0, e.dp(4))
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_accent))
            setOnClickListener { ports.visibility = if (ports.visibility == android.view.View.VISIBLE) android.view.View.GONE else android.view.View.VISIBLE }
        }
        serveurs.addView(lienPorts); serveurs.addView(ports)
        ports.addView(android.widget.TextView(this).apply { text = getString(R.string.pg_serveur_http); textSize = 13f
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux)) })
        e.champPort(ports, config.socketServerPort) { config.setSocketServerPortWithNotification(it) }
        ports.addView(android.widget.TextView(this).apply { text = getString(R.string.pg_serveur_ws); textSize = 13f
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux)) })
        e.champPort(ports, config.websocketPort) { config.setWebSocketPortWithNotification(it) }

        val perms = e.carte()
        batterie = e.interrupteur(perms, getString(R.string.pg_batterie), getString(R.string.pg_batterie_detail))
        batterie.setOnClickListener {
            ouvrir(if (sansRestrictionBatterie()) Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
                   else Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        }
        installer = e.interrupteur(perms, getString(R.string.pg_installer), getString(R.string.pg_installer_detail))
        installer.setOnClickListener { ouvrir(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))) }
        notifAffichage = e.interrupteur(perms, getString(R.string.pg_notifs_affichage), getString(R.string.pg_notifs_affichage_detail))
        notifAffichage.setOnClickListener {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !notifsAutorisees()) {
                demandeNotif.launch(android.Manifest.permission.POST_NOTIFICATIONS)
            } else {
                ouvrir(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
            }
        }

        val jeton = e.carte(getString(R.string.pg_section_jeton), getString(R.string.pg_jeton_detail))
        e.bouton(jeton, "📋  " + getString(R.string.pg_copier_jeton)) {
            // le jeton est marqué sensible : Android ne l'affiche pas dans l'aperçu du presse-papiers ni ne le propose au clavier
            val clip = android.content.ClipData.newPlainText("Pocketgeist", config.authToken)
            clip.description.extras = android.os.PersistableBundle().apply {
                if (android.os.Build.VERSION.SDK_INT >= 33) putBoolean(android.content.ClipDescription.EXTRA_IS_SENSITIVE, true)
                putBoolean("android.content.extra.IS_SENSITIVE", true) // Android 12 et avant : la clé reconnue par les claviers
            }
            getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(clip)
            android.widget.Toast.makeText(this, R.string.pg_jeton_copie, android.widget.Toast.LENGTH_SHORT).show()
        }
        e.bouton(jeton, "🔄  " + getString(R.string.pg_changer_jeton)) {
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_changer_jeton), getString(R.string.pg_changer_jeton_confirmer),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🔄", getString(R.string.pg_changer_jeton), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                    config.regenererJeton()
                    android.widget.Toast.makeText(this, R.string.pg_jeton_change, android.widget.Toast.LENGTH_LONG).show()
                }))
        }

        val pilotage = e.carte()
        val swSons = e.interrupteur(pilotage, getString(R.string.pg_sons), getString(R.string.pg_sons_detail))
        swSons.isChecked = com.backpackoder.pocketgeist.pocketgeist.Sons.actifs(this)
        swSons.setOnCheckedChangeListener { _, c -> com.backpackoder.pocketgeist.pocketgeist.Sons.setActifs(this, c); if (c) com.backpackoder.pocketgeist.pocketgeist.Sons.demande(this) }
        // Avant que l'IA commence : demander, compte à rebours de 3 s, ou rien
        val titreAccord = android.widget.TextView(this).apply {
            text = getString(R.string.pg_accord_reglage); textSize = 15.5f; setPadding(0, dp(10), 0, 0)
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
        }
        pilotage.addView(titreAccord)
        val choixAccord = listOf("demander" to R.string.pg_accord_demander, "rebours" to R.string.pg_accord_choix_rebours, "rien" to R.string.pg_accord_rien)
        val groupeAccord = android.widget.RadioGroup(this).apply { orientation = android.widget.RadioGroup.VERTICAL }
        choixAccord.forEachIndexed { i, (cle, t) ->
            groupeAccord.addView(android.widget.RadioButton(this).apply {
                id = 7300 + i; text = getString(t); textSize = 14.5f
                setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
                isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.modeAccord(this@SettingsActivity) == cle
            })
        }
        pilotage.addView(groupeAccord)
        // Android prévient deux fois du même choix quand le bouton de départ a été coché à la construction : une seule
        // réaction par choix (sinon deux avertissements empilés, vu le 27/11/2026)
        var dernierChoix = groupeAccord.checkedRadioButtonId
        groupeAccord.setOnCheckedChangeListener { g, id ->
            if (id == dernierChoix || id == -1) return@setOnCheckedChangeListener
            dernierChoix = id
            val cle = choixAccord[(id - 7300).coerceIn(0, 2)].first
            val avant = com.backpackoder.pocketgeist.pocketgeist.Pilotage.modeAccord(this)
            if (cle == "rien" && avant != "rien") com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_avert_titre), getString(R.string.pg_avert_accord_rien),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("⚠", getString(R.string.pg_avert_activer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                    com.backpackoder.pocketgeist.pocketgeist.Pilotage.setModeAccord(this, cle) }),
                surAbandon = { g.check(7300 + choixAccord.indexOfFirst { it.first == avant }) })
            else com.backpackoder.pocketgeist.pocketgeist.Pilotage.setModeAccord(this, cle)
        }

        // Quand je touche l'écran pendant que l'IA agit : pause, ou on travaille à deux (mêmes choix que sur le PC)
        val titreToucher = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL; setPadding(0, dp(10), 0, 0)
        }
        titreToucher.addView(android.widget.TextView(this).apply {
            text = getString(R.string.pg_toucher_titre); textSize = 15.5f
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
        })
        pilotage.addView(titreToucher) // chaque choix dit lui-même ce qu'il fait (plus de long paragraphe)
        val groupeToucher = android.widget.RadioGroup(this).apply { orientation = android.widget.RadioGroup.VERTICAL }
        listOf(R.string.pg_toucher_pause, R.string.pg_toucher_deux).forEachIndexed { i, t ->
            groupeToucher.addView(android.widget.RadioButton(this).apply {
                id = 7200 + i; text = getString(t); textSize = 14.5f
                setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
                isChecked = (i == 0) == com.backpackoder.pocketgeist.pocketgeist.Pilotage.pauseSiUtilisateur(this@SettingsActivity)
            })
        }
        pilotage.addView(groupeToucher)
        groupeToucher.setOnCheckedChangeListener { _, id -> com.backpackoder.pocketgeist.pocketgeist.Pilotage.setPauseSiUtilisateur(this, id == 7200) }
        // Bulle : « Bulle et notifications » (par défaut) ou « Notifications seulement », choisi dans une feuille (01/12/2026)
        val D = com.backpackoder.pocketgeist.pocketgeist.DemandesIA
        val modesBulle = listOf(D.MODE_BULLE to ("🫧" to R.string.pg_bulle_mode_bulle), D.MODE_NOTIFS to ("🔔" to R.string.pg_bulle_mode_notifs))
        fun texteBulle(): String {
            val (icone, nom) = modesBulle.first { it.first == com.backpackoder.pocketgeist.pocketgeist.Pilotage.modeBulle(this) }.second
            return icone + "  " + getString(nom)
        }
        pilotage.addView(android.widget.TextView(this).apply { // même titre que les autres choix de la carte
            text = getString(R.string.pg_bulle_reglage); textSize = 15.5f; setPadding(0, dp(14), 0, 0)
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
        })
        var boutonBulle: com.google.android.material.button.MaterialButton? = null
        boutonBulle = e.bouton(pilotage, texteBulle()) {
            Feuille.ouvrir(this, getString(R.string.pg_bulle_reglage), getString(R.string.pg_bulle_reglage_detail),
                actions = modesBulle.map { (cle, v) ->
                    val oui = cle == com.backpackoder.pocketgeist.pocketgeist.Pilotage.modeBulle(this)
                    Feuille.Action(v.first, getString(v.second) + if (oui) "  ✓" else "", if (oui) Feuille.Genre.PRINCIPAL else Feuille.Genre.SECONDAIRE) {
                        com.backpackoder.pocketgeist.pocketgeist.Pilotage.setModeBulle(this, cle); boutonBulle?.let { com.backpackoder.pocketgeist.pocketgeist.Icones.poser(it, texteBulle()) }
                    }
                })
        }
        // Protections : ce que l'IA ne fait pas sans ta permission (chacune réglable, protégée par défaut)
        val protections = e.carte()
        val swInstall = e.interrupteur(protections, getString(R.string.pg_protection_install), getString(R.string.pg_protection_install_detail))
        swInstall.isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.installAutorise(this)
        avecAvertissement(swInstall, R.string.pg_avert_install) { com.backpackoder.pocketgeist.pocketgeist.Pilotage.setInstallAutorise(this, it) }
        val swMdp = e.interrupteur(protections, getString(R.string.pg_protection_mdp), getString(R.string.pg_protection_mdp_detail))
        swMdp.isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.motsDePasseAutorises(this)
        avecAvertissement(swMdp, R.string.pg_avert_mdp) { com.backpackoder.pocketgeist.pocketgeist.Pilotage.setMotsDePasseAutorises(this, it) }
        val swConnexion = e.interrupteur(protections, getString(R.string.pg_protection_connexion), getString(R.string.pg_protection_connexion_detail))
        swConnexion.isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.connexionAutorisee(this)
        avecAvertissement(swConnexion, R.string.pg_avert_connexion) { com.backpackoder.pocketgeist.pocketgeist.Pilotage.setConnexionAutorisee(this, it) }
        resumeApplis = e.note(protections, "")
        e.bouton(protections, "📱  " + getString(R.string.pg_applis_titre)) { startActivity(Intent(this, ApplisActivity::class.java)) }
        val swReglages = e.interrupteur(protections, getString(R.string.pg_reglages_ia), getString(R.string.pg_reglages_ia_detail))
        swReglages.isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesAutorises(this)
        avecAvertissement(swReglages, R.string.pg_avert_reglages) { com.backpackoder.pocketgeist.pocketgeist.Pilotage.setReglagesAutorises(this, it) }
        // les fichiers du téléphone, sans écran : deux réglages séparés, désactivés par défaut (15/11/2026)
        val swLister = e.interrupteur(protections, getString(R.string.pg_fichiers_lister), getString(R.string.pg_fichiers_lister_detail))
        swLister.isChecked = com.backpackoder.pocketgeist.pocketgeist.Fichiers.permis(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.LISTER)
        swLister.setOnCheckedChangeListener { _, v -> com.backpackoder.pocketgeist.pocketgeist.Fichiers.regler(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.LISTER, v) }
        val swCopier = e.interrupteur(protections, getString(R.string.pg_fichiers_copier), getString(R.string.pg_fichiers_copier_detail))
        swCopier.isChecked = com.backpackoder.pocketgeist.pocketgeist.Fichiers.permis(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.COPIER)
        avecAvertissement(swCopier, R.string.pg_avert_fichiers_copier) { com.backpackoder.pocketgeist.pocketgeist.Fichiers.regler(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.COPIER, it) }
        val swEspace = e.interrupteur(protections, getString(R.string.pg_espace_sans_seance), getString(R.string.pg_espace_sans_seance_detail))
        swEspace.isChecked = com.backpackoder.pocketgeist.pocketgeist.Fichiers.espaceSansSeance(this)
        swEspace.setOnCheckedChangeListener { _, v -> com.backpackoder.pocketgeist.pocketgeist.Fichiers.regler(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.ESPACE_SANS_SEANCE, v) }
        val swSupprimer = e.interrupteur(protections, getString(R.string.pg_fichiers_supprimer), getString(R.string.pg_fichiers_supprimer_detail))
        swSupprimer.isChecked = com.backpackoder.pocketgeist.pocketgeist.Fichiers.permis(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.SUPPRIMER)
        avecAvertissement(swSupprimer, R.string.pg_avert_fichiers_supprimer) { com.backpackoder.pocketgeist.pocketgeist.Fichiers.regler(this, com.backpackoder.pocketgeist.pocketgeist.Fichiers.SUPPRIMER, it) }
        // presse-papiers et arrêt d'applis : chacun son droit, éteint par défaut (lot 2 de l'évaluation, 15/11/2026)
        for ((cle, titre, detail) in listOf(Triple("presse_papiers_ia", R.string.pg_presse_papiers_ia, R.string.pg_presse_papiers_ia_detail),
                Triple("arret_applis_ia", R.string.pg_arret_applis_ia, R.string.pg_arret_applis_ia_detail),
                Triple("envoi_ia", R.string.pg_envoi_ia, R.string.pg_envoi_ia_detail))) {
            val sw = e.interrupteur(protections, getString(titre), getString(detail))
            sw.isChecked = com.backpackoder.pocketgeist.pocketgeist.Pilotage.droitAccorde(this, cle)
            sw.setOnCheckedChangeListener { _, v -> com.backpackoder.pocketgeist.pocketgeist.Pilotage.setDroit(this, cle, v) }
        }

        val avantConnecteur = e.colonne.childCount
        carteConnecteur()
        val cartesConnecteur = (avantConnecteur until e.colonne.childCount).map { e.colonne.getChildAt(it) }



        fun vue(c: android.widget.LinearLayout) = c.parent as android.view.View
        val cloud = carteCloud()
        val ajout = e.carte(getString(R.string.pg_appareil_ajouter), getString(R.string.pg_appareil_ajouter_detail))
        e.bouton(ajout, "➕  " + getString(R.string.pg_appareil_ajouter)) { ajouterAppareil() }
        val compte = CarteCompte(this, e).also { carteCompte = it }
        val avantIA = e.colonne.childCount
        ReglagesIA(this, e).also { reglagesIA = it }.construire()
        val cartesIA = (avantIA until e.colonne.childCount).map { e.colonne.getChildAt(it) }
        // les composants libres de l'appli et leurs licences (comme dans toutes les applis)
        val apropos = e.carte("Pocketgeist " + version())
        carteMiseAJour(apropos)
        e.bouton(apropos, "📄  " + getString(R.string.pg_licences_titre)) { startActivity(Intent(this, LicencesActivity::class.java)) }
        // une page par sujet (27/12/2026) : la liste d'abord, courte ; chaque ligne ouvre ses cartes
        pages = mapOf(
            COMPTE to (R.string.pg_compte_titre to listOf(compte.contenu)),
            IA to (R.string.pg_reg_ia to cartesIA),
            APPLIS to (R.string.pg_reg_applis to cartesConnecteur),
            PILOTAGE to (R.string.pg_section_pilotage to listOf(vue(pilotage))),
            PROTECTIONS to (R.string.pg_section_protections to listOf(vue(protections))),
            AUTORISATIONS to (R.string.pg_section_permissions to listOf(vue(perms))),
            APROPOS to (R.string.pg_apropos_titre to listOf(vue(apropos))),
            AVANCE to (R.string.pg_section_avance to listOf(vue(appareils), vue(ajout), vue(cloud), vue(serveurs), vue(jeton))),
        )
        montrerPage(savedInstanceState?.getInt(EXTRA_PAGE) ?: intent.getIntExtra(EXTRA_PAGE, LISTE), anime = false)

        // l'onglet Réglages de la barre du bas ; un identifiant fixe : la position dans la page revient après un
        // changement de thème (l'écran est refait)
        e.racine.id = R.id.pg_defilement_reglages
        val O = com.backpackoder.pocketgeist.pocketgeist.Onglets
        val barre = O.barre(this, O.REGLAGES) { o -> if (o == O.REGLAGES) { if (page != LISTE) montrerPage(LISTE) else e.racine.smoothScrollTo(0, 0) } else O.revenir(this, o) }
        setContentView(O.habiller(this, e.racine, barre))
        // retour : la feuille ouverte se ferme d'elle-même ; puis de la page à la liste ; puis l'Accueil
        onBackPressedDispatcher.addCallback(this, object : androidx.activity.OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (page != LISTE) montrerPage(LISTE) else O.revenir(this@SettingsActivity, O.ACCUEIL) }
        })
    }

    // ---- la liste et ses pages ----

    private var pages: Map<Int, Pair<Int, List<android.view.View>>> = emptyMap()
    private var page = LISTE

    private fun version() = runCatching { packageManager.getPackageInfo(packageName, 0).versionName }.getOrNull().orEmpty()

    private fun montrerPage(p: Int, anime: Boolean = true) {
        page = p
        e.colonne.removeAllViews()
        val x = pages[p]
        if (x == null) liste()
        else { e.entete(getString(x.first)) { montrerPage(LISTE) }; x.second.forEach { e.colonne.addView(it) } }
        if (p == COMPTE) carteCompte?.afficher()
        e.racine.scrollTo(0, 0)
        if (anime) { e.colonne.alpha = 0f; e.colonne.animate().alpha(1f).setDuration(180).start() } else e.colonne.alpha = 1f
    }

    private fun liste() {
        val F = com.backpackoder.pocketgeist.pocketgeist.FournisseurIA
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        fun ligne(m: android.widget.LinearLayout, icone: Int, nom: Int, valeur: String?, p: Int) = e.ligneMenu(m, icone, getString(nom), valeur) { montrerPage(p) }
        e.entete(getString(R.string.pg_reglages))
        val a = e.menu()
        ligne(a, R.drawable.ic_t_compte, R.string.pg_reg_compte, C.compte(this).ifBlank { null }, COMPTE)
        ligne(a, R.drawable.ic_t_ia, R.string.pg_reg_ia, if (F.lire(this).configure) F.nomIA(this) else getString(R.string.pg_reg_aucune), IA)
        ligne(a, R.drawable.ic_t_lien, R.string.pg_reg_applis, C.ias(this).joinToString(", ").ifBlank { getString(R.string.pg_reg_aucune) }, APPLIS)
        val b = e.menu()
        ligne(b, R.drawable.ic_t_main, R.string.pg_section_pilotage, null, PILOTAGE)
        ligne(b, R.drawable.ic_t_bouclier, R.string.pg_section_protections, null, PROTECTIONS)
        ligne(b, R.drawable.ic_t_valider, R.string.pg_section_permissions, if (!sansRestrictionBatterie() || !notifsAutorisees()) getString(R.string.pg_reg_a_completer) else null, AUTORISATIONS)
        val c = e.menu()
        e.ligneMenu(c, R.drawable.ic_t_langue, getString(R.string.pg_section_langue), LANGUES.first { it.first == langueActuelle() }.second ?: getString(R.string.pg_theme_systeme)) { choisirLangue() }
        val A = com.backpackoder.pocketgeist.pocketgeist.Apparence
        e.ligneMenu(c, R.drawable.ic_t_lune, getString(R.string.pg_theme), getString(THEMES.getValue(A.choix(this)).second)) { choisirTheme() }
        e.ligneMenu(c, R.drawable.ic_t_aide, getString(R.string.pg_tuto_titre)) {
            Feuille.ouvrir(this, getString(R.string.pg_tuto_titre), getString(R.string.pg_tuto_detail),
                actions = listOf(Feuille.Action("▶", getString(R.string.pg_tuto_lancer)) { com.backpackoder.pocketgeist.ui.MainActivity.lancerTutoriel(this) })) }
        ligne(c, R.drawable.ic_t_infos, R.string.pg_apropos_titre, version(), APROPOS)
        ligne(c, R.drawable.ic_t_avance, R.string.pg_section_avance, null, AVANCE)
    }

    private fun langueActuelle() = androidx.appcompat.app.AppCompatDelegate.getApplicationLocales().toLanguageTags().substringBefore(',').substringBefore('-').let { l -> if (LANGUES.any { it.first == l }) l else "" }

    private fun choisirLangue() = Feuille.ouvrir(this, getString(R.string.pg_section_langue), null, actions = LANGUES.map { (code, nom) ->
        val oui = code == langueActuelle()
        Feuille.Action(if (oui) "✓" else "🌐", nom ?: getString(R.string.pg_langue_auto), if (oui) Feuille.Genre.PRINCIPAL else Feuille.Genre.SECONDAIRE) {
            androidx.appcompat.app.AppCompatDelegate.setApplicationLocales(
                if (code.isEmpty()) androidx.core.os.LocaleListCompat.getEmptyLocaleList() else androidx.core.os.LocaleListCompat.forLanguageTags(code))
        }
    })

    private fun choisirTheme() {
        val A = com.backpackoder.pocketgeist.pocketgeist.Apparence
        Feuille.ouvrir(this, getString(R.string.pg_theme), null, actions = A.CHOIX.map { t ->
            val oui = t == A.choix(this)
            Feuille.Action(if (oui) "✓" else THEMES.getValue(t).first, getString(THEMES.getValue(t).second), if (oui) Feuille.Genre.PRINCIPAL else Feuille.Genre.SECONDAIRE) { A.changer(this, t) }
        })
    }

    override fun onSaveInstanceState(outState: Bundle) { super.onSaveInstanceState(outState); outState.putInt(EXTRA_PAGE, page) }
    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); setIntent(intent); montrerPage(intent.getIntExtra(EXTRA_PAGE, LISTE), anime = false) }

    companion object {
        const val EXTRA_PAGE = "pg_page"
        const val LISTE = 0; const val COMPTE = 1; const val IA = 2; const val APPLIS = 3; const val PILOTAGE = 4
        const val PROTECTIONS = 5; const val AUTORISATIONS = 6; const val APROPOS = 7; const val AVANCE = 8
        private val LANGUES = listOf("" to null, "fr" to "Français", "en" to "English", "es" to "Español")
        private val THEMES = com.backpackoder.pocketgeist.pocketgeist.Apparence.let { mapOf(it.SYSTEME to ("📱" to R.string.pg_theme_systeme), it.CLAIR to ("☀" to R.string.pg_theme_clair), it.SOMBRE to ("🌙" to R.string.pg_theme_sombre)) }

        /** Ouvrir une page des Réglages directement. */
        fun ouvrir(a: android.app.Activity, page: Int) =
            a.startActivity(Intent(a, SettingsActivity::class.java).putExtra(EXTRA_PAGE, page).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
    }

    private var majApropos: (() -> Unit)? = null

    /** Mon cloud : le serveur de la personne (kit de la page de téléchargement), relié par la même feuille que l'onglet. */
    private fun carteCloud(): android.widget.LinearLayout {
        val D = com.backpackoder.pocketgeist.pocketgeist.Distant
        val M = com.backpackoder.pocketgeist.pocketgeist.MonCloud
        val carte = e.carte(getString(R.string.pg_cloud_titre), getString(R.string.pg_cloud_detail))
        val etat = e.note(carte, "")
        fun maj() {
            val a = M.adresse(this).ifBlank { D.adresseReglee(this) }
            etat.text = when {
                a.isBlank() -> getString(R.string.pg_cloud_aucun)
                M.relie(this) || D.pret() -> "● " + getString(R.string.pg_cloud_relie, M.nom(this).ifBlank { a })
                else -> getString(R.string.pg_cloud_attente, a)
            }
        }
        maj()
        e.bouton(carte, "⚙  " + getString(R.string.pg_cloud_regler)) {
            com.backpackoder.pocketgeist.ui.RelierCloud.ouvrir(this) { maj(); etat.postDelayed({ maj() }, 4000) }
        }
        return carte
    }

    /** Mises à jour depuis le site de Pocketgeist : état, bouton, interrupteur « automatiques » (27/11/2026). */
    private fun carteMiseAJour(apropos: android.widget.LinearLayout) {
        val maj = com.backpackoder.pocketgeist.pocketgeist.MiseAJour
        val etatMaj = android.widget.TextView(this).apply {
            textSize = 13.5f; setPadding(0, dp(6), 0, 0)
            setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux))
        }
        apropos.addView(etatMaj)
        var recherche = false
        lateinit var maj2: () -> Unit
        val boutonMaj = e.bouton(apropos, "") {
            recherche = true
            maj2()
            val installer = maj.disponible != null
            Thread { maj.verifier(applicationContext, installer); runOnUiThread { recherche = false; maj2() } }.start()
        }
        maj2 = {
            val v = maj.disponible?.nom.orEmpty()
            val texte = when {
                recherche && maj.etat != MiseAJour.Etat.TELECHARGEMENT && maj.etat != MiseAJour.Etat.INSTALLATION ->
                    getString(R.string.pg_maj_verification)
                maj.etat == MiseAJour.Etat.A_JOUR -> getString(R.string.pg_maj_a_jour)
                maj.etat == MiseAJour.Etat.DISPONIBLE -> getString(R.string.pg_maj_disponible, v)
                maj.etat == MiseAJour.Etat.TELECHARGEMENT -> getString(R.string.pg_maj_telechargement, v)
                maj.etat == MiseAJour.Etat.INSTALLATION -> getString(R.string.pg_maj_installation, v)
                maj.etat == MiseAJour.Etat.ERREUR -> getString(R.string.pg_maj_erreur, maj.derniereErreur(this))
                else -> ""
            }
            etatMaj.text = texte
            etatMaj.visibility = if (texte.isEmpty()) android.view.View.GONE else android.view.View.VISIBLE
            boutonMaj.isEnabled = !recherche && maj.etat != MiseAJour.Etat.TELECHARGEMENT && maj.etat != MiseAJour.Etat.INSTALLATION
            val texteBouton = if (maj.disponible != null) "⬇  " + getString(R.string.pg_maj_installer, v) else "🔄  " + getString(R.string.pg_maj_verifier)
            // une version à installer : bouton plein (action principale) ; sinon bouton à contour
            val couleur = { id: Int -> androidx.core.content.ContextCompat.getColor(this, id) }
            val plein = maj.disponible != null
            boutonMaj.backgroundTintList = android.content.res.ColorStateList.valueOf(
                if (plein) couleur(R.color.pg_accent) else android.graphics.Color.TRANSPARENT)
            boutonMaj.setTextColor(couleur(if (plein) R.color.pg_sur_bouton else R.color.pg_accent))
            com.backpackoder.pocketgeist.pocketgeist.Icones.poser(boutonMaj, texteBouton)
        }
        majApropos = maj2
        maj2()
        val auto = e.interrupteur(apropos, getString(R.string.pg_maj_auto), getString(R.string.pg_maj_auto_detail))
        auto.isChecked = maj.automatique(this)
        auto.setOnCheckedChangeListener { _, oui -> maj.setAutomatique(this, oui) }
    }

    override fun onResume() {
        super.onResume()
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = true
        config.addListener(this)
        rafraichir()
        if (page == LISTE) montrerPage(LISTE, anime = false) else if (page == COMPTE) carteCompte?.afficher()
        reglagesIA?.rafraichir()
        relireIas()
        com.backpackoder.pocketgeist.pocketgeist.MiseAJour.ecouteur = majApropos
        majApropos?.invoke()
        // « Toutes sauf 2 » / « Seulement 3 »
        val n = com.backpackoder.pocketgeist.pocketgeist.Pilotage.listeApplis(this).size
        resumeApplis?.text = if (com.backpackoder.pocketgeist.pocketgeist.Pilotage.modeApplis(this) == "seulement")
            resources.getQuantityString(R.plurals.pg_applis_resume_seulement, n, n)
            else if (n == 0) getString(R.string.pg_applis_resume_toutes) else resources.getQuantityString(R.plurals.pg_applis_resume_sauf, n, n)
    }

    override fun onPause() {
        com.backpackoder.pocketgeist.pocketgeist.Pilotage.reglagesPocketgeistOuverts = false
        config.removeListener(this)
        com.backpackoder.pocketgeist.pocketgeist.MiseAJour.ecouteur = null
        super.onPause()
    }

    override fun onDestroy() { carteCompte?.detruire(); super.onDestroy() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private lateinit var e: com.backpackoder.pocketgeist.pocketgeist.Ecran
    private var carteCompte: CarteCompte? = null
    private var reglagesIA: ReglagesIA? = null
    private var resumeApplis: android.widget.TextView? = null
    private lateinit var etatConnecteur: android.widget.TextView

    /** Les applis d'IA (Claude, ChatGPT, Gemini, Le Chat) : celles déjà reliées, en relier une, puis les réglages du connecteur. */
    private fun carteConnecteur() {
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        val ia = com.backpackoder.pocketgeist.ui.ConnexionIA(this) { }
        val boite = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL }
        e.colonne.addView(boite)
        dessinerIas = {
            boite.removeAllViews()
            val m = e.menu(boite); val reliees = C.ias(this)
            for (x in com.backpackoder.pocketgeist.ui.ConnexionIA.APPLIS_IA.keys)
                e.ligneMenu(m, if (x in reliees) R.drawable.ic_t_valider else R.drawable.ic_t_plus, x, if (x in reliees) getString(R.string.pg_conn_reliee) else getString(R.string.pg_conn_relier)) {
                    if (x in reliees) ia.ouvrirAppli(x) else relierIA(x) }
        }
        dessinerIas?.invoke()
        val carte = e.carte()
        val sw = e.interrupteur(carte, getString(R.string.pg_conn_activer), getString(R.string.pg_conn_activer_detail))
        sw.isChecked = C.actif(this)
        interrupteurConnecteur = sw
        etatConnecteur = e.note(carte, "")
        e.bouton(carte, getString(R.string.pg_conn_revoquer)) {
            Feuille.ouvrir(this, getString(R.string.pg_conn_revoquer_titre), getString(R.string.pg_conn_revoquer_confirmer),
                actions = listOf(Feuille.Action("🔌", getString(R.string.pg_conn_revoquer_oui), Feuille.Genre.DANGER) {
                    Thread {
                        val ok = try { C.revoquer(this); true } catch (_: Exception) { false }
                        runOnUiThread { android.widget.Toast.makeText(this, if (ok) R.string.pg_conn_revoque else R.string.pg_conn_revoque_echec, android.widget.Toast.LENGTH_SHORT).show(); relireIas() }
                    }.start()
                }))
        }
        e.bouton(carte, "⚙  " + getString(R.string.pg_conn_avance)) {
            val champ = Feuille.champ(this, "https://…", C.adresse(this), android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
            Feuille.ouvrir(this, getString(R.string.pg_conn_avance), getString(R.string.pg_conn_avance_detail), vue = champ, actions = listOf(
                Feuille.Action("💾", getString(R.string.pg_enregistrer)) { C.regler(this, sw.isChecked, champ.text.toString()); majConnecteur() }))
        }
        sw.setOnCheckedChangeListener { _, on -> C.regler(this, on, C.adresse(this)); majConnecteur() }
        C.surEtat = { runOnUiThread { majConnecteur() } }
        majConnecteur()
    }

    private var dessinerIas: (() -> Unit)? = null
    private var interrupteurConnecteur: SwitchMaterial? = null

    private fun relireIas() {
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        if (C.actif(this)) Thread { runCatching { C.relireIas(this) }; runOnUiThread { if (!isDestroyed) dessinerIas?.invoke() } }.start() else dessinerIas?.invoke()
    }

    /** Relier l'appli de [ia] : copier l'adresse, l'ajouter là-bas (sa page d'aide dit où), puis accepter ici. */
    private fun relierIA(ia: String) {
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        if (!C.actif(this)) interrupteurConnecteur?.isChecked = true // relier veut dire allumer le connecteur
        val note = when (ia) { "ChatGPT" -> "\n\n" + getString(R.string.pg_conn_note_chatgpt); "Gemini" -> "\n\n" + getString(R.string.pg_conn_note_gemini); else -> "" }
        Feuille.ouvrir(this, getString(R.string.pg_conn_relier_titre, ia), getString(R.string.pg_conn_etapes, ia) + note, annuler = getString(R.string.pg_feuille_fermer), actions = listOf(
            Feuille.Action("📋", getString(R.string.pg_conn_copier), fermer = false) {
                getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(android.content.ClipData.newPlainText("Pocketgeist", C.adresse(this) + "/mcp"))
                android.widget.Toast.makeText(this, R.string.pg_conn_copiee, android.widget.Toast.LENGTH_SHORT).show()
            },
            Feuille.Action("📖", getString(R.string.pg_conn_ou, ia), Feuille.Genre.SECONDAIRE, fermer = false) {
                ouvrir(Intent(Intent.ACTION_VIEW, Uri.parse(com.backpackoder.pocketgeist.ui.ConnexionIA.AIDES_IA.getValue(ia)))) },
            Feuille.Action("🔢", getString(R.string.pg_conn_code), Feuille.Genre.SECONDAIRE) { startActivity(Intent(this, com.backpackoder.pocketgeist.ui.CodeActivity::class.java)) },
        ))
    }

    private fun majConnecteur() {
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        etatConnecteur.text = getString(when { !C.actif(this) -> R.string.pg_conn_etat_off; C.connecte -> R.string.pg_conn_etat_ok; else -> R.string.pg_conn_etat_attente })
    }

    /** Noms des appareils (Tailscale répond au nom d'une adresse 100.x / fd7a:…), cherchés une fois en arrière-plan. */
    private val nomsAppareils = java.util.concurrent.ConcurrentHashMap<String, String>()
    private var nomsCherches = false

    private fun chercherNoms(liste: Collection<String>) {
        if (nomsCherches) return
        nomsCherches = true
        Thread {
            liste.forEach { ip ->
                try {
                    val n = java.net.InetAddress.getByName(ip).canonicalHostName
                    if (n.isNotBlank() && n != ip && !n.first().isDigit() && !n.contains(':')) nomsAppareils[ip] = n.substringBefore('.')
                } catch (_: Exception) { }
            }
            if (nomsAppareils.isNotEmpty()) runOnUiThread { afficherAppareils() }
        }.start()
    }

    /** Une ligne par appareil autorisé, avec une croix pour le retirer (après confirmation). */
    private fun afficherAppareils() {
        listeAppareils.removeAllViews()
        val liste = AccesClient.liste()
        chercherNoms(liste)
        if (liste.isEmpty()) {
            listeAppareils.addView(android.widget.TextView(this).apply {
                text = getString(R.string.pg_appareils_vide); textSize = 14f
                setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux))
            })
        }
        // une ligne par appareil : son nom (Tailscale) en grand, ses adresses en petit
        AccesClient.initNoms(this)
        // le nom choisi par l'utilisateur d'abord, sinon celui de Tailscale, sinon l'adresse
        val groupes = liste.groupBy { AccesClient.nom(it) ?: nomsAppareils[it] ?: it }
        groupes.forEach { (nom, adresses) ->
            val ip = adresses.first()
            val ligne = android.widget.LinearLayout(this).apply {
                orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL
            }
            val textes = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL }
            textes.addView(android.widget.TextView(this).apply {
                text = nom; textSize = 15.5f
                setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte))
            })
            if (nom != ip || adresses.size > 1) textes.addView(android.widget.TextView(this).apply {
                text = adresses.joinToString("  ·  "); textSize = 11.5f; typeface = android.graphics.Typeface.MONOSPACE
                setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux))
            })
            ligne.addView(textes, android.widget.LinearLayout.LayoutParams(0, android.widget.LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            // un appui sur l'appareil : lui donner un nom
            textes.setOnClickListener { nommerAppareil(adresses, nom.takeIf { it != ip } ?: "") }
            ligne.addView(android.widget.ImageButton(this).apply {
                setImageResource(R.drawable.ic_pg_effacer); contentDescription = getString(R.string.pg_appareil_retirer)
                setColorFilter(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux))
                val fond = android.util.TypedValue()
                theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, fond, true)
                setBackgroundResource(fond.resourceId)
                setOnClickListener {
                    com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this@SettingsActivity, texte = getString(R.string.pg_appareil_retirer_confirmer, nom),
                        actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("🗑", getString(R.string.pg_appareil_retirer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) {
                            AccesClient.enregistrer(AccesClient.liste() - adresses.toSet()); afficherAppareils()
                        }))
                }
            }, android.widget.LinearLayout.LayoutParams(dp(44), dp(44)))
            listeAppareils.addView(ligne)
        }
    }

    /** Fiche d'un appareil : son nom (choisi par l'utilisateur) et son adresse. */
    private fun nommerAppareil(adresses: List<String>, actuel: String) {
        val champ = com.backpackoder.pocketgeist.pocketgeist.Feuille.champ(this, getString(R.string.pg_appareil_nom_indice), actuel)
        com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_appareil_nommer), adresses.joinToString("  ·  "), champ,
            listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("💾", getString(R.string.pg_enregistrer)) {
                adresses.forEach { AccesClient.nommer(it, champ.text.toString()) }; afficherAppareils() }))
    }

    private fun ajouterAppareil() {
        val champNom = com.backpackoder.pocketgeist.pocketgeist.Feuille.champ(this, getString(R.string.pg_appareil_nom_indice))
        val champ = com.backpackoder.pocketgeist.pocketgeist.Feuille.champ(this, getString(R.string.pg_appareil_ip_indice), type = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
        com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_appareil_ajouter), getString(R.string.pg_appareil_ajouter_detail), com.backpackoder.pocketgeist.pocketgeist.Feuille.champs(this, champNom, champ),
            listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("💾", getString(R.string.pg_enregistrer)) {
                val ip = champ.text.toString().trim()
                if (AccesClient.adresseValide(ip)) {
                    AccesClient.ajouter(ip); AccesClient.initNoms(this)
                    if (champNom.text.isNotBlank()) AccesClient.nommer(ip, champNom.text.toString())
                    afficherAppareils()
                }
                else android.widget.Toast.makeText(this, getString(R.string.pg_adresse_invalide, ip), android.widget.Toast.LENGTH_LONG).show()
            }))
    }

    /** Affiche un code à 6 chiffres valable 2 minutes ; se ferme tout seul quand un appareil est appairé. */
    private fun appairer() {
        val code = Appairage.demarrer()
        // annuler, retour ou toucher à côté : le code ne reste pas valable
        val feuille = com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_code_titre, code.substring(0, 3) + " " + code.substring(3)), " ",
            surAbandon = { Appairage.arreter() }, surFermeture = { minuterie.removeCallbacksAndMessages(null) })
        val texte = feuille.texte
        val dialogue = feuille
        val adresse = adressesDuTelephone().firstOrNull() ?: "<ip>"
        val tic = object : Runnable {
            override fun run() {
                val appaire = Appairage.dernierAppareil
                when {
                    appaire != null -> {
                        dialogue.fermer()
                        afficherAppareils()
                        android.widget.Toast.makeText(this@SettingsActivity,
                            getString(R.string.pg_appaire, appaire), android.widget.Toast.LENGTH_LONG).show()
                    }
                    !Appairage.actif() -> { texte.text = getString(R.string.pg_code_expire) }
                    else -> {
                        texte.text = getString(R.string.pg_code_detail, Appairage.msRestantes() / 1000,
                            adresse, config.socketServerPort, code)
                        minuterie.postDelayed(this, 1000)
                    }
                }
            }
        }
        tic.run()
    }

    /** Adresses IP de ce téléphone (Tailscale, Wi-Fi…), pour savoir où joindre Pocketgeist. */
    private fun adressesDuTelephone(): List<String> = try {
        java.net.NetworkInterface.getNetworkInterfaces().toList()
            .filter { it.isUp && !it.isLoopback }
            .flatMap { it.inetAddresses.toList() }
            .filterIsInstance<java.net.Inet4Address>()
            .mapNotNull { it.hostAddress }
            .sortedBy { if (it.startsWith("100.")) 0 else 1 }
    } catch (_: Exception) { emptyList() }

    private fun ouvrir(intent: Intent) {
        try { startActivity(intent) } catch (_: Exception) {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
        }
        rafraichir()
    }

    private fun sansRestrictionBatterie() =
        getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(packageName) == true

    private fun notifsAutorisees() = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
        checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    private fun rafraichir() {
        miseAJourEnCours = true
        http.isChecked = config.socketServerEnabled
        ws.isChecked = config.websocketEnabled
        batterie.isChecked = sansRestrictionBatterie()
        installer.isChecked = packageManager.canRequestPackageInstalls()
        notifAffichage.isChecked = notifsAutorisees()
        miseAJourEnCours = false
    }

    override fun onOverlayVisibilityChanged(visible: Boolean) {}
    override fun onOverlayOffsetChanged(offset: Int) {}
    override fun onSocketServerEnabledChanged(enabled: Boolean) { runOnUiThread { rafraichir() } }
    override fun onSocketServerPortChanged(port: Int) {}
    override fun onWebSocketEnabledChanged(enabled: Boolean) { runOnUiThread { rafraichir() } }
    override fun onWebSocketPortChanged(port: Int) {}

    /** Un réglage sensible : l'activer demande une confirmation qui dit le risque ; le désactiver, jamais. */
    private fun avecAvertissement(sw: android.widget.CompoundButton, message: Int, enregistrer: (Boolean) -> Unit) {
        var retour = false
        sw.setOnCheckedChangeListener { _, actif ->
            if (retour) { retour = false; return@setOnCheckedChangeListener }
            if (!actif) { enregistrer(false); return@setOnCheckedChangeListener }
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_avert_titre), getString(message),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("⚠", getString(R.string.pg_avert_activer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) { enregistrer(true) }),
                surAbandon = { retour = true; sw.isChecked = false })
        }
    }
}
