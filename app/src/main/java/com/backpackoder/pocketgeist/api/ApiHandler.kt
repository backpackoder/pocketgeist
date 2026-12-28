package com.backpackoder.pocketgeist.api

import android.accessibilityservice.AccessibilityService
import android.app.ActivityManager
import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.content.Intent
import android.os.Looper
import android.util.Log
import android.view.KeyEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.net.Uri
import android.provider.Settings
import com.backpackoder.pocketgeist.input.PocketgeistKeyboardIME
import com.backpackoder.pocketgeist.input.IssueSaisie
import com.backpackoder.pocketgeist.core.JsonBuilders
import com.backpackoder.pocketgeist.core.StateRepository
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.service.GestureController
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import org.json.JSONArray
import org.json.JSONObject
import java.io.InputStream
import android.content.pm.PackageInstaller
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.IntentFilter
import android.os.Environment
import android.os.StatFs
import android.os.SystemClock
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.io.FilterInputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import androidx.core.net.toUri
import com.backpackoder.pocketgeist.service.FileOperations
import android.app.NotificationChannel
import android.app.NotificationManager
import androidx.core.app.NotificationCompat
import com.backpackoder.pocketgeist.state.AppVisibilityTracker
import com.backpackoder.pocketgeist.ui.PermissionDialogActivity
import java.util.Collections
import java.util.IdentityHashMap
import java.util.Locale

class ApiHandler(
    private val stateRepo: StateRepository,
    private val getKeyboardIME: () -> PocketgeistKeyboardIME?,
    private val getPackageManager: () -> PackageManager,
    private val appVersionProvider: () -> String,
    private val context: Context,
) {
    companion object {
        private const val SCREENSHOT_TIMEOUT_SECONDS = 5L
        private const val TAG = "ApiHandler"
        private const val MAX_APK_BYTES = 2L * 1024 * 1024 * 1024 // 2 GB
        private const val INSTALL_FREE_SPACE_MARGIN_BYTES = 200L * 1024 * 1024 // 200 MiB
        private const val MAX_ERROR_BODY_SIZE = 2048
        private const val STREAM_START_NOTIFICATION_ID = 3001
        private const val ENABLE_UI_STOP_FALLBACK = true
        private const val FORCE_STOP_SCREEN_READY_TIMEOUT_MS = 5000L
        private const val ACCESSIBILITY_SERVICE_NOT_AVAILABLE = "Accessibility service not available"
        private const val A11Y_READ_TIMEOUT_MS = 2_000L
        private const val EMPTY_TREE_MESSAGE =
            "Accessibility tree is empty: the service is connected but returned no UI " +
                "nodes (no active window / root filtered out). Toggle Pocketgeist " +
                "Accessibility off and on; reboot the device if it persists."
        private const val APP_LAUNCH_REQUIRES_ACCESSIBILITY = "App launch requires Accessibility service"
        const val ACTION_INSTALL_RESULT = "com.backpackoder.pocketgeist.action.INSTALL_RESULT"
        const val EXTRA_INSTALL_SUCCESS = "install_success"
        const val EXTRA_INSTALL_MESSAGE = "install_message"
        const val EXTRA_INSTALL_PACKAGE = "install_package"
        private const val INSTALL_NOTIFICATION_CHANNEL_ID = "install_result_channel"
        private const val INSTALL_NOTIFICATION_ID = 4001
    }

    private val installLock = Any()
    private val fileOperations: FileOperations by lazy { FileOperations() }

    // Bounds a11y reads so a wedged binder can't hang HTTP workers.
    private val a11yReads = A11yReadGate()

    /** Release the a11y read gate's dedicated thread. Call on service teardown. */
    fun close() {
        a11yReads.close()
    }
    val applicationContext: Context
        get() = context.applicationContext

    private fun getAvailableInternalBytes(): Long? {
        return try {
            StatFs(Environment.getDataDirectory().absolutePath).availableBytes
        } catch (e: Exception) {
            Log.w(TAG, "Failed to read free space", e)
            null
        }
    }

    private class SizeLimitedInputStream(
        inputStream: InputStream,
        private val maxBytes: Long,
    ) : FilterInputStream(inputStream) {
        private var totalRead: Long = 0

        private fun onBytesRead(count: Int) {
            if (count <= 0) return
            totalRead += count.toLong()
            if (totalRead > maxBytes)
                throw IOException("APK exceeds max allowed size (${maxBytes} bytes)")

        }

        override fun read(): Int {
            val value = super.read()
            if (value != -1) onBytesRead(1)
            return value
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            val count = super.read(b, off, len)
            if (count > 0) onBytesRead(count)
            return count
        }
    }

    // Queries
    fun ping() = ApiResponse.Success("pong")

    private fun requireAccessibilityService(): ApiResponse.Error? {
        return if (stateRepo.hasAccessibilityService) {
            null
        } else {
            ApiResponse.Error(ACCESSIBILITY_SERVICE_NOT_AVAILABLE)
        }
    }

    // The five accessibility reads below run through a11yReads.wrap so a wedged
    // a11y binder times out (returning the last good snapshot, degraded) instead
    // of hanging the HTTP worker. Filter is part of the cache key so filtered and
    // unfiltered full-tree snapshots never cross-contaminate.
    fun getTree(): ApiResponse =
        a11yReads.wrap("a11y_tree", A11Y_READ_TIMEOUT_MS) { getTreeUncached() }

    private fun getTreeUncached(): ApiResponse {
        requireAccessibilityService()?.let { return it }
        val elements = stateRepo.getVisibleElements()
        // Empty only signals a fault when there is also no active window/root
        // (the "tree died" freeze). A window with no semantic children — a
        // Flutter/game/WebView surface — keeps returning an empty success.
        if (elements.isEmpty() && !stateRepo.hasActiveRoot()) {
            return ApiResponse.Error(EMPTY_TREE_MESSAGE)
        }
        val json = elements.map { JsonBuilders.elementNodeToJson(it) }
        return ApiResponse.Success(JSONArray(json).toString())
    }

    fun getTreeFull(filter: Boolean): ApiResponse =
        a11yReads.wrap("a11y_tree_full:filter=$filter", A11Y_READ_TIMEOUT_MS) { getTreeFullUncached(filter) }

    private fun getTreeFullUncached(filter: Boolean): ApiResponse {
        requireAccessibilityService()?.let { return it }
        val tree = stateRepo.getFullTree(filter)
            ?: return ApiResponse.Error("No active window or root filtered out")
        return ApiResponse.Success(tree.toString())
    }

    fun getPhoneState(): ApiResponse =
        a11yReads.wrap("phone_state", A11Y_READ_TIMEOUT_MS) { getPhoneStateUncached() }

    private fun getPhoneStateUncached(): ApiResponse {
        requireAccessibilityService()?.let { return it }
        val state = stateRepo.getPhoneState()
        return ApiResponse.Success(JsonBuilders.phoneStateToJson(state).toString())
    }

    fun getState(): ApiResponse =
        a11yReads.wrap("state", A11Y_READ_TIMEOUT_MS) { getStateUncached() }

    private fun getStateUncached(): ApiResponse {
        requireAccessibilityService()?.let { return it }
        val elements = stateRepo.getVisibleElements()
        if (elements.isEmpty() && !stateRepo.hasActiveRoot()) {
            return ApiResponse.Error(EMPTY_TREE_MESSAGE)
        }
        val treeJson = elements.map { JsonBuilders.elementNodeToJson(it) }
        val phoneStateJson = JsonBuilders.phoneStateToJson(stateRepo.getPhoneState())

        val combined = JSONObject().apply {
            put("a11y_tree", JSONArray(treeJson))
            put("phone_state", phoneStateJson)
        }
        return ApiResponse.Success(combined.toString())
    }

    fun getStateFull(filter: Boolean): ApiResponse =
        a11yReads.wrap("state_full:filter=$filter", A11Y_READ_TIMEOUT_MS) { getStateFullUncached(filter) }

    private fun getStateFullUncached(filter: Boolean): ApiResponse {
        requireAccessibilityService()?.let { return it }
        val tree = stateRepo.getFullTree(filter)
            ?: return ApiResponse.Error("No active window or root filtered out")
        val phoneStateJson = JsonBuilders.phoneStateToJson(stateRepo.getPhoneState())
        val deviceContext = stateRepo.getDeviceContext()

        val combined = JSONObject().apply {
            put("a11y_tree", tree)
            put("phone_state", phoneStateJson)
            put("device_context", deviceContext)
        }
        return ApiResponse.RawObject(combined)
    }

    fun getVersion() = ApiResponse.Success(appVersionProvider())


    fun getPackages(): ApiResponse {
        Log.d(TAG, "getPackages called")
        return try {
            val pm = getPackageManager()
            val mainIntent =
                Intent(android.content.Intent.ACTION_MAIN, null).apply {
                    addCategory(android.content.Intent.CATEGORY_LAUNCHER)
                }

            val resolvedApps: List<android.content.pm.ResolveInfo> =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    pm.queryIntentActivities(mainIntent, PackageManager.ResolveInfoFlags.of(0L))
                } else {
                    @Suppress("DEPRECATION")
                    pm.queryIntentActivities(mainIntent, 0)
                }

            Log.d("ApiHandler", "Found ${resolvedApps.size} raw resolved apps")

            val arr = JSONArray()

            for (resolveInfo in resolvedApps) {
                try {
                    val pkgInfo = try {
                        pm.getPackageInfo(resolveInfo.activityInfo.packageName, 0)
                    } catch (e: PackageManager.NameNotFoundException) {
                        Log.w(
                            "ApiHandler",
                            "Package not found: ${resolveInfo.activityInfo.packageName}",
                        )
                        continue
                    }

                    val label = try {
                        resolveInfo.loadLabel(pm).toString()
                    } catch (e: Exception) {
                        Log.w(
                            "ApiHandler",
                            "Label load failed for ${pkgInfo.packageName}: ${e.message}",
                        )
                        // Fallback to package name if label load fails (Samsung resource error with ARzone or something)
                        pkgInfo.packageName
                    }

                    val appInfo = resolveInfo.activityInfo.applicationInfo
                    val obj = JSONObject()

                    obj.put("packageName", pkgInfo.packageName)
                    obj.put("label", label)
                    obj.put("versionName", pkgInfo.versionName ?: JSONObject.NULL)

                    val versionCode =
                        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.P) {
                            pkgInfo.longVersionCode
                        } else {
                            @Suppress("DEPRECATION")
                            pkgInfo.versionCode.toLong()
                        }
                    obj.put("versionCode", versionCode)

                    val isSystem = (appInfo.flags and ApplicationInfo.FLAG_SYSTEM) != 0
                    obj.put("isSystemApp", isSystem)

                    arr.put(obj)
                } catch (e: Exception) {
                    Log.w(
                        "ApiHandler",
                        "Skipping package ${resolveInfo.activityInfo.packageName}: ${e.message}",
                    )
                }
            }

            Log.d("ApiHandler", "Returning ${arr.length()} packages")

            ApiResponse.RawArray(arr)

        } catch (e: Exception) {
            Log.e("ApiHandler", "getPackages failed", e)
            ApiResponse.Error("Failed to enumerate launchable apps: ${e.message}")
        }
    }

    // Saisie de texte : d'abord par le clavier de Pocketgeist (vérifiée), sinon par l'accessibilité.
    // Si le clavier a peut-être déjà écrit (issue incertaine), on ne retape pas : le texte serait en double.
    private fun reponseSaisie(issue: IssueSaisie, quoi: String): ApiResponse? = when (issue) {
        IssueSaisie.VERIFIEE -> ApiResponse.Success("$quoi done via IME")
        IssueSaisie.NON_VERIFIEE -> ApiResponse.Error("$quoi accepted via IME but could not be verified; fallback skipped")
        IssueSaisie.INCERTAINE -> ApiResponse.Error("IME $quoi outcome unknown; fallback skipped")
        IssueSaisie.CHAMP_CHANGE -> ApiResponse.Error("input field changed during IME $quoi; fallback skipped")
        IssueSaisie.REFUSEE -> null
    }

    fun keyboardInput(base64Text: String, clear: Boolean): ApiResponse {
        getKeyboardIME()?.let { ime -> reponseSaisie(ime.ecrireBase64(base64Text, clear), "input")?.let { return it } }
        val texte = try {
            String(android.util.Base64.decode(base64Text, android.util.Base64.DEFAULT), Charsets.UTF_8)
        } catch (e: IllegalArgumentException) {
            return ApiResponse.Error("input failed: invalid base64 text")
        }
        return if (stateRepo.inputText(texte, clear)) ApiResponse.Success("input done via Accessibility (clear=$clear)")
        else ApiResponse.Error("input failed (IME not active and Accessibility fallback failed)")
    }

    fun keyboardClear(): ApiResponse {
        val ime = getKeyboardIME()
        if (ime != null && ime.hasInputConnection()) reponseSaisie(ime.effacer(), "clear")?.let { return it }
        return if (stateRepo.inputText("", clear = true)) ApiResponse.Success("Text cleared via Accessibility")
        else ApiResponse.Error("Clear failed (IME not active and Accessibility fallback failed)")
    }

    fun getClipboard(): ApiResponse {
        if (!isKeyboardImeActiveAndSelected()) {
            return ApiResponse.Error("Clipboard read requires Pocketgeist Keyboard to be selected")
        }

        val ime = getKeyboardIME() ?: PocketgeistKeyboardIME.getInstance()
            ?: return ApiResponse.Error("Clipboard read requires Pocketgeist Keyboard to be active")
        val text = ime.getClipboardText()
            ?: return ApiResponse.Error("Clipboard is empty or access was denied")

        return ApiResponse.Success(text)
    }

    fun setClipboard(text: String): ApiResponse {
        return try {
            val ime = getKeyboardIME() ?: PocketgeistKeyboardIME.getInstance()
            if (ime != null && ime.setClipboardText(text)) {
                return ApiResponse.Success("Clipboard set")
            }

            val fallbackSet = runOnMainThreadBlocking {
                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                    ?: return@runOnMainThreadBlocking false
                clipboard.setPrimaryClip(ClipData.newPlainText("text", text))
                true
            } ?: false
            if (!fallbackSet) return ApiResponse.Error("Clipboard service unavailable")
            ApiResponse.Success("Clipboard set")
        } catch (e: Exception) {
            Log.e(TAG, "Failed to set clipboard", e)
            ApiResponse.Error("Failed to set clipboard: ${e.message}")
        }
    }

    private fun <T> runOnMainThreadBlocking(block: () -> T): T? {
        if (!shouldUseMainThreadClipboardAccess()) {
            return block()
        }

        var result: T? = null
        var failure: Throwable? = null
        val latch = CountDownLatch(1)
        Handler(Looper.getMainLooper()).post {
            try {
                result = block()
            } catch (t: Throwable) {
                failure = t
            } finally {
                latch.countDown()
            }
        }
        if (!latch.await(2, TimeUnit.SECONDS)) {
            throw IllegalStateException("Timed out waiting for main thread clipboard access")
        }
        failure?.let { throw it }
        return result
    }

    private fun shouldUseMainThreadClipboardAccess(): Boolean {
        return Build.VERSION.SDK_INT > 0 &&
            Build.VERSION.SDK_INT <= Build.VERSION_CODES.O_MR1 &&
            Looper.myLooper() == null
    }

    /**
     * Helper to check if PocketgeistKeyboardIME is both available and selected as the system default.
     * Matches the pattern used in ScrcpyControlChannel.
     */
    private fun isKeyboardImeActiveAndSelected(): Boolean {
        if (!PocketgeistKeyboardIME.isAvailable()) return false
        return PocketgeistKeyboardIME.isSelected(applicationContext)
    }

    fun keyboardKey(keyCode: Int): ApiResponse {
        // System navigation keys - use global actions (no IME needed)
        when (keyCode) {
            KeyEvent.KEYCODE_BACK -> return performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK)
            KeyEvent.KEYCODE_HOME -> return performGlobalAction(AccessibilityService.GLOBAL_ACTION_HOME)
            KeyEvent.KEYCODE_APP_SWITCH -> return performGlobalAction(AccessibilityService.GLOBAL_ACTION_RECENTS)
        }

        // ENTER key: prefer direct IME dispatch, then ACTION_IME_ENTER, then newline insertion
        if (keyCode == KeyEvent.KEYCODE_ENTER || keyCode == KeyEvent.KEYCODE_NUMPAD_ENTER) {
            if (isKeyboardImeActiveAndSelected()) {
                val keyboard = PocketgeistKeyboardIME.getInstance()
                if (keyboard != null && keyboard.sendKeyEventDirect(keyCode)) {
                    return ApiResponse.Success("Enter sent via IME")
                }
            }

            val state = stateRepo.getPhoneState()
            val focusedNode = state.focusedElement

            try {
                if (focusedNode != null &&
                    android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.R
                ) {
                    if (focusedNode.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)) {
                        return ApiResponse.Success("Enter performed via Accessibility")
                    }
                }
            } catch (e: Exception) {
                Log.w(TAG, "Accessibility enter failed", e)
            } finally {
                try {
                    focusedNode?.recycle()
                } catch (_: Exception) {
                }
            }

            // Fallback: some multiline fields accept newline via ACTION_SET_TEXT
            return if (stateRepo.inputText("\n", clear = false))
                ApiResponse.Success("Newline inserted via Accessibility")
            else
                ApiResponse.Success("Enter handled (no focused element)")
        }

        // DEL key: prefer IME direct dispatch, then fall back to accessibility
        if (keyCode == KeyEvent.KEYCODE_DEL) {
            if (isKeyboardImeActiveAndSelected()) {
                val keyboard = getKeyboardIME() ?: PocketgeistKeyboardIME.getInstance()
                if (keyboard != null && keyboard.sendKeyEventDirect(keyCode)) {
                    return ApiResponse.Success("Delete handled")
                }
            }
            val service =
                PocketgeistAccessibilityService.getInstance()
                    ?: return ApiResponse.Success("Delete handled (no service)")
            service.deleteText(1)
            return ApiResponse.Success("Delete handled")
        }

        // Forward DEL key: accessibility only
        if (keyCode == KeyEvent.KEYCODE_FORWARD_DEL) {
            val service = PocketgeistAccessibilityService.getInstance()
                ?: return ApiResponse.Success("Forward delete handled (no service)")
            service.deleteText(1, forward = true)
            return ApiResponse.Success("Forward delete handled")
        }

        // TAB key: try IME if available and selected, else use accessibility
        // If nothing is focused, just succeed silently (noop)
        if (keyCode == KeyEvent.KEYCODE_TAB) {
            if (isKeyboardImeActiveAndSelected()) {
                val keyboard = PocketgeistKeyboardIME.getInstance()
                if (keyboard != null && keyboard.sendKeyEventDirect(keyCode)) {
                    return ApiResponse.Success("Tab sent via IME")
                }
            }
            // Fallback to accessibility - if it fails (nothing focused), just succeed as noop
            stateRepo.inputText("\t", clear = false)
            return ApiResponse.Success("Tab handled")
        }

        // For other keycodes: try IME first, then convert to unicode character
        if (isKeyboardImeActiveAndSelected()) {
            val keyboard = PocketgeistKeyboardIME.getInstance()
            if (keyboard != null && keyboard.sendKeyEventDirect(keyCode)) {
                return ApiResponse.Success("Key event sent via IME - code: $keyCode")
            }
        }

        // Fallback: convert keycode to character using KeyEvent
        val keyEvent = KeyEvent(KeyEvent.ACTION_DOWN, keyCode)
        val unicodeChar = keyEvent.getUnicodeChar(0)

        if (unicodeChar > 0) {
            val char = unicodeChar.toChar()
            return if (stateRepo.inputText(char.toString(), clear = false))
                ApiResponse.Success("Character '$char' inserted via Accessibility")
            else
                ApiResponse.Error("Failed to insert character")
        }

        return ApiResponse.Error("Unsupported key code: $keyCode (no unicode mapping and IME not available)")
    }

    // Overlay
    fun setOverlayOffset(offset: Int): ApiResponse {
        return if (stateRepo.setOverlayOffset(offset)) {
            ApiResponse.Success("Overlay offset updated to $offset")
        } else {
            ApiResponse.Error("Failed to update overlay offset")
        }
    }

    fun setOverlayVisible(visible: Boolean): ApiResponse {
        return if (stateRepo.setOverlayVisible(visible)) {
            ApiResponse.Success("Overlay visibility set to $visible")
        } else {
            ApiResponse.Error("Failed to set overlay visibility")
        }
    }

    fun isOverlayVisible(): ApiResponse {
        return ApiResponse.RawObject(JSONObject().apply {
            put("visible", stateRepo.isOverlayVisible())
        })
    }

    fun setSocketPort(port: Int): ApiResponse {
        return if (stateRepo.updateSocketServerPort(port)) {
            ApiResponse.Success("Socket server port updated to $port")
        } else {
            ApiResponse.Error("Failed to update socket server port to $port (bind failed or invalid)")
        }
    }

    fun getScreenshot(
        hideOverlay: Boolean,
        format: String = "png",
        qualite: Int = 70,
        largeur: Int = 0,
    ): ApiResponse {
        return try {
            val future = stateRepo.takeScreenshot(hideOverlay)
            // Wait up to a fixed timeout
            val result =
                future.get(SCREENSHOT_TIMEOUT_SECONDS, java.util.concurrent.TimeUnit.SECONDS)

            if (result.startsWith("error:")) {
                ApiResponse.Error(result.substring(7))
            } else {
                // la capture reste du texte base 64 dans la réponse JSON, quel que soit le canal
                ApiResponse.Text(com.backpackoder.pocketgeist.pocketgeist.CaptureLegere.convertir(result, format, qualite, largeur))
            }
        } catch (e: java.util.concurrent.TimeoutException) {
            ApiResponse.Error("Screenshot timeout - operation took too long")
        } catch (e: Exception) {
            ApiResponse.Error("Failed to get screenshot: ${e.message}")
        }
    }

    // New Gesture Actions
    fun performTap(x: Int, y: Int): ApiResponse {
        return if (GestureController.tap(x, y)) {
            ApiResponse.Success("Tap performed at ($x, $y)")
        } else {
            ApiResponse.Error("Failed to perform tap at ($x, $y)")
        }
    }

    fun performSwipe(startX: Int, startY: Int, endX: Int, endY: Int, duration: Int): ApiResponse {
        return if (GestureController.swipe(startX, startY, endX, endY, duration)) {
            ApiResponse.Success("Swipe performed")
        } else {
            ApiResponse.Error("Failed to perform swipe")
        }
    }

    fun performGlobalAction(action: Int): ApiResponse {
        return if (GestureController.performGlobalAction(action)) {
            ApiResponse.Success("Global action $action performed")
        } else {
            ApiResponse.Error("Failed to perform global action $action")
        }
    }

    fun startApp(packageName: String, activityName: String? = null): ApiResponse {
        if (!stateRepo.hasAccessibilityService) {
            return ApiResponse.Error(APP_LAUNCH_REQUIRES_ACCESSIBILITY)
        }

        return try {
            val pm = getPackageManager()
            val intent = if (!activityName.isNullOrEmpty() && activityName != "null") {
                Intent().apply {
                    setClassName(
                        packageName,
                        if (activityName.startsWith(".")) packageName + activityName else activityName
                    )
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
            } else {
                pm.getLaunchIntentForPackage(packageName)?.apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
            }

            if (intent != null) {
                context.startActivity(intent)
                ApiResponse.Success("Started app $packageName")
            } else {
                Log.e(
                    "ApiHandler",
                    "Could not create intent for $packageName - getLaunchIntentForPackage returned null. Trying fallback.",
                )

                try {
                    val fallbackIntent = Intent(Intent.ACTION_MAIN)
                    fallbackIntent.addCategory(Intent.CATEGORY_LAUNCHER)
                    fallbackIntent.setPackage(packageName)
                    fallbackIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

                    if (fallbackIntent.resolveActivity(pm) != null) {
                        context.startActivity(fallbackIntent)
                        ApiResponse.Success("Started app $packageName (fallback)")
                    } else {
                        ApiResponse.Error("Could not create intent for $packageName")
                    }
                } catch (e2: Exception) {
                    Log.e("ApiHandler", "Fallback start failed", e2)
                    ApiResponse.Error("Could not create intent for $packageName")
                }
            }
        } catch (e: Exception) {
            Log.e("ApiHandler", "Error starting app", e)
            ApiResponse.Error("Error starting app: ${e.message}")
        }
    }

    fun stopApp(packageName: String): ApiResponse {
        if (packageName.isBlank()) {
            return ApiResponse.Error("Missing required param: 'package'")
        }
        if (packageName == context.packageName) {
            return ApiResponse.Error("Refusing to stop Pocketgeist")
        }

        val pm = getPackageManager()
        val appLabel = getAppLabel(packageName)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.getPackageInfo(packageName, PackageManager.PackageInfoFlags.of(0L))
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(packageName, 0)
            }
        } catch (e: PackageManager.NameNotFoundException) {
            return ApiResponse.Error("Package not installed: $packageName")
        }

        val granted =
            context.checkSelfPermission(Manifest.permission.KILL_BACKGROUND_PROCESSES) ==
                    PackageManager.PERMISSION_GRANTED
        if (!granted) {
            return ApiResponse.Error("Missing permission: KILL_BACKGROUND_PROCESSES")
        }

        // sans passer par l'accueil : Android le montrait parfois après la fiche des réglages, qu'il recouvrait (28/12/2026)
        var killError: String? = null
        val killSuccess = try {
            val am = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
            am.killBackgroundProcesses(packageName)
            true
        } catch (e: Exception) {
            Log.e(TAG, "Error stopping app", e)
            killError = e.message
            false
        }

        val uiResult = if (ENABLE_UI_STOP_FALLBACK) {
            tryForceStopViaSettings(packageName, appLabel)
        } else {
            ForceStopUiResult(attempted = false, success = false, reason = "ui_disabled")
        }

        // Android dit lui-même si l'appli est arrêtée ; « killBackgroundProcesses » réussit toujours, même quand elle tourne encore.
        val overallSuccess = estArretee(packageName)
        val resultJson = JSONObject().apply {
            put("message", "Stop requested for $packageName")
            put("killBackgroundProcesses", killSuccess)
            put("killError", killError ?: JSONObject.NULL)
            put("uiAttempted", uiResult.attempted)
            put("uiSuccess", uiResult.success)
            put("uiReason", uiResult.reason ?: JSONObject.NULL)
            put("overallSuccess", overallSuccess)
        }

        return if (overallSuccess) {
            ApiResponse.RawObject(resultJson)
        } else {
            ApiResponse.Error(resultJson.toString())
        }
    }

    fun getTime(): ApiResponse {
        return ApiResponse.Success(System.currentTimeMillis())
    }

    private fun getAppLabel(packageName: String): String? {
        return try {
            val pm = getPackageManager()
            val appInfo = pm.getApplicationInfo(packageName, 0)
            pm.getApplicationLabel(appInfo).toString()
        } catch (e: Exception) {
            Log.w(TAG, "Failed to get app label for $packageName: ${e.message}")
            null
        }
    }

    private data class ForceStopUiResult(
        val attempted: Boolean,
        val success: Boolean,
        val reason: String?,
    )

    /** Les applis où se trouve la fiche d'une appli sur ce téléphone : celle qu'Android ouvre, et les deux connues. */
    private fun paquetsDesReglages(intent: Intent): Set<String> {
        val ouvre = try { intent.resolveActivity(getPackageManager())?.packageName } catch (_: Exception) { null }
        return setOfNotNull(ouvre?.takeIf { it != "android" }, "com.android.settings", "com.miui.securitycenter")
    }

    private fun estArretee(packageName: String): Boolean = try {
        getPackageManager().getApplicationInfo(packageName, 0).flags and android.content.pm.ApplicationInfo.FLAG_STOPPED != 0
    } catch (_: Exception) { false }

    /** « Forcer l'arrêt » tel que l'écrivent les réglages de ce téléphone, dans sa langue ; null si on ne peut pas le lire. */
    @android.annotation.SuppressLint("DiscouragedApi")
    private fun libelleArretForce(): String? = try {
        val r = getPackageManager().getResourcesForApplication("com.android.settings")
        r.getIdentifier("force_stop", "string", "com.android.settings").takeIf { it != 0 }?.let { r.getString(it) }
    } catch (_: Exception) { null }

    /** Ouvre la fiche de l'appli et touche « Forcer l'arrêt », puis la confirmation. Règles des boutons : ArretForce.
     *  S'arrête aussitôt que la personne arrête ou met en pause. */
    private fun tryForceStopViaSettings(packageName: String, appLabel: String?): ForceStopUiResult {
        val service = PocketgeistAccessibilityService.getInstance()
            ?: return ForceStopUiResult(false, false, "service_unavailable")
        val intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
            data = Uri.fromParts("package", packageName, null)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        val reglages = paquetsDesReglages(intent)
        val libelles = ArretForce.libelles(libelleArretForce())
        val ok = ArretForce.oui(context.getString(android.R.string.ok))
        try {
            context.startActivity(intent)
        } catch (e: Exception) {
            Log.w(TAG, "Failed to open app settings for $packageName: ${e.message}")
            return ForceStopUiResult(attempted = true, success = false, reason = "open_settings_failed")
        }

        fun arrete() = com.backpackoder.pocketgeist.pocketgeist.Pilotage.enPause()
        // sans ce signe, l'accueil qui revient quand l'appli s'arrête passait pour un geste de la personne : pause (28/12/2026)
        fun toucher(n: AccessibilityNodeInfo): Boolean {
            if (arrete()) return false
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.gesteDeLIA()
            return n.performAction(AccessibilityNodeInfo.ACTION_CLICK)
        }
        fun fin(succes: Boolean, raison: String): ForceStopUiResult {
            if (arrete()) return ForceStopUiResult(attempted = true, success = succes, reason = "paused")
            if (!succes) logUiSnapshot("force_stop_$raison")
            com.backpackoder.pocketgeist.pocketgeist.Pilotage.gesteDeLIA()
            service.performGlobalAction(AccessibilityService.GLOBAL_ACTION_HOME)
            return ForceStopUiResult(attempted = true, success = succes, reason = raison)
        }

        var desactive = false
        var ficheVue = false
        val touche = waitForUiAction(timeoutMs = FORCE_STOP_SCREEN_READY_TIMEOUT_MS, intervalMs = 250L, stop = ::arrete) {
            val elements = flattenElements(stateRepo.getVisibleElements())
            val fiche = elements.filter { it.nodeInfo.packageName?.toString() in reglages }
            if (!isAppLabelVisible(fiche, appLabel, packageName)) return@waitForUiAction false
            ficheVue = true
            val i = ArretForce.bouton(elements.map(::ligne), reglages, libelles) ?: return@waitForUiAction false
            val cible = cliquable(elements, elements[i])
            if (!elements[i].nodeInfo.isEnabled || !cible.nodeInfo.isEnabled) { desactive = true; return@waitForUiAction true }
            toucher(cible.nodeInfo)
        }
        if (desactive) return fin(true, "force_stop_disabled") // déjà arrêtée
        if (!touche) return fin(false, if (ficheVue) "force_stop_button_not_found" else "screen_not_ready")

        val confirme = waitForUiAction(timeoutMs = 4000L, intervalMs = 250L, stop = ::arrete) {
            val elements = flattenElements(stateRepo.getVisibleElements())
            val i = ArretForce.confirmation(elements.map(::ligne), reglages, libelles, ok) ?: return@waitForUiAction false
            toucher(cliquable(elements, elements[i]).nodeInfo)
        }
        if (confirme) waitForUiAction(timeoutMs = 3000L, intervalMs = 150L) { estArretee(packageName) }
        else if (!arrete()) service.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK) // la question ne reste pas ouverte dans les réglages
        return fin(confirme, if (confirme) "confirm_clicked" else "confirm_not_found")
    }

    private fun ligne(e: com.backpackoder.pocketgeist.model.ElementNode) = ArretForce.Ligne(
        paquet = e.nodeInfo.packageName?.toString().orEmpty(),
        id = e.nodeInfo.viewIdResourceName.orEmpty(),
        texte = e.text,
        description = e.nodeInfo.contentDescription?.toString().orEmpty(),
    )

    /** Ce qui reçoit l'appui pour cet élément : lui-même, un parent, ou la plus petite zone cliquable qui le contient. */
    private fun cliquable(
        elements: List<com.backpackoder.pocketgeist.model.ElementNode>,
        e: com.backpackoder.pocketgeist.model.ElementNode,
    ): com.backpackoder.pocketgeist.model.ElementNode {
        if (e.nodeInfo.isClickable) return e
        findClickableAncestor(e)?.let { return it }
        return elements.filter { it.nodeInfo.isClickable && it.nodeInfo.packageName == e.nodeInfo.packageName && it.rect.contains(e.rect) }
            .minByOrNull { it.rect.width() * it.rect.height() } ?: e
    }

    private fun isAppLabelVisible(
        elements: List<com.backpackoder.pocketgeist.model.ElementNode>,
        appLabel: String?,
        packageName: String,
    ): Boolean {
        val label = appLabel?.trim().orEmpty().lowercase()
        val minLength = 3
        return elements.any { element ->
            val text = element.text.lowercase()
            val desc = element.nodeInfo.contentDescription?.toString()?.lowercase().orEmpty()
            val labelMatch =
                label.length >= minLength &&
                        (text.contains(label) || desc.contains(label))
            val packageMatch = text.contains(packageName) || desc.contains(packageName)
            labelMatch || packageMatch
        }
    }

    private fun findClickableAncestor(
        node: com.backpackoder.pocketgeist.model.ElementNode,
        maxDepth: Int = 6,
    ): com.backpackoder.pocketgeist.model.ElementNode? {
        var current = node.parent
        var depth = 0
        while (current != null && depth < maxDepth) {
            if (current.nodeInfo.isClickable) return current
            current = current.parent
            depth++
        }
        return null
    }

    private fun waitForUiAction(
        timeoutMs: Long,
        intervalMs: Long,
        stop: () -> Boolean = { false },
        action: () -> Boolean,
    ): Boolean {
        val deadline = SystemClock.elapsedRealtime() + timeoutMs
        while (SystemClock.elapsedRealtime() < deadline) {
            if (stop()) return false
            if (action()) return true
            SystemClock.sleep(intervalMs)
        }
        return false
    }

    private fun flattenElements(
        elements: List<com.backpackoder.pocketgeist.model.ElementNode>
    ): List<com.backpackoder.pocketgeist.model.ElementNode> {
        val all = mutableListOf<com.backpackoder.pocketgeist.model.ElementNode>()
        val visited = Collections.newSetFromMap(IdentityHashMap<com.backpackoder.pocketgeist.model.ElementNode, Boolean>())
        fun collect(node: com.backpackoder.pocketgeist.model.ElementNode) {
            if (!visited.add(node)) {
                Log.w(TAG, "Skipping cyclic flattened element: ${node.redactedLogIdentifier()}")
                return
            }
            all.add(node)
            try {
                node.children.forEach { child -> collect(child) }
            } finally {
                visited.remove(node)
            }
        }
        elements.forEach { root -> collect(root) }
        return all
    }

    private fun logUiSnapshot(reason: String) {
        val elements = flattenElements(stateRepo.getVisibleElements())
        val total = elements.size
        val maxLines = 80
        val sb = StringBuilder()
        var lines = 0
        for (element in elements) {
            val viewId = element.nodeInfo.viewIdResourceName?.trim().orEmpty() // jamais les textes : ils peuvent être privés
            if (viewId.isEmpty()) continue
            sb.append("[").append(element.className).append("] ")
            if (viewId.isNotEmpty()) sb.append("id='").append(viewId).append("' ")
            sb.append("rect=").append(element.rect.toShortString())
            sb.append('\n')
            lines++
            if (lines >= maxLines) break
        }
        Log.d(TAG, "UI snapshot reason=$reason total=$total listed=$lines\n$sb")
    }

    fun installApp(
        apkStream: InputStream,
        hideOverlay: Boolean = false,
        expectedSizeBytes: Long = -1L,
    ): ApiResponse {
        return try {
            if (!context.packageManager.canRequestPackageInstalls()) {
                Log.e(
                    TAG,
                    "Install permission not granted (canRequestPackageInstalls = false)"
                )
                // Show permission dialog to guide the user
                showInstallPermissionDialog()
                return ApiResponse.Error("Install permission denied. Please enable 'Install unknown apps' for Pocketgeist in Settings.")
            }

            if (expectedSizeBytes > MAX_APK_BYTES) {
                return ApiResponse.Error("APK too large: $expectedSizeBytes bytes (max $MAX_APK_BYTES)")
            }

            if (expectedSizeBytes > 0) {
                val availableBytes = getAvailableInternalBytes()
                if (availableBytes != null) {
                    val requiredBytes = expectedSizeBytes + INSTALL_FREE_SPACE_MARGIN_BYTES
                    if (availableBytes < requiredBytes) {
                        return ApiResponse.Error(
                            "Insufficient storage: need ~$requiredBytes bytes, have $availableBytes bytes",
                        )
                    }
                }
            }

            val packageInstaller = getPackageManager().packageInstaller
            val params =
                PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
            val sessionId = packageInstaller.createSession(params)
            sansReste(sessionId) {
                packageInstaller.openSession(sessionId).use {
                    val totalBytes = writeApkToSession(it, "base_apk", apkStream, expectedSizeBytes)
                    Log.i("ApiHandler", "Written $totalBytes decoded bytes to install session")
                    commitInstallSession(sessionId, it, hideOverlay)
                }
            }
        } catch (e: Exception) {
            Log.e("ApiHandler", "Install failed", e)
            ApiResponse.Error("Install exception: ${e.message}")
        }
    }

    /** Une installation coupée en route (réseau, place) ne laisse pas son fichier dans le téléphone. */
    private fun <T> sansReste(sessionId: Int, faire: () -> T): T = try {
        faire()
    } catch (e: Exception) {
        try { getPackageManager().packageInstaller.abandonSession(sessionId) } catch (_: Exception) { }
        throw e
    }

    private fun writeApkToSession(
        session: PackageInstaller.Session,
        entryName: String,
        apkStream: InputStream,
        expectedSizeBytes: Long,
    ): Long {
        val writeSize = if (expectedSizeBytes > 0) expectedSizeBytes else -1L
        val out = session.openWrite(entryName, 0, writeSize)
        var totalBytes = 0L
        apkStream.use { rawInput ->
            val input = SizeLimitedInputStream(rawInput, MAX_APK_BYTES)
            val buffer = ByteArray(65536)
            var c: Int
            while (input.read(buffer).also { c = it } != -1) {
                out.write(buffer, 0, c)
                totalBytes += c
            }
        }
        session.fsync(out)
        out.close()
        return totalBytes
    }

    private fun commitInstallSession(
        sessionId: Int,
        session: PackageInstaller.Session,
        hideOverlay: Boolean,
    ): ApiResponse {
        val latch = CountDownLatch(1)
        var success = false
        var errorMsg = ""
        var confirmationLaunched = false
        var installedPackageName: String? = null
        val wasOverlayVisible = stateRepo.isOverlayVisible()
        val shouldHideOverlay = hideOverlay && wasOverlayVisible
        var receiverRegistered = false

        val receiver = object : BroadcastReceiver() {
            override fun onReceive(c: Context?, intent: Intent?) {
                val status =
                    intent?.getIntExtra(
                        PackageInstaller.EXTRA_STATUS,
                        PackageInstaller.STATUS_FAILURE,
                    )
                val message = intent?.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)
                val packageName = intent?.getStringExtra(PackageInstaller.EXTRA_PACKAGE_NAME)
                if (!packageName.isNullOrBlank()) installedPackageName = packageName

                Log.d("ApiHandler", "Install Status Received: $status, Message: $message")

                if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                    val confirmationIntent =
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            intent?.getParcelableExtra(
                                Intent.EXTRA_INTENT,
                                Intent::class.java,
                            )
                        } else {
                            @Suppress("DEPRECATION")
                            (intent?.getParcelableExtra(Intent.EXTRA_INTENT))
                        }

                    if (confirmationIntent == null) {
                        errorMsg = "Install confirmation intent missing"
                        latch.countDown()
                        return
                    }

                    if (!confirmationLaunched) {
                        confirmationIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        try {
                            context.startActivity(confirmationIntent)
                        } catch (e: Exception) {
                            errorMsg = "Failed to launch install confirmation: ${e.message}"
                            latch.countDown()
                        }
                    }
                    return
                }

                if (status == PackageInstaller.STATUS_SUCCESS) {
                    success = true
                    latch.countDown()
                    return
                }

                errorMsg = message ?: "Unknown error (Status Code: $status)"
                if (status == PackageInstaller.STATUS_FAILURE_INVALID) errorMsg += " [INVALID]"
                if (status == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE) errorMsg += " [INCOMPATIBLE]"
                if (status == PackageInstaller.STATUS_FAILURE_STORAGE) errorMsg += " [STORAGE]"
                latch.countDown()
            }
        }

        val action = "com.backpackoder.pocketgeist.INSTALL_COMPLETE_${sessionId}"
        val pendingIntent = PendingIntent.getBroadcast(
            context,
            sessionId,
            Intent(action).setPackage(context.packageName),
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                context.registerReceiver(
                    receiver,
                    IntentFilter(action),
                    Context.RECEIVER_NOT_EXPORTED,
                )
            } else {
                @Suppress("DEPRECATION")
                context.registerReceiver(receiver, IntentFilter(action))
            }
            receiverRegistered = true

            if (shouldHideOverlay) {
                Log.i(TAG, "Hiding overlay to prevent Tapjacking protection...")
                stateRepo.setOverlayVisible(false)
            }

            Log.i(TAG, "Committing install session...")
            session.commit(pendingIntent.intentSender)

            val completed =
                latch.await(3, TimeUnit.MINUTES) // timeout for user interaction
            if (!completed && errorMsg.isBlank()) {
                errorMsg = "Timed out waiting for install result"
            }
        } finally {
            if (receiverRegistered) {
                try {
                    context.unregisterReceiver(receiver)
                } catch (e: Exception) {
                    Log.w(TAG, "Failed to unregister install receiver", e)
                }
            }
            if (shouldHideOverlay) {
                stateRepo.setOverlayVisible(wasOverlayVisible)
            }
        }

        val packageSuffix = installedPackageName?.let { " ($it)" } ?: ""
        val response = if (success) {
            ApiResponse.Success("App installed successfully")
        } else {
            ApiResponse.Error("Install failed: $errorMsg")
        }

        val message = if (success) {
            "App installed successfully$packageSuffix"
        } else {
            "Install failed$packageSuffix: $errorMsg"
        }

        notifyInstallResult(success, message, installedPackageName)
        return response
    }

    private fun notifyInstallResult(success: Boolean, message: String, packageName: String?) {
        try {
            val intent = Intent(ACTION_INSTALL_RESULT)
                .setPackage(context.packageName)
                .putExtra(EXTRA_INSTALL_SUCCESS, success)
                .putExtra(EXTRA_INSTALL_MESSAGE, message)
                .putExtra(EXTRA_INSTALL_PACKAGE, packageName ?: "")
            context.sendBroadcast(intent)

            if (!AppVisibilityTracker.isInForeground()) {
                showInstallNotification(success, message)
            }
        } catch (e: Exception) {
            Log.w(TAG, "Failed to broadcast install result", e)
        }
    }

    private fun showInstallNotification(success: Boolean, message: String) {
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val channel = NotificationChannel(
            INSTALL_NOTIFICATION_CHANNEL_ID,
            "Install Results",
            NotificationManager.IMPORTANCE_HIGH,
        )
        nm.createNotificationChannel(channel)

        val icon = if (success) {
            android.R.drawable.stat_sys_download_done
        } else {
            android.R.drawable.stat_notify_error
        }

        val notification = NotificationCompat.Builder(context, INSTALL_NOTIFICATION_CHANNEL_ID)
            .setSmallIcon(icon)
            .setContentTitle("App install")
            .setContentText(message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(message))
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .build()

        nm.notify(INSTALL_NOTIFICATION_ID, notification)
    }

    private fun installSplitApksFromUrls(urls: List<String>, hideOverlay: Boolean): ApiResponse {
        val invalidUrl = urls.firstOrNull { url ->
            val scheme = url.toUri().scheme?.lowercase()
            scheme != "https" && scheme != "http"
        }
        if (invalidUrl != null) {
            val scheme = invalidUrl.toUri().scheme?.lowercase()
            return ApiResponse.Error("Unsupported URL scheme: ${scheme ?: "null"}")
        }

        val packageInstaller = getPackageManager().packageInstaller
        val params =
            PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        val sessionId = packageInstaller.createSession(params)
        return sansReste(sessionId) { installerLot(sessionId, packageInstaller.openSession(sessionId), urls, hideOverlay) }
    }

    private fun installerLot(sessionId: Int, session: PackageInstaller.Session, urls: List<String>, hideOverlay: Boolean): ApiResponse {
        session.use {
            var totalBytes = 0L
            urls.forEachIndexed { index, urlString ->
                val connection = (URL(urlString).openConnection() as HttpURLConnection).apply {
                    instanceFollowRedirects = true
                    connectTimeout = 15_000
                    readTimeout = 60_000
                    requestMethod = "GET"
                    setRequestProperty(
                        "Accept",
                        "application/vnd.android.package-archive,application/octet-stream,*/*",
                    )
                }

                try {
                    val code = connection.responseCode
                    if (code !in 200..299) {
                        val errorBody =
                            connection.errorStream?.bufferedReader()?.use { reader ->
                                val text = reader.readText()
                                if (text.length > MAX_ERROR_BODY_SIZE) text.take(
                                    MAX_ERROR_BODY_SIZE
                                ) else text
                            }
                        session.abandon()
                        return ApiResponse.Error(
                            buildString {
                                append("Download failed: HTTP $code")
                                connection.responseMessage?.let { msg ->
                                    if (msg.isNotBlank()) append(" $msg")
                                }
                                if (!errorBody.isNullOrBlank()) append(": $errorBody")
                            },
                        )
                    }

                    val contentLength = connection.contentLengthLong
                    if (contentLength > MAX_APK_BYTES) {
                        session.abandon()
                        return ApiResponse.Error(
                            "APK too large: $contentLength bytes (max $MAX_APK_BYTES)",
                        )
                    }

                    val availableBytes = getAvailableInternalBytes()
                    if (availableBytes != null) {
                        val requiredBytes = when {
                            contentLength > 0 -> contentLength + INSTALL_FREE_SPACE_MARGIN_BYTES
                            else -> INSTALL_FREE_SPACE_MARGIN_BYTES
                        }
                        if (availableBytes < requiredBytes) {
                            session.abandon()
                            return ApiResponse.Error(
                                "Insufficient storage: need ~$requiredBytes bytes, have $availableBytes bytes",
                            )
                        }
                    }

                    val entryName = "apk_${index}.apk"
                    val writtenBytes = connection.inputStream.use { stream ->
                        writeApkToSession(session, entryName, stream, contentLength)
                    }
                    totalBytes += writtenBytes
                } finally {
                    try {
                        connection.disconnect()
                    } catch (_: Exception) {
                    }
                }
            }

            Log.i("ApiHandler", "Written $totalBytes decoded bytes to install session")
            return commitInstallSession(sessionId, it, hideOverlay)
        }
    }

    fun installFromUrls(urls: List<String>, hideOverlay: Boolean = false): ApiResponse {
        if (urls.isEmpty()) return ApiResponse.Error("No APK URLs provided")

        if (!context.packageManager.canRequestPackageInstalls()) {
            Log.e(TAG, "Install permission not granted (canRequestPackageInstalls = false)")
            // Show permission dialog to guide the user
            showInstallPermissionDialog()
            return ApiResponse.Error(
                "Install permission denied. Please enable 'Install unknown apps' for Pocketgeist in Settings.",
            )
        }

        val results = JSONArray()
        var successCount = 0
        val uniqueUrls = urls.map { it.trim() }.filter { it.isNotEmpty() }.distinct()

        synchronized(installLock) {
            if (uniqueUrls.size > 1) {
                val installResponse = try { installSplitApksFromUrls(uniqueUrls, hideOverlay) }
                catch (e: Exception) { Log.e(TAG, "Install failed", e); ApiResponse.Error("Install exception: ${e.message}") }
                val success = installResponse is ApiResponse.Success
                val message = when (installResponse) {
                    is ApiResponse.Success -> installResponse.data.toString()
                    is ApiResponse.Error -> installResponse.message
                    else -> "Unexpected install response: ${installResponse.javaClass.simpleName}"
                }

                for (urlString in uniqueUrls) {
                    val result = JSONObject().apply { put("url", urlString) }
                    if (success) {
                        successCount += 1
                        result.put("success", true)
                        result.put("message", message)
                    } else {
                        result.put("success", false)
                        result.put("error", message)
                    }
                    results.put(result)
                }
            } else {
                for (urlString in uniqueUrls) {
                    val result = JSONObject().apply { put("url", urlString) }

                    try {
                        val uri = urlString.toUri()
                        val scheme = uri.scheme?.lowercase()
                        if (scheme != "https" && scheme != "http") {
                            result.put("success", false)
                            result.put("error", "Unsupported URL scheme: ${scheme ?: "null"}")
                            results.put(result)
                            continue
                        }

                        val connection =
                            (URL(urlString).openConnection() as HttpURLConnection).apply {
                                instanceFollowRedirects = true
                                connectTimeout = 15_000
                                readTimeout = 60_000
                                requestMethod = "GET"
                                setRequestProperty(
                                    "Accept",
                                    "application/vnd.android.package-archive,application/octet-stream,*/*",
                                )
                            }

                        try {
                            val code = connection.responseCode
                            if (code !in 200..299) {
                                val errorBody =
                                    connection.errorStream?.bufferedReader()?.use { reader ->
                                        val text = reader.readText()
                                        if (text.length > MAX_ERROR_BODY_SIZE) text.take(
                                            MAX_ERROR_BODY_SIZE
                                        ) else text
                                    }
                                result.put("success", false)
                                result.put(
                                    "error",
                                    buildString {
                                        append("Download failed: HTTP $code")
                                        connection.responseMessage?.let { msg ->
                                            if (msg.isNotBlank()) append(" $msg")
                                        }
                                        if (!errorBody.isNullOrBlank()) append(": $errorBody")
                                    },
                                )
                                results.put(result)
                                continue
                            }

                            val contentLength = connection.contentLengthLong

                            if (contentLength > MAX_APK_BYTES) {
                                result.put("success", false)
                                result.put(
                                    "error",
                                    "APK too large: $contentLength bytes (max $MAX_APK_BYTES)",
                                )
                                results.put(result)
                                continue
                            }

                            val availableBytes = getAvailableInternalBytes()
                            if (availableBytes != null) {
                                val requiredBytes = when {
                                    contentLength > 0 -> contentLength + INSTALL_FREE_SPACE_MARGIN_BYTES
                                    else -> INSTALL_FREE_SPACE_MARGIN_BYTES
                                }
                                if (availableBytes < requiredBytes) {
                                    result.put("success", false)
                                    result.put(
                                        "error",
                                        "Insufficient storage: need ~$requiredBytes bytes, have $availableBytes bytes",
                                    )
                                    results.put(result)
                                    continue
                                }
                            }

                            val installResponse =
                                connection.inputStream.use { stream ->
                                    installApp(
                                        stream,
                                        hideOverlay,
                                        expectedSizeBytes = contentLength
                                    )
                                }

                            when (installResponse) {
                                is ApiResponse.Success -> {
                                    successCount += 1
                                    result.put("success", true)
                                    result.put("message", installResponse.data.toString())
                                }

                                is ApiResponse.Error -> {
                                    result.put("success", false)
                                    result.put("error", installResponse.message)
                                }

                                else -> {
                                    result.put("success", false)
                                    result.put(
                                        "error",
                                        "Unexpected install response: ${installResponse.javaClass.simpleName}",
                                    )
                                }
                            }
                        } finally {
                            try {
                                connection.disconnect()
                            } catch (_: Exception) {
                            }
                        }
                    } catch (e: Exception) {
                        Log.e(TAG, "Install from URL failed: $urlString", e)
                        result.put("success", false)
                        result.put("error", e.message ?: "Install from URL failed")
                    }

                    results.put(result)
                }
            }
        }

        val summary = JSONObject().apply {
            put("overallSuccess", successCount == uniqueUrls.size)
            put("successCount", successCount)
            put("failureCount", uniqueUrls.size - successCount)
            put("results", results)
        }

        return ApiResponse.RawObject(summary)
    }

    private fun fileOperationsUnavailableResponse(): ApiResponse? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) return null
        return ApiResponse.Error(
            "File operations are only supported on Android 11+ in this compatibility tier"
        )
    }

    fun listFiles(path: String): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        return fileOperations.listFiles(path).fold(
            onSuccess = { response ->
                ApiResponse.RawObject(response.toJson())
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is java.nio.file.NoSuchFileException -> ApiResponse.Error("Path not found: $path")
                    is NoSuchFileException -> ApiResponse.Error("Path not found: $path")
                    is IllegalArgumentException -> ApiResponse.Error(error.message ?: "Invalid argument")
                    else -> ApiResponse.Error("Failed to list files: ${error.message}")
                }
            }
        )
    }

    fun downloadFile(path: String): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        if (path.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'path'")
        }

        return fileOperations.readFile(path).fold(
            onSuccess = { data ->
                ApiResponse.Binary(data)
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is java.nio.file.NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    is NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    is IllegalArgumentException -> ApiResponse.Error(error.message ?: "Invalid argument")
                    else -> ApiResponse.Error("Failed to read file: ${error.message}")
                }
            }
        )
    }

    fun uploadFile(path: String, data: ByteArray): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        if (path.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'path'")
        }

        return fileOperations.writeFile(path, data).fold(
            onSuccess = {
                ApiResponse.Success("File written successfully")
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is IllegalArgumentException -> ApiResponse.Error(error.message ?: "Invalid argument")
                    else -> ApiResponse.Error("Failed to write file: ${error.message}")
                }
            }
        )
    }

    fun deleteFile(path: String): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        if (path.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'path'")
        }

        return fileOperations.deleteFile(path).fold(
            onSuccess = {
                ApiResponse.Success("File deleted successfully")
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is java.nio.file.NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    is NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    else -> ApiResponse.Error("Failed to delete file: ${error.message}")
                }
            }
        )
    }

    fun fetchFile(url: String, path: String): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        if (url.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'url'")
        }
        if (path.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'path'")
        }

        return fileOperations.fetchFile(url, path).fold(
            onSuccess = {
                ApiResponse.Success("ok")
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is IllegalArgumentException -> ApiResponse.Error(error.message ?: "Invalid argument")
                    else -> ApiResponse.Error("Failed to fetch file: ${error.message}")
                }
            }
        )
    }

    fun pushFile(url: String, path: String): ApiResponse {
        fileOperationsUnavailableResponse()?.let { return it }
        if (url.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'url'")
        }
        if (path.isEmpty()) {
            return ApiResponse.Error("Missing required param: 'path'")
        }

        return fileOperations.pushFile(url, path).fold(
            onSuccess = {
                ApiResponse.Success("ok")
            },
            onFailure = { error ->
                when (error) {
                    is SecurityException -> ApiResponse.Error("Security error: ${error.message}")
                    is java.nio.file.NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    is NoSuchFileException -> ApiResponse.Error("File not found: $path")
                    is IllegalArgumentException -> ApiResponse.Error(error.message ?: "Invalid argument")
                    else -> ApiResponse.Error("Failed to push file: ${error.message}")
                }
            }
        )
    }

    private fun showInstallPermissionDialog() {
        try {
            val intent = PermissionDialogActivity.createInstallPermissionIntent(context)
            context.startActivity(intent)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to show install permission dialog", e)
        }
    }
}
