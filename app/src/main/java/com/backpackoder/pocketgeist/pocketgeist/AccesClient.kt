package com.backpackoder.pocketgeist.pocketgeist

import android.content.Context
import android.util.Log
import com.backpackoder.pocketgeist.BuildConfig
import com.backpackoder.pocketgeist.config.ConfigManager
import java.net.InetAddress
import java.security.MessageDigest

/**
 * Pocketgeist : seuls les appareils autorisés (et le téléphone lui-même) peuvent ouvrir une
 * connexion vers les serveurs locaux. Toute autre connexion est fermée avant de lire la requête.
 * La liste se règle dans l'appli (Réglages → Appareils autorisés) ou par appairage avec un code.
 * Sans appareil autorisé, personne d'autre que le téléphone ne peut se connecter.
 */
object AccesClient {
    private const val TAG = "AccesClient"
    private val TOUJOURS = listOf("127.0.0.1", "::1")

    @Volatile private var config: ConfigManager? = null
    @Volatile private var texteEnCache: String? = null
    @Volatile private var enCache: Set<String> = emptySet()

    fun init(contexte: Context) {
        config = ConfigManager.getInstance(contexte.applicationContext)
    }

    /** Adresses saisies par l'utilisateur (sans le téléphone lui-même). */
    fun liste(): List<String> = decouper(config?.clientsAutorises ?: BuildConfig.CLIENTS_AUTORISES)

    fun decouper(texte: String): List<String> =
        texte.split(',', ';', ' ', '\n', '\t').map { it.trim() }.filter { it.isNotEmpty() }.distinct()

    /** Vrai si le texte est une adresse IP valide (jamais de nom de domaine : pas de résolution DNS). */
    fun adresseValide(texte: String): Boolean =
        texte.isNotEmpty() && texte.all { it.isLetterOrDigit() || it == '.' || it == ':' } &&
            (texte.contains(':') || texte.count { it == '.' } == 3) &&
            try { InetAddress.getByName(texte); true } catch (_: Exception) { false }

    fun enregistrer(adresses: List<String>) {
        config?.clientsAutorises = adresses.filter { adresseValide(it) }.distinct().joinToString(",")
    }

    fun ajouter(adresse: String) = enregistrer(liste() + normaliser(adresse))

    /** Nom donné par l'utilisateur à un appareil (fiche : nom + adresse), gardé dans les réglages de l'appli. */
    @Volatile private var noms: android.content.SharedPreferences? = null
    fun initNoms(c: Context) { noms = c.applicationContext.getSharedPreferences("pg_appareils", Context.MODE_PRIVATE) }
    fun nom(adresse: String): String? = noms?.getString(adresse, null)?.takeIf { it.isNotBlank() }
    fun nommer(adresse: String, nom: String) { noms?.edit()?.putString(adresse, nom.trim().take(40))?.apply() }

    private fun normaliser(ip: String): String {
        var s = ip.substringBefore('%').lowercase()
        if (s.startsWith("::ffff:")) s = s.removePrefix("::ffff:")
        return s
    }

    private fun autorises(): Set<String> {
        val texte = config?.clientsAutorises ?: BuildConfig.CLIENTS_AUTORISES
        if (texte != texteEnCache) {
            enCache = (decouper(texte) + TOUJOURS).mapNotNull { litteral ->
                try {
                    if (!adresseValide(litteral)) null
                    else normaliser(InetAddress.getByName(litteral).hostAddress ?: litteral)
                } catch (e: Exception) {
                    Log.w(TAG, "Adresse autorisée invalide ignorée : $litteral"); null
                }
            }.toSet()
            texteEnCache = texte
        }
        return enCache
    }

    fun estAutorise(adresse: InetAddress?): Boolean {
        val hote = adresse?.hostAddress ?: return false
        val ok = normaliser(hote) in autorises()
        if (!ok) Log.w(TAG, "Connexion refusée depuis $hote")
        return ok
    }

    /** Comparaison en temps constant, pour ne rien laisser deviner du jeton. */
    fun jetonValide(recu: String?, attendu: String): Boolean =
        recu != null && MessageDigest.isEqual(recu.toByteArray(), attendu.toByteArray())
}
