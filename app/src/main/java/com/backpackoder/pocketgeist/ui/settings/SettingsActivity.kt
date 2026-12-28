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


        // chaque page est une suite de vues, construite ici puis montrée par montrerPage
        fun page(construire: () -> Unit): List<android.view.View> {
            val avant = e.colonne.childCount; construire()
            return (avant until e.colonne.childCount).map { e.colonne.getChildAt(it) }
        }
        val avance = page { pageAvance() }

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
        val protections = page { pageProtections() }
        val cartesConnecteur = page { carteConnecteur() }
        fun vue(c: android.widget.LinearLayout) = c.parent as android.view.View
        val compte = CarteCompte(this, e).also { carteCompte = it }
        val cartesIA = page { ReglagesIA(this, e).also { reglagesIA = it }.construire() }
        val apropos = page {
            // installée par un magasin d'applis (F-Droid…) : c'est lui qui la met à jour, l'appli ne propose rien
            val magasin = MiseAJour.magasin(this)
            if (magasin == null) carteMiseAJour(e.carte("Pocketgeist " + version()))
            val m = e.menu()
            if (magasin != null) {
                e.ligneMenu(m, R.drawable.ic_t_infos, "Pocketgeist", version(), action = null)
                e.ligneMenu(m, R.drawable.ic_t_actualiser, getString(R.string.pg_maj_titre), magasin, action = null)
            }
            // les composants libres de l'appli et leurs licences (comme dans toutes les applis)
            e.ligneMenu(m, R.drawable.ic_t_document, getString(R.string.pg_licences_titre)) { startActivity(Intent(this, LicencesActivity::class.java)) }
        }
        // une page par sujet (27/12/2026) : la liste d'abord, courte ; chaque ligne ouvre ses cartes
        pages = mapOf(
            COMPTE to (R.string.pg_compte_titre to listOf(compte.contenu)),
            IA to (R.string.pg_reg_ia to cartesIA),
            APPLIS to (R.string.pg_reg_applis to cartesConnecteur),
            PILOTAGE to (R.string.pg_section_pilotage to listOf(vue(pilotage))),
            PROTECTIONS to (R.string.pg_section_protections to protections),
            AUTORISATIONS to (R.string.pg_section_permissions to listOf(vue(perms))),
            APROPOS to (R.string.pg_apropos_titre to apropos),
            AVANCE to (R.string.pg_section_avance to avance),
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

    /** Où en était chaque page : au retour, la liste est là où on l'avait laissée (27/12/2026). */
    private val positions = HashMap<Int, Int>()

    private fun montrerPage(p: Int, anime: Boolean = true) {
        val meme = p == page && e.colonne.childCount > 0
        positions[page] = e.racine.scrollY
        page = p
        e.colonne.removeAllViews()
        val x = pages[p]
        if (x == null) liste()
        else { e.entete(getString(x.first)) { montrerPage(LISTE) }; x.second.forEach { e.colonne.addView(it) } }
        if (p == COMPTE) carteCompte?.afficher()
        // une page qu'on ouvre commence en haut ; la liste, et la page déjà affichée, gardent leur place
        val y = if (p == LISTE || meme) positions[p] ?: 0 else 0
        e.racine.scrollTo(0, 0)
        if (y > 0) e.racine.viewTreeObserver.addOnPreDrawListener(object : android.view.ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean { e.racine.viewTreeObserver.removeOnPreDrawListener(this); e.racine.scrollTo(0, y); return true }
        })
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
        e.ligneMenu(c, R.drawable.ic_t_loupe, getString(R.string.pg_nav_moteur), com.backpackoder.pocketgeist.pocketgeist.NavigateurSeances.moteur(this).nom) {
            com.backpackoder.pocketgeist.ui.SessionsActivity.choisirMoteur(this) { montrerPage(LISTE, anime = false) } }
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

    // ---- Avancé : les ordinateurs qui pilotent ce téléphone sans passer par le compte ----

    private fun pageAvance() {
        e.section(getString(R.string.pg_section_appareils), getString(R.string.pg_appareils_detail))
        listeAppareils = e.menu()
        afficherAppareils()

        e.section(getString(R.string.pg_section_serveurs), getString(R.string.pg_serveurs_detail))
        val m = e.menu()
        http = e.interrupteurMenu(m, getString(R.string.pg_serveur_http), getString(R.string.pg_http_detail))
        http.setOnCheckedChangeListener { _, c -> if (!miseAJourEnCours) config.setSocketServerEnabledWithNotification(c) }
        ws = e.interrupteurMenu(m, getString(R.string.pg_serveur_ws), getString(R.string.pg_ws_detail))
        ws.setOnCheckedChangeListener { _, c -> if (!miseAJourEnCours) config.setWebSocketEnabledWithNotification(c) }
        e.ligneMenu(m, R.drawable.ic_t_tel, getString(R.string.pg_mes_adresses), sous = adressesDuTelephone().joinToString("  ·  ").ifEmpty { "?" }, action = null)
        e.ligneMenu(m, R.drawable.ic_t_cle, getString(R.string.pg_section_jeton)) { feuilleCle() }
        lignePorts = e.ligneMenu(m, R.drawable.ic_t_avance, getString(R.string.pg_ports_avance), "${config.socketServerPort} · ${config.websocketPort}") { feuillePorts() }

        e.section(getString(R.string.pg_conn_section), getString(R.string.pg_conn_avance_detail))
        val C = com.backpackoder.pocketgeist.pocketgeist.Connecteur
        fun nomDuConnecteur() = C.adresse(this).let { if (it == C.ADRESSE_COMMUNE) "Pocketgeist" else Uri.parse(it).host ?: it }
        lateinit var valeur: android.widget.TextView
        valeur = e.ligneMenu(e.menu(), R.drawable.ic_t_lien, getString(R.string.pg_conn_avance), nomDuConnecteur()) {
            val commun = C.adresse(this) == C.ADRESSE_COMMUNE
            val champ = Feuille.champ(this, "https://…", if (commun) "" else C.adresse(this), android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_URI)
            lateinit var f: Feuille.Ouverte
            f = Feuille.ouvrir(this, getString(R.string.pg_conn_avance), getString(R.string.pg_conn_avance_detail), vue = champ, actions = listOf(
                Feuille.Action("💾", getString(R.string.pg_enregistrer), fermer = false) {
                    // même règle que Mon cloud : jamais une adresse d'Internet sans chiffrement, ni une saisie qui ne mène nulle part
                    val M = com.backpackoder.pocketgeist.pocketgeist.MonCloud
                    val adr = champ.text.toString().trim().let { if (it.isEmpty()) "" else M.normaliser(it) }
                    if (adr.isNotEmpty() && !M.adresseAdmise(adr)) champ.error = getString(R.string.pg_cloud_adresse_invalide)
                    else { C.regler(this, C.actif(this), adr); majConnecteur(); valeur.text = nomDuConnecteur(); f.fermer() }
                }))
        }
    }

    private var lignePorts: android.widget.TextView? = null

    /** La clé que les ordinateurs autorisés présentent à chaque demande : la copier, ou en changer. */
    private fun feuilleCle() = Feuille.menu(this, getString(R.string.pg_section_jeton), listOf(
        Feuille.Ligne(R.drawable.ic_t_copier, getString(R.string.pg_copier_jeton)) {
            // marquée sensible : Android ne l'affiche pas dans l'aperçu du presse-papiers ni ne la propose au clavier
            val clip = android.content.ClipData.newPlainText("Pocketgeist", config.authToken)
            clip.description.extras = android.os.PersistableBundle().apply {
                if (Build.VERSION.SDK_INT >= 33) putBoolean(android.content.ClipDescription.EXTRA_IS_SENSITIVE, true)
                putBoolean("android.content.extra.IS_SENSITIVE", true) // Android 12 et avant : la clé reconnue par les claviers
            }
            getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(clip)
            android.widget.Toast.makeText(this, R.string.pg_jeton_copie, android.widget.Toast.LENGTH_SHORT).show()
        },
        Feuille.Ligne(R.drawable.ic_t_actualiser, getString(R.string.pg_changer_jeton)) {
            Feuille.ouvrir(this, getString(R.string.pg_changer_jeton), getString(R.string.pg_changer_jeton_confirmer),
                actions = listOf(Feuille.Action("🔄", getString(R.string.pg_changer_jeton), Feuille.Genre.DANGER) {
                    config.regenererJeton()
                    android.widget.Toast.makeText(this, R.string.pg_jeton_change, android.widget.Toast.LENGTH_LONG).show()
                }))
        }), texte = getString(R.string.pg_jeton_detail))

    private fun feuillePorts() {
        val nombre = android.text.InputType.TYPE_CLASS_NUMBER
        val a = Feuille.champ(this, getString(R.string.pg_serveur_http), config.socketServerPort.toString(), nombre)
        val b = Feuille.champ(this, getString(R.string.pg_serveur_ws), config.websocketPort.toString(), nombre)
        fun titre(id: Int) = android.widget.TextView(this).apply { text = getString(id); textSize = 13.5f; setTextColor(androidx.core.content.ContextCompat.getColor(this@SettingsActivity, R.color.pg_texte_doux)); setPadding(0, dp(8), 0, 0) }
        lateinit var f: Feuille.Ouverte
        f = Feuille.ouvrir(this, getString(R.string.pg_ports_avance), getString(R.string.pg_ports_detail),
            vue = Feuille.champs(this, titre(R.string.pg_serveur_http), a, titre(R.string.pg_serveur_ws), b), actions = listOf(Feuille.Action("💾", getString(R.string.pg_enregistrer), fermer = false) {
                val x = a.text.toString().toIntOrNull(); val y = b.text.toString().toIntOrNull()
                val bon = { n: Int? -> n != null && n in 1024..65535 }
                if (!bon(x)) a.error = getString(R.string.pg_port_invalide)
                else if (!bon(y) || x == y) b.error = getString(R.string.pg_port_invalide)
                else {
                    if (x != config.socketServerPort) config.setSocketServerPortWithNotification(x!!)
                    if (y != config.websocketPort) config.setWebSocketPortWithNotification(y!!)
                    lignePorts?.text = "$x · $y"; f.fermer()
                }
            }))
    }

    // ---- Protections : ce que l'IA a le droit de faire seule (tout est éteint au départ) ----

    /** Un droit peut changer ailleurs (« Toujours » dans la bulle) : l'interrupteur est relu à chaque retour sur l'écran. */
    private val droitsAffiches = mutableListOf<Pair<android.widget.CompoundButton, () -> Boolean>>()

    private fun pageProtections() {
        val P = com.backpackoder.pocketgeist.pocketgeist.Pilotage
        val F = com.backpackoder.pocketgeist.pocketgeist.Fichiers
        /** [risque] : ce que dit l'avertissement avant de l'activer ; null pour un droit sans danger. */
        fun droit(m: android.widget.LinearLayout, nom: Int, detail: Int, actif: () -> Boolean, risque: Int?, regler: (Boolean) -> Unit) {
            val sw = e.interrupteurMenu(m, getString(nom), getString(detail))
            sw.isChecked = actif()
            droitsAffiches += sw to actif
            if (risque != null) avecAvertissement(sw, risque, regler) else sw.setOnCheckedChangeListener { _, v -> if (!miseAJourEnCours) regler(v) }
        }
        e.explication(e.colonne, getString(R.string.pg_prot_intro)).setPadding(dp(4), 0, dp(4), dp(14))
        e.section(getString(R.string.pg_prot_comptes))
        val comptes = e.menu()
        droit(comptes, R.string.pg_envoi_ia, R.string.pg_envoi_ia_detail, { P.droitAccorde(this, "envoi_ia") }, R.string.pg_avert_envoi) { P.setDroit(this, "envoi_ia", it) }
        droit(comptes, R.string.pg_protection_connexion, R.string.pg_protection_connexion_detail, { P.connexionAutorisee(this) }, R.string.pg_avert_connexion) { P.setConnexionAutorisee(this, it) }
        droit(comptes, R.string.pg_protection_mdp, R.string.pg_protection_mdp_detail, { P.motsDePasseAutorises(this) }, R.string.pg_avert_mdp) { P.setMotsDePasseAutorises(this, it) }
        e.section(getString(R.string.pg_prot_fichiers))
        val fichiers = e.menu()
        droit(fichiers, R.string.pg_fichiers_lister, R.string.pg_fichiers_lister_detail, { F.permis(this, F.LISTER) }, null) { F.regler(this, F.LISTER, it) }
        droit(fichiers, R.string.pg_fichiers_copier, R.string.pg_fichiers_copier_detail, { F.permis(this, F.COPIER) }, R.string.pg_avert_fichiers_copier) { F.regler(this, F.COPIER, it) }
        droit(fichiers, R.string.pg_fichiers_supprimer, R.string.pg_fichiers_supprimer_detail, { F.permis(this, F.SUPPRIMER) }, R.string.pg_avert_fichiers_supprimer) { F.regler(this, F.SUPPRIMER, it) }
        droit(fichiers, R.string.pg_espace_sans_seance, R.string.pg_espace_sans_seance_detail, { F.espaceSansSeance(this) }, null) { F.regler(this, F.ESPACE_SANS_SEANCE, it) }
        e.section(getString(R.string.pg_prot_telephone))
        val tel = e.menu()
        droit(tel, R.string.pg_protection_install, R.string.pg_protection_install_detail, { P.installAutorise(this) }, R.string.pg_avert_install) { P.setInstallAutorise(this, it) }
        droit(tel, R.string.pg_reglages_ia, R.string.pg_reglages_ia_detail, { P.reglagesAutorises(this) }, R.string.pg_avert_reglages) { P.setReglagesAutorises(this, it) }
        droit(tel, R.string.pg_presse_papiers_ia, R.string.pg_presse_papiers_ia_detail, { P.droitAccorde(this, "presse_papiers_ia") }, null) { P.setDroit(this, "presse_papiers_ia", it) }
        droit(tel, R.string.pg_arret_applis_ia, R.string.pg_arret_applis_ia_detail, { P.droitAccorde(this, "arret_applis_ia") }, null) { P.setDroit(this, "arret_applis_ia", it) }
        resumeApplis = e.ligneMenu(e.menu(), R.drawable.ic_t_tel, getString(R.string.pg_applis_titre), " ") { startActivity(Intent(this, ApplisActivity::class.java)) }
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

    override fun onDestroy() { com.backpackoder.pocketgeist.pocketgeist.Connecteur.surEtat = null; carteCompte?.detruire(); super.onDestroy() }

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
                    if (x in reliees) Feuille.menu(this, x, listOf(
                        Feuille.Ligne(R.drawable.ic_t_sortie, getString(R.string.pg_acc_ouvrir, x)) { ia.ouvrirAppli(x) },
                        // son appli redemande parfois un code (autre compte, connecteur ajouté de nouveau) : il reste à portée ici
                        Feuille.Ligne(R.drawable.ic_t_cle, getString(R.string.pg_conn_code)) { startActivity(Intent(this, com.backpackoder.pocketgeist.ui.CodeActivity::class.java)) }))
                    else relierIA(x) }
        }
        val carte = e.carte()
        val sw = e.interrupteur(carte, getString(R.string.pg_conn_activer), getString(R.string.pg_conn_activer_detail))
        sw.isChecked = C.actif(this)
        interrupteurConnecteur = sw
        etatConnecteur = e.note(carte, "")
        val delier = e.bouton(carte, getString(R.string.pg_conn_revoquer)) {
            Feuille.ouvrir(this, getString(R.string.pg_conn_revoquer_titre), getString(R.string.pg_conn_revoquer_confirmer),
                actions = listOf(Feuille.Action("🔌", getString(R.string.pg_conn_revoquer_oui), Feuille.Genre.DANGER) {
                    Thread {
                        val ok = try { C.revoquer(this); true } catch (_: Exception) { false }
                        runOnUiThread { android.widget.Toast.makeText(this, if (ok) R.string.pg_conn_revoque else R.string.pg_conn_revoque_echec, android.widget.Toast.LENGTH_SHORT).show(); relireIas() }
                    }.start()
                }))
        }
        val lignes = dessinerIas
        dessinerIas = { lignes?.invoke(); delier.visibility = if (C.ias(this).isEmpty()) android.view.View.GONE else android.view.View.VISIBLE }
        dessinerIas?.invoke()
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
                } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("SettingsActivity.chercherNoms", e) }
            }
            if (nomsAppareils.isNotEmpty()) runOnUiThread { afficherAppareils() }
        }.start()
    }

    /** Une ligne par ordinateur autorisé (la toucher : lui donner un nom ; la croix : le retirer), puis « Autoriser un ordinateur ». */
    private fun afficherAppareils() {
        listeAppareils.removeAllViews()
        val liste = AccesClient.liste()
        chercherNoms(liste)
        AccesClient.initNoms(this)
        // le nom choisi par l'utilisateur d'abord, sinon celui de Tailscale, sinon l'adresse
        for ((nom, adresses) in liste.groupBy { AccesClient.nom(it) ?: nomsAppareils[it] ?: it }) {
            val ip = adresses.first()
            e.ligneMenu(listeAppareils, R.drawable.ic_t_pc, nom, sous = if (nom != ip || adresses.size > 1) adresses.joinToString("  ·  ") else null,
                fin = Triple(R.drawable.ic_t_fermer, getString(R.string.pg_appareil_retirer)) {
                    Feuille.ouvrir(this, texte = getString(R.string.pg_appareil_retirer_confirmer, nom), actions = listOf(Feuille.Action("🗑", getString(R.string.pg_appareil_retirer), Feuille.Genre.DANGER) {
                        AccesClient.enregistrer(AccesClient.liste() - adresses.toSet()); afficherAppareils() }))
                }) { nommerAppareil(adresses, nom.takeIf { it != ip } ?: "") }
        }
        e.ligneMenu(listeAppareils, R.drawable.ic_t_plus, getString(R.string.pg_appareil_autoriser)) {
            Feuille.menu(this, getString(R.string.pg_appareil_autoriser), listOf(
                Feuille.Ligne(R.drawable.ic_t_cle, getString(R.string.pg_appairer), getString(R.string.pg_appairer_detail)) { appairer() },
                Feuille.Ligne(R.drawable.ic_t_crayon, getString(R.string.pg_appareil_ajouter), getString(R.string.pg_appareil_ajouter_court)) { ajouterAppareil() })) }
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
        for ((sw, actif) in droitsAffiches) sw.isChecked = actif()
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
            if (miseAJourEnCours) return@setOnCheckedChangeListener
            if (retour) { retour = false; return@setOnCheckedChangeListener }
            if (!actif) { enregistrer(false); return@setOnCheckedChangeListener }
            com.backpackoder.pocketgeist.pocketgeist.Feuille.ouvrir(this, getString(R.string.pg_avert_titre), getString(message),
                actions = listOf(com.backpackoder.pocketgeist.pocketgeist.Feuille.Action("⚠", getString(R.string.pg_avert_activer), com.backpackoder.pocketgeist.pocketgeist.Feuille.Genre.DANGER) { enregistrer(true) }),
                surAbandon = { retour = true; sw.isChecked = false })
        }
    }
}
