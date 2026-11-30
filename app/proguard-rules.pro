# Pocketgeist est open source (30/11/2026) : pas de brouillage des noms ; R8 retire seulement le code inutile.
-dontobfuscate
# Add project specific ProGuard rules here.
# You can control the set of applied configuration files using the
# proguardFiles setting in build.gradle.
#
# For more details, see
#   http://developer.android.com/guide/developing/tools/proguard.html

# If your project uses WebView with JS, uncomment the following
# and specify the fully qualified class name to the JavaScript interface
# class:
#-keepclassmembers class fqcn.of.javascript.interface.for.webview {
#   public *;
#}

# Uncomment this to preserve the line number information for
# debugging stack traces.
#-keepattributes SourceFile,LineNumberTable

# If you keep the line number information, uncomment this to
# hide the original source file name.
#-renamesourcefileattribute SourceFile
# Pocketgeist (27/11/2026) : notre code est renommé et raccourci par R8 (plus difficile à lire après désassemblage).
# Ce qu'Android appelle par son nom (services, activités, récepteurs, vues des mises en page) est gardé par les règles
# que produit la fabrication à partir du manifeste et des mises en page ; notre code n'utilise pas la réflexion.
# Les numéros de ligne restent (rapports de plantage lisibles avec le fichier de correspondance), sans le nom des fichiers.
-keepattributes SourceFile,LineNumberTable
-keep class org.java_websocket.** { *; }
-dontwarn org.slf4j.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**
-dontwarn com.google.auto.value.AutoValue
