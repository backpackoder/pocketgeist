plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.jetbrains.kotlin.android)
}

android {
    // les tests sans Android : l'horloge et les journaux d'Android répondent par défaut (zéro) au lieu de planter
    testOptions { unitTests.isReturnDefaultValues = true }
    namespace = "com.backpackoder.pocketgeist"
    compileSdk = 34

    // la page « voir et piloter » (visionneuse/visionneuse.html) : la même pour toutes les versions de Pocketgeist
    sourceSets { getByName("main") { assets.srcDir("../visionneuse") } }

    defaultConfig {
        applicationId = "com.backpackoder.pocketgeist"
        minSdk = 30
        targetSdk = 34
        versionCode = (project.findProperty("versionCode") as String).toInt()
        versionName = project.findProperty("versionName") as String

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        setProperty("archivesBaseName", "$applicationId-$versionName")

        val clientsAutorises =
            (project.findProperty("clientsAutorises") as String?)
                ?: ""
        buildConfigField("String", "CLIENTS_AUTORISES", "\"$clientsAutorises\"")
        // site de Pocketgeist : page de téléchargement et versions.json des mises à jour
        buildConfigField("String", "SITE_POCKETGEIST", "\"https://pocketgeist.pages.dev\"")

    }

    buildFeatures {
        viewBinding = true
        buildConfig = true
    }

    signingConfigs {
        create("release") {
            // Pocketgeist : clé de signature de l'éditeur, hors du dépôt (voir README-POCKETGEIST.md)
            storeFile = file(System.getenv("POCKETGEIST_KEYSTORE_PATH") ?: "/dev/null")
            storePassword = System.getenv("POCKETGEIST_KEYSTORE_PASSWORD")
            keyAlias = System.getenv("POCKETGEIST_KEYSTORE_KEY_ALIAS")
            keyPassword = System.getenv("POCKETGEIST_KEYSTORE_PASSWORD")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true // Pocketgeist : retire le code inutilisé des bibliothèques (Anthropic surtout)
            signingConfig = signingConfigs.getByName("release")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }
    kotlinOptions {
        jvmTarget = "1.8"
    }
}

dependencies {

    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.material)
    implementation(libs.androidx.recyclerview)
    implementation(libs.androidx.swiperefreshlayout)
    implementation(libs.java.websocket)
    // Pocketgeist : assistant intégré, Claude par la bibliothèque officielle d'Anthropic
    implementation("com.anthropic:anthropic-java:3.2.0")
    implementation("androidx.webkit:webkit:1.11.0") // profils séparés du navigateur intégré (une séance = un profil)
    testImplementation(libs.junit)
    testImplementation(libs.json)
    testImplementation(libs.mockk)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
}
