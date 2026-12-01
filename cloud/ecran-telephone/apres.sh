#!/bin/sh
# Après la construction de ws-scrcpy (dans /src) : petit script ajouté à la page de l'écran. Il prévient la page
# Mon cloud (le cadre parent, même origine : l'écran passe par Mon cloud) quand la connexion vidéo se ferme
# (téléphone redémarré, page en arrière-plan, réseau) : la page recharge alors l'écran au lieu de garder une image figée.
set -e
cat > dist/public/pocketgeist.js <<'JS'
(function () {
  var Origine = WebSocket;
  function prevenir() {
    try { if (window.parent !== window) window.parent.postMessage({ flux: 'ferme' }, window.location.origin); } catch (e) {}
  }
  function WS(url, protocoles) {
    var ws = protocoles === undefined ? new Origine(url) : new Origine(url, protocoles);
    ws.addEventListener('close', prevenir);
    ws.addEventListener('error', prevenir);
    return ws;
  }
  WS.prototype = Origine.prototype;
  WS.CONNECTING = 0; WS.OPEN = 1; WS.CLOSING = 2; WS.CLOSED = 3;
  window.WebSocket = WS;
})();
JS
grep -q '<script defer="defer" src="bundle.js">' dist/public/index.html
sed -i 's|<script defer="defer" src="bundle.js">|<script src="pocketgeist.js"></script><script defer="defer" src="bundle.js">|' dist/public/index.html
grep -q 'pocketgeist.js' dist/public/index.html
echo "script de reconnexion ajouté"
