package com.backpackoder.pocketgeist.model

import android.view.accessibility.AccessibilityNodeInfo

data class PhoneState (
    val focusedElement: AccessibilityNodeInfo?,
    val keyboardVisible: Boolean,
    val packageName: String?,
    val appName: String?,
    val isEditable: Boolean,
    val activityName: String?
)
