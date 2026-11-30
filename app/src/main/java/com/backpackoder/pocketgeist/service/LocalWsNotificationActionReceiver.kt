package com.backpackoder.pocketgeist.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import com.backpackoder.pocketgeist.config.ConfigManager

class LocalWsNotificationActionReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != PocketgeistAccessibilityService.ACTION_DISABLE_LOCAL_WS_SERVER) {
            return
        }

        val appContext = context.applicationContext
        val configManager = ConfigManager.getInstance(appContext)
        configManager.setWebSocketEnabledWithNotification(false)
        PocketgeistAccessibilityService.getInstance()?.hideLocalWebSocketConnectionNotification()
        Log.i(
            PocketgeistAccessibilityService.TAG,
            "Disabled local WebSocket server from notification action",
        )
    }
}
