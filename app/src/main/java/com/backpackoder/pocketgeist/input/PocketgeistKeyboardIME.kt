package com.backpackoder.pocketgeist.input

import com.backpackoder.pocketgeist.R

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.inputmethodservice.InputMethodService
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.util.Base64
import android.util.Log
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.Toast
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class PocketgeistKeyboardIME : InputMethodService() {
    private val TAG = "PocketgeistKeyboardIME"
    /** Numéro du champ en cours : il change à chaque champ ouvert ou fermé (une saisie ne passe jamais d'un champ à l'autre). */
    @Volatile
    private var numeroChamp = 0L
    private val saisie by lazy {
        SaisieClavier(connexion = { currentInputConnection }, numeroDuChamp = { numeroChamp }, attendre = { SystemClock.sleep(it) })
    }

    companion object {
        private var instance: PocketgeistKeyboardIME? = null
        
        fun getInstance(): PocketgeistKeyboardIME? = instance
        
        /**
         * Check if the PocketgeistKeyboardIME is currently active and available
         */
        fun isAvailable(): Boolean = instance != null

        /**
         * Check if this IME is currently selected as the system default
         */
        fun isSelected(context: android.content.Context): Boolean {
            val currentId = android.provider.Settings.Secure.getString(
                context.contentResolver,
                android.provider.Settings.Secure.DEFAULT_INPUT_METHOD
            )
            val myId = android.content.ComponentName(context, PocketgeistKeyboardIME::class.java).flattenToShortString()
            return currentId == myId
        }
    }

    override fun onCreate() {
        super.onCreate()
        instance = this
        Log.d(TAG, "PocketgeistKeyboardIME: onCreate() called")
    }


    /** Le texte reçu en base 64 (pour garder les accents et les emojis intacts en route). */
    internal fun ecrireBase64(base64: String, remplacerTout: Boolean = true): IssueSaisie {
        val texte = try {
            String(Base64.decode(base64, Base64.DEFAULT), Charsets.UTF_8)
        } catch (e: IllegalArgumentException) {
            Log.e(TAG, "Texte en base 64 illisible", e)
            return IssueSaisie.REFUSEE
        }
        return ecrire(texte, remplacerTout)
    }

    internal fun ecrire(texte: String, remplacerTout: Boolean = true): IssueSaisie {
        val issue = try { saisie.ecrire(texte, remplacerTout) } catch (e: Exception) {
            Log.e(TAG, "Saisie impossible", e); IssueSaisie.REFUSEE
        }
        if (issue != IssueSaisie.VERIFIEE) Log.w(TAG, "Saisie : $issue (remplacer=$remplacerTout)")
        return issue
    }

    internal fun effacer(): IssueSaisie = ecrire("", remplacerTout = true)

    /** Une touche (Entrée, Tab, effacement…) envoyée au champ, appuyée puis relâchée. */
    fun sendKeyEventDirect(keyCode: Int): Boolean {
        val c = currentInputConnection ?: return false.also { Log.w(TAG, "Pas de champ pour la touche $keyCode") }
        return try {
            c.sendKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, keyCode))
            c.sendKeyEvent(KeyEvent(KeyEvent.ACTION_UP, keyCode))
            true
        } catch (e: Exception) {
            Log.e(TAG, "Touche $keyCode impossible", e)
            false
        }
    }

    /** L'action de la touche Entrée du champ ouvert (EditorInfo.IME_ACTION_SEND, GO, DONE…), ou null sans champ relié à ce clavier.
     *  IME_FLAG_NO_ENTER_ACTION : Entrée ne fait qu'un retour à la ligne (IME_ACTION_NONE). Sert à la protection des envois. */
    fun actionDuChamp(): Int? {
        if (currentInputConnection == null) return null
        val e = currentInputEditorInfo ?: return null
        if (e.imeOptions and android.view.inputmethod.EditorInfo.IME_FLAG_NO_ENTER_ACTION != 0) return android.view.inputmethod.EditorInfo.IME_ACTION_NONE
        return e.imeOptions and android.view.inputmethod.EditorInfo.IME_MASK_ACTION
    }

    /**
     * Get current input connection status
     */
    fun hasInputConnection(): Boolean {
        return currentInputConnection != null
    }

    fun getClipboardText(): String? {
        return try {
            runOnMainThreadBlocking {
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                    ?: return@runOnMainThreadBlocking null
                clipboard.primaryClip
                    ?.takeIf { it.itemCount > 0 }
                    ?.getItemAt(0)
                    ?.coerceToText(this)
                    ?.toString()
            }
        } catch (e: Exception) {
            Log.e(TAG, "Failed to read clipboard", e)
            null
        }
    }

    fun setClipboardText(text: String): Boolean {
        return try {
            runOnMainThreadBlocking {
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                    ?: return@runOnMainThreadBlocking false
                clipboard.setPrimaryClip(ClipData.newPlainText("text", text))
                true
            } ?: false
        } catch (e: Exception) {
            Log.e(TAG, "Failed to set clipboard", e)
            false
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

    override fun onCreateInputView(): View {
        Log.d(TAG, "onCreateInputView called")

        val view = layoutInflater.inflate(R.layout.keyboard_view, null)
        view.findViewById<Button>(R.id.switch_keyboard_button)?.setOnClickListener {
            handleSwitchKeyboard()
        }
        return view
    }

    override fun onStartInput(attribute: android.view.inputmethod.EditorInfo?, restarting: Boolean) {
        numeroChamp++ // nouveau champ
        super.onStartInput(attribute, restarting)
        Log.d(TAG, "onStartInput called - restarting: $restarting")
    }

    override fun onFinishInput() {
        numeroChamp++ // le champ se ferme : une saisie en cours s'arrête
        super.onFinishInput()
    }

    override fun onStartInputView(attribute: android.view.inputmethod.EditorInfo?, restarting: Boolean) {
        super.onStartInputView(attribute, restarting)
        Log.d(TAG, "onStartInputView called - keyboard should be visible now")
    }

    override fun onDestroy() {
        Log.d(TAG, "PocketgeistKeyboardIME: onDestroy() called")
        instance = null
        super.onDestroy()
    }

    private fun handleSwitchKeyboard() {
        if (showInputMethodPickerIfAlternativeExists()) return
        openInputMethodSettings()
    }

    private fun showInputMethodPickerIfAlternativeExists(): Boolean {
        val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager ?: return false
        if (imm.enabledInputMethodList.size <= 1) return false

        return try {
            imm.showInputMethodPicker()
            true
        } catch (e: Exception) {
            Log.w(TAG, "Failed to show input method picker", e)
            false
        }
    }

    private fun openInputMethodSettings() {
        try {
            val intent = Intent(Settings.ACTION_INPUT_METHOD_SETTINGS).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            startActivity(intent)
            Toast.makeText(this, R.string.keyboard_switch_settings_help, Toast.LENGTH_LONG).show()
        } catch (e: Exception) {
            Log.e(TAG, "Error opening keyboard settings", e)
            Toast.makeText(this, R.string.keyboard_switch_unavailable, Toast.LENGTH_SHORT).show()
        }
    }
}
