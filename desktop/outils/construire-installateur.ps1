# Pocketgeist Desktop : fabrique « Installer Pocketgeist Desktop.exe » (à lancer sur un PC Windows avec uv).
#   powershell -ExecutionPolicy Bypass -File outils\construire-installateur.ps1 [-Sortie <dossier>]
# Contenu de l'.exe : le paquet (.whl, fabriqué ici), contraintes.txt (versions exactes des dépendances, tirées de uv.lock),
# l'icône (uv est téléchargé à l'installation) ; outils\installateur.py fait le reste chez la personne (Python,
# programme, tâche de démarrage, menu Démarrer, désinstallation).
param([string]$Sortie = "$PSScriptRoot\..\dist-installateur")
$ErrorActionPreference = "Continue"
$Depot = Resolve-Path "$PSScriptRoot\.."
$Uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
# sinon le uv livré avec Pocketgeist Desktop (déjà installé sur ce PC)
if (-not $Uv -and (Test-Path "$env:LOCALAPPDATA\Pocketgeist\uv.exe")) { $Uv = "$env:LOCALAPPDATA\Pocketgeist\uv.exe" }
$Py = Get-ChildItem "$env:APPDATA\uv\python" -Directory -Filter "cpython-3.14*" | Where-Object { Test-Path "$($_.FullName)\python.exe" } |
    Select-Object -Last 1 | ForEach-Object { "$($_.FullName)\python.exe" }
$Travail = Join-Path $env:TEMP "pocketgeist-installateur"
Remove-Item -Recurse -Force $Travail -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path "$Travail\contenu", $Sortie | Out-Null
& $Uv build --wheel --out-dir "$Travail\contenu" $Depot 2>&1 | ForEach-Object { "$_" } | Select-Object -Last 1
# Dépendances figées (relecture de sécurité, lot 2, 01/12/2026) : chez la personne, uv installe exactement les versions de
# uv.lock, pas les dernières de PyPI. --locked : arrêt si uv.lock ne correspond plus à pyproject.toml (lancer « uv lock »).
# --no-header : l'en-tête écrirait le nom du compte Windows dans l'installateur (27/12/2026)
& $Uv export --project $Depot --locked --no-dev --format requirements-txt --no-emit-project --no-header --quiet `
    -o "$Travail\contenu\contraintes.txt" 2>&1 | ForEach-Object { "$_" }
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$Travail\contenu\contraintes.txt")) {
    "ARRÊT : uv.lock n'est pas à jour (uv lock), contraintes.txt pas fabriqué"; exit 1
}
& $Uv run --python $Py --with pillow python -c @"
import base64, io, re
from PIL import Image
src = open(r'$Depot\src\windows_mcp\pocketgeist\icone.py', encoding='utf-8').read()
png = base64.b64decode(re.search(r'APPLI_PNG = \"([^\"]+)\"', src).group(1))
im = Image.open(io.BytesIO(png)).convert('RGBA')
im.save(r'$Travail\contenu\icone.png')
im.resize((96, 96), Image.LANCZOS).save(r'$Travail\contenu\icone-96.png')
im.save(r'$Travail\pocketgeist.ico', format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
"@
$Donnees = Get-ChildItem "$Travail\contenu" | ForEach-Object { "--add-data"; "$($_.FullName);." }
& $Uv tool run --python $Py --from pyinstaller pyinstaller --noconfirm --onefile --windowed `
    --name "Installer Pocketgeist Desktop" --icon "$Travail\pocketgeist.ico" `
    --distpath $Sortie --workpath "$Travail\build" --specpath $Travail @Donnees "$Depot\outils\installateur.py" 2>&1 |
    ForEach-Object { "$_" } | Select-Object -Last 2
Get-ChildItem $Sortie -Filter *.exe | ForEach-Object { "$($_.Name) : $([math]::Round($_.Length / 1MB, 1)) Mo" }
