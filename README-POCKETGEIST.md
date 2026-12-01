# Pocketgeist

L'appli Android qui laisse une IA voir et piloter ton téléphone, avec ton accord (« l'esprit dans ta poche »). Partie d'un fork de Mobilerun Portal, dans sa version sous licence MIT ; l'appli de départ est passée en AGPL le 10/07/2026 et rien de ce qu'elle a ajouté depuis n'est gardé (ne plus reprendre ses nouvelles versions). Licences des composants : Réglages → À propos.

Brancher une IA (serveur MCP, appairage) : `mcp/README.md`. 

## Ce que fait Pocketgeist

- Service d'accessibilité : lire l'écran (arbre d'éléments, captures), appuyer, glisser, gestes à plusieurs doigts, écrire, ouvrir et fermer des applis, touches système.
- Serveur HTTP local (8080) et WebSocket local (8081, pour installer des APK ; fermé hors séances de code).
- Fichiers (avec « Accès à tous les fichiers »), installation d'APK (avec « Installer des applis » ; la personne confirme toujours elle-même dans la fenêtre d'Android). Sans la permission Android correspondante, la fonction ne fait rien. Retirés en 1.45.6 : le relais des notifications de Mobilerun (il envoyait le titre et le texte de toutes les notifications aux clients du WebSocket) et l'appui automatique sur « Installer », qui ne servaient plus.
- Accès par adb (ContentProvider, utilisateur shell seulement) : `ping`, `version`, `auth_token`, `state_full`, `toggle_socket_server`, `toggle_websocket_server`…, autorité `content://com.backpackoder.pocketgeist/`.

## Réglages par commande (1.7.5)

`POST /reglages/websocket` et `POST /reglages/connecteur` (`enabled=true|false`) : l'IA règle Pocketgeist sans gestes à l'écran, avec la même règle que les gestes (seulement si « Laisser l'IA modifier les réglages du téléphone » est activé, sinon `REGLAGES`). L'outil `nas-infra/apps/pilotage-telephone/installer-apk.py` s'en sert : WebSocket allumé, installation, attente de la nouvelle version, WebSocket recoupé.

## Premier lancement (1.6.7)

Le moins de réglages possible : le **serveur HTTP est activé d'office** (sans danger : tant qu'aucun appareil n'est autorisé, personne d'autre que le téléphone ne s'y connecte). L'accueil affiche une carte **« Pour commencer »** avec seulement les étapes qui manquent, chacune avec son bouton : accessibilité (avec l'astuce « paramètres restreints » et un bouton vers la fiche de l'appli), batterie sans restriction, notifications, brancher son IA. La carte disparaît quand tout est fait.

**Nom de l'IA** : notifications et fiche disent qui pilote (« Claude pilote ton téléphone », « Ce que fait Claude ») d'après le nom que l'IA donne en se connectant (MCP `clientInfo`, connecteur) ou l'IA réglée dans l'assistant ; « une IA » seulement si on ne sait pas.

## Connecteur de l'appli Claude (1.7.1)

Réglages → **Connecteur de l'appli Claude** (désactivé par défaut) : le téléphone garde une connexion sortante vers le connecteur (`pocketgeist/Connecteur.kt`, par défaut l'instance commune `https://pocketgeist-connector.backpackoder.workers.dev`, voir `connecteur-cloudflare/`). Dans l'appli Claude : connecteur personnalisé `…/mcp`, puis le code de « Afficher un code ». « Déconnecter les comptes Claude » coupe tous les accès. Avancé : l'adresse de son propre connecteur. Identifiant et secret de l'appareil dans `pg_connecteur` (exclu des sauvegardes). Les ordres passent par le même dispatcher que l'API locale (origine `WEBSOCKET_REVERSE`), donc avec toutes les protections.

## Brancher son IA (assistant intégré, 1.3.0+)

Chacun branche sa propre IA dans Réglages → **Ton IA** (1.6.0, `ui/settings/ReglagesIA.kt`) : on choisit le fournisseur, et seuls les champs utiles pour lui apparaissent (adresse du relais, clé), avec une aide courte et, pour « Mon serveur », un bouton « Comment installer le relais ? ». Le **modèle** se choisit dans une liste (Automatique, Haiku, Sonnet, Opus, Fable ; pour OpenAI ou un service compatible, la liste est lue chez le fournisseur au « Tester ») ou s'écrit à la main ; une phrase explique ce que fait le choix (vitesse, prix). Puis, sur l'accueil, carte **Assistant** : on écrit ou on **dicte** (micro à droite du champ, reconnaissance vocale du téléphone, sur l'appareil quand c'est possible ; retoucher le micro arrête l'écoute) ce qu'il faut faire ; la croix efface le champ, qui se vide après l'envoi. L'assistant agit étape par étape ; notification « en cours » avec un bouton **Arrêter**, puis notification de fin.

**Sessions** (1.5.0, `pocketgeist/Sessions.kt`) : comme une conversation. La demande et la réponse de l'IA s'affichent dans la carte ; si l'IA a besoin d'une décision, elle pose sa question (notification « Pocketgeist a une question ») et on lui répond dans le même champ : elle garde le fil. **Nouvelle session** repart de zéro ; **Historique** rouvre une ancienne session pour la continuer. À chaque demande, l'IA reçoit la conversation de la session et un résumé des 10 sessions précédentes (date, demande, dernière réponse). Avec **Mon serveur**, Claude Code garde la conversation complète de son côté (`--resume`). Stockage : fichier privé `pg_sessions.json` (200 sessions au plus), exclu des sauvegardes en ligne, gardé lors d'un transfert vers un nouveau téléphone.

**Automatique** = Sonnet ; s'il échoue ou tourne en rond, une deuxième tentative avec Opus, seulement si « Relancer avec le plus intelligent » est activé (Limites et dépenses). Un modèle précis choisi = jamais d'autre modèle.

**Limites et dépenses** (carte du même nom, `pocketgeist/Conso.kt`) : étapes par tâche (30 par défaut, 0 à 100), durée (10 min, 0 à 120), tokens et dollars au maximum **par tâche, par jour, par semaine (7 jours), par mois (30 jours)** (vide = pas de limite). Une limite de période atteinte : la tâche ne démarre pas ; la limite de la tâche : l'assistant s'arrête (avec le relais, `--max-budget-usd` de Claude Code). Prix de son service (OpenAI, autre) à saisir pour estimer le coût. L'assistant s'arrête aussi s'il répète 3 fois la même action sur le même écran.

**Consommation** (carte) : tokens et coût estimé aujourd'hui, 7 et 30 jours, et le détail des 50 dernières tâches (modèle, tokens d'entrée, de sortie, de cache, coût). Coût : prix publics d'Anthropic pour Claude (Haiku 5.5 0,10 / 0,50 $, Sonnet 5.5 2 / 10 $, Opus 5.5 4 / 20 $, Fable 5.1 10 / 50 $ par million de tokens, 10/2026) ; avec Mon serveur, le chiffre donné par Claude Code (avec un abonnement, rien n'est facturé en plus) ; OpenAI ou autre, avec les prix saisis. Fichier privé `pg_conso.json`.

**Voix** : « Lire les réponses à voix haute » (Pendant le pilotage, désactivé par défaut), synthèse vocale du téléphone. **Annuler ce qui a été fait** (carte Assistant) : l'IA défait au mieux ce qu'elle a fait dans la session (elle a la liste de ses actions) et dit ce qui ne se défait pas (message envoyé, fichier supprimé…).

| Fournisseur | Comment | Exemple de modèle |
|---|---|---|
| Mon serveur | relais Pocketgeist sur son ordinateur (`serveur/`), IA en ligne de commande avec son abonnement | celui de son IA |
| Claude (Anthropic) | bibliothèque officielle `anthropic-java` ; repli côté serveur activé sur l'API directe pour les modèles qui l'acceptent | `claude-opus-5-5` (par défaut) |
| OpenAI | API `chat/completions` (`https://api.openai.com/v1`) | celui de son compte |
| Autre, compatible OpenAI | même API, adresse à saisir : OpenRouter, Mistral, Groq, Gemini, Ollama local (`http://<ip>:11434/v1`, clé facultative) | celui du fournisseur |

Il faut une **clé d'API** (facturée à l'usage par le fournisseur) : un abonnement Claude ou ChatGPT n'en donne pas. La clé reste dans des réglages privés de l'appli, exclus des sauvegardes, et ne part que vers le fournisseur choisi. **Ce qui est à l'écran est envoyé à ce fournisseur à chaque étape.** L'assistant n'achète rien, n'envoie rien, ne supprime rien et ne tape aucun mot de passe sans que le but le demande (règles dans sa consigne, `pocketgeist/AgentIA.kt`).

Sans clé d'API, avec son **abonnement** (Claude Code, Codex…) : choix **Mon serveur** dans « Ton IA ». L'appli envoie l'ordre au relais (`serveur/README.md`) sur son ordinateur ou serveur, où l'IA en ligne de commande pilote le téléphone par l'outil MCP. Et sans passer par l'appli : brancher directement l'outil MCP (`mcp/README.md`) dans Claude Code ou Claude Desktop.

## Pendant le pilotage (1.4.0+)

- **Séance et halo** (1.6.3) : une séance de pilotage a un début et une fin nets. Elle s'ouvre à la première demande de l'IA (ou `POST /session/start`) ; le halo violet reste allumé de bout en bout, même quand l'IA réfléchit entre deux gestes (orange en pause), avec une notification « en cours » et son bouton Arrêter. Elle se ferme par `POST /session/end` (outil MCP `telephone_terminer`, appelé aussi tout seul quand l'IA s'en va), par Arrêter, ou après 3 minutes sans demande : le halo passe au vert, s'élargit et s'efface, et une notification dit « pilotage terminé » (`pocketgeist/Pilotage.kt`, halo désactivable).
- **Bulle flottante** (1.6.1) : pendant le pilotage, l'icône de Pocketgeist (le fantôme) dans un rond, au-dessus de l'écran. Un appui fait sortir ses boutons en éventail autour d'elle, tournés vers le centre de l'écran (animation ; le fantôme rapetisse sans bouger de place : depuis la 1.6.8 il a sa propre fenêtre, qui ne change jamais de taille, et les boutons une autre) ; un nouvel appui les fait rentrer. Boutons : **Arrêter**, **Pause / Reprendre** (en pause, l'IA attend sans abandonner la tâche ; l'outil MCP attend aussi, 10 min au plus) et **Annuler ce qui a été fait** (toujours disponible : pendant une tâche, il l'arrête puis l'IA répare ; après, la bulle reste 15 s et le bouton reste dans l'appli). On la déplace en la faisant glisser (position retenue). Désactivable.
- **Texte de l'action en cours** (1.7.3) : 4e bouton de la bulle (violet = affiché). Seulement l'action en cours, en lilas, sans boîte, légèrement transparent, avec un reflet qui ondule et « … » animés ; juste sous le fantôme (au-dessus s'il est en bas de l'écran), quand les boutons sont ouverts, il s'écarte au-delà de l'éventail (il ne les couvre jamais), il suit le fantôme quand on le déplace ; une nouvelle action fait monter l'ancienne ; il s'efface après quelques secondes sans nouvelle action. Sources : raisons de l'assistant, paramètre `annonce` des outils MCP et du connecteur, `POST /session/annonce`, sinon une description automatique.
- **La bulle ne gêne pas l'IA** : l'IA lit l'écran par la fenêtre de l'appli au premier plan (la bulle n'y est pas) ; si un de ses appuis ou glissements tombe sur la bulle, celle-ci devient traversable le temps du geste sans disparaître (le geste atteint le bouton dessous, la bulle ne réagit pas). Pendant une capture d'écran, bulle et halo restent visibles pour l'instant (mise au point ; `Pilotage.cacherPendantCapture`). Seul l'utilisateur peut l'actionner. Elle est ignorée quand l'IA cherche un élément, et un appui de l'IA qui tomberait dessus ne compte pas.
- **Reprise en main** : si l'utilisateur appuie, fait défiler ou écrit pendant le pilotage, les actions de l'IA sont refusées (« PAUSE: l'utilisateur utilise le téléphone… ») jusqu'à 15 s sans geste de sa part ; l'IA attend ou arrête. Désactivable (Réglages → Pendant le pilotage).
- **Réglages du téléphone protégés** (1.4.1) : par défaut, l'IA ne peut pas agir sur les écrans de réglages (Paramètres Android, autorisations, appli de sécurité du fabricant, réglages de Pocketgeist lui-même) : ses actions y sont refusées avec « REGLAGES: … » ; lire l'écran, ouvrir la page et en sortir (retour, accueil, autre appli) restent possibles. Interrupteur « Laisser l'IA modifier les réglages du téléphone » (Réglages → Pendant le pilotage), désactivé par défaut, que l'IA ne peut pas activer elle-même. Limite : le panneau des réglages rapides (Wi-Fi, Bluetooth… dans le volet des notifications) n'est pas protégé.
- **Arrêter** (bulle, accueil ou notification) : tâche annulée, toute action refusée pendant 5 secondes (`STOPPED`), tâche du relais arrêtée (`POST /arreter`) ; ensuite l'accord est redemandé dans la bulle quel que soit le réglage « Avant que l'IA commence » (1.40.0 : avant, « tout de suite » et « compte à rebours » laissaient l'IA repartir seule).
- **Accord, ce qui ne le contourne pas** (1.40.0) : une IA extérieure ne peut pas se présenter sous les noms de séance internes (`distant`, `tutoriel`) ; pendant une tâche de l'assistant intégré, une IA extérieure attend (`OCCUPE`), sauf le relais de « Mon serveur » qui fait la tâche ; `reglages/distant` suit la règle des réglages (`REGLAGES` si « Laisser l'IA modifier les réglages » est éteint) ; la protection « se connecter » couvre aussi l'appui long et le geste à un point. L'assistant intégré n'actionne un élément par son texte que si ce texte est unique à l'écran, sinon il appuie à sa position.
- **Sauvegardes** : le jeton de l'appareil distant (`pg_distant`), le journal de diagnostic et la consommation ne partent pas dans la sauvegarde en ligne.
- **Actions directes**, plus rapides et plus fiables qu'un doigt simulé (`pocketgeist/ActionsDirectes.kt`) : `click` (`text`, `id`, `long` : actionne l'élément par l'accessibilité), `set_text` (`value`, et `text`/`id` du champ, sinon le champ actif), `intent` (`action`, `data`, `package`, `extras` en JSON : alarme, minuteur, page web, page de réglages… sans toucher l'écran).

## Différences avec Mobilerun Portal

1. **Seuls les appareils autorisés peuvent se connecter** (`pocketgeist/AccesClient.kt`) : la liste se règle dans l'appli (Réglages → Appareils autorisés : une ligne par appareil avec une croix pour le retirer, « Ajouter une adresse à la main » ; ports cachés sous « Avancé ») ou par **appairage avec un code** (`pocketgeist/Appairage.kt` : code à 6 chiffres valable 2 minutes, 5 essais, `POST /pair` avec `code=…`, réponse = le jeton). Sans appareil autorisé, personne d'autre que le téléphone ne peut se connecter. HTTP : connexion fermée dès l'acceptation, avant lecture ; WebSocket : refus (403) à la poignée de main, avant le contrôle du jeton. Leçon du 02/11/2026 : ne pas filtrer dans `onConnect` de Java-WebSocket (appelé avec la clé du serveur ; un refus y désactive tout le serveur WebSocket). Valeur de départ à la compilation : propriété Gradle `clientsAutorises` (vide : les appareils s'appairent avec un code). Bouton **Changer de jeton** dans les réglages.
2. **Jeton exigé partout**, `/ping` compris, comparé en temps constant.
3. **Gestes à plusieurs doigts** : méthode `gesture`, `strokes` = un tableau de points `[x, y]` par doigt.
4. **Capture légère** : `/screenshot?format=jpeg&qualite=70&largeur=720` (≈ 110 Ko au lieu de 2,7 Mo).
5. **Retiré** : tout le cloud Mobilerun (connexion inverse, compte, tâches, crédits), streaming vidéo (WebRTC), règles automatiques (triggers), SMS, maintien de l'écran allumé, vérification de mise à jour vers GitHub, capture MediaProjection (Android 11+ requis, `minSdk 30`). Bibliothèques WebRTC, okhttp et zxing retirées : APK de 7,7 Mo (1.4.0, R8 activé, assistant compris) au lieu de 54 Mo. Permissions SMS, contacts, téléphone, démarrage, alarmes retirées.
6. **Écrans réécrits** (accueil et réglages, en code, sans cloud) ; nom « Pocketgeist », icône fantôme (`drawable/ic_pocketgeist_foreground.xml`), paquet `com.backpackoder.pocketgeist`, version `1.x`, signée avec la clé de l'éditeur (certificat « CN=Pocketgeist », sans nom de personne).

Le code Kotlin garde l'espace de noms `com.mobilerun.portal` pour limiter les conflits avec les futures versions officielles ; notre code est dans `pocketgeist/`. **L'appli est la même pour tout le monde** : aucun nom, aucune adresse ni aucun réglage propre à une personne n'est écrit dans le code ou la fabrication (les appareils qui pilotent le téléphone s'appairent avec un code, comme tout le monde).

## Code repris de Mobilerun Portal

Pocketgeist est open source (30/11/2026), dépôt public https://github.com/backpackoder/pocketgeist, licence AGPL-3.0 (`LICENSE`, détail des composants dans `NOTICE.md`). Le code n'est plus brouillé (R8 : `-dontobfuscate`, il retire seulement le code inutile). Une partie du code vient de Mobilerun Portal, version sous licence MIT (mention dans `NOTICE.md` et dans l'appli : Réglages → À propos → Licences des composants) ; ses versions suivantes sont sous AGPL, comme Pocketgeist désormais : en reprendre du code est possible, en gardant la mention de ses auteurs.

## Mises à jour et page de téléchargement

- Téléchargements : les « releases » GitHub du dépôt (https://github.com/backpackoder/pocketgeist/releases), quatre fichiers aux noms fixes (`pocketgeist.apk`, `Pocketgeist-Desktop-Setup.exe`, `pocketgeist-extension.zip`, `pocketgeist-cloud.zip`) plus `versions.json` ; `…/releases/latest/download/<nom>` donne toujours la dernière. La page d'accueil publique est le `README.md` du dépôt (EN, FR, ES).
- **https://pocketgeist.pages.dev** (Cloudflare Pages, projet `pocketgeist`, source dans `site/`) garde seulement `versions.json` (lu par les applis installées), `llms.txt`, la page de confidentialité et un renvoi vers GitHub.
- Publier : `site/publier.sh --android <apk>` et/ou `--pc "<Installer Pocketgeist Desktop.exe>" 0.8.8+pocketgeist.N` (l'.exe : `~/workspace/bin/deployer-pocketgeist-desktop.sh --fabriquer`). Le script lit le numéro dans l'APK (aapt), refait l'extension et le kit cloud, crée la release `v<version Android>-pc<N>` (ou remplace ses fichiers si elle existe), recalcule taille, SHA-256 et adresse GitHub dans `versions.json`, revérifie les fichiers publiés, puis publie pages.dev. Ce qui n'est pas donné reprend le fichier de la dernière publication (copie de travail `~/workspace/pocketgeist-site`, hors du dépôt). `--essai` prépare sans publier.
- Dans l'appli (`pocketgeist/MiseAJour.kt`) : 2 min après le démarrage du service d'accessibilité puis toutes les 6 h, lecture de `versions.json` ; une version plus récente est téléchargée, vérifiée (taille, SHA-256, nom du paquet, même signature) et installée hors séance et hors demande d'accord. Réglages → À propos : état, « Rechercher une mise à jour » / « Installer la version … », interrupteur « Mises à jour automatiques » (oui par défaut).
- Sans confirmation seulement quand Pocketgeist est son propre installateur (`pm list packages -i` : `installer=com.backpackoder.pocketgeist`) : c'est le cas après une première mise à jour par l'appli ou une installation par `installer-apk.py`. Installée autrement (navigateur, câble), la première mise à jour demande « Mettre à jour » à Android : la fenêtre s'ouvre si l'appli est affichée, sinon une notification. Permission `UPDATE_PACKAGES_WITHOUT_USER_ACTION` obligatoire pour la suite sans confirmation (essai du 27/11/2026 sans elle : confirmation demandée à chaque fois).
- Vérifié le 27/11/2026 sur le téléphone virtuel : 1.49.2 → 1.49.3 avec confirmation (installée par câble), puis 1.49.5 → 1.49.6 seule en moins de 2 min, accessibilité restée active.

## Confidentialité

Page publique : https://pocketgeist.pages.dev/confidentialite.html (source `site/confidentialite.html`, FR/EN/ES). Elle décrit ce que garde le connecteur : à tenir à jour à chaque changement de ce qu'il stocke. « Déconnecter l'appli Claude » (Android et PC) appelle `/appareil/revoquer` : connexions, jetons, codes et fiche de l'appareil (`app:<id>`) effacés, liaison fermée (code 4401) ; l'appli oublie son identifiant et se réinscrit à neuf si son connecteur reste allumé. Un identifiant inconnu reçoit 410 à la liaison : l'appli se réinscrit (vérifié le 27/11/2026 sur le téléphone virtuel et par un appareil fictif : 101, 401 mauvais secret, 410 après effacement).

## Leçons

- 27/11/2026 : les boutons de la bulle vivent dans leur propre fenêtre (`menu`) : ils ne doivent jamais s'ouvrir sans la bulle à l'écran, ni lui survivre. La 1.48.x ouvrait les boutons chaque fois que la bulle revenait du bord, y compris au déverrouillage hors séance : Stop, Pause, ?, son sont restés seuls à l'écran toute la nuit sur l'OPPO. Corrigé en 1.50.4 (`ouvrirBulle` refuse sans bulle visible, seul un toucher de la personne ouvre les boutons, la bulle cachée ferme ses boutons même en pause). Pour comprendre un incident : `POST /action/journal` (lecture seule) ; ne pas appeler `session/etat`, qui compte comme présence de l'IA et prolonge la séance.

## Essai d'installation à partir de zéro (27/11/2026)

Sur le téléphone virtuel : APK de la page, `pm clear`, accessibilité coupée, `appops set … ACCESS_RESTRICTED_SETTINGS deny` (état d'une appli téléchargée par un navigateur). Parcours vérifié : accueil « À configurer » ; accessibilité → Android refuse (« Paramètre restreint ») ; étape 2 du guide → fiche de l'appli, menu ⋮, « Autoriser les paramètres restreints » (ce menu n'existe qu'après ce premier refus : l'étape doit rester après celle de l'accessibilité) ; accessibilité activée ; code de connexion ; connexion comme l'appli Claude (OAuth) ; demande d'accord dans la bulle avec le nom de l'IA ; ✓ ; l'IA lit l'écran ; « terminer » efface la bulle ; « Déconnecter l'appli Claude » coupe l'accès (401) et le téléphone se réinscrit à neuf. Défaut trouvé et corrigé : à la première utilisation, la liaison et la demande de code s'inscrivaient en même temps sous deux identifiants ; l'appli Claude se reliait à celui qui n'était jamais en ligne (inscription exclusive, Android 1.50.5, PC 139).

## Compiler (dans la VM)

```
export ANDROID_HOME=~/android-sdk
export POCKETGEIST_KEYSTORE_PATH=~/.config/pocketgeist/signature-publique.p12
export POCKETGEIST_KEYSTORE_KEY_ALIAS=pocketgeist
export POCKETGEIST_KEYSTORE_PASSWORD="$(cat ~/.config/pocketgeist/motdepasse-publique)"
./gradlew assembleRelease                      # version publique : aucun appareil autorisé au départ
```

Vérifier avant d'installer : `apksigner verify --print-certs <apk>` doit afficher `CN=Pocketgeist` seul. L'ancienne clé `signature.p12` (certificat avec un nom de personne) ne sert plus : une APK signée avec elle est refusée par les téléphones (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`, erreur du 14/11/2026).

APK : `app/build/outputs/apk/release/`. Clé (EC P-256) et mot de passe dans `~/.config/pocketgeist/`, jamais dans le dépôt ; copie de sauvegarde dans Bitwarden (note sécurisée : clé en base64 + mot de passe). Perdue = chaque mise à jour oblige à désinstaller et tout refaire.

## Sécurité des mises à jour et du connecteur (01/12/2026)

- `versions.json` est signé (Ed25519) : `site/publier.sh` écrit `versions.json.sig` avec la clé de publication `~/.config/pocketgeist/maj-signature.pem` (seulement sur la machine qui publie, jamais sur GitHub ni sur le site ; sauvegardée avec le disque de la VM). Pocketgeist Desktop (147 et suivantes) n'installe rien sans signature valide (clé publique `CLE_PUBLIQUE` dans `desktop/src/windows_mcp/pocketgeist/mise_a_jour.py`). Clé perdue : nouvelle clé, nouvelle version à installer à la main sur les PC. Android est déjà protégé par la signature de l'APK.
- Codes faux sur le connecteur : au plus 30 par minute pour tout le connecteur et 10 par adresse en 10 minutes ; les compteurs sont dans le stockage du Durable Object (un redémarrage ne les remet plus à zéro), l'adresse IP n'y est que sous forme d'empreinte et s'efface après 10 minutes.
- Liaison par code (01/12/2026) : les applis récentes demandent leur code avec `confirmer` ; un code juste ne relie alors rien, le connecteur envoie `liaison/confirmer` à l'appareil qui l'a montré, qui demande « Autoriser ? » (Android : `ApprobationActivity` ; PC : `demanderApprobation`) ; Refuser appelle `/appareil/refuser`, la page l'affiche. Seul cet appareil peut confirmer. Les anciennes versions (sans `confirmer`) gardent le lien direct.
- Envoyer, payer, supprimer, publier (01/12/2026) : droit `envoi_ia`, éteint par défaut, même liste de mots partout (`Regles.MOTS_SENSIBLES` sur Android, `protections.MOTS_SENSIBLES` sur le PC, transmis à l'extension, `MOTS_SENSIBLES` du navigateur cloud). Réponse `PROTEGE: ENVOI` / `ENVOI_PROTEGE` ; l'IA propose `autoriser` (✓ séance, ✓✓ toujours) ou demande à la personne d'appuyer. Vérifié sur le téléphone virtuel le 01/12/2026 (refusé par texte et par coordonnées, puis permis après ✓).
- PC : lire le contenu d'un fichier par Commande (`Get-Content`, `type`, `Select-String`…) attend ▶ sans le droit `fichiers_lire`.
- Tests du connecteur : `node --test connecteur-cloudflare/test/` (limites des codes faux, liaison avec confirmation).
