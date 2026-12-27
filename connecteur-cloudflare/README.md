# Connecteur Pocketgeist sur Cloudflare

Le connecteur commun, gratuit, pour piloter ses appareils (téléphones avec Pocketgeist, PC avec Pocketgeist Desktop) depuis l'appli de son IA (Claude, ChatGPT, Gemini ou Le Chat de Mistral ; liste `RETOURS` de `src/index.js`) **sans serveur à soi et sans clé d'API** : Workers + Durable Objects (stockage SQLite), offre gratuite de Cloudflare.

Adresse de l'instance commune : `https://pocketgeist-connector.backpackoder.workers.dev` (connecteur à ajouter dans l'appli Claude : la même adresse suivie de `/mcp`). **Un seul connecteur pour tous les appareils** (l'offre gratuite de Claude n'en autorise qu'un) ; l'ancienne adresse `/pc/mcp` reste valable et fait la même chose.

## Fonctionnement
- **Téléphone** (Pocketgeist, réglage « Connecteur ») : `POST /appareil/inscription` une fois (identifiant + secret, gardé dans l'appli), puis une connexion WebSocket sortante `GET /appareil/ws` (`Authorization: Bearer <id>:<secret>`) qui reste ouverte. Il exécute les ordres reçus (`{"id", "method", "params"}`, les mêmes actions que l'API locale) et répond `{"id", "result"}`.
- **Une connexion = un ou plusieurs appareils** : ajouter le connecteur dans l'appli Claude crée une connexion avec l'appareil qui autorise. Pour en relier un autre à la même connexion : sur cet appareil, « Afficher un code », puis dire à l'IA « relie mon PC, code 123456 » (action `relier`). Actions `appareils` (liste : nom, type, en ligne), `renommer`, `oublier`. L'IA ne choisit pas l'appareil : l'action dit si c'est un téléphone ou un PC ; un seul de ce type en ligne = lui ; plusieurs = le dernier utilisé, ou celui nommé dans le paramètre `appareil`. Les actions du PC viennent du PC (gardées pour quand il n'est pas en ligne). Les jetons d'avant la fusion (un seul appareil) deviennent une connexion à cet appareil.
- **Relier un compte Claude** : dans Pocketgeist, « Afficher un code » (`POST /appareil/code`, 6 chiffres, 2 minutes) ; dans l'appli Claude, ajouter le connecteur, puis taper ce code sur la page de connexion (OAuth avec PKCE ; seules les adresses de retour de Claude sont acceptées ; 5 essais).
- **Un seul outil `pocketgeist`** (paramètre `action` ; une seule autorisation dans l'appli Claude). Actions du téléphone (dans `src/index.js`, mêmes noms que l'outil MCP local) : lire l'écran, capture, appuyer, glisser, touche, écrire, applis, ouvrir, raccourci, séquence, terminer. Actions du PC : celles de Pocketgeist Desktop (Snapshot, Click, Type, Commande, App, AToi, EndSession…). Paramètre `annonce` : la phrase s'affiche en sous-titre sur l'appareil.
- **Sécurité** : secrets et jetons gardés en empreinte SHA-256 seulement ; jetons d'accès 1 h, renouvelables 90 jours ; « Déconnecter les comptes Claude » dans Pocketgeist (`POST /appareil/revoquer` : l'appareil quitte toutes ses connexions ; une connexion sans appareil perd ses jetons) ; relier un appareil demande son code (6 chiffres, 2 minutes, 5 essais par connexion) ; rien de ce qui passe (écran, textes) n'est enregistré ; toutes les protections de Pocketgeist restent actives sur le téléphone.

## Publier (dans la VM)
```
export CLOUDFLARE_API_TOKEN="$(tr -d ' \n' < ~/.config/cloudflare/token)"
npx wrangler@3 deploy --var CLOUDS:https://pocketgeist-clouds.<compte>.workers.dev
npx wrangler@3 deploy -c wrangler.clouds.toml
```
Deux adresses : le connecteur, et les pages des clouds (`/c/…`). Une page de cloud vient de chez quelqu'un ; à la même adresse que la page de connexion, son code pourrait agir sur la connexion d'un autre. Pour un usage personnel, le premier suffit, sans `--var CLOUDS` : les pages restent alors à la même adresse.

Offre gratuite, commune à tous : un minuteur est toujours annulé après la réponse (en attente, il empêche l'objet de dormir et ce temps est compté) ; `/appareil/comptes` lit la fiche de chaque connexion, jamais tous les jetons ; 240 appels par minute et par connexion au plus ; les limites « par réseau » comptent un bloc IPv6 /64 comme une seule adresse.
Pour héberger son propre connecteur : son compte Cloudflare (gratuit), la même commande ; ou le connecteur Python `serveur/pocketgeist_connecteur.py` sur son serveur.
