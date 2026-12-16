#!/bin/sh
# Assemble Pocketgeist pour Linux (le contenu de pocketgeist-linux.zip) dans un dossier : compose, scripts, notice, et
# les programmes Pocketgeist Distant et Mon cloud (sources Python), et l'écran du téléphone (ws-scrcpy, construit sur
# place). Utilisé par site/publier.sh, et pour essayer le kit.
#   sh cloud/assembler-kit.sh <dossier>
set -e
[ -n "$1" ] || { echo "usage : sh cloud/assembler-kit.sh <dossier>"; exit 1; }
ICI="$(cd "$(dirname "$0")" && pwd)"; RACINE="$(dirname "$ICI")"
mkdir -p "$1/distant" "$1/moncloud" "$1/ecran-telephone"
cp "$ICI/docker-compose.yaml" "$ICI/installer.sh" "$ICI/detecter-telephone.sh" "$ICI/LISEZMOI.txt" "$1/"
cp "$ICI/ecran-telephone/Dockerfile" "$ICI/ecran-telephone/adapter.sh" "$ICI/ecran-telephone/apres.sh" \
   "$ICI/ecran-telephone/demarrer.sh" "$1/ecran-telephone/"
cp "$ICI/distant/Dockerfile" "$RACINE/distant/serveur.py" "$1/distant/"
cp "$RACINE/moncloud/Dockerfile" "$RACINE/moncloud/serveur.py" "$RACINE/moncloud/logique.py" "$RACINE/moncloud/compte.py" "$RACINE/moncloud/tunnel.py" "$RACINE/moncloud/copies.py" "$RACINE/moncloud/page.html" "$1/moncloud/"
