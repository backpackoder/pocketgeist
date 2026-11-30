package com.backpackoder.pocketgeist.service

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.UriMatcher
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.Binder
import android.util.Log
import androidx.core.net.toUri
import com.backpackoder.pocketgeist.api.ApiHandler
import com.backpackoder.pocketgeist.api.ApiResponse
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.core.StateRepository
import com.backpackoder.pocketgeist.input.PocketgeistKeyboardIME

/*
 * Pocketgeist : accès par adb seulement (utilisateur shell ou root), pour l'installation et le dépannage.
 * Lecture : ping, version, auth_token, a11y_tree, a11y_tree_full, phone_state, state, state_full, packages, clipboard/get.
 * Écriture : toggle_socket_server, toggle_websocket_server (enabled, port), overlay_visible (visible).
 */

internal fun ensureLocalServerHostAvailableForEnable(
    providerContext: Context?,
    configManager: ConfigManager,
    accessibilityServiceAvailable: Boolean = PocketgeistAccessibilityService.getInstance() != null,
    portalServiceRunning: Boolean = PortalService.getInstance() != null,
    startPortalService: (Context) -> Unit = { context ->
        context.startForegroundService(Intent(context, PortalService::class.java))
    },
): ApiResponse? {
    if (accessibilityServiceAvailable) return null
    if (!configManager.noA11yMode) {
        return ApiResponse.Error("AccessibilityService or no-a11y mode required to enable local servers")
    }
    if (portalServiceRunning) return null
    val context = providerContext ?: return ApiResponse.Error("context unavailable")
    return try {
        startPortalService(context)
        Log.i("PocketgeistContentProvider", "Restarted PortalService (no-a11y mode persisted)")
        null
    } catch (e: Exception) {
        Log.w("PocketgeistContentProvider", "Could not restart PortalService: ${e.message}")
        ApiResponse.Error(e.message ?: "PortalService start failed")
    }
}

internal fun handleSocketServerToggleInsert(
    configManager: ConfigManager,
    values: ContentValues?,
    ensureLocalServerHost: () -> ApiResponse?,
): ApiResponse {
    val port = values?.getAsInteger("port") ?: configManager.socketServerPort
    val enabled = values?.getAsBoolean("enabled") ?: true
    val hasPort = values?.containsKey("port") == true
    val wasEnabled = configManager.socketServerEnabled
    val currentPort = configManager.socketServerPort

    if (enabled) {
        ensureLocalServerHost()?.let { return it }
        if (hasPort && port != currentPort) {
            if (wasEnabled) {
                configManager.setSocketServerPortWithNotification(port)
            } else {
                configManager.socketServerPort = port
            }
        }
        if (!wasEnabled) {
            configManager.setSocketServerEnabledWithNotification(true)
        }
    } else {
        if (wasEnabled) {
            configManager.setSocketServerEnabledWithNotification(false)
        }
        if (hasPort && port != currentPort) {
            configManager.socketServerPort = port
        }
    }
    return ApiResponse.Success("HTTP server ${if (enabled) "enabled" else "disabled"} on port $port")
}

internal fun handleWebSocketServerToggleInsert(
    configManager: ConfigManager,
    values: ContentValues?,
    ensureLocalServerHost: () -> ApiResponse?,
): ApiResponse {
    val port = values?.getAsInteger("port") ?: configManager.websocketPort
    val enabled = values?.getAsBoolean("enabled") ?: true
    val hasPort = values?.containsKey("port") == true
    val wasEnabled = configManager.websocketEnabled
    val currentPort = configManager.websocketPort

    if (enabled) {
        ensureLocalServerHost()?.let { return it }
        if (hasPort && port != currentPort) {
            if (wasEnabled) {
                configManager.setWebSocketPortWithNotification(port)
            } else {
                configManager.websocketPort = port
            }
        }
        if (!wasEnabled) {
            configManager.setWebSocketEnabledWithNotification(true)
        }
    } else {
        if (wasEnabled) {
            configManager.setWebSocketEnabledWithNotification(false)
        }
        if (hasPort && port != currentPort) {
            configManager.websocketPort = port
        }
    }
    return ApiResponse.Success("WebSocket server ${if (enabled) "enabled" else "disabled"} on port $port")
}


class PocketgeistContentProvider : ContentProvider() {
    companion object {
        private const val TAG = "PocketgeistContentProvider"
        private val AUTHORITY = com.backpackoder.pocketgeist.BuildConfig.APPLICATION_ID
        private const val A11Y_TREE = 1
        private const val PHONE_STATE = 2
        private const val PING = 3
        private const val STATE = 5
        private const val PACKAGES = 7
        private const val A11Y_TREE_FULL = 8
        private const val VERSION = 9
        private const val STATE_FULL = 10
        private const val OVERLAY_VISIBLE = 12
        private const val TOGGLE_WEBSOCKET_SERVER = 13
        private const val AUTH_TOKEN = 14
        private const val TOGGLE_SOCKET_SERVER = 17
        private const val CLIPBOARD_GET = 30

        private val uriMatcher = UriMatcher(UriMatcher.NO_MATCH).apply {
            addURI(AUTHORITY, "a11y_tree", A11Y_TREE)
            addURI(AUTHORITY, "a11y_tree_full", A11Y_TREE_FULL)
            addURI(AUTHORITY, "phone_state", PHONE_STATE)
            addURI(AUTHORITY, "ping", PING)
            addURI(AUTHORITY, "state", STATE)
            addURI(AUTHORITY, "state_full", STATE_FULL)
            addURI(AUTHORITY, "packages", PACKAGES)
            addURI(AUTHORITY, "version", VERSION)
            addURI(AUTHORITY, "overlay_visible", OVERLAY_VISIBLE)
            addURI(AUTHORITY, "toggle_websocket_server", TOGGLE_WEBSOCKET_SERVER)
            addURI(AUTHORITY, "auth_token", AUTH_TOKEN)
            addURI(AUTHORITY, "toggle_socket_server", TOGGLE_SOCKET_SERVER)
            addURI(AUTHORITY, "clipboard/get", CLIPBOARD_GET)
        }
    }

    private lateinit var configManager: ConfigManager
    private val apiHandlerCache = ServiceInstanceCache<PocketgeistAccessibilityService, ApiHandler>()

    override fun onCreate(): Boolean {
        val appContext = context?.applicationContext ?: return false
        configManager = ConfigManager.getInstance(appContext)
        return true
    }

    private fun getAppVersion(): String {
        val appContext = context ?: return "unknown"
        return try {
            appContext.packageManager.getPackageInfo(appContext.packageName, 0).versionName ?: "unknown"
        } catch (e: Exception) {
            "unknown"
        }
    }

    private fun getHandler(): ApiHandler? {
        val service = PocketgeistAccessibilityService.getInstance()
        val providerContext = context
        if (service == null || providerContext == null) {
            apiHandlerCache.clear()
            return null
        }
        return apiHandlerCache.get(service) { currentService ->
            ApiHandler(
                stateRepo = StateRepository(currentService),
                getKeyboardIME = { PocketgeistKeyboardIME.getInstance() },
                getPackageManager = { providerContext.packageManager },
                appVersionProvider = { getAppVersion() },
                context = providerContext,
            )
        }
    }

    private fun enforceAuthorizedCaller() {
        val appContext = context?.applicationContext ?: throw SecurityException("Provider context unavailable")
        val callingUid = Binder.getCallingUid()
        if (!ContentProviderAccessPolicy.isUidAllowed(callingUid, appContext.applicationInfo.uid)) {
            Log.w(TAG, "Rejected content provider call from uid=$callingUid")
            throw SecurityException("Caller uid $callingUid is not allowed")
        }
    }

    override fun query(
        uri: Uri,
        projection: Array<String>?,
        selection: String?,
        selectionArgs: Array<String>?,
        sortOrder: String?,
    ): Cursor {
        enforceAuthorizedCaller()
        val cursor = MatrixCursor(arrayOf("result"))
        try {
            val match = uriMatcher.match(uri)
            val response = when (match) {
                VERSION -> ApiResponse.Success(getAppVersion())
                AUTH_TOKEN -> ApiResponse.Text(configManager.authToken)
                PING -> ApiResponse.Success("pong")
                else -> {
                    val handler = getHandler()
                    if (handler == null) {
                        ApiResponse.Error("Accessibility service not available")
                    } else {
                        when (match) {
                            A11Y_TREE -> handler.getTree()
                            A11Y_TREE_FULL -> handler.getTreeFull(uri.getBooleanQueryParameter("filter", true))
                            PHONE_STATE -> handler.getPhoneState()
                            STATE -> handler.getState()
                            STATE_FULL -> handler.getStateFull(uri.getBooleanQueryParameter("filter", true))
                            PACKAGES -> handler.getPackages()
                            CLIPBOARD_GET -> handler.getClipboard()
                            else -> ApiResponse.Error("Unknown endpoint: ${uri.path}")
                        }
                    }
                }
            }
            cursor.addRow(arrayOf(response.toJson()))
        } catch (e: Exception) {
            Log.e(TAG, "Query execution failed", e)
            cursor.addRow(arrayOf(ApiResponse.Error("Execution failed: ${e.message}").toJson()))
        }
        return cursor
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri? {
        enforceAuthorizedCaller()
        val response = try {
            when (uriMatcher.match(uri)) {
                TOGGLE_SOCKET_SERVER -> handleSocketServerToggleInsert(configManager, values) {
                    ensureLocalServerHostAvailableForEnable(context, configManager)
                }
                TOGGLE_WEBSOCKET_SERVER -> handleWebSocketServerToggleInsert(configManager, values) {
                    ensureLocalServerHostAvailableForEnable(context, configManager)
                }
                OVERLAY_VISIBLE -> {
                    val handler = getHandler()
                    handler?.setOverlayVisible(values?.getAsBoolean("visible") ?: true)
                        ?: ApiResponse.Error("Accessibility service not available")
                }
                else -> ApiResponse.Error("Unsupported insert endpoint: ${uri.path}")
            }
        } catch (e: Exception) {
            Log.e(TAG, "Insert execution failed", e)
            ApiResponse.Error("Execution failed: ${e.message}")
        }
        return responseToResultUri(response)
    }

    private fun responseToResultUri(response: ApiResponse): Uri = when (response) {
        is ApiResponse.Success ->
            "content://$AUTHORITY/result?status=success&message=${Uri.encode(response.data.toString())}".toUri()
        is ApiResponse.Error ->
            "content://$AUTHORITY/result?status=error&message=${Uri.encode(response.message)}".toUri()
        else -> "content://$AUTHORITY/result?status=success&message=ok".toUri()
    }

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<String>?): Int = 0

    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<String>?): Int = 0

    override fun getType(uri: Uri): String? = null
}
