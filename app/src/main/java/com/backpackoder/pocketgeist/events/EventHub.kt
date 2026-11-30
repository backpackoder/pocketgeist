package com.backpackoder.pocketgeist.events

import android.util.Log
import com.backpackoder.pocketgeist.config.ConfigManager
import com.backpackoder.pocketgeist.events.model.EventType
import com.backpackoder.pocketgeist.events.model.PortalEvent

object EventHub {
    private const val TAG = "PocketgeistEventHub"

    private val listeners = linkedSetOf<(PortalEvent) -> Unit>()

    // TODO replace
    private var configManager: ConfigManager? = null

    fun init(config: ConfigManager) {
        this.configManager = config
    }

    fun subscribe(callback: (PortalEvent) -> Unit) {
        synchronized(listeners) {
            listeners.add(callback)
        }
    }

    fun unsubscribe(callback: (PortalEvent) -> Unit) {
        synchronized(listeners) {
            listeners.remove(callback)
        }
    }

    fun emit(event: PortalEvent) {
        // Check if this specific event type is enabled in config
        if (isEventEnabled(event.type)) {
            try {
                val snapshot = synchronized(listeners) { listeners.toList() }
                snapshot.forEach { it.invoke(event) }
            } catch (e: Exception) {
                Log.e(TAG, "Error broadcasting event: ${e.message}")
            }
        }
    }

    private fun isEventEnabled(type: EventType): Boolean {
        val config = configManager ?: return true // Default to true if config not loaded

        // Always allow PONG and UNKNOWN (debug)
        if (type == EventType.PONG || type == EventType.UNKNOWN) return true

        // Check ConfigManager for specific toggle
        // We'll implement this dynamic check in ConfigManager next
        return config.isEventEnabled(type)
    }
}
