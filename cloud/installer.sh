#!/bin/sh
# Pocketgeist pour Linux : installe ton cloud sur ce serveur (NAS, serveur loué, PC Linux, avec Docker) : le navigateur
# de travail de l'IA, le téléphone Android virtuel (si le noyau de ce serveur le permet : voir LISEZMOI.txt) et la page
# de la section « Mon cloud » de Pocketgeist qui les gère.
#   sudo sh installer.sh
# Crée le jeton (une seule fois), démarre tout, puis affiche les adresses, le jeton et un code d'appairage à mettre dans
# Pocketgeist (téléphone ou PC : onglet Mon cloud → Relier mon cloud). Sans risque à relancer : rien n'est effacé.
set -e
cd "$(dirname "$0")"
command -v docker >/dev/null 2>&1 || { echo "Docker est nécessaire : https://docs.docker.com/engine/install/"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Il faut « docker compose » (Docker récent)."; exit 1; }

# adresse d'écoute : celle de Tailscale si ce serveur y est relié (le plus simple et le plus sûr), sinon cette machine
# seulement (à toi de mettre un proxy HTTPS devant : voir LISEZMOI.txt)
umask 077  # .env et sa copie temporaire contiennent le jeton : lisibles par toi seul
ECOUTE="127.0.0.1"
if command -v tailscale >/dev/null 2>&1 && tailscale ip -4 >/dev/null 2>&1; then ECOUTE="$(tailscale ip -4 | head -1)"; fi
# une installation existante garde son adresse (relancer le script ne change rien de ce qui marche) ; sauf 127.0.0.1 posé
# faute de mieux : si Tailscale est arrivé depuis, son adresse la remplace (avec un proxy HTTPS devant, elle reste)
if [ -f .env ] && grep -q '^ECOUTE=' .env; then
  AVANT="$(sed -n 's/^ECOUTE=//p' .env)"
  [ "$AVANT" = "127.0.0.1" ] && ! grep -q '^ADRESSE_[A-Z]*=https://' .env || ECOUTE="$AVANT"
fi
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
# la socket de Docker (Mon cloud s'en sert pour allumer et éteindre le navigateur et le téléphone) et son groupe
SOCKET_DOCKER="/var/run/docker.sock"
case "$DOCKER_HOST" in unix://*) SOCKET_DOCKER="${DOCKER_HOST#unix://}" ;; esac
[ -S "$SOCKET_DOCKER" ] || { echo "Socket de Docker introuvable ($SOCKET_DOCKER)."; exit 1; }
DOCKER_GID="$(stat -c %g "$SOCKET_DOCKER")"
# le téléphone virtuel : possible seulement si le noyau a « binder » (detecter-telephone.sh, qui essaie de le charger
# en root). Jeu d'accès binder choisi (POCKETGEIST_BINDER=4 : /dev/binder4…) pour un serveur où un autre Android tourne
# déjà ; retenu dans .env. POCKETGEIST_TELEPHONE=non : pas de téléphone.
BINDER="$(sed -n 's/^TELEPHONE_BINDER=//p' .env)"; BINDER="${POCKETGEIST_BINDER-$BINDER}"
case "$BINDER" in ""|[1-9]|[1-9][0-9]) ;; *) echo "POCKETGEIST_BINDER : un nombre de 1 à 99 (ou vide)."; exit 1 ;; esac
# la version d'Android du téléphone (16/12/2026) : POCKETGEIST_ANDROID=11 à 15, 14 par défaut ; retenue dans .env
ANDROID="$(sed -n 's/^TELEPHONE_ANDROID=//p' .env 2>/dev/null)"; ANDROID_AVANT="$ANDROID"; ANDROID="${POCKETGEIST_ANDROID:-${ANDROID:-14}}"
case "$ANDROID" in
  11) IMAGE="11.0.0-240527" ;; 12) IMAGE="12.0.0_64only-240527" ;; 13) IMAGE="13.0.0_64only-240527" ;;
  14) IMAGE="14.0.0_64only-240527" ;; 15) IMAGE="15.0.0-250627" ;;
  *) echo "POCKETGEIST_ANDROID : 11, 12, 13, 14 ou 15."; exit 1 ;;
esac
DETECTION="$(sh ./detecter-telephone.sh "$BINDER")"
TELEPHONE="${DETECTION%% *}"; TELEPHONE_RAISON="${DETECTION#* }"
if [ -n "$BINDER" ]; then
  # le jeu choisi est monté sous les noms habituels (un montage, pas « devices: » : en mode privilégié, Docker y
  # mettrait les accès de la machine du même nom, ceux de l'autre Android)
  { echo "# Écrit par installer.sh : le téléphone utilise le jeu d'accès binder « $BINDER » de ce serveur."
    echo "services:"
    echo "  telephone:"
    echo "    volumes:"
    for n in binder hwbinder vndbinder; do
      echo "      - { type: bind, source: /dev/$n$BINDER, target: /dev/$n, bind: { create_host_path: false } }"
    done; } > telephone-binder.yaml
  FICHIERS="docker-compose.yaml:telephone-binder.yaml"
  [ -f docker-compose.override.yaml ] && FICHIERS="$FICHIERS:docker-compose.override.yaml"
else
  rm -f telephone-binder.yaml
  FICHIERS=""
fi
# réglages retenus dans .env (docker compose les relit à chaque commande, même sans ce script)
NOM_AVANT="$(sed -n 's/^NOM=//p' .env)"
grep -v -E '^(ECOUTE|VOIR|NOM|PORT_MONCLOUD|ADRESSE_MONCLOUD|ADRESSE_DISTANT|SOCKET_DOCKER|DOCKER_GID|TELEPHONE|TELEPHONE_RAISON|TELEPHONE_BINDER|TELEPHONE_ANDROID|TELEPHONE_IMAGE|COMPOSE_PROFILES|COMPOSE_FILE)=' .env > .env.tmp || true
printf 'ECOUTE=%s\nVOIR=%s\nNOM=%s\nPORT_MONCLOUD=%s\nADRESSE_MONCLOUD=%s\nADRESSE_DISTANT=%s\nSOCKET_DOCKER=%s\nDOCKER_GID=%s\n' \
  "$ECOUTE" "$VOIR" "${POCKETGEIST_NOM:-${NOM_AVANT:-Cloud}}" "$PORT_MONCLOUD" "$MONCLOUD" "$ADRESSE" "$SOCKET_DOCKER" "$DOCKER_GID" >> .env.tmp
printf 'TELEPHONE=%s\nTELEPHONE_RAISON=%s\nTELEPHONE_BINDER=%s\nTELEPHONE_ANDROID=%s\nTELEPHONE_IMAGE=%s\n' "$TELEPHONE" "$TELEPHONE_RAISON" "$BINDER" "$ANDROID" "$IMAGE" >> .env.tmp
[ "$TELEPHONE" = oui ] && echo "COMPOSE_PROFILES=telephone" >> .env.tmp
[ -n "$FICHIERS" ] && echo "COMPOSE_FILE=$FICHIERS" >> .env.tmp
mv .env.tmp .env; chmod 600 .env
mkdir -p donnees moncloud-donnees
# le navigateur, Pocketgeist Distant et Mon cloud tournent avec l'utilisateur 1000 : ils doivent pouvoir écrire leurs dossiers
if [ "$(id -u)" = 0 ]; then chown -R 1000:1000 donnees moncloud-donnees
elif [ "$(id -u)" != 1000 ]; then echo "Lance ce script avec sudo (les dossiers donnees et moncloud-donnees doivent appartenir à l'utilisateur 1000)."; exit 1; fi
docker compose up -d --build navigateur distant moncloud
if [ "$TELEPHONE" = oui ]; then
  # créé éteint (Mon cloud l'allume à la demande) ; la première fois : Android à télécharger (~1,6 Go) et son écran à
  # construire, quelques minutes
  echo "Téléphone virtuel : Android $ANDROID ; préparation (la première fois, quelques minutes)…"
  if [ -n "$ANDROID_AVANT" ] && [ "$ANDROID_AVANT" != "$ANDROID" ]; then
    # les données d'un Android ne démarrent pas sous une autre version : le volume reste, à effacer soi-même s'il le faut
    echo "Attention : le téléphone passe d'Android $ANDROID_AVANT à Android $ANDROID. S'il ne démarre plus, efface ses données :"
    echo "  docker compose rm -sf telephone    puis    docker volume ls | grep telephone    et    docker volume rm <ce volume>"
  fi
  docker compose create --build telephone ecran-telephone
else
  docker compose rm -sf telephone ecran-telephone >/dev/null 2>&1 || true   # le volume d'Android reste
fi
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
echo "Pocketgeist pour Linux est démarré : ton cloud est prêt."
echo "Page Mon cloud (allumer, éteindre, voir l'écran du navigateur et du téléphone) : $MONCLOUD"
case "$TELEPHONE_RAISON" in
  binder|binderfs|binder_choisi) echo "Téléphone virtuel : possible sur ce serveur (allume-le dans Mon cloud, onglet Téléphone)." ;;
  module_charge) echo "Téléphone virtuel : possible ; binder vient d'être chargé, jusqu'au prochain redémarrage. Pour le garder :"
    echo "  echo binder_linux | sudo tee /etc/modules-load.d/binder.conf"
    echo "  echo 'options binder_linux devices=binder,hwbinder,vndbinder' | sudo tee /etc/modprobe.d/binder.conf" ;;
  sans_root) echo "Téléphone virtuel : pas vérifié jusqu'au bout. Relance avec sudo pour essayer de charger binder." ;;
  desactive) echo "Téléphone virtuel : non (POCKETGEIST_TELEPHONE=non)." ;;
  *) echo "Téléphone virtuel : impossible sur ce serveur ($TELEPHONE_RAISON) ; pourquoi et que faire : LISEZMOI.txt, ou l'onglet Téléphone de Mon cloud." ;;
esac
echo "Dans Pocketgeist (téléphone ou PC) : onglet Mon cloud → Relier mon cloud"
echo "  Adresse : $MONCLOUD"
[ -n "$CODE" ] && echo "  Code    : $CODE (10 minutes, une fois ; un autre : docker compose exec moncloud python serveur.py code)"
echo "Autre façon (Relier mon cloud → Autre façon) : adresse $ADRESSE, jeton $JETON"
echo
echo "Attention : Mon cloud a accès à Docker sur cette machine (pour allumer et éteindre le navigateur et le téléphone). Son"
echo "code ne touche qu'aux conteneurs de ce kit, mais quiconque a ton jeton peut allumer, éteindre, voir et toucher ton"
echo "navigateur et ton téléphone : garde-le secret."
case "$ECOUTE" in 100.*) echo "Tous les appareils de ton réseau Tailscale peuvent joindre ces adresses (avec le jeton). N'utilise pas un réseau Tailscale partagé avec d'autres personnes (ou limite l'accès dans ses règles d'accès)." ;; esac
[ "$ECOUTE" = "127.0.0.1" ] && echo "Attention : ce serveur n'est joignable que par lui-même. Relie-le à Tailscale puis relance ce script, ou mets un proxy HTTPS devant (LISEZMOI.txt)."
exit 0
