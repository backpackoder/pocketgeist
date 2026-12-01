# Contributing

Thanks for helping! Pocketgeist lets an AI act on someone's phone or PC: every change is reviewed with that in mind.

- **Talk first** for anything big: open an issue describing what you want to change and why.
- **One pull request = one topic.** Keep it small; explain what it changes and how you tested it.
- **Security**: never weaken the consent bubble, the pause on touch or a protection (passwords, sign-in pages, Send/Pay/Delete/Publish buttons, settings, installers, files) without discussing it first. A new action, tool or route must be added to the policy table that classifies it (unknown actions are refused). Report vulnerabilities privately: [SECURITY.md](SECURITY.md).
- **Tests**: `node --test connecteur-cloudflare/test/`; in `desktop/`: `python3 -m unittest discover -s tests/pocketgeist -t .`; `python3 -m unittest discover -s moncloud/tests`; Android: `./gradlew assembleRelease` (runs the unit tests). GitHub runs these on every pull request.
- **Texts**: every user-facing string exists in English, French and Spanish (Android: `app/src/main/res/values*/pg_textes.xml`; Windows: the `T(fr, en, es)` / `texte(fr, en, es)` helpers). Code comments are in French.
- **No personal data** (names, addresses, devices, hostnames) in code, tests or commits.
- **License**: by contributing you agree that your contribution is published under the [GNU AGPL v3.0](LICENSE), like the rest of the project.
