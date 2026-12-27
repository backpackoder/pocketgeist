package com.backpackoder.pocketgeist.ui

import android.annotation.SuppressLint
import android.os.Bundle
import android.view.View
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.backpackoder.pocketgeist.R

/**
 * La page d'un cloud du compte Pocketgeist (16/12/2026), ouverte par le tunnel du connecteur : de n'importe où, sans
 * Tailscale. L'adresse arrive avec un billet à usage unique (Connecteur.compteOuvrir), qui devient un cookie de session
 * limité à ce cloud. La page fait elle-même navigateur, téléphone, mains et écrans, comme Mon cloud.
 */
class CloudCompteActivity : AppCompatActivity() {
    companion object { const val EXTRA_ADRESSE = "adresse" }
    private lateinit var page: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        page = WebView(this).apply {
            setBackgroundColor(ContextCompat.getColor(this@CloudCompteActivity, R.color.pg_fond))
            settings.javaScriptEnabled = true; settings.domStorageEnabled = true; settings.mediaPlaybackRequiresUserGesture = false
            webViewClient = object : WebViewClient() {
                // la page du cloud reste ici ; un autre site s'ouvre dans le navigateur du téléphone
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    val depart = android.net.Uri.parse(intent.getStringExtra(EXTRA_ADRESSE) ?: "")
                    if (r.url.host == depart.host && r.url.path?.startsWith(depart.path?.substringBeforeLast('/') ?: "/") == true) return false
                    try { startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, r.url)) } catch (e: Exception) { com.backpackoder.pocketgeist.pocketgeist.Journal.ignoree("CloudCompteActivity.shouldOverrideUrlLoading", e) }
                    return true
                }
            }
        }
        CookieManager.getInstance().setAcceptCookie(true)
        page.addJavascriptInterface(Appli(), "PocketgeistAppli")
        page.isFocusable = true; page.isFocusableInTouchMode = true // sans ça, le clavier du téléphone ne s'ouvre pas
        setContentView(page)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (page.canGoBack()) page.goBack() else finish() }
        })
        intent.getStringExtra(EXTRA_ADRESSE)?.let { page.loadUrl(it) } ?: finish()
    }

    /** Ce que la page du cloud peut demander à l'appli, rien d'autre : se fermer, et la couleur des barres d'Android. */
    private inner class Appli {
        @android.webkit.JavascriptInterface fun fermer() = runOnUiThread { finish() }
        /** [liste] : la page des sessions, claire comme le reste ; sinon un écran, sur fond noir jusqu'en haut. */
        @android.webkit.JavascriptInterface fun barres(liste: Boolean) = runOnUiThread {
            val fond = ContextCompat.getColor(this@CloudCompteActivity, R.color.pg_fond); val noir = android.graphics.Color.BLACK
            val clair = androidx.core.graphics.ColorUtils.calculateLuminance(fond) > 0.5
            page.setBackgroundColor(if (liste) fond else noir)
            window.statusBarColor = if (liste) fond else noir
            window.navigationBarColor = if (liste) fond else ContextCompat.getColor(this@CloudCompteActivity, R.color.pg_carte)
            androidx.core.view.WindowCompat.getInsetsController(window, page).apply { isAppearanceLightStatusBars = liste && clair; isAppearanceLightNavigationBars = clair }
        }
    }

    override fun onResume() { super.onResume(); page.onResume() }
    override fun onPause() { page.onPause(); CookieManager.getInstance().flush(); super.onPause() }
    override fun onDestroy() { page.destroy(); super.onDestroy() }
}
