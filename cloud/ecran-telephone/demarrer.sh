#!/bin/sh
# Relie adb au téléphone du kit (souvent en train de démarrer) : on retente toutes les 5 s, puis on lance ws-scrcpy.
# Un téléphone redémarré change d'adresse : sa liaison passe « offline », on la refait.
TELEPHONE=${TELEPHONE:-telephone:5555}
adb start-server
( while true; do
    etat="$(adb devices | awk -v t="$TELEPHONE" '$1 == t { print $2 }')"
    if [ "$etat" != "device" ]; then
      [ -n "$etat" ] && adb disconnect "$TELEPHONE" >/dev/null 2>&1
      adb connect "$TELEPHONE" >/dev/null 2>&1
    fi
    sleep 5
  done ) &
exec node index.js
