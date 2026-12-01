#!/bin/sh
# Pocketgeist : installe ton cloud sur ce serveur (Linux avec Docker) : le navigateur de travail de l'IA et la page
# « Mon cloud » qui le gère.
#   sh installer.sh
# Crée le jeton (une seule fois), démarre tout, puis affiche les adresses, le jeton et un code d'appairage à mettre dans
# Pocketgeist (téléphone ou PC : Réglages → Mon navigateur cloud). Sans risque à relancer : rien n'est effacé.
set -e
cd "$(dirname "$0")"
command -v docker >/dev/null 2>&1 || { echo "Docker est nécessaire : https://docs.docker.com/engine/install/"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Il faut « docker compose » (Docker récent)."; exit 1; }

# adresse d'écoute : celle de Tailscale si ce serveur y est relié (le plus simple et le plus sûr), sinon cette machine
# seulement (à toi de mettre un proxy HTTPS devant : voir LISEZMOI.txt)
umask 077  # .env et sa copie temporaire contiennent le jeton : lisibles par toi seul
ECOUTE="127.0.0.1"
if command -v tailscale >/dev/null 2>&1 && tailscale ip -4 >/dev/null 2>&1; then ECOUTE="$(tailscale ip -4 | head -1)"; fi
# une installation existante garde son adresse (relancer le script ne change rien de ce qui marche)
[ -f .env ] && grep -q '^ECOUTE=' .env && ECOUTE="$(sed -n 's/^ECOUTE=//p' .env)"
[ -n "$POCKETGEIST_ECOUTE" ] && ECOUTE="$POCKETGEIST_ECOUTE"

if [ ! -f .env ]; then
  JETON="$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  printf 'JETON=%s\n' "$JETON" > .env
fi
JETON="$(sed -n 's/^JETON=//p' .env)"
PORT_MONCLOUD="$(sed -n 's/^PORT_MONCLOUD=//p' .env)"; PORT_MONCLOUD="${POCKETGEIST_PORT_MONCLOUD:-${PORT_MONCLOUD:-8045}}"
# les adresses données (proxy HTTPS devant) sont retenues dans .env ; sinon celles de l'adresse d'écoute
ADRESSE_AVANT="$(sed -n 's/^ADRESSE_DISTANT=//p' .env)"; MONCLOUD_AVANT="$(sed -n 's/^ADRESSE_MONCLOUD=//p' .env)"
case "$ADRESSE_AVANT" in http://*:8043) ADRESSE_AVANT="" ;; esac       # celles par défaut suivent l'adresse d'écoute
case "$MONCLOUD_AVANT" in http://*:"$PORT_MONCLOUD") MONCLOUD_AVANT="" ;; esac
ADRESSE="${POCKETGEIST_ADRESSE:-${ADRESSE_AVANT:-http://$ECOUTE:8043}}"
MONCLOUD="${POCKETGEIST_MONCLOUD:-${MONCLOUD_AVANT:-http://$ECOUTE:$PORT_MONCLOUD}}"
# l'écran du navigateur passe désormais par Mon cloud (avec le jeton) : l'ancienne adresse directe (port 3000) est oubliée
VOIR="${POCKETGEIST_VOIR:-$MONCLOUD/ecran}"
# la socket de Docker (Mon cloud s'en sert pour allumer et éteindre le navigateur) et son groupe
SOCKET_DOCKER="/var/run/docker.sock"
case "$DOCKER_HOST" in unix://*) SOCKET_DOCKER="${DOCKER_HOST#unix://}" ;; esac
[ -S "$SOCKET_DOCKER" ] || { echo "Socket de Docker introuvable ($SOCKET_DOCKER)."; exit 1; }
DOCKER_GID="$(stat -c %g "$SOCKET_DOCKER")"
# réglages retenus dans .env (docker compose les relit à chaque commande, même sans ce script)
NOM_AVANT="$(sed -n 's/^NOM=//p' .env)"
grep -v -E '^(ECOUTE|VOIR|NOM|PORT_MONCLOUD|ADRESSE_MONCLOUD|ADRESSE_DISTANT|SOCKET_DOCKER|DOCKER_GID)=' .env > .env.tmp || true
printf 'ECOUTE=%s\nVOIR=%s\nNOM=%s\nPORT_MONCLOUD=%s\nADRESSE_MONCLOUD=%s\nADRESSE_DISTANT=%s\nSOCKET_DOCKER=%s\nDOCKER_GID=%s\n' \
  "$ECOUTE" "$VOIR" "${POCKETGEIST_NOM:-${NOM_AVANT:-Cloud}}" "$PORT_MONCLOUD" "$MONCLOUD" "$ADRESSE" "$SOCKET_DOCKER" "$DOCKER_GID" >> .env.tmp
mv .env.tmp .env; chmod 600 .env
mkdir -p donnees moncloud-donnees
# le navigateur, Pocketgeist Distant et Mon cloud tournent avec l'utilisateur 1000 : ils doivent pouvoir écrire leurs dossiers
if [ "$(id -u)" = 0 ]; then chown -R 1000:1000 donnees moncloud-donnees
elif [ "$(id -u)" != 1000 ]; then echo "Lance ce script avec sudo (les dossiers donnees et moncloud-donnees doivent appartenir à l'utilisateur 1000)."; exit 1; fi
docker compose up -d --build
# le dossier des téléchargements (volume partagé) appartient au navigateur : il y écrit, Pocketgeist les y prend
docker compose exec -T navigateur chown 1000:1000 /config/Downloads >/dev/null 2>&1 || true
# un code d'appairage neuf (10 minutes) : Mon cloud doit avoir démarré
CODE=""
for i in 1 2 3 4 5 6 7 8 9 10; do
  CODE="$(docker compose exec -T moncloud python serveur.py code 2>/dev/null | sed -n 's/^Code d.appairage : \([0-9]\{6\}\).*/\1/p')" || true
  [ -n "$CODE" ] && break
  sleep 2
done

echo
echo "Ton cloud Pocketgeist est démarré."
echo "Page Mon cloud (allumer, éteindre, voir l'écran du navigateur) : $MONCLOUD"
echo "Dans Pocketgeist (téléphone ou PC) : Réglages → Mon navigateur cloud"
echo "  Adresse : $ADRESSE"
echo "  Jeton   : $JETON"
[ -n "$CODE" ] && echo "Code d'appairage (pour la page Mon cloud, et bientôt les applis) : $CODE (10 minutes, une fois ; un autre : docker compose exec moncloud python serveur.py code)"
echo
echo "Attention : Mon cloud a accès à Docker sur cette machine (pour allumer et éteindre le navigateur). Son code ne touche"
echo "qu'aux conteneurs de ce kit, mais quiconque a ton jeton peut allumer, éteindre et voir ton navigateur : garde-le secret."
case "$ECOUTE" in 100.*) echo "Tous les appareils de ton réseau Tailscale peuvent joindre ces adresses (avec le jeton). N'utilise pas un réseau Tailscale partagé avec d'autres personnes (ou limite l'accès dans ses règles d'accès)." ;; esac
[ "$ECOUTE" = "127.0.0.1" ] && echo "Attention : ce serveur n'est joignable que par lui-même. Relie-le à Tailscale puis relance ce script, ou mets un proxy HTTPS devant (LISEZMOI.txt)."
exit 0
