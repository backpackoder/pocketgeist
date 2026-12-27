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
        // un écran seul (navigateur ou téléphone du cloud) : fond noir jusqu'aux barres d'Android
        if (intent.getStringExtra(EXTRA_ADRESSE).orEmpty().contains("seul=1")) {
            page.setBackgroundColor(android.graphics.Color.BLACK)
            window.statusBarColor = android.graphics.Color.BLACK; window.navigationBarColor = android.graphics.Color.BLACK
            androidx.core.view.WindowCompat.getInsetsController(window, page).apply { isAppearanceLightStatusBars = false; isAppearanceLightNavigationBars = false }
        }
        setContentView(page)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (page.canGoBack()) page.goBack() else finish() }
        })
        intent.getStringExtra(EXTRA_ADRESSE)?.let { page.loadUrl(it) } ?: finish()
    }

    override fun onResume() { super.onResume(); page.onResume() }
    override fun onPause() { page.onPause(); CookieManager.getInstance().flush(); super.onPause() }
    override fun onDestroy() { page.destroy(); super.onDestroy() }
}
