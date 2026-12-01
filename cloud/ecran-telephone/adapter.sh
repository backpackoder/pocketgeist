#!/bin/sh
# Adaptations de ws-scrcpy pour la page Mon cloud de Pocketgeist (lancé pendant la construction de l'image, dans /src).
# La construction s'arrête si un passage attendu du code de ws-scrcpy a changé (mise à jour à revoir).
# 1. Vidéo nette : la taille demandée suit les vrais pixels de l'écran (densité, au plus ×2), pas les pixels CSS.
# 2. Réactivité : Android n'a ici qu'un encodeur logiciel ; 30 images/s au lieu de 60, débit 4 Mbit/s,
#    et le lecteur WebCodecs (choisi par la page) reçoit les mêmes réglages au lieu de 24 images/s en 480 px.
# 3. Touches et texte envoyés par la page (postMessage, seulement depuis la même origine : la page Mon cloud qui contient ce cadre)
#    directement dans le flux de ws-scrcpy : instantané, et le texte garde ses accents.
# 4. Barre de boutons de ws-scrcpy cachée : la page a ses propres boutons.
set -e
python3 - <<'EOF'
import re
def changer(chemin, avant, apres, fois=1):
    s = open(chemin, encoding='utf-8').read()
    if s.count(avant) != fois:
        raise SystemExit(f'adapter.sh : passage introuvable dans {chemin} : {avant[:60]!r}')
    open(chemin, 'w', encoding='utf-8').write(s.replace(avant, apres))

S = 'src/app/googDevice/client/StreamClientScrcpy.ts'
changer(S, 'const width = (body.clientWidth - this.controlButtons.clientWidth) & ~15;',
        'const ratio = Math.min(window.devicePixelRatio || 1, 2);\n'
        '        const width = Math.round((body.clientWidth - this.controlButtons.clientWidth) * ratio) & ~15;')
changer(S, 'const height = body.clientHeight & ~15;', 'const height = Math.round(body.clientHeight * ratio) & ~15;')

for P in ('src/app/player/MsePlayer.ts', 'src/app/player/WebCodecsPlayer.ts'):
    s = open(P, encoding='utf-8').read()
    bloc = re.search(r'preferredVideoSettings: VideoSettings = new VideoSettings\(\{.*?\}\);', s, re.S)
    if not bloc:
        raise SystemExit(f'adapter.sh : réglages vidéo introuvables dans {P}')
    nouveau = re.sub(r'bitrate: \d+', 'bitrate: 4000000', bloc.group(0))
    nouveau = re.sub(r'maxFps: \d+', 'maxFps: 30', nouveau)
    nouveau = re.sub(r'iFrameInterval: \d+', 'iFrameInterval: 5', nouveau)
    nouveau = re.sub(r'bounds: new Size\(\d+, \d+\)', 'bounds: new Size(1080, 1080)', nouveau)
    open(P, 'w', encoding='utf-8').write(s.replace(bloc.group(0), nouveau))

G = 'src/app/googDevice/toolbox/GoogToolBox.ts'
changer(G, "import { KeyCodeControlMessage } from '../../controlMessage/KeyCodeControlMessage';",
        "import { KeyCodeControlMessage } from '../../controlMessage/KeyCodeControlMessage';\n"
        "import { TextControlMessage } from '../../controlMessage/TextControlMessage';")
changer(G, '        const list = BUTTONS.slice();',
        '''        const list = BUTTONS.slice();
        // Page Mon cloud : touches et texte envoyés par la page qui contient ce cadre
        window.addEventListener('message', (e: MessageEvent) => {
            if (e.origin !== window.location.origin || !e.data) {
                return;
            }
            if (typeof e.data.touche === 'number') {
                client.sendMessage(new KeyCodeControlMessage(KeyEvent.ACTION_DOWN, e.data.touche, 0, 0));
                client.sendMessage(new KeyCodeControlMessage(KeyEvent.ACTION_UP, e.data.touche, 0, 0));
            } else if (typeof e.data.texte === 'string' && e.data.texte) {
                client.sendMessage(new TextControlMessage(e.data.texte.slice(0, 300)));
            }
        });''')

with open('src/style/app.css', 'a', encoding='utf-8') as f:
    f.write('\n/* Page Mon cloud : barre cachée, vidéo à la taille du cadre */\n'
            '.control-buttons-list { display: none !important; }\n'
            'body { background: #000 !important; }\n'
            '.video video, .video canvas { width: 100% !important; height: auto !important; max-height: 100vh; object-fit: contain; }\n')
print('adaptations appliquées')
EOF
