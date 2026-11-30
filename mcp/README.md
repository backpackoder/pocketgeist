# Piloter un téléphone Pocketgeist depuis une IA (serveur MCP)

`pocketgeist_mcp.py` est un petit serveur MCP (protocole standard de branchement d'outils aux IA) qui permet à n'importe quelle IA compatible MCP de voir et contrôler un téléphone Android où tourne Pocketgeist : Claude Code, Claude Desktop, et toute autre application qui accepte des serveurs MCP en « stdio ».

Un seul fichier, aucune dépendance : Python 3.8 ou plus récent suffit (Linux, macOS ; Windows sans le verrou entre sessions).

## 1. Préparer le téléphone

1. Installer Pocketgeist et activer son service d'accessibilité (Réglages Android → Accessibilité → Pocketgeist).
2. Dans Pocketgeist → Réglages : **Serveur HTTP** allumé, **Batterie sans restriction**.
3. L'ordinateur qui fait tourner l'IA doit pouvoir joindre le téléphone : même Wi-Fi, ou mieux un réseau privé comme Tailscale (marche aussi en données mobiles et à l'étranger).

## 2. Brancher l'outil à son IA

Claude Code :

```
claude mcp add --scope user telephone -- python3 /chemin/vers/pocketgeist_mcp.py
```

Claude Desktop (fichier `claude_desktop_config.json`) :

```json
{
  "mcpServers": {
    "telephone": { "command": "python3", "args": ["/chemin/vers/pocketgeist_mcp.py"] }
  }
}
```

## 3. Appairer le téléphone (une fois)

Dans Pocketgeist → Réglages → **Appairer un appareil avec un code** : un code à 6 chiffres s'affiche pour 2 minutes, avec l'adresse IP du téléphone. Puis dire à l'IA, par exemple :

> Appaire mon téléphone « perso », IP 100.64.0.2, code 482 913.

L'IA appelle `telephone_appairer`. Le téléphone ajoute l'adresse de l'ordinateur à ses **appareils autorisés** et renvoie son jeton, rangé dans `~/.config/pocketgeist-mcp/perso.jeton` (droits 600, jamais affiché). C'est fini : « lis l'écran de mon téléphone », « ouvre la calculatrice et tape 7 + 5 »…

Sans appairage, on peut aussi saisir l'adresse de l'ordinateur à la main dans Réglages → Appareils autorisés, puis copier le jeton (bouton sur l'accueil) dans le fichier `<nom>.jeton` et déclarer le téléphone dans `telephones.json`.

## Outils proposés à l'IA

| Outil | Rôle |
|---|---|
| `telephone_appairer` | appairer un téléphone avec le code affiché par l'appli |
| `telephone_ecran` | lire l'écran en texte (appli au premier plan, éléments, coordonnées, cases cochées) : à privilégier |
| `telephone_capture` | capture d'écran JPEG légère (`complete=true` pour le PNG pleine taille) |
| `telephone_appuyer` | appuyer sur un élément : par son texte (actionné directement par l'accessibilité, plus fiable), sinon par x/y ; appui long possible |
| `telephone_glisser` / `telephone_geste` | glissade à un doigt / geste à plusieurs doigts |
| `telephone_touche` | retour, accueil, récentes, notifications, réglages rapides, alimentation, verrouiller |
| `telephone_ecrire` | écrire dans un champ (désigné par son texte ou son indice, sinon le champ actif), rempli directement |
| `telephone_raccourci` | action Android directe, sans menus : alarme, minuteur, page web, lieu sur la carte, numéro (clavier d'appel, sans appeler), page de réglages, intention libre |
| `telephone_sequence` | plusieurs actions sûres d'affilée, l'écran n'étant relu qu'à la fin (plus rapide) |
| `telephone_applis` / `telephone_ouvrir` | lister / ouvrir les applis |
| `telephone_terminer` | fin de séance : le halo s'éteint avec une animation de fin (la séance s'ouvre toute seule au premier outil, et se ferme aussi quand l'IA s'en va) |
| `telephone_api` | appel direct à l'API de Pocketgeist (fichiers, presse-papiers…) |

Chaque outil accepte un paramètre `annonce` : une phrase courte que la personne voit sur son téléphone (fiche de la bulle), pour savoir ce que fait l'IA et pourquoi. Chaque geste renvoie l'écran obtenu (relu 0,8 s après), pour que l'IA vérifie avant de continuer. Si l'utilisateur touche l'écran pendant le pilotage, Pocketgeist refuse les actions avec une erreur « PAUSE » (15 s sans geste de sa part) : l'IA doit attendre ou s'arrêter. Sur les écrans de réglages (Paramètres Android, autorisations, réglages de Pocketgeist), les actions sont refusées avec « REGLAGES » tant que l'utilisateur n'a pas activé « Laisser l'IA modifier les réglages du téléphone » : l'IA ne doit pas chercher de détour. Plusieurs téléphones : paramètre `telephone` (nom choisi à l'appairage), le premier par défaut.

## Configuration (variables d'environnement, facultatives)

| Variable | Défaut | Rôle |
|---|---|---|
| `POCKETGEIST_DOSSIER` | `~/.config/pocketgeist-mcp` | dossier des jetons (`<nom>.jeton`) et du verrou |
| `POCKETGEIST_TELEPHONES` | `<dossier>/telephones.json` | liste des téléphones `{"nom": {"ip": "…", "port": 8080}}` |
| `POCKETGEIST_DEFAUT` | le premier de la liste | téléphone utilisé quand l'IA n'en précise pas |

## Sécurité

- Le téléphone n'accepte que les **appareils autorisés** (liste dans l'appli) ; tout autre appareil est coupé avant même de lire sa demande. Chaque demande doit en plus porter le jeton.
- L'appairage ne dure que 2 minutes, 5 essais au plus.
- Téléphone perdu ou ordinateur compromis : Pocketgeist → Réglages → **Changer de jeton** (l'ancien ne vaut plus rien), retirer les appareils de la liste, ou désactiver l'accessibilité de Pocketgeist.
- C'est un accès complet au téléphone : ne l'appairez qu'avec un ordinateur et une IA de confiance.
