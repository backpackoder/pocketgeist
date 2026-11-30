# Pocketgeist

Pocketgeist lets an AI (Claude, ChatGPT, your own) see and drive your **Android phone** or your **Windows PC**, only with your consent: a bubble on the screen asks before the AI starts, shows what it does, and you can pause or stop it at any time. Free, open source, no account.

*[Français](#français) · [Español](#español)*

## Download

| | File |
|---|---|
| 📱 Android 11 or newer | [**pocketgeist.apk**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist.apk) |
| 💻 Windows 10 / 11 | [**Pocketgeist-Desktop-Setup.exe**](https://github.com/backpackoder/pocketgeist/releases/latest/download/Pocketgeist-Desktop-Setup.exe) |
| 🧩 Chrome extension (optional, PC) | [**pocketgeist-extension.zip**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist-extension.zip) |
| ☁ Your own cloud browser (optional) | [**pocketgeist-cloud.zip**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist-cloud.zip) |

All versions: [Releases](https://github.com/backpackoder/pocketgeist/releases). Once installed, the apps update themselves, never during a session.

**Easiest: let your AI guide you.** Open [`llms.txt`](site/llms.txt), copy it and paste it to Claude or ChatGPT: it walks you through every step.

## Install

**Android**
1. Open the downloaded APK. If Android asks, allow installs from this source; if Play Protect warns, choose *Install anyway*.
2. Open Pocketgeist and follow *Getting started*. If Android answers *Restricted setting* when you turn on accessibility: app info (Settings → Apps → Pocketgeist) → menu ⋮ → *Allow restricted settings*, then turn accessibility on again.

**Windows**
1. If Edge blocks the download (*is not commonly downloaded*): downloads icon → *…* → *Keep* → arrow next to *Delete* → *Keep anyway*.
2. If Windows shows *Windows protected your PC*: *More info* → *Run anyway* (the installer is not signed).
3. *Install* (about 3 minutes), then *Open*: the home screen shows how to connect your AI.

**Chrome extension** (the AI reads and fills web pages directly, faster): in Pocketgeist Desktop, Settings → Browser extension, then `chrome://extensions` → *Developer mode* → *Load unpacked* → the folder it opens.

**Your own cloud browser** (the AI browses the web on your server instead of your device): a Linux server with Docker, [Tailscale](https://tailscale.com) on the server and on your device; unzip the kit, run `sh installer.sh`, then in Pocketgeist: Settings → Advanced → *My cloud browser*.

## Connect the Claude app

With your Claude subscription, no API key:
1. Pocketgeist: Settings → *Claude app connector* → *Show a connection code* (PC: the home card *Connect your AI*).
2. Claude app: Settings → Connectors → *Add custom connector*, address `https://pocketgeist-connector.backpackoder.workers.dev/mcp`.
3. Type the 6-digit code on the page that opens. Then ask Claude « look at my screen »: the bubble asks for your consent.

Other AIs: the built-in assistant with an API key (Anthropic, OpenAI, OpenRouter…), or your own server (`mcp/`).

## Privacy

Pocketgeist runs on your device. The connector only relays: it never stores screen content, text or messages. Details: [privacy](https://pocketgeist.pages.dev/confidentialite.html).

## Code

- The Android app (`app/`), the Claude app connector (`connecteur-cloudflare/`), the cloud browser (`distant/`, kit in `cloud/`), the MCP server for your own machine (`mcp/`, `serveur/`). Developer notes (French): [README-POCKETGEIST.md](README-POCKETGEIST.md).
- The Windows app, Pocketgeist Desktop: [`desktop/`](desktop/) (based on [Windows-MCP](https://github.com/CursorTouch/Windows-MCP), MIT). Developer notes (French): [desktop/POCKETGEIST.md](desktop/POCKETGEIST.md).
- Contributions are welcome: open an issue or a pull request.

License: [GNU AGPL v3.0](LICENSE). Reused components keep their own licenses: [NOTICE.md](NOTICE.md).

---

## Français

Pocketgeist permet à une IA de piloter votre téléphone Android ou votre PC Windows, toujours avec votre accord : une bulle demande la permission et montre ce que fait l'IA. Gratuit, open source, sans compte.

- **Télécharger** : le tableau du haut (Android, Windows, extension Chrome, kit cloud).
- **Le plus simple** : ouvrez [`llms.txt`](site/llms.txt), copiez-le et collez-le dans Claude ou ChatGPT : il vous guide pas à pas.
- **PC** : si Edge bloque le fichier : icône des téléchargements → *…* → *Conserver* → flèche à côté de *Supprimer* → *Conserver quand même*. Puis *Installer* et *Ouvrir* : l'accueil explique comment relier votre IA.
- **Android** : si Android répond *Paramètre restreint* en activant l'accessibilité : fiche de l'appli → menu ⋮ → *Autoriser les paramètres restreints*.

## Español

Pocketgeist deja que una IA controle tu teléfono Android o tu PC Windows, siempre con tu permiso: una burbuja pide permiso y muestra lo que hace la IA. Gratis, de código abierto, sin cuenta.

- **Descargar**: la tabla de arriba (Android, Windows, extensión de Chrome, kit de nube).
- **Lo más fácil**: abre [`llms.txt`](site/llms.txt), cópialo y pégalo en Claude o ChatGPT: te guía paso a paso.
- **PC**: si Edge bloquea el archivo: icono de descargas → *…* → *Conservar* → flecha junto a *Eliminar* → *Conservar de todos modos*. Luego *Instalar* y *Abrir*.
- **Android**: si Android dice *Ajuste restringido* al activar la accesibilidad: información de la app → menú ⋮ → *Permitir ajustes restringidos*.
