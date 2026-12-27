#!/bin/bash
# Pocketgeist : publie une version sur GitHub (https://github.com/backpackoder/pocketgeist/releases) et la liste des
# versions lue par les applis installées (https://pocketgeist.pages.dev/versions.json, Cloudflare Pages).
#   site/publier.sh [--android <fichier.apk>] [--pc <Installer….exe> <version, ex. 0.8.8+pocketgeist.146>] [--essai]
# Ce qui n'est pas donné reprend le fichier de la dernière publication (copie de travail : ~/workspace/pocketgeist-site).
# Chaque publication est une « release » GitHub avec les quatre fichiers aux noms fixes (pocketgeist.apk,
# Pocketgeist-Desktop-Setup.exe, pocketgeist-extension.zip, pocketgeist-linux.zip) et versions.json : le lien
# …/releases/latest/download/<nom> donne toujours la dernière. versions.json est recalculé (taille, empreinte SHA-256,
# adresse GitHub de la release) ; les appareils le lisent toutes les 6 heures et s'installent la nouvelle version hors
# séance. pages.dev ne garde que versions.json, llms.txt, la page de confidentialité et un renvoi vers GitHub.
# versions.json est signé (versions.json.sig, Ed25519, clé ~/.config/pocketgeist/maj-signature.pem, jamais publiée) :
# Pocketgeist Desktop refuse une liste sans signature valide. --essai prépare tout sans rien publier.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
TRAVAIL="$HOME/workspace/pocketgeist-site"
DEPOT="backpackoder/pocketgeist"
ANDROID="" ; PC="" ; PC_VERSION="" ; ESSAI=0
while [ $# -gt 0 ]; do
  case "$1" in
    --android) ANDROID="$2"; shift 2 ;;
    --pc) PC="$2"; PC_VERSION="$3"; shift 3 ;;
    --essai) ESSAI=1; shift ;;
    *) echo "argument inconnu : $1"; exit 2 ;;
  esac
done
FICHIERS="$TRAVAIL/fichiers"   # les fichiers de la release (hors du site)
SITE="$TRAVAIL/site"           # ce qui va sur pages.dev
mkdir -p "$FICHIERS" "$SITE"
cp "$ICI/index.html" "$ICI/confidentialite.html" "$ICI/llms.txt" "$ICI/icone.png" "$ICI/_headers" "$SITE/"
# l'extension du navigateur (facultative, PC) : refaite à chaque publication depuis desktop/
EXT="$ICI/../desktop/src/windows_mcp/pocketgeist/extension_chrome"
python3 -c "import sys,zipfile,os; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(sys.argv[2],n),n) for n in ('manifest.json','fond.js','icone-128.png')]" "$FICHIERS/pocketgeist-extension.zip" "$EXT"
# Pocketgeist pour Linux (le kit cloud/) : compose, scripts, notice, les programmes Pocketgeist Distant et Mon cloud
# (sources Python), l'écran du téléphone
T="$(mktemp -d)"
sh "$ICI/../cloud/assembler-kit.sh" "$T/pocketgeist-linux"
python3 -c "import sys,zipfile,os; r=sys.argv[2]; z=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED)
for b,_,fs in os.walk(r):
  for n in sorted(fs):
    p=os.path.join(b,n); i=zipfile.ZipInfo(os.path.relpath(p,os.path.dirname(r))); i.external_attr=(0o755 if n.endswith('.sh') else 0o644)<<16; i.compress_type=zipfile.ZIP_DEFLATED; z.writestr(i,open(p,'rb').read())" "$FICHIERS/pocketgeist-linux.zip" "$T/pocketgeist-linux"
rm -rf "$T"
ETIQUETTE="$(python3 - "$TRAVAIL" "$FICHIERS" "$ANDROID" "$PC" "$PC_VERSION" "$DEPOT" <<'PY'
import glob, hashlib, json, os, re, shutil, subprocess, sys
travail, fichiers, apk, exe, pc_version, depot = sys.argv[1:7]
f = os.path.join(travail, "versions.json")
v = json.load(open(f)) if os.path.exists(f) else {}
def empreinte(p):
    h = hashlib.sha256()
    with open(p, "rb") as e:
        for b in iter(lambda: e.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
if apk:
    # numéro et nom lus dans l'APK lui-même (aapt du SDK), jamais devinés
    aapt = sorted(glob.glob(os.path.expanduser("~/android-sdk/build-tools/*/aapt")) + glob.glob("/opt/android-sdk/build-tools/*/aapt"))
    if not aapt: sys.exit("aapt introuvable")
    sortie = subprocess.run([aapt[-1], "dump", "badging", apk], capture_output=True, text=True).stdout
    m = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", sortie)
    if not m or m.group(1) != "com.backpackoder.pocketgeist": sys.exit("APK inattendu")
    shutil.copy(apk, os.path.join(fichiers, "pocketgeist.apk"))
    v["android"] = {"code": int(m.group(2)), "nom": m.group(3)}
if exe:
    if not re.search(r"pocketgeist\.(\d+)$", pc_version): sys.exit("version PC attendue : 0.8.8+pocketgeist.N")
    shutil.copy(exe, os.path.join(fichiers, "Pocketgeist-Desktop-Setup.exe"))
    v["pc"] = {"version": pc_version}
for nom in ("pocketgeist.apk", "Pocketgeist-Desktop-Setup.exe"):
    if not os.path.exists(os.path.join(fichiers, nom)): sys.exit(f"{nom} manquant : donne-le une première fois")
etiquette = "v%s-pc%s" % (v["android"]["nom"], re.search(r"(\d+)$", v["pc"]["version"]).group(1))
base = f"https://github.com/{depot}/releases/download/{etiquette}/"
for cle, nom in (("android", "pocketgeist.apk"), ("pc", "Pocketgeist-Desktop-Setup.exe")):
    p = os.path.join(fichiers, nom)
    v[cle].update(adresse=base + nom, sha256=empreinte(p), taille=os.path.getsize(p))
json.dump(v, open(f, "w"), indent=1)
shutil.copy(f, os.path.join(fichiers, "versions.json"))
print(json.dumps(v, indent=1), file=sys.stderr)
print(etiquette)
PY
)"
echo "release : $ETIQUETTE"
# aucune trace personnelle, ni dans l'historique ni dans les fichiers
python3 -I "$ICI/controle-anonymat.py" git "$ICI/.."
python3 -I "$ICI/controle-anonymat.py" fichiers "$FICHIERS"/pocketgeist.apk "$FICHIERS"/Pocketgeist-Desktop-Setup.exe "$FICHIERS"/pocketgeist-extension.zip "$FICHIERS"/pocketgeist-linux.zip "$SITE"/*
[ "$ESSAI" = 1 ] && { echo "essai : rien de publié ($TRAVAIL)"; exit 0; }
# ce qui est publié vient exactement du commit publié : aucun changement local non enregistré (licence AGPL : le code
# source correspond aux fichiers ; 01/12/2026)
[ -z "$(git -C "$ICI/.." status --porcelain)" ] || { echo "ARRÊT : changements pas enregistrés dans le dépôt (git commit d'abord)"; exit 1; }
GH="$(command -v gh || echo "$HOME/.local/bin/gh")"
# la release est accrochée au commit d'où viennent ces fichiers (celui de cette copie, déjà envoyé sur GitHub), jamais à
# « main » de GitHub, qui peut contenir des changements pas encore vérifiés
CIBLE="$(git -C "$ICI/.." rev-parse HEAD)"
"$GH" api "repos/$DEPOT/commits/$CIBLE" --jq .sha >/dev/null 2>&1 || { echo "ARRÊT : $CIBLE pas encore envoyé sur GitHub (git push d'abord)"; exit 1; }
NOTES="Pocketgeist Android $(python3 -c "import json;print(json.load(open('$TRAVAIL/versions.json'))['android']['nom'])") · Pocketgeist Desktop $(python3 -c "import json;print(json.load(open('$TRAVAIL/versions.json'))['pc']['version'].rsplit('.',1)[1])")

Download and install: https://github.com/$DEPOT#download"
if "$GH" release view "$ETIQUETTE" -R "$DEPOT" >/dev/null 2>&1; then
  "$GH" release upload "$ETIQUETTE" -R "$DEPOT" --clobber "$FICHIERS"/pocketgeist.apk "$FICHIERS"/Pocketgeist-Desktop-Setup.exe "$FICHIERS"/pocketgeist-extension.zip "$FICHIERS"/pocketgeist-linux.zip "$FICHIERS"/versions.json
else
  # en brouillon d'abord : la release ne devient visible (et « la dernière ») qu'une fois ses fichiers vérifiés
  "$GH" release create "$ETIQUETTE" -R "$DEPOT" --target "$CIBLE" --draft --title "Pocketgeist $ETIQUETTE" --notes "$NOTES" \
    "$FICHIERS"/pocketgeist.apk "$FICHIERS"/Pocketgeist-Desktop-Setup.exe "$FICHIERS"/pocketgeist-extension.zip "$FICHIERS"/pocketgeist-linux.zip "$FICHIERS"/versions.json
fi
# vérifier que les fichiers publiés sont bien ceux de versions.json avant de les montrer et de l'annoncer aux appareils
VERIF="$(mktemp -d)"
"$GH" release download "$ETIQUETTE" -R "$DEPOT" -D "$VERIF" -p pocketgeist.apk -p Pocketgeist-Desktop-Setup.exe
python3 - "$TRAVAIL/versions.json" "$VERIF" <<'PY'
import hashlib, json, os, sys
v = json.load(open(sys.argv[1]))
for cle, nom in (("android", "pocketgeist.apk"), ("pc", "Pocketgeist-Desktop-Setup.exe")):
    d = open(os.path.join(sys.argv[2], nom), "rb").read()
    if len(d) != v[cle]["taille"] or hashlib.sha256(d).hexdigest() != v[cle]["sha256"]: sys.exit(f"{cle} : fichier publié différent")
    print(cle, "vérifié", len(d), "octets")
PY
rm -rf "$VERIF"
"$GH" release edit "$ETIQUETTE" -R "$DEPOT" --draft=false --latest >/dev/null
cp "$TRAVAIL/versions.json" "$SITE/versions.json"
# signature de la liste (Ed25519, clé de publication gardée seulement ici) : sans elle, Pocketgeist Desktop n'installe rien
CLE="$HOME/.config/pocketgeist/maj-signature.pem"
openssl pkeyutl -sign -inkey "$CLE" -rawin -in "$SITE/versions.json" | base64 -w0 > "$SITE/versions.json.sig"
openssl pkey -in "$CLE" -pubout -out /tmp/pg-maj-pub.pem
openssl pkeyutl -verify -pubin -inkey /tmp/pg-maj-pub.pem -rawin -in "$SITE/versions.json" -sigfile <(base64 -d "$SITE/versions.json.sig") >/dev/null || { echo "signature ratée"; exit 1; }
export CLOUDFLARE_API_TOKEN="$(tr -d ' \n' < ~/.config/cloudflare/token)"
cd "$ICI/../connecteur-cloudflare"  # wrangler y est déjà installé
npx --yes wrangler@3.114.17 pages deploy "$SITE" --project-name pocketgeist --branch main --commit-dirty=true  # version figée
