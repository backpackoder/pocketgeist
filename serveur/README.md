# Relais Pocketgeist : l'assistant de l'appli avec ton abonnement IA

`pocketgeist_relais.py` permet à l'assistant de l'appli Pocketgeist d'utiliser **ton abonnement** (Claude Code, ou une autre IA en ligne de commande comme Codex) au lieu d'une clé d'API payée à l'usage.

Comment ça marche : sur le téléphone, Assistant → « Ouvre la calculatrice et calcule 7 + 5 ». L'appli envoie cette phrase au relais, sur ton ordinateur ou ton serveur. Le relais lance ton IA (par défaut Claude Code, `claude -p`), qui pilote le téléphone avec l'outil MCP `telephone` (voir `../mcp/README.md`), puis renvoie son compte rendu à l'appli.

Par défaut le relais **prépare lui-même** Claude Code pour la tâche, dans `~/.config/pocketgeist-relais/` : seul l'outil du téléphone (`mcp.json`, pointant vers `../mcp/pocketgeist_mcp.py`), sans tes instructions CLAUDE.md, ta mémoire ni tes connecteurs (`reglages.json`), dans un dossier vide. Environ 10 000 tokens par étape au lieu de 120 000 (mesuré), et le même comportement pour tout le monde, quelle que soit ta configuration personnelle. (`--bare` serait encore plus léger mais n'accepte qu'une clé d'API, pas un abonnement.)

Modèle : celui choisi dans l'appli (Réglages → IA connectée → Modèle, champ `modele` : `haiku`, `sonnet`, `opus`, `fable` ou un identifiant exact, utilisé tel quel et jamais remplacé) ; *Automatique* = `sonnet`, relancé une fois avec `opus` (à partir de l'écran où il s'est arrêté) s'il finit par `STATUT: ECHEC`, seulement si l'appli l'autorise (`escalade`). `budget_usd` (limite de dépense de l'appli) devient `--max-budget-usd`. La réponse donne les tokens (`tokens_entree`, `tokens_sortie`, `tokens_cache`) et le coût pour la carte Consommation. L'IA est priée de s'arrêter quand elle est bloquée plutôt que de réessayer sans fin.

## Prérequis

1. L'outil MCP `telephone` installé dans ton IA et le téléphone appairé (`../mcp/README.md`) : le relais utilise la même liste de téléphones (`telephones.json`).
2. Le téléphone doit pouvoir joindre l'ordinateur : même réseau, ou mieux Tailscale.
3. Python 3.9+, aucune dépendance.

## Lancer le relais

```
python3 pocketgeist_relais.py --ecoute 100.64.0.1:8790 --telephones ~/.config/pocketgeist-mcp/telephones.json
```

`--ecoute` : l'adresse de l'ordinateur sur ton réseau privé (Tailscale conseillé) et un port libre. Puis, dans l'appli : Réglages → IA connectée → **Avec mon abonnement**, adresse `100.64.0.1:8790`, « Connecter ».

Options :

| Option | Défaut | Rôle |
|---|---|---|
| `--telephones` | `~/.config/pocketgeist-mcp/telephones.json` | seuls ces téléphones (leur adresse IP) peuvent envoyer des ordres |
| `--jeton-fichier` | aucun | jeton exigé en plus (à coller dans l'appli, champ « Clé ») ; conseillé hors Tailscale |
| `--mcp-dossier` | `~/.config/pocketgeist-mcp` | dossier des jetons de l'outil MCP, s'il est ailleurs |
| `--claude` | `claude` | chemin de Claude Code |
| `--budget-usd` | aucun | coût maximum par tâche (`--max-budget-usd` de Claude Code ; utile avec une clé d'API) |
| `--commande` | Claude Code allégé (ci-dessus) | autre IA en ligne de commande ; `{consigne}` est remplacé par la demande, `{modele}` par `haiku`/`sonnet`/`opus`. Par défaut, Claude Code n'a **que** les outils du téléphone (aucun accès aux fichiers ni aux commandes de l'ordinateur) |
| `--dossier` | dossier vide | dossier de travail de l'IA |
| `--delai` | 3600 | plafond d'une tâche (secondes) ; la limite réglée dans l'appli s'applique en dessous |
| `--journal` | aucun | fichier markdown où noter chaque tâche (date, durée, tokens, coût indicatif, résultat) |

Une seule tâche à la fois (une deuxième reçoit « déjà en cours »).

## API

- `POST /tache` avec `{"but": "…", "mode": "auto|rapide|equilibre|intelligent", "limite_minutes": 10, "session": "…", "contexte": "…"}` → `{"resultat": "…", "statut": "OK|ECHEC|QUESTION", "session": "…", "modele": "sonnet", "duree_s": …, "cout_usd": …}`. `session` = l'identifiant renvoyé la fois d'avant : Claude Code reprend la même conversation (`--resume`, placeholder `{reprise}` dans `--commande`) ; sans session, l'appli envoie `contexte` (conversation de la session et résumé des sessions précédentes). `QUESTION` : l'IA attend une réponse du propriétaire.
- `POST /arreter` → arrête la tâche en cours (bouton Arrêter de l'appli)
- `GET /etat` → `{"libre": true|false, "ia": "Claude"}` (utilisé par « Connecter » : l'appli affiche ce nom ; ne lance rien)

## Sécurité

- Seuls les téléphones déclarés peuvent envoyer des ordres. Sur Tailscale, leur adresse est garantie par le réseau lui-même ; sur un autre réseau, ajouter `--jeton-fichier`.
- Le relais n'écoute que sur l'adresse donnée : choisir une adresse privée, jamais une adresse publique.
- La consigne envoyée à l'IA lui interdit d'acheter, d'envoyer, de supprimer ou de taper un mot de passe sans demande explicite.

## Connecteur pour l'appli Claude (`pocketgeist_connecteur.py`)

La façon la plus simple de brancher son IA : on ajoute Pocketgeist comme **connecteur personnalisé** dans l'appli Claude (téléphone, claude.ai, Claude Desktop). L'IA de l'appli, avec l'abonnement de l'utilisateur, pilote alors le téléphone : **aucune clé d'API dans Pocketgeist**. C'est la troisième façon, à côté de la clé d'API dans l'appli et du relais ci-dessus ; aucune n'est obligatoire.

```
python3 pocketgeist_connecteur.py --ecoute 127.0.0.1:8791 --adresse-publique https://mon-serveur.exemple \
    --telephones ~/.config/pocketgeist-mcp/telephones.json --telephone mon-telephone --journal ~/pocketgeist-connecteur.md
```

L'appli Claude appelle le connecteur depuis les serveurs d'Anthropic : il doit donc être joignable **en HTTPS depuis internet** (Tailscale Funnel, ou un serveur web comme Caddy devant le port local). Puis, dans l'appli Claude : Réglages → Connecteurs → Ajouter un connecteur personnalisé → l'adresse publique suivie de `/mcp`. L'appli ouvre une page de connexion : taper le **code à 6 chiffres** qui arrive en notification sur le téléphone.

Sécurité :
- connexion OAuth (inscription des clients, PKCE obligatoire) ; seules les adresses de retour de Claude sont acceptées ;
- code à 6 chiffres envoyé sur le téléphone (2 min, 5 essais) : sans le téléphone en main, impossible de connecter un compte ;
- jetons d'accès d'une heure, renouvelables 90 jours, gardés en empreinte SHA-256 seulement (`~/.config/pocketgeist-connecteur/etat.json`, droits 600) ; `--revoquer` déconnecte tous les comptes ;
- seulement les outils du téléphone, avec toutes les protections de Pocketgeist ; chaque connexion et chaque outil notés dans `--journal`.

## Où la demande est faite (27/12/2026)

L'appli envoie avec la demande l'endroit choisi (`lieu`) : ce téléphone, un navigateur du cloud, un PC, ou rien (l'IA choisit).
- Navigateur du cloud : l'IA s'en sert par le téléphone (outil `telephone_cloud`), qui y est déjà relié ; rien à régler ici.
- PC : ceux du fichier `--ordinateurs` (`{"salon": {"ip": "…", "mcp": "http://…/mcp", "nom": "Nom affiché"}}`), avec `--pc-faire`. Un PC éteint est grisé dans l'appli.
Essais : `python3 -m unittest serveur/test_relais.py`.
