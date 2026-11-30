package com.backpackoder.pocketgeist.config

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import com.backpackoder.pocketgeist.events.model.EventType

/**
 * Les réglages de base de Pocketgeist (serveurs locaux, jeton, appareils autorisés, calque de débogage).
 * Allégé le 16/11/2026 (lot 7) : tout ce qui servait au cloud d'origine (connexion inverse, sessions, reprise,
 * passerelle SMS, installation automatique, tâches) est retiré. Les noms des réglages enregistrés ne changent pas.
 */
class ConfigManager private constructor(private val context: Context) {

    companion object {
        private const val PREFS_NAME = "pg_config"
        private const val SECRET_PREFS_NAME = "pg_secrets"
        // noms d'avant le 25/11/2026 : leur contenu (réglages, jeton d'appairage) est recopié au premier lancement
        private val ANCIENS = listOf("mobilerun_config" to PREFS_NAME, "mobilerun_secrets" to SECRET_PREFS_NAME)

        /** Recopie une seule fois les anciens fichiers de réglages dans les nouveaux, puis efface les anciens. */
        private fun migrer(context: Context) {
            for ((ancien, nouveau) in ANCIENS) {
                val vieux = context.getSharedPreferences(ancien, Context.MODE_PRIVATE)
                if (vieux.all.isEmpty()) continue
                val neuf = context.getSharedPreferences(nouveau, Context.MODE_PRIVATE)
                if (neuf.all.isEmpty()) {
                    val e = neuf.edit()
                    for ((cle, valeur) in vieux.all) {
                        @Suppress("UNCHECKED_CAST")
                        when (valeur) {
                            is String -> e.putString(cle, valeur)
                            is Boolean -> e.putBoolean(cle, valeur)
                            is Int -> e.putInt(cle, valeur)
                            is Long -> e.putLong(cle, valeur)
                            is Float -> e.putFloat(cle, valeur)
                            is Set<*> -> e.putStringSet(cle, valeur as Set<String>)
                        }
                    }
                    if (!e.commit()) continue // pas écrit : on garde l'ancien fichier
                }
                context.deleteSharedPreferences(ancien)
            }
        }
        private const val KEY_OVERLAY_VISIBLE = "overlay_visible"
        private const val KEY_OVERLAY_OFFSET = "overlay_offset"
        private const val KEY_AUTO_OFFSET_ENABLED = "auto_offset_enabled"
        private const val KEY_AUTO_OFFSET_CALCULATED = "auto_offset_calculated"
        private const val KEY_SOCKET_SERVER_ENABLED = "socket_server_enabled"
        private const val KEY_SOCKET_SERVER_PORT = "socket_server_port"
        private const val KEY_WEBSOCKET_ENABLED = "websocket_enabled"
        private const val KEY_WEBSOCKET_PORT = "websocket_port"
        private const val KEY_NO_A11Y_MODE = "no_a11y_mode"
        private const val PREFIX_EVENT_ENABLED = "event_enabled_"
        private const val KEY_AUTH_TOKEN = "auth_token"
        private const val KEY_PG_CLIENTS_AUTORISES = "pg_clients_autorises"
        private const val DEFAULT_OFFSET = 0
        private const val DEFAULT_SOCKET_PORT = 8080
        private const val DEFAULT_WEBSOCKET_PORT = 8081

        @Volatile
        private var INSTANCE: ConfigManager? = null

        fun getInstance(context: Context): ConfigManager {
            return INSTANCE ?: synchronized(this) {
                INSTANCE ?: ConfigManager(context.applicationContext).also { INSTANCE = it }
            }
        }
    }

    init {
        migrer(context)
    }

    private val sharedPrefs: SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private val secretsPrefs: SharedPreferences =
        context.getSharedPreferences(SECRET_PREFS_NAME, Context.MODE_PRIVATE)

    init {
        // un très vieux jeton rangé avec les réglages ordinaires passe dans le fichier des secrets (exclu des sauvegardes)
        if (!secretsPrefs.contains(KEY_AUTH_TOKEN)) {
            sharedPrefs.getString(KEY_AUTH_TOKEN, null)?.let { ancien ->
                secretsPrefs.edit { putString(KEY_AUTH_TOKEN, ancien) }
                sharedPrefs.edit { remove(KEY_AUTH_TOKEN) }
            }
        }
    }

    /** Le jeton de l'API locale, créé au premier besoin. */
    val authToken: String
        get() {
            var token = secretsPrefs.getString(KEY_AUTH_TOKEN, null)
            if (token == null) {
                token = java.util.UUID.randomUUID().toString()
                secretsPrefs.edit { putString(KEY_AUTH_TOKEN, token) }
            }
            return token
        }

    /** Appareils autorisés à se connecter (adresses IP séparées par des virgules). Première lecture : valeur de compilation (vide par défaut). */
    var clientsAutorises: String
        get() = sharedPrefs.getString(KEY_PG_CLIENTS_AUTORISES, null)
            ?: com.backpackoder.pocketgeist.BuildConfig.CLIENTS_AUTORISES.also { valeur ->
                sharedPrefs.edit { putString(KEY_PG_CLIENTS_AUTORISES, valeur) }
            }
        set(value) { sharedPrefs.edit { putString(KEY_PG_CLIENTS_AUTORISES, value) } }

    /** Remplace le jeton par un nouveau ; l'ancien ne vaut plus rien. */
    fun regenererJeton() {
        secretsPrefs.edit { putString(KEY_AUTH_TOKEN, java.util.UUID.randomUUID().toString()) }
    }

    var overlayVisible: Boolean
        get() = sharedPrefs.getBoolean(KEY_OVERLAY_VISIBLE, false)
        set(value) { sharedPrefs.edit { putBoolean(KEY_OVERLAY_VISIBLE, value) } }

    var overlayOffset: Int
        get() = sharedPrefs.getInt(KEY_OVERLAY_OFFSET, DEFAULT_OFFSET)
        set(value) { sharedPrefs.edit { putInt(KEY_OVERLAY_OFFSET, value) } }

    var autoOffsetEnabled: Boolean
        get() = sharedPrefs.getBoolean(KEY_AUTO_OFFSET_ENABLED, true)
        set(value) { sharedPrefs.edit { putBoolean(KEY_AUTO_OFFSET_ENABLED, value) } }

    var autoOffsetCalculated: Boolean
        get() = sharedPrefs.getBoolean(KEY_AUTO_OFFSET_CALCULATED, false)
        set(value) { sharedPrefs.edit { putBoolean(KEY_AUTO_OFFSET_CALCULATED, value) } }

    /** Sans accessibilité : PortalService porte les serveurs locaux à la place du service d'accessibilité. */
    var noA11yMode: Boolean
        get() = sharedPrefs.getBoolean(KEY_NO_A11Y_MODE, false)
        set(value) { sharedPrefs.edit(commit = true) { putBoolean(KEY_NO_A11Y_MODE, value) } }

    /** Serveur HTTP local : activé d'office (personne n'y accède sans appareil autorisé). */
    var socketServerEnabled: Boolean
        get() = sharedPrefs.getBoolean(KEY_SOCKET_SERVER_ENABLED, true)
        set(value) { sharedPrefs.edit { putBoolean(KEY_SOCKET_SERVER_ENABLED, value) } }

    var socketServerPort: Int
        get() = sharedPrefs.getInt(KEY_SOCKET_SERVER_PORT, DEFAULT_SOCKET_PORT)
        set(value) { sharedPrefs.edit { putInt(KEY_SOCKET_SERVER_PORT, value) } }

    /** WebSocket local (installer des APK) : coupé par défaut, ne jamais le mettre à vrai d'office. */
    var websocketEnabled: Boolean
        get() = sharedPrefs.getBoolean(KEY_WEBSOCKET_ENABLED, false)
        set(value) { sharedPrefs.edit { putBoolean(KEY_WEBSOCKET_ENABLED, value) } }

    var websocketPort: Int
        get() = sharedPrefs.getInt(KEY_WEBSOCKET_PORT, DEFAULT_WEBSOCKET_PORT)
        set(value) { sharedPrefs.edit { putInt(KEY_WEBSOCKET_PORT, value) } }

    interface ConfigChangeListener {
        fun onOverlayVisibilityChanged(visible: Boolean)
        fun onOverlayOffsetChanged(offset: Int)
        fun onSocketServerEnabledChanged(enabled: Boolean)
        fun onSocketServerPortChanged(port: Int)
        fun onWebSocketEnabledChanged(enabled: Boolean) {}
        fun onWebSocketPortChanged(port: Int) {}
    }

    private val listeners = mutableSetOf<ConfigChangeListener>()

    /** Événements du WebSocket : tous permis sauf réglage contraire. */
    fun isEventEnabled(type: EventType): Boolean = sharedPrefs.getBoolean(PREFIX_EVENT_ENABLED + type.name, true)

    fun addListener(listener: ConfigChangeListener) { listeners.add(listener) }

    fun removeListener(listener: ConfigChangeListener) { listeners.remove(listener) }

    fun setSocketServerEnabledWithNotification(enabled: Boolean) {
        socketServerEnabled = enabled
        listeners.forEach { it.onSocketServerEnabledChanged(enabled) }
    }

    fun setSocketServerPortWithNotification(port: Int) {
        socketServerPort = port
        listeners.forEach { it.onSocketServerPortChanged(port) }
    }

    fun setWebSocketEnabledWithNotification(enabled: Boolean) {
        websocketEnabled = enabled
        listeners.forEach { it.onWebSocketEnabledChanged(enabled) }
    }

    fun setWebSocketPortWithNotification(port: Int) {
        websocketPort = port
        listeners.forEach { it.onWebSocketPortChanged(port) }
    }

    data class Configuration(
        val overlayVisible: Boolean,
        val overlayOffset: Int,
        val autoOffsetEnabled: Boolean,
        val autoOffsetCalculated: Boolean,
        val socketServerEnabled: Boolean,
        val socketServerPort: Int,
        val websocketEnabled: Boolean,
        val websocketPort: Int,
        val authToken: String,
    )

    fun getCurrentConfiguration() = Configuration(
        overlayVisible = overlayVisible,
        overlayOffset = overlayOffset,
        autoOffsetEnabled = autoOffsetEnabled,
        autoOffsetCalculated = autoOffsetCalculated,
        socketServerEnabled = socketServerEnabled,
        socketServerPort = socketServerPort,
        websocketEnabled = websocketEnabled,
        websocketPort = websocketPort,
        authToken = authToken,
    )
}
