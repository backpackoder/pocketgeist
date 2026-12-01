# Pocketgeist

Pocketgeist lets an AI (Claude, ChatGPT, your own) see and drive your **Android phone** or your **Windows PC**, only with your consent: a bubble on the screen asks before the AI starts, shows what it does, and you can pause or stop it at any time. With **Pocketgeist for Linux**, it can also work in your own cloud browser and virtual phone, on your NAS or server. Free, open source, no account.

*[Français](#français) · [Español](#español)*

## Download

| | File |
|---|---|
| 📱 Android 11 or newer | [**pocketgeist.apk**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist.apk) |
| 💻 Windows 10 / 11 | [**Pocketgeist-Desktop-Setup.exe**](https://github.com/backpackoder/pocketgeist/releases/latest/download/Pocketgeist-Desktop-Setup.exe) |
| 🧩 Chrome extension (optional, PC) | [**pocketgeist-extension.zip**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist-extension.zip) |
| 🐧 Linux (NAS, server, Linux PC): your own cloud browser and virtual phone (optional) | [**pocketgeist-linux.zip**](https://github.com/backpackoder/pocketgeist/releases/latest/download/pocketgeist-linux.zip) |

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

**Linux** (NAS, server, Linux PC): Pocketgeist for Linux is your own cloud browser and virtual phone: the AI browses the web on your machine instead of your phone or PC. You need Docker, and [Tailscale](https://tailscale.com) on that machine and on your device. Unzip `pocketgeist-linux.zip`, run `sudo sh installer.sh`, then in Pocketgeist (phone or PC): *My cloud* tab → *Link my cloud*, with the address and 6-digit code it shows. The *My cloud* section (also a web page, port 8045) shows the Browser and the Phone: turn them on and off, see their screen, take control.

## Connect the Claude app

With your Claude subscription, no API key:
1. Pocketgeist: Settings → *Claude app connector* → *Show a connection code* (PC: the home card *Connect your AI*).
2. Claude app: Settings → Connectors → *Add custom connector*, address `https://pocketgeist-connector.backpackoder.workers.dev/mcp`.
3. Type the 6-digit code on the page that opens. Then ask Claude « look at my screen »: the bubble asks for your consent.

Other AIs: the built-in assistant with an API key (Anthropic, OpenAI, OpenRouter…), or your own server (`mcp/`).

## Security

- **Your consent first**: nothing happens before you accept in the bubble; touching the screen pauses the AI.
- **Send, pay, delete, publish**: an AI can be misled by instructions hidden in a page or a message (prompt injection). Buttons like *Send*, *Pay*, *Delete* or *Publish* are refused to the AI unless you allow it in the bubble (for this session) or press them yourself. Same on Android, Windows (screen and browser extension) and in your cloud browser. Passwords, sign-in pages, installers and system settings are protected the same way.
- **Files on Windows**: reading a file's content through a command waits for your ▶, unless you allow it.
- **Linking an AI with a code**: a correct code is not enough; the device that showed it asks you to confirm (*Allow* / *Decline*).
- **Signed updates**: the version list is signed (Ed25519) with a key that is never on GitHub or the website; the Windows app installs nothing without a valid signature, and Android only accepts updates signed like the installed app.
- **The connector** relays and stores no screen content, text or messages ([privacy](https://pocketgeist.pages.dev/confidentialite.html)). Its code is in `connecteur-cloudflare/`: you can run your own (free Cloudflare plan) and set its address in the app (*Advanced: my own connector*).
- Found a security problem? Please report it privately: [SECURITY.md](SECURITY.md).

## Privacy

Pocketgeist runs on your device. The connector only relays: it never stores screen content, text or messages. Details: [privacy](https://pocketgeist.pages.dev/confidentialite.html).

## Code

- The Android app (`app/`), the Claude app connector (`connecteur-cloudflare/`), Pocketgeist for Linux (`cloud/`, with `distant/` and `moncloud/`), the MCP server for your own machine (`mcp/`, `serveur/`). Developer notes (French): [README-POCKETGEIST.md](README-POCKETGEIST.md).
- The Windows app, Pocketgeist Desktop: [`desktop/`](desktop/) (based on [Windows-MCP](https://github.com/CursorTouch/Windows-MCP), MIT). Developer notes (French): [desktop/POCKETGEIST.md](desktop/POCKETGEIST.md).
- Contributions are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md), then open an issue or a pull request.

License: [GNU AGPL v3.0](LICENSE). Reused components keep their own licenses: [NOTICE.md](NOTICE.md).

---

## Français

Pocketgeist permet à une IA de piloter votre téléphone Android ou votre PC Windows, toujours avec votre accord : une bulle demande la permission et montre ce que fait l'IA. Gratuit, open source, sans compte.

- **Télécharger** : le tableau du haut (Android, Windows, Linux, extension Chrome). Pocketgeist pour Linux (NAS, serveur, PC Linux) : ton navigateur et ton téléphone virtuel dans ton propre cloud, gérés dans la section *Mon cloud* de Pocketgeist.
- **Le plus simple** : ouvrez [`llms.txt`](site/llms.txt), copiez-le et collez-le dans Claude ou ChatGPT : il vous guide pas à pas.
- **PC** : si Edge bloque le fichier : icône des téléchargements → *…* → *Conserver* → flèche à côté de *Supprimer* → *Conserver quand même*. Puis *Installer* et *Ouvrir* : l'accueil explique comment relier votre IA.
- **Android** : si Android répond *Paramètre restreint* en activant l'accessibilité : fiche de l'appli → menu ⋮ → *Autoriser les paramètres restreints*.

## Español

Pocketgeist deja que una IA controle tu teléfono Android o tu PC Windows, siempre con tu permiso: una burbuja pide permiso y muestra lo que hace la IA. Gratis, de código abierto, sin cuenta.

- **Descargar**: la tabla de arriba (Android, Windows, Linux, extensión de Chrome). Pocketgeist para Linux (NAS, servidor, PC con Linux): tu navegador y tu teléfono virtual en tu propia nube, gestionados en la sección *Mi nube* de Pocketgeist.
- **Lo más fácil**: abre [`llms.txt`](site/llms.txt), cópialo y pégalo en Claude o ChatGPT: te guía paso a paso.
- **PC**: si Edge bloquea el archivo: icono de descargas → *…* → *Conservar* → flecha junto a *Eliminar* → *Conservar de todos modos*. Luego *Instalar* y *Abrir*.
- **Android**: si Android dice *Ajuste restringido* al activar la accesibilidad: información de la app → menú ⋮ → *Permitir ajustes restringidos*.
