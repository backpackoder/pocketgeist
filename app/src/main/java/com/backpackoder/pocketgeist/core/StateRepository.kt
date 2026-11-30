package com.backpackoder.pocketgeist.core

import android.graphics.Rect
import android.util.Log
import android.view.accessibility.AccessibilityNodeInfo
import com.backpackoder.pocketgeist.service.PocketgeistAccessibilityService
import com.backpackoder.pocketgeist.model.ElementNode
import com.backpackoder.pocketgeist.model.PhoneState
import org.json.JSONObject

class StateRepository(private val service: PocketgeistAccessibilityService?) {
    companion object {
        private const val TAG = "StateRepository"
    }

    val hasAccessibilityService: Boolean
        get() = service != null

    fun getVisibleElements(): List<ElementNode> = service?.getVisibleElements() ?: emptyList()

    /**
     * True when an accessibility root window is currently resolvable (active
     * window or a user-facing fallback window). Lets callers tell a genuine
     * "no active window" freeze apart from a window that simply exposes no
     * semantic elements — e.g. a Flutter/game/WebView surface with no a11y
     * children — which must NOT be treated as an error.
     */
    fun hasActiveRoot(): Boolean {
        val svc = service ?: return false
        val racines = RacinesEcran.lire(svc)
        PocketgeistAccessibilityService.libererRacines(racines.map { it.noeud })
        return racines.isNotEmpty()
    }

    /**
     * L'arbre complet de l'écran : la fenêtre active, et les menus ou fenêtres par-dessus ajoutés comme enfants de la
     * première. Chaque racine passée au constructeur d'arbre est libérée par lui ; les autres sont libérées ici.
     */
    fun getFullTree(filter: Boolean): JSONObject? {
        val svc = service ?: return null
        val racines = RacinesEcran.lire(svc)
        var donnees = 0
        try {
            val cadre = if (filter) svc.getScreenBounds() else null
            var arbre: JSONObject? = null
            for (r in racines) {
                donnees++
                val partie = AccessibilityTreeBuilder.buildFullAccessibilityTreeJson(r.noeud, cadre) ?: continue
                val premier = arbre
                if (premier == null) { arbre = partie; continue }
                val enfants = premier.optJSONArray("children") ?: org.json.JSONArray().also { premier.put("children", it) }
                enfants.put(partie)
            }
            return arbre
        } finally {
            PocketgeistAccessibilityService.libererRacines(racines.drop(donnees).map { it.noeud })
        }
    }

    fun getPhoneState(): PhoneState =
        service?.getPhoneState() ?: PhoneState(
            focusedElement = null,
            keyboardVisible = false,
            packageName = null,
            appName = null,
            isEditable = false,
            activityName = null,
        )

    fun getDeviceContext(): JSONObject = service?.getDeviceContext() ?: JSONObject()

    fun getScreenBounds(): Rect = service?.getScreenBounds() ?: Rect()

    fun setOverlayOffset(offset: Int): Boolean = service?.setOverlayOffset(offset) ?: false

    fun setOverlayVisible(visible: Boolean): Boolean = service?.setOverlayVisible(visible) ?: false

    fun isOverlayVisible(): Boolean = service?.isOverlayVisible() ?: false

    fun takeScreenshot(hideOverlay: Boolean): java.util.concurrent.CompletableFuture<String> {
        val liveService = service
        if (liveService != null) {
            return liveService.takeScreenshotBase64(hideOverlay)
        }
        return java.util.concurrent.CompletableFuture<String>().apply {
            completeExceptionally(IllegalStateException("Accessibility service not available"))
        }
    }

    fun updateSocketServerPort(port: Int): Boolean = service?.updateSocketServerPort(port) ?: false

    fun inputText(text: String, clear: Boolean): Boolean = service?.inputText(text, clear) ?: false
}
