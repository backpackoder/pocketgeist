#!/bin/sh
# Pocketgeist : installe ton navigateur cloud sur ce serveur (Linux avec Docker).
#   sh installer.sh
# Crée le jeton (une seule fois), démarre le navigateur, puis affiche l'adresse et le jeton à mettre dans Pocketgeist
# (téléphone ou PC : Réglages → Mon navigateur cloud). Sans risque à relancer : rien n'est effacé.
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
ADRESSE="${POCKETGEIST_ADRESSE:-http://$ECOUTE:8043}"
VOIR_AVANT="$(sed -n 's/^VOIR=//p' .env)"
VOIR="${POCKETGEIST_VOIR:-${VOIR_AVANT:-http://$ECOUTE:3000}}"
# réglages retenus dans .env (docker compose les relit à chaque commande, même sans ce script)
grep -v -E '^(ECOUTE|VOIR|NOM)=' .env > .env.tmp || true
printf 'ECOUTE=%s\nVOIR=%s\nNOM=%s\n' "$ECOUTE" "$VOIR" "${POCKETGEIST_NOM:-Cloud}" >> .env.tmp
mv .env.tmp .env; chmod 600 .env
mkdir -p donnees
# le navigateur et le programme Pocketgeist tournent avec l'utilisateur 1000 : ils doivent pouvoir écrire leurs dossiers
if [ "$(id -u)" = 0 ]; then chown -R 1000:1000 donnees
elif [ "$(id -u)" != 1000 ]; then echo "Lance ce script avec sudo (le dossier donnees doit appartenir à l'utilisateur 1000)."; exit 1; fi
docker compose up -d --build
# le dossier des téléchargements (volume partagé) appartient au navigateur : il y écrit, Pocketgeist les y prend
docker compose exec -T navigateur chown 1000:1000 /config/Downloads >/dev/null 2>&1 || true

echo
echo "Navigateur cloud de Pocketgeist démarré."
echo "Dans Pocketgeist (téléphone ou PC) : Réglages → Mon navigateur cloud"
echo "  Adresse : $ADRESSE"
echo "  Jeton   : $JETON"
case "$ECOUTE" in 100.*) echo "Attention : l'écran du navigateur (port 3000) n'a pas de mot de passe : tous les appareils de ton réseau Tailscale peuvent le voir. N'utilise pas un réseau Tailscale partagé avec d'autres personnes (ou limite l'accès dans ses règles d'accès)." ;; esac
[ "$ECOUTE" = "127.0.0.1" ] && echo "Attention : ce serveur n'est joignable que par lui-même. Relie-le à Tailscale puis relance ce script, ou mets un proxy HTTPS devant (LISEZMOI.txt)."
exit 0
