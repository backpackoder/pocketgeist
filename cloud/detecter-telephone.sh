#!/bin/sh
# Pocketgeist, kit cloud : ce serveur peut-il faire tourner le téléphone virtuel (Android dans un conteneur, redroid) ?
# Android a besoin de « binder », un pilote du noyau Linux par lequel ses programmes se parlent.
#   sh detecter-telephone.sh [jeu]
# jeu : le jeu d'accès binder à utiliser (ex. 4 pour /dev/binder4, /dev/hwbinder4, /dev/vndbinder4), pour un serveur où
# un autre Android tourne déjà ; vide : les noms habituels.
# Affiche une seule ligne, « oui <raison> » ou « non <raison> » ; les raisons sont des codes, traduits par la page
# Mon cloud (logique.RAISONS_OUI, RAISONS_NON). Lancé par installer.sh, sur le serveur lui-même (pas dans un conteneur).
# En root, si binder manque, il essaie de le charger (modprobe binder_linux), jusqu'au prochain redémarrage.
# Pour les essais : PG_PROC (/proc), PG_DEV (/dev), PG_MODPROBE (modprobe), PG_UID (id -u), PG_ARCH (uname -m),
# PG_CONTENEUR (fichier qui marque un conteneur, /run/systemd/container).
PROC="${PG_PROC:-/proc}"
DEV="${PG_DEV:-/dev}"
MODPROBE="${PG_MODPROBE:-modprobe}"
UID_="${PG_UID:-$(id -u)}"
ARCH="${PG_ARCH:-$(uname -m)}"
CONTENEUR="${PG_CONTENEUR:-/run/systemd/container}"
JEU="$1"

[ "$POCKETGEIST_TELEPHONE" = "non" ] && { echo "non desactive"; exit 0; }
case "$ARCH" in x86_64|amd64|aarch64|arm64) ;; *) echo "non architecture"; exit 0 ;; esac
# 4 Go de mémoire au moins : Android en prend de 1 à 4 (limite du compose), le navigateur jusqu'à 3
MEM="$(sed -n 's/^MemTotal: *\([0-9]*\) kB/\1/p' "$PROC/meminfo" 2>/dev/null)"
[ -n "$MEM" ] && [ "$MEM" -lt 3800000 ] && { echo "non memoire"; exit 0; }

trois() { [ -e "$DEV/binder$1" ] && [ -e "$DEV/hwbinder$1" ] && [ -e "$DEV/vndbinder$1" ]; }
binderfs() { grep -q '[[:space:]]binder$' "$PROC/filesystems" 2>/dev/null; }

if [ -n "$JEU" ]; then
  if trois "$JEU"; then echo "oui binder_choisi"; else echo "non binder_choisi_absent"; fi
  exit 0
fi
trois "" && { echo "oui binder"; exit 0; }
binderfs && { echo "oui binderfs"; exit 0; }
# binder chargé avec le seul accès « binder » (réglage par défaut de Debian) : Android veut aussi hwbinder et vndbinder
[ -e "$DEV/binder" ] && { echo "non binder_incomplet"; exit 0; }
[ "$UID_" = 0 ] || { echo "non sans_root"; exit 0; }
if "$MODPROBE" binder_linux devices=binder,hwbinder,vndbinder >/dev/null 2>&1; then
  i=0
  while [ $i -lt 5 ]; do   # udev crée les accès un instant après
    { trois "" || binderfs; } && { echo "oui module_charge"; exit 0; }
    sleep 1; i=$((i + 1))
  done
fi
if [ -e "$PROC/vz" ] || [ -e "$CONTENEUR" ]; then echo "non conteneur"; else echo "non pas_de_binder"; fi
exit 0
