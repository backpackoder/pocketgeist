#!/bin/sh
# Assemble le kit cloud (le contenu de pocketgeist-cloud.zip) dans un dossier : compose, script, notice, et les
# programmes Pocketgeist Distant et Mon cloud (sources Python). Utilisé par site/publier.sh, et pour essayer le kit.
#   sh cloud/assembler-kit.sh <dossier>
set -e
[ -n "$1" ] || { echo "usage : sh cloud/assembler-kit.sh <dossier>"; exit 1; }
ICI="$(cd "$(dirname "$0")" && pwd)"; RACINE="$(dirname "$ICI")"
mkdir -p "$1/distant" "$1/moncloud"
cp "$ICI/docker-compose.yaml" "$ICI/installer.sh" "$ICI/LISEZMOI.txt" "$1/"
cp "$ICI/distant/Dockerfile" "$RACINE/distant/serveur.py" "$1/distant/"
cp "$RACINE/moncloud/Dockerfile" "$RACINE/moncloud/serveur.py" "$RACINE/moncloud/logique.py" "$RACINE/moncloud/page.html" "$1/moncloud/"
