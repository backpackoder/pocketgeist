#!/usr/bin/env python3
"""Pocketgeist Desktop : confier « fais ça sur le PC » à une IA rapide et peu coûteuse (Claude Code, Sonnet par défaut).

Une conversation (souvent avec un modèle plus cher) délègue le pilotage du PC à Claude Code lancé pour cette seule
tâche : seulement les outils de Pocketgeist Desktop, sans tes instructions CLAUDE.md, ta mémoire ni tes autres outils
(quelques milliers de tokens par étape au lieu de plus de 100 000). Lecture de l'écran en texte d'abord.

  pc_faire.py "Ouvre le Bloc-notes et écris bonjour"            -> réponse, puis « SESSION: <id> » et « STATUT: … »
  pc_faire.py --session <id> "Oui, enregistre-le sur le bureau" -> suite de la même conversation (réponse à sa question)
  pc_faire.py --modele opus "…"                                 -> autre modèle si Sonnet ne suffit pas

Options : --mcp <adresse du serveur Pocketgeist Desktop> (par défaut http://127.0.0.1:8000/mcp, ou $POCKETGEIST_PC_MCP),
--limite <minutes> (10), --journal <fichier .md> (une ligne par appel : durée, tokens, coût), --claude <commande>.
Sortie : code 0 si STATUT OK ou QUESTION, 1 sinon. Sans dépendance (Python 3.9+).
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

CONSIGNE = (
    "You control a Windows PC through the Pocketgeist Desktop tools (mcp__pc__*). Request:\n\n{but}\n\n"
    "Be quick and frugal: read the screen with Snapshot (use_vision=false) and only take a Screenshot when the text is "
    "not enough; act on elements by label; check the screen again after anything uncertain. Fill the `annonce` "
    "parameter of each tool with one short sentence, in the language of the request, saying what you do and why (the "
    "user sees it under the Pocketgeist bubble). The first tool waits until the user allows you in the bubble; "
    "PAUSE = still waiting (the user's answer or their ▶ after they clicked or typed): use Wait (20 s), then call the "
    "same tool again, up to 10 times, then stop and say so; REFUSED = the user declined, stop; STOPPED = the user pressed Stop, stop; "
    "APPLI_PROTEGEE, REGLAGES_PROTEGES, INSTALLATION_PROTEGEE, MOT_DE_PASSE, CONNEXION_PROTEGEE, CONSOLE_PROTEGEE = "
    "protected: propose to switch it on with Autoriser when it is the best way, otherwise use AToi. For each task pick the most efficient way (fastest and "
    "most reliable for this task, no fixed order): a command, a direct address, the Page tool for web pages, the app's bulk "
    "feature, direct actions, or the mouse when it is the only way (an « I am not a robot » box, drag and drop). A long task that runs by itself: start it, check it once, then "
    "finish with STATUT: OK saying what is still running (do not wait for it). Do not buy anything, send messages or payments, delete anything or change security settings unless the "
    "request says so; never type a password. If you are stuck, try another way; if nothing works, stop. If you need a "
    "decision only the user can make, ask briefly instead of guessing. When finished call EndSession, answer in one "
    "or two sentences in the language of the request, and end with a last line that is exactly STATUT: OK, "
    "STATUT: QUESTION (waiting for an answer) or STATUT: ECHEC."
)
SUITE = "The user answers (same rules, same PC):\n\n{but}\n\nRead the screen again before acting. End with the STATUT line."


def preparer(dossier, adresse_mcp):
    mcp = {"mcpServers": {"pc": {"type": "http", "url": adresse_mcp}}}
    # le jeton de ce client sur le serveur MCP du PC (créé sur le PC par « pocketgeist-pc --jeton <nom> »), jamais affiché
    fichier_jeton = os.path.expanduser(os.environ.get("POCKETGEIST_PC_JETON", "~/.config/pilotage-pc/mcp-jeton"))
    if os.path.exists(fichier_jeton):
        with open(fichier_jeton) as f:
            mcp["mcpServers"]["pc"]["headers"] = {"Authorization": "Bearer " + f.read().strip()}
    reglages = {
        "claudeMdExcludes": [os.path.expanduser("~/.claude/CLAUDE.md"), "**/CLAUDE.md", "**/CLAUDE.local.md"],
        "autoMemoryEnabled": False,
        "disableClaudeAiConnectors": True,
    }
    os.makedirs(os.path.join(dossier, "travail"), exist_ok=True)
    chemins = os.path.join(dossier, "mcp.json"), os.path.join(dossier, "reglages.json")
    for chemin, contenu in zip(chemins, (mcp, reglages)):
        with open(chemin, "w") as f:
            json.dump(contenu, f, indent=2)
    return chemins


def noter(journal, but, duree, res, modele):
    if not journal:
        return
    u = (res or {}).get("usage", {}) or {}
    ligne = "| {} | Pocketgeist Desktop : {} | {} | {} min | {} / {} / {} | {} | {} |\n".format(
        datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), but.replace("|", "/").replace("\n", " ")[:120],
        ",".join((res or {}).get("modelUsage", {}).keys()) or modele, round(duree / 60, 1),
        u.get("input_tokens", "?"), u.get("output_tokens", "?"),
        (u.get("cache_read_input_tokens", 0) or 0) + (u.get("cache_creation_input_tokens", 0) or 0),
        f"{(res or {}).get('total_cost_usd', 0):.2f} $" if res else "?",
        ((res or {}).get("result") or "échec").replace("\n", " ").replace("|", "/")[:300])
    with open(os.path.expanduser(journal), "a", encoding="utf-8") as f:
        f.write(ligne)


def main():
    a = argparse.ArgumentParser(description="Confier une tâche sur le PC à Claude Code (Sonnet).")
    a.add_argument("but")
    a.add_argument("--session", default="")
    a.add_argument("--modele", default="sonnet")
    a.add_argument("--mcp", default=os.environ.get("POCKETGEIST_PC_MCP", "http://127.0.0.1:8000/mcp"))
    a.add_argument("--limite", type=float, default=10)
    a.add_argument("--journal", default="")
    a.add_argument("--claude", default="claude")
    a.add_argument("--dossier", default=os.path.expanduser("~/.config/pocketgeist-pc-faire"))
    args = a.parse_args()
    if args.session and not re.match(r"^[0-9a-fA-F-]{8,64}$", args.session):
        sys.exit("session invalide")
    if not re.match(r"^[a-z0-9][a-z0-9.\-]{1,63}$", args.modele):
        sys.exit("modèle invalide")
    chemin_mcp, chemin_reglages = preparer(args.dossier, args.mcp)
    consigne = (SUITE if args.session else CONSIGNE).format(but=args.but)
    commande = [args.claude, "-p", consigne, "--model", args.modele, "--output-format", "json", "--tools", "",
                "--allowedTools", "mcp__pc__*", "--strict-mcp-config", "--mcp-config", chemin_mcp,
                "--settings", chemin_reglages]
    if args.session:
        commande += ["--resume", args.session]
    debut = time.time()
    try:
        p = subprocess.run(commande, cwd=os.path.join(args.dossier, "travail"), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=args.limite * 60)
        sortie, erreurs, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        sortie, erreurs, code = "", "délai dépassé", 124
    try:
        res = json.loads(sortie.strip())
        texte = res.get("result") or ""
    except ValueError:
        res, texte = None, (sortie.strip()[-2000:] or erreurs.strip()[-500:] or f"erreur (code {code})")
    noter(args.journal, args.but, time.time() - debut, res, args.modele)
    lignes = texte.rstrip().splitlines()
    statut = "ECHEC"
    if lignes and lignes[-1].strip().upper().startswith("STATUT:"):
        fin = lignes[-1].upper()
        statut = "QUESTION" if "QUESTION" in fin else "OK" if "OK" in fin else "ECHEC"
        texte = "\n".join(lignes[:-1]).strip()
    print(texte)
    if res and res.get("session_id"):
        print(f"SESSION: {res['session_id']}")
    if res:
        print(f"COUT: {res.get('total_cost_usd', 0):.2f} $  DUREE: {round(time.time() - debut)} s")
    print(f"STATUT: {statut}")
    sys.exit(0 if statut in ("OK", "QUESTION") else 1)


if __name__ == "__main__":
    main()
