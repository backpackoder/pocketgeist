# Security

Pocketgeist lets an AI act on a phone or a PC, so security problems matter a lot. Thank you for looking.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Use GitHub's private reporting instead:
[Report a vulnerability](https://github.com/backpackoder/pocketgeist/security/advisories/new) (tab *Security* → *Report a vulnerability*).

Describe what an attacker can do, the steps to reproduce, and the version (Android: Settings → About; Windows: Settings → About). You will get an answer within a few days. Fixes are published as a new release; the apps update themselves.

## What is in scope

- The Android app (`app/`), the Windows app (`desktop/`), the Chrome extension (`desktop/src/windows_mcp/pocketgeist/extension_chrome/`).
- The shared connector for the Claude app (`connecteur-cloudflare/`, running at `pocketgeist-connector.backpackoder.workers.dev`).
- Pocketgeist for Linux, the cloud kit (`cloud/`, `distant/`, `moncloud/`).
- The release and update chain (`site/publier.sh`, signed `versions.json`).

Typical problems: an AI (or a web page or message the AI reads) getting around the user's consent or a protection (passwords, sign-in pages, Send/Pay/Delete/Publish buttons, settings, installers, file access); one user reaching another user's device through the connector; a way to make a device install an update that was not published.

## Known limits

- Protections recognise buttons and actions by their name and type; a page can still mislead an AI in ways they do not catch. The consent bubble and the pause on touch are the last line: watch what the AI does.
- The « My cloud » page of Pocketgeist for Linux (`moncloud/`) has the server's Docker socket, so it controls Docker on that machine; its code only starts, stops and restarts the kit's own containers (label `pocketgeist.cloud=1`, same project, services `navigateur`, `distant`, `telephone`, `ecran-telephone`). The screens of the cloud browser and of the virtual phone are only reachable through it, with the token. The virtual phone container (redroid) is privileged, as redroid requires. Keep the kit on a private network (your own Tailscale network) and the token secret.
- Devices linked before version 1.53.0 (Android) / 147 (Windows) are linked with a code alone, without the confirmation on the device.
