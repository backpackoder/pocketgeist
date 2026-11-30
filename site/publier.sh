#!/bin/bash
# Pocketgeist : publie la page de téléchargement et les mises à jour sur https://pocketgeist.pages.dev (Cloudflare Pages).
#   site/publier.sh [--android <fichier.apk>] [--pc <Installer….exe> <version, ex. 0.8.8+pocketgeist.137>] [--essai]
# Ce qui n'est pas donné reste tel qu'il est publié (copie de travail : ~/workspace/pocketgeist-site). versions.json est
# recalculé (taille, empreinte SHA-256) ; les appareils l'interrogent toutes les 6 heures et s'installent la nouvelle
# version hors séance. --essai prépare le dossier sans publier.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
TRAVAIL="$HOME/workspace/pocketgeist-site"
ANDROID="" ; PC="" ; PC_VERSION="" ; ESSAI=0
while [ $# -gt 0 ]; do
  case "$1" in
    --android) ANDROID="$2"; shift 2 ;;
    --pc) PC="$2"; PC_VERSION="$3"; shift 3 ;;
    --essai) ESSAI=1; shift ;;
    *) echo "argument inconnu : $1"; exit 2 ;;
  esac
done
mkdir -p "$TRAVAIL"
cp "$ICI/index.html" "$ICI/confidentialite.html" "$ICI/llms.txt" "$ICI/icone.png" "$ICI/_headers" "$TRAVAIL/"
# l'extension du navigateur (facultative, PC) : zip refait à chaque publication depuis le dépôt de Pocketgeist Desktop
EXT="$HOME/projects/pocketgeist-pc/src/windows_mcp/pocketgeist/extension_chrome"
# le kit du navigateur cloud : compose, script, notice, et le programme Pocketgeist Distant compilé (Python 3.12, sans source)
KIT="$ICI/../cloud"
if [ -d "$KIT" ]; then
  T="$(mktemp -d)"; mkdir -p "$T/pocketgeist-cloud/distant"
  cp "$KIT/docker-compose.yaml" "$KIT/installer.sh" "$KIT/LISEZMOI.txt" "$T/pocketgeist-cloud/"
  cp "$KIT/distant/Dockerfile" "$T/pocketgeist-cloud/distant/"
  ssh nas "sudo docker run --rm -i python:3.12-slim python -c 'import sys,importlib.util,marshal; s=sys.stdin.read(); c=compile(s,\"serveur.py\",\"exec\"); sys.stdout.buffer.write(importlib.util.MAGIC_NUMBER+(0).to_bytes(4,\"little\")+bytes(8)+marshal.dumps(c))'" < "$ICI/../distant/serveur.py" > "$T/pocketgeist-cloud/distant/serveur.pyc"
  [ -s "$T/pocketgeist-cloud/distant/serveur.pyc" ] || { echo "compilation du kit ratée"; exit 1; }
  rm -f "$TRAVAIL"/pocketgeist-cloud*.zip
  python3 -c "import sys,zipfile,os; r=sys.argv[2]; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED)
for b,_,fs in os.walk(r):
  for n in fs:
    p=os.path.join(b,n); i=zipfile.ZipInfo(os.path.relpath(p,os.path.dirname(r))); i.external_attr=(0o755 if n.endswith('.sh') else 0o644)<<16; i.compress_type=zipfile.ZIP_DEFLATED; z.writestr(i,open(p,'rb').read())" "$TRAVAIL/pocketgeist-cloud.zip" "$T/pocketgeist-cloud"
  rm -rf "$T"
fi
if [ -d "$EXT" ]; then rm -f "$TRAVAIL"/pocketgeist-extension*.zip; python3 -c "import sys,zipfile,os; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(sys.argv[2],n),n) for n in ('manifest.json','fond.js','icone-128.png')]" "$TRAVAIL/pocketgeist-extension.zip" "$EXT"; fi
python3 - "$TRAVAIL" "$ANDROID" "$PC" "$PC_VERSION" <<'PY'
import hashlib, json, os, re, shutil, subprocess, sys, zipfile
travail, apk, exe, pc_version = sys.argv[1:5]
f = os.path.join(travail, "versions.json")
v = json.load(open(f)) if os.path.exists(f) else {}
def empreinte(p):
    h = hashlib.sha256()
    with open(p, "rb") as e:
        for b in iter(lambda: e.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
if apk:
    # numéro et nom lus dans l'APK lui-même (aapt du SDK), jamais devinés
    aapt = sorted(__import__("glob").glob(os.path.expanduser("~/android-sdk/build-tools/*/aapt")) +
                  __import__("glob").glob("/opt/android-sdk/build-tools/*/aapt"))
    if not aapt: sys.exit("aapt introuvable")
    sortie = subprocess.run([aapt[-1], "dump", "badging", apk], capture_output=True, text=True).stdout
    m = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", sortie)
    if not m or m.group(1) != "com.backpackoder.pocketgeist": sys.exit("APK inattendu")
    nom = f"pocketgeist-{m.group(3)}.apk"
    for x in os.listdir(travail):
        if x.endswith(".apk"): os.remove(os.path.join(travail, x))
    shutil.copy(apk, os.path.join(travail, nom))
    v["android"] = {"code": int(m.group(2)), "nom": m.group(3), "adresse": nom, "sha256": empreinte(apk), "taille": os.path.getsize(apk)}
if exe:
    n = re.search(r"pocketgeist\.(\d+)$", pc_version)
    if not n: sys.exit("version PC attendue : 0.8.8+pocketgeist.N")
    if os.path.getsize(exe) > 25 * 1024 * 1024: sys.exit("installateur trop gros pour la page (25 Mo au plus)")
    nom = f"Installer-Pocketgeist-Desktop-{n.group(1)}.exe"
    for x in os.listdir(travail):
        if x.endswith(".exe"): os.remove(os.path.join(travail, x))
    shutil.copy(exe, os.path.join(travail, nom))
    v["pc"] = {"version": pc_version, "adresse": nom, "sha256": empreinte(exe), "taille": os.path.getsize(exe)}
json.dump(v, open(f, "w"), indent=1)
print(json.dumps(v, indent=1))
PY
[ "$ESSAI" = 1 ] && { echo "essai : rien de publié ($TRAVAIL)"; exit 0; }
export CLOUDFLARE_API_TOKEN="$(tr -d ' \n' < ~/.config/cloudflare/token)"
cd "$ICI/../connecteur-cloudflare"  # wrangler y est déjà installé
npx wrangler@3 pages project list 2>/dev/null | grep -q "│ pocketgeist " || npx wrangler@3 pages project create pocketgeist --production-branch main
npx wrangler@3 pages deploy "$TRAVAIL" --project-name pocketgeist --branch main --commit-dirty=true
