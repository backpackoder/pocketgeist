package com.backpackoder.pocketgeist

import android.app.Activity
import android.app.Application
import android.os.Bundle
import com.backpackoder.pocketgeist.state.AppForegroundTransitionTracker
import com.backpackoder.pocketgeist.state.AppVisibilityTracker

class PortalApplication : Application() {
    private val foregroundTransitionTracker =
        AppForegroundTransitionTracker(
            onForeground = ::onAppForegrounded,
            onBackground = ::onAppBackgrounded,
        )

    override fun onCreate() {
        super.onCreate()
        com.backpackoder.pocketgeist.pocketgeist.Journal.appli = this
        com.backpackoder.pocketgeist.pocketgeist.AccesClient.init(this)
        com.backpackoder.pocketgeist.pocketgeist.Coupures.verifier(this)
        registerActivityLifecycleCallbacks(
            object : ActivityLifecycleCallbacks {
                // le thème choisi (Réglages → Apparence) est posé avant que l'écran construise ses vues
                override fun onActivityPreCreated(activity: Activity, savedInstanceState: Bundle?) {
                    com.backpackoder.pocketgeist.pocketgeist.Apparence.appliquer(activity)
                }

                override fun onActivityPostCreated(activity: Activity, savedInstanceState: Bundle?) {
                    com.backpackoder.pocketgeist.pocketgeist.Apparence.apresCreation(activity)
                }

                override fun onActivityCreated(
                    activity: Activity,
                    savedInstanceState: Bundle?,
                ) = Unit

                override fun onActivityStarted(activity: Activity) {
                    foregroundTransitionTracker.onActivityStarted()
                }

                override fun onActivityResumed(activity: Activity) = Unit

                override fun onActivityPaused(activity: Activity) = Unit

                override fun onActivityStopped(activity: Activity) {
                    foregroundTransitionTracker.onActivityStopped()
                }

                override fun onActivitySaveInstanceState(
                    activity: Activity,
                    outState: Bundle,
                ) = Unit

                override fun onActivityDestroyed(activity: Activity) {
                    com.backpackoder.pocketgeist.pocketgeist.Apparence.oublier(activity)
                }
            },
        )
    }

    private fun onAppForegrounded() {
        AppVisibilityTracker.setForeground(true)
    }

    private fun onAppBackgrounded() {
        AppVisibilityTracker.setForeground(false)
    }

    companion object {
        private const val TAG = "PortalApplication"
    }
}
