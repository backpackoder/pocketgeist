"""Pocketgeist Desktop : la page de la fenêtre de l'appli (HTML, CSS et JavaScript d'un seul tenant), servie par
fenetre.py. Même style que l'appli du téléphone (couleurs, cartes, boutons). Textes en français, anglais, espagnol.

Thèmes : réglage « theme » (systeme, clair, sombre ; choisis le 09/12/2026 : clair lavande, sombre, pas de nuit).
Toutes les couleurs sont dans THEMES, plus bas, et nulle part ailleurs : les changer là suffit. « Système » suit
Windows (clair ou sombre). La bulle (panneau.py, Tk) garde ses propres couleurs."""

PAGE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Pocketgeist Desktop</title>
<link rel="icon" href="/pocketgeist/icone.png">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--rayon:18px}
/*THEMES*/
html.fondu body,html.fondu .carte,html.fondu .rond,html.fondu button.b,html.fondu input,html.fondu textarea,html.fondu .choix label{transition:background-color .3s,color .3s,border-color .3s}
*{box-sizing:border-box}
html,body{margin:0;background:var(--fond);color:var(--texte);font:15px/1.45 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;user-select:none}
body{display:flex;flex-direction:column;height:100vh;overflow:hidden}
main{flex:1;overflow-y:auto;padding:22px 20px 28px;scroll-behavior:smooth}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--bord);border-radius:10px;border:3px solid transparent;background-clip:padding-box}
::-webkit-scrollbar-thumb:hover{background:color-mix(in srgb,var(--violet) 45%,var(--bord));background-clip:padding-box;border:3px solid transparent}
::-webkit-scrollbar-button{display:none;height:0}
.partage-bandeau{position:fixed;left:10px;right:10px;top:8px;transform:translateY(-8px);opacity:0;transition:opacity .2s,transform .2s;z-index:60;display:flex;align-items:center;gap:12px;padding:8px 8px 8px 14px;border-radius:14px;background:var(--carte);border:1.5px solid var(--alerte);box-shadow:0 6px 24px #0005}
.partage-bandeau.vu{opacity:1;transform:none}
.partage-bandeau span{flex:1;min-width:0;line-height:1.3}
.perdu{position:fixed;left:50%;top:14px;transform:translateX(-50%);background:color-mix(in srgb,var(--alerte) 14%,var(--carte));border:1px solid color-mix(in srgb,var(--alerte) 40%,transparent);color:var(--alerte);
padding:8px 16px;border-radius:12px;font-size:13.5px;z-index:9;animation:apparait .2s}
.entete{display:flex;align-items:center;gap:12px;margin:2px 0 18px}
.entete img{width:42px;height:42px;filter:drop-shadow(0 4px 12px #7C5CFA55)}
.entete h1{font:700 24px "Segoe UI Variable Display","Segoe UI",sans-serif;margin:0;letter-spacing:-.2px}
.entete .sous{color:var(--doux);font-size:13px;margin-top:1px}
.entete .esp{flex:1}
.vue{position:fixed;left:0;right:0;bottom:0;top:78px;width:100%;height:calc(100% - 78px);border:0;background:#000;pointer-events:none}
.vue.mains{pointer-events:auto}
.qtexte{font-size:19px;line-height:1.45;margin:2px 0 14px}
.choix-liste{display:flex;flex-direction:column;gap:10px;margin-bottom:16px}
.b.choix{width:100%;justify-content:flex-start;text-align:left;padding:12px 16px;font-size:15px;display:flex;flex-direction:row;align-items:center;gap:12px;min-height:48px}
.b.choix .num{color:var(--accent);font-size:18px;flex:none}
.saisie textarea{min-height:64px}
.repli summary{cursor:pointer;font-weight:600;list-style:none;display:flex;align-items:center;gap:8px}
.repli summary::-webkit-details-marker{display:none}
.repli[open] summary{margin-bottom:10px}
.echange{padding:8px 0;border-top:1px solid var(--bord)}.echange:first-of-type{border-top:0}
.echange .rep{color:var(--accent);margin-top:3px}
.question-ia{border:1px solid var(--accent)}.etiquette{font-size:12px;font-weight:600;color:var(--accent);margin-bottom:6px;letter-spacing:.02em}
.bul{overflow-wrap:anywhere}.fil-bulles{display:flex;flex-direction:column;gap:8px}.bul{max-width:85%;padding:9px 12px;border-radius:14px;line-height:1.4;animation:apparait .18s ease}
.bul.ia{align-self:flex-start;background:var(--fond);border:1px solid var(--bord)}.bul.moi{align-self:flex-end;background:var(--bouton);color:var(--sur-bouton)}
.danger-texte{color:var(--erreur)}.licence{white-space:pre-wrap;font-size:11.5px;color:var(--doux);max-height:320px;overflow:auto;margin:8px 0 4px}.repli{padding:8px 0;border-top:1px solid var(--bord)}.repli:first-child{border-top:0}.repli>summary{display:block;cursor:pointer;line-height:1.45}@keyframes apparait{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.voile{position:fixed;top:92px;left:50%;transform:translateX(-50%);background:color-mix(in srgb,var(--carte) 94%,transparent);color:var(--texte);border:1px solid var(--violet);border-radius:16px;padding:8px 10px 8px 16px;font-size:14px;z-index:6;max-width:90%;text-align:center;display:flex;align-items:center;gap:6px;box-shadow:0 6px 24px rgba(0,0,0,.4)}
.cmd{font:13px Consolas,'Cascadia Mono',monospace;white-space:pre-wrap;word-break:break-all;background:var(--fond);border:1px solid var(--bord);border-radius:12px;padding:12px;margin:0;max-height:55vh;overflow:auto;color:var(--texte);user-select:text}
.halo{position:fixed;left:0;right:0;bottom:0;top:78px;pointer-events:none;border-radius:14px;border:4px solid transparent;display:none}
.halo.ia{display:block;border-color:#7c5cfa;box-shadow:inset 0 0 22px #7c5cfa88;animation:halo 2.4s ease-in-out infinite}
.halo.moi{display:block;border-color:#ffb45e;box-shadow:inset 0 0 22px #ffb45e88}
@keyframes halo{50%{border-color:#b39dff;box-shadow:inset 0 0 34px #b39dffaa}}
.rond{width:40px;height:40px;border-radius:50%;border:1px solid var(--bord);background:var(--carte);color:var(--texte);
display:grid;place-items:center;cursor:pointer;transition:transform .15s,background .15s,border-color .15s}
.rond:hover{background:var(--carte2);border-color:var(--violet);transform:scale(1.06)}
.rond svg{width:20px;height:20px}
.retour{font-size:20px;flex:none}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:var(--rayon);padding:18px;margin-bottom:14px}
.anime .carte,.anime .section{animation:monte .28s ease both}.anime .carte:nth-of-type(2){animation-delay:.03s}.anime .carte:nth-of-type(3){animation-delay:.06s}
@keyframes monte{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.section{font:700 11.5px "Segoe UI",sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);margin:22px 4px 10px}
.etat{display:flex;gap:14px;align-items:flex-start}
.pastille{width:14px;height:14px;border-radius:50%;margin-top:7px;flex:none;background:var(--doux);box-shadow:0 0 0 5px color-mix(in srgb,var(--doux) 10%,transparent)}
.pastille.ok{background:var(--ok);box-shadow:0 0 0 5px color-mix(in srgb,var(--ok) 12%,transparent)}.pastille.attention{background:var(--alerte);box-shadow:0 0 0 5px color-mix(in srgb,var(--alerte) 13%,transparent)}
.pastille.erreur{background:var(--erreur);box-shadow:0 0 0 5px color-mix(in srgb,var(--erreur) 12%,transparent)}
.pastille.vit{animation:pouls 1.6s ease-in-out infinite}
@keyframes pouls{50%{box-shadow:0 0 0 10px transparent}}
.etat h2{font:700 21px "Segoe UI Variable Display","Segoe UI",sans-serif;margin:0}
.doux{color:var(--doux)}.petit{font-size:13px}
.boutons{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
button.b{border:0;border-radius:14px;padding:11px 18px;font:600 14.5px "Segoe UI",sans-serif;color:var(--sur-bouton);cursor:pointer;
background:var(--bouton);transition:transform .12s,filter .15s,box-shadow .15s;box-shadow:0 6px 18px color-mix(in srgb,var(--bouton) 25%,transparent)}
button.b:hover{filter:brightness(1.12);transform:translateY(-1px)}button.b:active{transform:scale(.97)}
button.b.second{background:var(--carte2);color:var(--texte);box-shadow:none;border:1px solid var(--bord)}
button.b.danger{background:var(--danger);color:var(--sur-bouton);box-shadow:0 6px 18px color-mix(in srgb,var(--danger) 25%,transparent)}
button.b.second.danger-texte{color:var(--erreur)}
button.b:disabled{opacity:.45;cursor:default;transform:none}
.ligne{display:flex;align-items:center;gap:12px;padding:13px 4px;border-top:1px solid var(--bord);cursor:pointer;border-radius:10px}
.ligne:first-of-type{border-top:0}.ligne:hover{background:color-mix(in srgb,var(--texte) 3%,transparent)}
.ligne .t{flex:1}.ligne .t b{display:block;font-weight:500;font-size:15.5px}.ligne .t span{color:var(--doux);font-size:13px}
.chev{color:var(--doux);font-size:18px}
.inter{position:relative;width:46px;height:26px;flex:none;cursor:pointer}
.inter input{display:none}.inter i{position:absolute;inset:0;border-radius:20px;background:color-mix(in srgb,var(--doux) 40%,var(--carte));transition:.2s}
.inter i:after{content:"";position:absolute;left:3px;top:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:.2s}
.inter input:checked+i{background:var(--bouton)}.inter input:checked+i:after{left:23px}
.choix{display:flex;flex-direction:column;gap:8px;margin-top:10px}
.choix label{display:flex;gap:12px;background:var(--carte);padding:12px 14px;border:1px solid var(--bord);border-radius:14px;cursor:pointer;
transition:border-color .15s,background .15s}
.choix label:hover{border-color:color-mix(in srgb,var(--violet) 50%,var(--bord))}
.choix input{accent-color:var(--violet);margin-top:3px}
.choix label.on{border-color:var(--violet);background:color-mix(in srgb,var(--violet) 8%,transparent)}
.choix b{font-weight:500}.choix span{display:block;color:var(--doux);font-size:13px}
.titre-r{font-weight:600;margin:16px 2px 0}
textarea,input[type=text],input[type=password],input[type=email],select{width:100%;background:var(--fond);border:1px solid var(--bord);border-radius:14px;
color:var(--texte);font:15px "Segoe UI",sans-serif;padding:12px 14px;outline:none;transition:border-color .15s}
textarea:focus,input:focus,select:focus{border-color:var(--violet)}
textarea{min-height:110px;resize:vertical}
.fil{display:flex;flex-direction:column;gap:10px;margin-top:4px}
.msg{max-width:88%;overflow-wrap:anywhere;padding:11px 14px;border-radius:16px;white-space:pre-wrap;user-select:text;animation:monte .25s ease both}
.msg.moi{align-self:flex-end;background:var(--bouton);color:var(--sur-bouton);border-bottom-right-radius:6px}
.msg.ia{align-self:flex-start;background:var(--carte2);border:1px solid var(--bord);border-bottom-left-radius:6px}
.statut{display:flex;align-items:center;gap:10px;color:var(--accent);font-size:14px;margin-top:12px}
.statut i{width:8px;height:8px;border-radius:50%;background:var(--accent);animation:clign 1s infinite}
@keyframes clign{50%{opacity:.25}}
.histo{display:flex;align-items:center;gap:10px;padding:12px 4px;border-top:1px solid var(--bord)}
.histo:first-child{border-top:0}.histo .t{flex:1;cursor:pointer}.histo .x{color:var(--doux);cursor:pointer;padding:4px 8px;border-radius:8px}
.histo .x:hover{color:var(--erreur);background:color-mix(in srgb,var(--erreur) 8%,transparent)}
.vide{color:var(--doux);text-align:center;padding:16px}
.appli{display:flex;align-items:center;gap:12px;padding:9px 4px;border-top:1px solid var(--bord)}
.appli:first-child{border-top:0}.appli span{flex:1}
.appli span:first-child{min-width:0;overflow-wrap:anywhere}
@media(max-width:600px){.appli{flex-wrap:wrap;gap:8px 10px}.appli span:first-child{flex:1 1 100%}.appli .doux{flex:1 1 0!important}} /* fenêtre étroite : le nom, puis les deux interrupteurs dessous */
.pied{color:var(--doux);opacity:.8;font-size:12.5px;text-align:center;margin-top:18px}
details.plus summary{cursor:pointer;color:var(--accent);padding:16px 6px;font-size:15px;list-style-position:inside}
.lien{color:var(--accent);cursor:pointer;text-decoration:none;font-size:13.5px}.lien:hover{text-decoration:underline}
.annonces{margin:12px 0 0;padding:0;list-style:none;max-height:150px;overflow:auto}
.annonces li{padding:3px 0;color:var(--doux);font-size:13.5px}.annonces li:last-child{color:var(--texte)}
.annonces b{color:var(--accent);margin-right:6px;font-weight:600}
.etapes{margin:12px 0 10px;padding-left:22px}.etapes li{margin:0 0 10px;line-height:1.5}
button.b.mini{padding:6px 12px;font-size:13px;margin-left:6px}
.fond-modal{position:fixed;inset:0;background:#0009;display:grid;place-items:center;animation:apparait .2s}
@keyframes apparait{from{opacity:0}}
.modal{background:var(--carte);border:1px solid var(--bord);border-radius:22px;padding:22px;width:min(420px,88vw);animation:monte .25s}
.modal h3{margin:0 0 8px;font-size:19px}
/* la barre d'onglets du bas : Appareils, Discussion, Réglages (comme l'appli du téléphone) */
.onglets{display:flex;background:var(--carte);border-top:1px solid var(--bord);padding:6px 6px 8px;flex:none}
.onglets.cache{display:none}
.onglet{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;border:0;background:transparent;color:var(--doux);cursor:pointer;
font:500 12.5px "Segoe UI",sans-serif;padding:2px 0;border-radius:14px;min-height:52px;justify-content:center}
.onglet .pas{width:60px;height:32px;border-radius:16px;display:grid;place-items:center;transition:background .18s,transform .18s}
.onglet svg{width:22px;height:22px}.onglet:hover .pas{background:color-mix(in srgb,var(--texte) 5%,transparent)}
.onglet.actif{color:var(--texte);font-weight:700}.onglet.actif svg{color:var(--accent)}.onglet.actif .pas{background:var(--carte2);animation:pastille .18s ease}
@keyframes pastille{from{transform:scaleX(.6);opacity:.4}}
.ic-t{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
/* les cartes de couleur des appareils, les mêmes que sur le téléphone */
.sec{font:700 14px "Segoe UI",sans-serif;color:var(--doux);margin:22px 4px 10px}.entete+.sec{margin-top:0}
.grille-a{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:14px;align-items:start;margin-bottom:14px}
.ca{border-radius:24px;padding:14px 16px 16px;color:#fff;box-shadow:0 6px 20px #0002}.ca.tel{background:linear-gradient(125deg,#7C5CFA,#5B3FD6)}.ca.cloud{background:linear-gradient(125deg,#3A5BD9,#2B3FA8)}.ca.pc{background:linear-gradient(125deg,#17806F,#0F5F5A)}.ca.hl{background:linear-gradient(125deg,#8F87A8,#766E90)}
.ca[draggable]{cursor:grab}.ca.tenue{opacity:.35}
.ca .n{display:flex;align-items:center;gap:11px;min-height:40px}.ca .n b{flex:1;min-width:0;font:700 18px "Segoe UI Variable Display","Segoe UI",sans-serif;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ca .n span{font-size:13px;opacity:.9}.ca .ic-t{width:24px;height:24px}
.ca button{border:0;color:#fff;cursor:pointer;font:600 15px "Segoe UI",sans-serif;transition:background .15s,transform .12s}.ca .pts{background:transparent;border-radius:12px;width:38px;height:38px;display:grid;place-items:center;margin-right:-8px}.ca .pts:hover{background:#ffffff22}
.ca .a{display:flex;flex-wrap:wrap;gap:9px;margin-top:9px}.ca .a button{flex:1 1 40%;display:flex;align-items:center;justify-content:center;gap:9px;height:50px;border-radius:16px;background:#ffffff30;white-space:nowrap}.ca .a button:hover{background:#ffffff48}.ca .a button:active{transform:scale(.98)}
/* menus : une ligne par sujet */
.menu-r{background:var(--carte);border:1px solid var(--bord);border-radius:20px;overflow:hidden;margin-bottom:14px}.menu-r+.doux.intro{margin-top:-4px}.choix+.sec{margin-top:20px}.detail .choix{display:flex!important}.lm.danger-texte,.lm.danger-texte .ic-t{color:var(--erreur)}.doux.intro{margin:0 4px 16px;font-size:14px}.detail>.sec:first-child{margin-top:4px}.lm .inter{margin-left:2px}.menu-r.etroit{max-width:520px;margin-left:0!important}
.lm{display:flex;align-items:center;gap:14px;width:100%;min-height:54px;padding:9px 14px 9px 16px;border:0;border-top:1px solid var(--bord);background:transparent;color:var(--texte);font:500 15.5px "Segoe UI",sans-serif;text-align:left;cursor:pointer;transition:background .15s}.lm:first-child{border-top:0}.lm:hover{background:color-mix(in srgb,var(--texte) 4%,transparent)}.lm.on{background:var(--carte2)}.lm.fixe{cursor:default;background:transparent}
.lm .ic-t{color:var(--accent)}.lm .ic-t:last-child:not(:first-child){width:16px;height:16px;color:var(--doux);opacity:.7}.lm b{flex:1;min-width:0;font-weight:500}.lm small{display:block;color:var(--doux);font-size:13px;font-weight:400;overflow:hidden;text-overflow:ellipsis}.lm span{color:var(--doux);font-size:13.5px;max-width:160px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.qm{border:0;background:transparent;color:var(--doux);cursor:pointer;width:34px;height:34px;border-radius:50%;display:grid;place-items:center;flex:none;opacity:.8}.qm:hover{background:var(--carte2);color:var(--accent);opacity:1}.qm .ic-t{width:20px;height:20px}
.raccourcis{display:grid;grid-template-columns:auto 1fr;gap:8px 14px;align-items:center;font-size:14px}.raccourcis kbd{font:600 12px "Segoe UI",sans-serif;background:var(--carte2);border:1px solid var(--bord);border-radius:8px;padding:4px 8px}
/* l'Accueil : parler à son IA */
.haut{display:flex;align-items:center;gap:8px;min-height:42px}.haut .esp,.saisie-ia .esp{flex:1}
.puce{display:flex;align-items:center;gap:9px;height:40px;padding:0 16px 0 14px;border-radius:20px;border:1px solid var(--bord);background:var(--carte);color:var(--texte);font:600 14px "Segoe UI",sans-serif;cursor:pointer}.puce:hover,.carre:hover{border-color:var(--violet)}
.pt{width:9px;height:9px;border-radius:50%;background:var(--alerte)}.pt.ok{background:var(--ok)}.pt.act{background:var(--accent);animation:clign 1s infinite}
.carre{width:40px;height:40px;border-radius:14px;border:1px solid var(--bord);background:var(--carte);color:var(--doux);display:grid;place-items:center;cursor:pointer}
.centre{min-height:calc(100% - 60px);display:flex;flex-direction:column;justify-content:center;max-width:660px!important;width:100%;padding:20px 0 60px}.q{font:700 30px "Segoe UI Variable Display","Segoe UI",sans-serif;text-align:center;margin:0 0 24px;letter-spacing:-.3px}
.saisie-ia{background:var(--carte);border:1.5px solid color-mix(in srgb,var(--violet) 35%,var(--bord));border-radius:26px;padding:8px 10px 10px 18px;box-shadow:0 8px 26px color-mix(in srgb,var(--violet) 14%,transparent)}.saisie-ia:focus-within{border-color:var(--violet)}
.saisie-ia textarea{border:0;background:transparent;border-radius:0;padding:9px 8px 8px 0;min-height:42px;max-height:180px;resize:none;font-size:16px}.saisie-ia .r{display:flex;align-items:center;gap:8px}
.modele{display:flex;align-items:center;gap:7px;border:0;background:transparent;color:var(--doux);font:600 13.5px "Segoe UI",sans-serif;cursor:pointer;padding:8px 10px 8px 0;border-radius:10px}.modele:hover{color:var(--texte)}.modele .ic-t{width:17px;height:17px}
.env{width:44px;height:44px;border-radius:50%;border:0;background:var(--bouton);color:var(--sur-bouton);display:grid;place-items:center;cursor:pointer;transition:transform .12s,filter .15s}.env:hover{filter:brightness(1.12)}.env:active{transform:scale(.94)}
.lieu{display:inline-flex;align-items:center;gap:8px;align-self:flex-start;min-height:38px;margin:0 0 9px;padding:0 13px;border:1px solid var(--bord);border-radius:19px;background:var(--carte);color:var(--texte);font:600 14px "Segoe UI",sans-serif;cursor:pointer;transition:border-color .15s,transform .12s}.lieu:hover{border-color:var(--violet)}.lieu:active{transform:scale(.97)}.lieu .ic-t{width:18px;height:18px;color:var(--accent)}.lieu .ic-t:last-child{width:14px;height:14px;color:var(--doux)}
.ou{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-top:10px;font-size:14.5px}.ou .b{min-height:38px;padding:6px 14px}
.talk-ia{display:flex;flex-direction:column;min-height:100%;max-width:760px!important}.talk-ia .fil{flex:1;justify-content:flex-end;padding:18px 0}.talk-ia .saisie-ia{position:sticky;bottom:0}
button.b .ic-t,.lien-b .ic-t{width:18px;height:18px;vertical-align:-4px}.petit-ecran .titre-champ{font:700 13px "Segoe UI",sans-serif;color:var(--doux);margin:22px 4px 8px}
.onglets .conv{display:none}.feuille .ligne-choix .ic-t{width:20px;height:20px}
/* état vide : rien de relié */
.vide-etat{text-align:center;padding:30px 22px}.vide-etat h2{font:700 20px "Segoe UI Variable Display","Segoe UI",sans-serif;margin:10px 0 6px}
.grand-icone{width:64px;height:64px;margin:0 auto;border-radius:20px;display:grid;place-items:center;color:var(--accent);
background:color-mix(in srgb,var(--violet) 12%,transparent)}.grand-icone svg{width:34px;height:34px}
.adresse{font:13px Consolas,"Cascadia Mono",monospace;color:var(--doux);overflow-wrap:anywhere;user-select:text}
/* la feuille du bas (choix, liaison) : monte du bas, se ferme en touchant le fond */
.fond-feuille{position:fixed;inset:0;z-index:20;display:flex;align-items:flex-end;justify-content:center;background:transparent;transition:background .22s}
.fond-feuille.ouverte{background:#0009}
.feuille{background:var(--carte);border:1px solid var(--bord);border-bottom:0;border-radius:24px 24px 0 0;padding:10px 20px 20px;
width:min(560px,100%);max-height:90vh;overflow-y:auto;transform:translateY(100%);transition:transform .24s cubic-bezier(.2,.8,.2,1);box-shadow:0 -10px 40px #0005}
.fond-feuille.ouverte .feuille{transform:none}
.poignee{width:42px;height:4px;border-radius:4px;background:var(--bord);margin:0 auto 14px}
/* ordinateur (fenêtre large, souris) : le menu à gauche comme Mon cloud, le contenu centré, les feuilles au milieu
   (27/12/2026 : sinon, l'écran du téléphone étiré sur toute la largeur) */
@media (min-width:900px) and (hover:hover){
 body{flex-direction:row-reverse}
 .onglets{flex-direction:column;justify-content:flex-start;gap:6px;width:236px;border-top:0;border-right:1px solid var(--bord);padding:18px 14px}
 .onglet{flex:none;flex-direction:row;justify-content:flex-start;gap:12px;font-size:15px;min-height:48px;padding:0 10px;text-align:left;
  transition:background .15s}
 .onglet.o-accueil{order:-1}
 .onglet .pas{width:34px;height:34px;border-radius:11px}
 .onglet:hover{background:color-mix(in srgb,var(--texte) 5%,transparent)}.onglet:hover .pas{background:transparent}
 .onglet.actif{background:var(--carte2)}.onglet.actif .pas{background:transparent;animation:none}
 main>*,main>.entete,main>.section,main>.carte{max-width:1040px;margin-left:auto;margin-right:auto}
 main>.section{padding:0 4px}
 .choix{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
 .fond-feuille{align-items:center}
 .feuille{border-bottom:1px solid var(--bord);border-radius:22px;transform:translateY(14px) scale(.98);opacity:0;
  transition:transform .2s cubic-bezier(.2,.8,.2,1),opacity .2s;box-shadow:0 20px 60px #0006}
 .fond-feuille.ouverte .feuille{opacity:1}
 .feuille .poignee{display:none}.feuille{padding:22px 24px}
 .partage-bandeau{left:260px}.petit-ecran{display:none!important}main{padding:26px 40px 32px}
 .conv{display:block!important;overflow-y:auto;min-height:0;margin-top:14px}.conv h6{font:700 12px "Segoe UI",sans-serif;color:var(--doux);margin:6px 12px}.conv button{display:block;width:100%;border:0;background:transparent;color:var(--doux);font:14px "Segoe UI",sans-serif;text-align:left;padding:8px 12px;border-radius:12px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.conv button:hover{background:color-mix(in srgb,var(--texte) 5%,transparent)}.conv button.actif{background:var(--carte2);color:var(--texte)}
 .deux{display:grid;grid-template-columns:minmax(280px,340px) minmax(0,1fr);gap:20px;align-items:start}.detail .carte:first-child{margin-top:0}
}
.feuille h3{margin:0 0 6px;font-size:19px}.feuille h3 .qm{display:inline-grid;vertical-align:-10px}.feuille .titre-champ{font-weight:600;font-size:13.5px;margin:14px 2px 6px}
.feuille .actions{display:flex;gap:10px;justify-content:flex-end;margin-top:16px;flex-wrap:wrap}
.feuille .actions .b{min-width:120px;justify-content:center}
.feuille .erreur{color:var(--erreur);font-size:13.5px;min-height:1.3em;margin-top:8px}
.feuille .erreur:empty{min-height:0;margin:0}.feuille .adresse{margin-bottom:6px}
.feuille .ligne-choix{display:flex;align-items:center;gap:10px;width:100%;margin-top:10px;text-align:left}
input.code{font:700 26px Consolas,"Cascadia Mono",monospace;letter-spacing:6px;text-align:center}
.volet{animation:monte .22s ease both}
.lien-b{background:transparent;border:1px solid var(--bord);color:var(--accent);border-radius:12px;padding:8px 12px;font:600 13.5px "Segoe UI",sans-serif;cursor:pointer;margin-top:14px;transition:background .15s}
.lien-b:hover{background:color-mix(in srgb,var(--violet) 8%,transparent)}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:var(--carte2);border:1px solid var(--bord);color:var(--texte);
padding:10px 16px;border-radius:14px;font-size:14px;z-index:30;max-width:90%;box-shadow:0 8px 24px #0006;animation:monte .2s ease both}
/* « Parler à Claude » (01/12/2026) : blocs qui glissent, fils repliables, état du message */
#talk{display:flex;flex-direction:column;gap:12px}
#talk .entete{margin-bottom:2px}#talk .carte{margin:0}
#talk h1{font-size:22px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button.rond{padding:0;font:inherit;flex:none}
.t-etat{display:flex;align-items:flex-start;gap:8px;color:var(--doux);font-size:13.5px;margin-top:3px;line-height:1.4}
.t-etat i{width:8px;height:8px;border-radius:50%;background:var(--doux);flex:none;margin-top:6px;transition:background .2s}
.t-etat i.ia{background:var(--accent);animation:clign 1.6s ease-in-out infinite}.t-etat i.att{background:var(--alerte);animation:clign 1.2s ease-in-out infinite}
.fondu-t{opacity:0;transition:opacity .14s ease}.t-etat span,.t-statut .t,#t-envoyer-lib{transition:opacity .14s ease}
.bloc{display:grid;grid-template-rows:1fr;opacity:1;transform:none;transition:grid-template-rows .24s cubic-bezier(.2,.8,.2,1),opacity .2s ease,transform .24s cubic-bezier(.2,.8,.2,1),margin-top .24s ease}
.bloc>.dedans{min-height:0;overflow:hidden;padding:2px}.bloc>.dedans>*{margin:0}
.bloc.cache{grid-template-rows:0fr;opacity:0;transform:translateY(-6px);margin-top:-12px;pointer-events:none}
.t-attente{border:1px solid color-mix(in srgb,var(--alerte) 55%,var(--bord));background:color-mix(in srgb,var(--alerte) 6%,var(--carte))}
.t-attente .etiquette{color:var(--alerte)}.t-attente .qtexte{font-size:17px;margin:2px 0 10px}.t-attente .boutons{margin-top:12px}
.arrive{animation:monte .24s cubic-bezier(.2,.8,.2,1) both}
.t-saisie-zone{display:flex;flex-direction:column;gap:10px}
.t-saisie{padding:12px}.t-saisie textarea{min-height:84px;border-radius:12px;user-select:text;resize:none;display:block}
.t-envoi{display:flex;align-items:center;gap:12px;margin-top:10px}.t-envoi .doux{flex:1;min-width:0}
#t-envoyer{display:inline-flex;align-items:center;gap:8px;min-width:132px;justify-content:center}
#t-envoyer .ic{display:inline-block;transition:transform .25s ease}#t-envoyer:hover .ic{transform:translateX(2px)}
#t-envoyer.envoi .ic{animation:file .5s ease-in-out infinite alternate}@keyframes file{to{transform:translateX(5px)}}
.t-secondaires{display:flex;gap:10px}.t-secondaires:empty{display:none}
.t-secondaires .b{flex:1;display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:10px 14px}
.secoue{animation:secoue .32s ease}@keyframes secoue{25%{transform:translateX(-5px)}75%{transform:translateX(5px)}}
.t-repli{padding:0;overflow:hidden}
.t-tete{all:unset;box-sizing:border-box;width:100%;display:flex;align-items:center;gap:10px;padding:14px 16px;cursor:pointer;font-weight:600;border-radius:var(--rayon);transition:background .15s}
.t-tete:hover{background:color-mix(in srgb,var(--texte) 4%,transparent)}.t-tete:focus-visible{outline:2px solid var(--violet);outline-offset:-2px}
.t-tete .t-titre{flex:1}.t-tete .t-ic{font-size:16px;width:22px;text-align:center}
.t-nb{font:600 12px "Segoe UI",sans-serif;color:var(--accent);background:color-mix(in srgb,var(--violet) 14%,transparent);border-radius:20px;padding:2px 9px;min-width:24px;text-align:center}
.t-chev{display:grid;place-items:center;color:var(--doux)}.t-chev svg{width:18px;height:18px;transition:transform .24s cubic-bezier(.2,.8,.2,1)}
.t-repli.ouvert .t-chev svg{transform:rotate(180deg)}
.repliable{display:grid;grid-template-rows:0fr;transition:grid-template-rows .26s cubic-bezier(.2,.8,.2,1)}
.t-repli.ouvert .repliable{grid-template-rows:1fr}.repliable>.dedans{min-height:0;overflow:hidden}
.t-repli .fil-bulles{padding:2px 16px 16px;max-height:340px;overflow-y:auto}
.t-ech{display:flex;flex-direction:column;gap:4px}
.t-ech .bul{max-width:85%;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text}
.t-ech .bul.ia{border-bottom-left-radius:6px}.t-ech .bul.moi{border-bottom-right-radius:6px}
.t-qui{font-size:12px;color:var(--doux);margin:4px 0 0 4px}
.t-statut{align-self:flex-end;display:flex;gap:5px;font-size:12px;color:var(--doux);margin:0 4px 6px 0}
.t-statut.ok .i{color:var(--ok)}.t-statut.att .i{color:var(--alerte)}
.t-acts{list-style:none;margin:0;padding:0 10px 12px;max-height:300px;overflow-y:auto}
.t-act{display:flex;align-items:flex-start;gap:10px;padding:8px 6px;border-top:1px solid var(--bord);font-size:13.5px;color:var(--doux)}
.t-act:first-child{border-top:0}.t-act .t-ic{width:22px;text-align:center;flex:none}.t-act .t-txt{flex:1;overflow-wrap:anywhere}
.t-act .t-num{font:600 11.5px "Segoe UI",sans-serif;color:var(--doux);opacity:.75;flex:none;margin-top:2px}
.t-act.derniere{color:var(--texte)}.t-act.derniere .t-num{color:var(--accent);opacity:1}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
.ligne-appareil{display:flex;align-items:center;gap:12px;padding:9px 0;border-bottom:1px solid var(--bord)}.ligne-appareil:last-of-type{border-bottom:0}
.tete-appareil{display:flex;align-items:center;gap:14px;margin-bottom:8px}.tete-appareil .ic{font-size:28px;line-height:1}.tete-appareil .t{min-width:0}
.tete-appareil h2{font:700 18px "Segoe UI Variable Display","Segoe UI",sans-serif;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tete-appareil span{font-size:13px;color:var(--doux)}.tete-appareil span.en-ligne{color:var(--ok)}
.ligne-appareil .t b{font-weight:500}.ligne-appareil button.mini{margin-left:0;min-height:38px;white-space:nowrap}
.ligne-appareil .ic{font-size:20px}.ligne-appareil .t{flex:1;min-width:0}.ligne-appareil .t b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ligne-appareil .t span{font-size:12.5px;color:var(--doux)}.ligne-appareil .t span.en-ligne{color:var(--ok)}
.compte-connecte{display:flex;align-items:center;gap:8px;margin-bottom:6px}.compte-connecte .pastille{width:9px;height:9px;flex:none;margin-top:0}
</style>
</head>
<body>
<main id="m"></main>
<nav id="onglets" class="onglets cache"></nav>
<script>
const P=new URLSearchParams(location.hash.slice(1)),J=P.get('t')||'';let page=P.get('p')||'accueil',E=null,L='fr';
history.replaceState(null,'',location.pathname); // le jeton ne reste pas dans l'adresse
const T=(fr,en,es)=>L==='fr'?fr:L==='es'?(es||en):en;
const $=s=>document.querySelector(s);const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const js=s=>esc(JSON.stringify(String(s??''))); /* un texte dans un onclick : esc seul ne suffit pas (l'apostrophe redevient du code, 28/12/2026) */
let LIC=null,MAJ=null,MAJ_SUIVI=0;
/* première utilisation : aucune IA reliée (ni compte Claude, ni assistant réglé) → l'accueil guide (28/11/2026) */
function aRelier(){const c=(E&&E.connecteur)||{},a=(E&&E.assistant)||{};return c.comptes===0&&!a.configure}
/* thèmes (01/12/2026) : une classe sur <html> (couleurs dans THEMES, page.py) ; gardé aussi dans la page pour que la
   fenêtre s'ouvre tout de suite dans le bon thème, avant la première réponse de Pocketgeist */
const THEMES_PG=['systeme','clair','sombre'];
function appliquerTheme(t,anime){if(t==='nuit')t='sombre';if(!THEMES_PG.includes(t))t='systeme';const h=document.documentElement;if(h.classList.contains('theme-'+t))return;
 if(anime){h.classList.add('fondu');setTimeout(()=>h.classList.remove('fondu'),400)}
 THEMES_PG.forEach(x=>h.classList.toggle('theme-'+x,x===t));try{localStorage.setItem('pg_theme',t)}catch(e){}}
appliquerTheme((()=>{try{return localStorage.getItem('pg_theme')}catch(e){return ''}})()||'systeme');
/* un message court en bas de la fenêtre (erreur, confirmation), qui s'efface seul */
let toastT=0;function toast(txt,ms){let d=$('#toast');if(!d){d=document.createElement('div');d.id='toast';d.className='toast';document.body.append(d)}
 d.textContent=txt;d.style.animation='none';d.offsetHeight;d.style.animation='';clearTimeout(toastT);toastT=setTimeout(()=>d.remove(),ms||4000)}
/* « 0.8.8+pocketgeist.138 » → « 138 » : le numéro que voit la personne (page de téléchargement, mises à jour) */
function versionCourte(){return String((E||{}).version||'').replace(/^.*pocketgeist\./,'')}
/* mises à jour depuis le site de Pocketgeist (27/11/2026) */
function carteMaj(){if(!MAJ){MAJ={etat:'recherche'};api('maj').then(r=>{MAJ=r;dessiner(true);if(r.etat==='inconnu')majAction('verifier')});} /* jamais vérifié depuis le démarrage : on vérifie en ouvrant la page */
 const m=MAJ||{},v=(m.disponible||{}).version||'',n=(m.disponible||{}).numero||'';
 const etat={a_jour:T('À jour','Up to date','Actualizado'),recherche:T('Recherche…','Checking…','Buscando…'),
  disponible:T(`Version ${n} disponible`,`Version ${n} available`,`Versión ${n} disponible`),
  telechargement:T(`Téléchargement de la version ${n}…`,`Downloading version ${n}…`,`Descargando la versión ${n}…`),
  installation:T(`Installation de la version ${n}… Pocketgeist va redémarrer.`,`Installing version ${n}… Pocketgeist will restart.`,`Instalando la versión ${n}… Pocketgeist se reiniciará.`),
  erreur:T('Mise à jour impossible : ','Update failed: ','No se pudo actualizar: ')+(m.erreur||'')}[m.etat]||'';
 const occupe=['recherche','telechargement','installation'].includes(m.etat);
 const bouton=m.disponible?`<button class="b" ${occupe?'disabled':''} onclick="majAction('installer')">${ic('telecharger')} ${T(`Installer la version ${n}`,`Install version ${n}`,`Instalar la versión ${n}`)}</button>`
  :`<button class="b second" ${occupe?'disabled':''} onclick="majAction('verifier')">${ic('actualiser')} ${T('Rechercher une mise à jour','Check for updates','Buscar actualizaciones')}</button>`;
 return `<div class="ligne"><div class="t"><b>Pocketgeist Desktop ${esc(versionCourte())}</b>${etat?`<span>${esc(etat)}</span>`:''}</div></div><div style="padding:0 0 10px">${bouton}</div>`}
async function majAction(quoi){MAJ=await api('maj',{quoi});dessiner(true);clearInterval(MAJ_SUIVI);let n=0;
 MAJ_SUIVI=setInterval(async()=>{n++;try{MAJ=await api('maj')}catch(e){}dessiner(true);if(n>120||!['recherche','telechargement'].includes((MAJ||{}).etat))clearInterval(MAJ_SUIVI)},1000)}
async function api(nom,d){const r=await fetch('/pocketgeist/api/'+nom,{method:d?'POST':'GET',headers:{'X-Pocketgeist-Jeton':J,'Content-Type':'application/json'},body:d?JSON.stringify(d):undefined});return r.json()}
const R=()=>E.reglages, A=()=>E.assistant;
const BULLE='<svg class="ic-t" viewBox="0 0 24 24"><path d="M5.5 4h13A2.5 2.5 0 0 1 21 6.500v8a2.500 2.500 0 0 1-2.500 2.500H11l-4.500 4V17h-1A2.500 2.500 0 0 1 3 14.500v-8A2.500 2.500 0 0 1 5.500 4zM8 8.700h8M8 12.300h5"/></svg>';
/* une seule famille d'icônes au trait, la même que sur le téléphone (27/12/2026) */
const IC={globe:'<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>',tel:'<rect x="7" y="3" width="10" height="18" rx="2.5"/><path d="M11 18h2"/>',nas:'<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h.01M8 16.5h.01"/>',pc:'<rect x="3" y="5" width="18" height="11" rx="1.5"/><path d="M1.5 19.5h21"/>',ecran:'<rect x="3" y="4.500" width="18" height="12" rx="2"/><path d="M9 20h6M12 16.500V20"/>',points:'<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>',histo:'<path d="M3.500 12a8.500 8.500 0 1 0 2.600-6.100L3.500 8.300M3.500 4v4.300h4.300M12 7.500V12l3 2"/>',plus:'<path d="M12 5v14M5 12h14"/>',envoyer:'<path d="M12 19V5M6 11l6-6 6 6"/>',stop:'<rect x="7" y="7" width="10" height="10" rx="2"/>',compte:'<circle cx="12" cy="8" r="4"/><path d="M4.500 20c1-4 4-5.500 7.500-5.500s6.500 1.500 7.500 5.500"/>',ia:'<path d="M12 4l1.800 5.200L19 11l-5.200 1.800L12 18l-1.800-5.200L5 11l5.200-1.800z"/>',lien:'<path d="M10 14a4 4 0 0 0 5.700 0l3-3A4 4 0 0 0 13 5.300l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3a4 4 0 0 0 5.700 5.700l1-1"/>',cle:'<circle cx="8" cy="15" r="4"/><path d="M11 12l8-8M16 7l2.500 2.500M13.500 9.500l1.500 1.500"/>',main:'<path d="M8 12V6a1.600 1.600 0 0 1 3.200 0v5M11.200 10V4.600a1.600 1.600 0 0 1 3.200 0V11M14.400 7a1.600 1.600 0 0 1 3.200 0v7c0 4-2.500 6.500-6 6.500-3 0-4.500-1.500-6-4.500l-1.500-3c-.6-1.500 1.200-2.400 2.200-1.200L8 13.500"/>',bouclier:'<path d="M12 3l7.500 3v5.500c0 4.500-3 7.500-7.500 9.500-4.500-2-7.500-5-7.500-9.500V6z"/>',langue:'<path d="M4 6h9M8.500 4v2M6 6c.5 4 3 6.500 6 8M11 6c-.5 4-3 6.500-7 8M12.500 20l4-9 4 9M14 17h5"/>',lune:'<path d="M20 14.500A8.500 8.500 0 0 1 9.500 4 8.500 8.500 0 1 0 20 14.500z"/>',aide:'<circle cx="12" cy="12" r="8.500"/><path d="M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.300-1 .8-1 1.700M12 16.500h.01"/>',infos:'<circle cx="12" cy="12" r="8.500"/><path d="M12 11v5M12 8h.01"/>',avance:'<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',chevron:'<path d="M9 5l7 7-7 7"/>',bas:'<path d="M6 9l6 6 6-6"/>',haut:'<path d="m6 15 6-6 6 6"/>',crayon:'<path d="M4 20l1-4L16.500 4.500a2.100 2.100 0 0 1 3 3L8 19l-4 1zM14.500 6.500l3 3"/>',corbeille:'<path d="M4.500 7h15M9.500 7V4.500h5V7M6.500 7l.8 12.500h9.400L17.500 7M10 11v5M14 11v5"/>',valider:'<path d="M5 12.500l4.500 4.500L19 7.500"/>',sortie:'<path d="M10 4H6a1.500 1.500 0 0 0-1.500 1.500v13A1.500 1.500 0 0 0 6 20h4M14.500 8l4 4-4 4M9.500 12h9"/>',bulle:'<path d="M5 5h14a1.500 1.500 0 0 1 1.500 1.500v9A1.500 1.500 0 0 1 19 17h-7l-4.500 3.500V17H5a1.500 1.500 0 0 1-1.500-1.500v-9A1.500 1.500 0 0 1 5 5z"/>',actualiser:'<path d="M20 12a8 8 0 1 1-2.340-5.660L20 8.500M20 4v4.500h-4.500"/>',document:'<path d="M7 3.500h7l4.500 4.500V19a1.500 1.500 0 0 1-1.500 1.500H7A1.500 1.500 0 0 1 5.500 19V5A1.500 1.500 0 0 1 7 3.500zM14 3.500V8h4.500M9 12.500h6M9 16h6"/>',telecharger:'<path d="M12 4v11M7.500 11l4.500 4.500 4.500-4.500M5 19.500h14"/>',module:'<path d="M9 4.500a2 2 0 0 1 4 0V6h4a1 1 0 0 1 1 1v3.500h.5a2 2 0 0 1 0 4H18V18a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h3z"/>'};
const ic=n=>`<svg class="ic-t" viewBox="0 0 24 24">${IC[n]||''}</svg>`;
/* les onglets ont remplacé la roue dentée de l'en-tête (comme sur le téléphone) : seules les pages du dessous ont ← */
function entete(titre,sous,retour){return `<div class="entete">${retour?`<div class="rond retour" onclick="${retour.includes('(')?retour:`aller('${retour}')`}">←</div>`:''}<div><h1>${titre}</h1>${sous?`<div class="sous">${sous}</div>`:''}</div></div>`}
/* Appareils, Discussion au milieu, Réglages (27/12/2026), comme sur le téléphone ; dans le menu de gauche, Discussion est en haut */
const ONGLETS=[['appareils','<svg class="ic-t" viewBox="0 0 24 24"><rect x="2.500" y="4.500" width="14" height="10" rx="1.500"/><path d="M6.500 18.500h6"/><rect x="15.500" y="9.500" width="6" height="11" rx="1.500" fill="var(--carte)"/></svg>',()=>T('Appareils','Devices','Dispositivos')],['accueil',BULLE,()=>T('Discussion','Chat','Chat')],['reglages',ic('avance'),()=>T('Réglages','Settings','Ajustes')]];
function dessinerOnglets(){const n=$('#onglets');if(!n||!E)return;const vu=ONGLETS.some(o=>o[0]===page);n.classList.toggle('cache',!vu&&!LARGE.matches);if(!vu&&!LARGE.matches)return;
 const conv=(A().sessions||[]).slice(0,12),ici=(A().session||{}).id||'';
 const cle=JSON.stringify([L,page,conv.map(x=>[x.id,x.titre]),ici]);if(n.dataset.cle===cle)return;n.dataset.cle=cle;
 /* la roue garde son id « roue » : le tutoriel l'entoure (fenetre.cible("reglages")) */
 n.innerHTML=ONGLETS.map(([p,icone,t])=>`<button class="onglet o-${p} ${p===page?'actif':''}" ${p==='reglages'?'id="roue"':''} onclick="${p==='accueil'?'accueilNeuf()':`aller('${p}')`}"><span class="pas">${icone}</span>${t()}</button>`).join('')+
  (conv.length?`<div class="conv"><h6>${T('Conversations','Conversations','Conversaciones')}</h6>${conv.map(x=>`<button class="${page==='accueil'&&x.id===ici?'actif':''}" onclick="ouvrirConv(${js(x.id)})">${esc(x.titre||'…')}</button>`).join('')}</div>`:'')}
const LARGE=matchMedia('(min-width:900px) and (hover:hover)');LARGE.addEventListener('change',()=>E&&dessiner(true));
async function accueilNeuf(){if(page==='accueil'&&A().session&&!A().en_cours)await asst({quoi:'nouvelle'});aller('accueil')}
async function ouvrirConv(id){await asst({quoi:'ouvrir',id});aller('accueil')}
function aller(p){if(p==='reglages')RG=null;page=p;const m=$('#m');m.classList.add('anime');dessiner(true);m.scrollTop=0;setTimeout(()=>m.classList.remove('anime'),450)}
function qm(titre,detail){return detail?`<button class="qm" title="${esc(detail)}" aria-label="${T('Aide','Help','Ayuda')}" onclick="event.stopPropagation();expliquer(this)" data-t="${esc(titre)}" data-d="${esc(detail)}">${ic('aide')}</button>`:''}
function expliquer(b){feuille(`<h3>${esc(b.dataset.t)}</h3><div class="doux">${esc(b.dataset.d)}</div><div class="actions"><button class="b" onclick="fermerFeuille()">OK</button></div>`)}
function inter(cle,titre,detail){return `<div class="ligne" onclick="basculer('${cle}')"><div class="t"><b>${titre}</b></div>${qm(titre,detail)}<label class="inter" onclick="event.preventDefault()"><input type="checkbox" ${(cle==='_connecteur'?E.connecteur.actif:R()[cle])?'checked':''}><i></i></label></div>`}
function interM(cle,titre,detail){return `<div class="lm" onclick="basculer('${cle}')"><b>${titre}</b>${qm(titre,detail)}<label class="inter" onclick="event.preventDefault()"><input type="checkbox" ${(cle==='_connecteur'?E.connecteur.actif:R()[cle])?'checked':''}><i></i></label></div>`}
const groupe=(titre,...lignes)=>`${titre?`<h6 class="sec">${titre}</h6>`:''}<div class="menu-r">${lignes.join('')}</div>`;
const AVERT={partage_sans_demander:T('Tout appareil connecté à ton compte pourra voir et piloter ce PC sans ton accord.','Any device signed in to your account will be able to see and control this PC without your consent.','Cualquier dispositivo conectado a tu cuenta podrá ver y controlar este PC sin tu permiso.'),
 console_ia:T('Ce code agit avec tes comptes ouverts dans le navigateur : il peut supprimer, envoyer ou payer.','This code acts with the accounts open in your browser: it can delete, send or pay.','Este código actúa con las cuentas abiertas en tu navegador: puede borrar, enviar o pagar.'),
 install_ia:T('Un programme installé peut lire tes données ou coûter de l\'argent.','An installed program can read your data or cost money.','Un programa instalado puede leer tus datos o costar dinero.'),
 mdp_ia:T('L\'IA et le service qui la fait tourner verront tes mots de passe.','The AI and the service that runs it will see your passwords.','La IA y el servicio que la ejecuta verán tus contraseñas.'),
 envoi_ia:T('L\'IA pourra payer, envoyer, publier et supprimer sans te demander. Une page peut contenir des consignes cachées qui la trompent.','The AI will be able to pay, send, publish and delete without asking you. A page can hide instructions that mislead it.','La IA podrá pagar, enviar, publicar y borrar sin preguntarte. Una página puede esconder instrucciones que la engañen.'),
 fichiers_lire:T('L\'IA pourra lire tes fichiers sans te demander. Une consigne cachée peut la pousser à les recopier ailleurs.','The AI will be able to read your files without asking you. A hidden instruction can push it to copy them elsewhere.','La IA podrá leer tus archivos sin preguntarte. Una instrucción oculta puede empujarla a copiarlos en otro sitio.'),
 connexion_ia:T('L\'IA pourra entrer dans tes comptes (mails, banque, réseaux sociaux…) et y agir à ta place.','The AI will be able to enter your accounts (mail, bank, social networks…) and act in them for you.','La IA podrá entrar en tus cuentas (correo, banco, redes sociales…) y actuar en ellas por ti.'),
 reglages_ia:T('Un mauvais changement dans Windows (réseau, sécurité, comptes) peut être difficile à défaire.','A wrong change in Windows (network, security, accounts) can be hard to undo.','Un cambio equivocado en Windows (red, seguridad, cuentas) puede ser difícil de deshacer.')};
function avertir(cle){return new Promise(ok=>{const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${T('Tu es sûr ?','Are you sure?','¿Seguro?')}</h3><div class="doux">${AVERT[cle]}</div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="oui">${ic('valider')} ${T('Activer','Turn on','Activar')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>{d.remove();ok(false)};d.querySelector('#oui').onclick=()=>{d.remove();ok(true)}})}
async function basculer(cle){await basculer0(cle);const z=$('#ici-partage');if(z)z.innerHTML=partageIci()}
async function basculer0(cle){if(AVERT[cle]&&!R()[cle]&&!(await avertir(cle)))return;if(cle==='_connecteur'){await api('connecteur',{quoi:E.connecteur.actif?'desactiver':'activer'});return setTimeout(()=>rafraichir(true),400)}const rr=await api('regler',{[cle]:!R()[cle]});if(rr&&rr.erreur)alert(rr.erreur);await rafraichir(true)}
function demanderApprobation(d,n){const box=document.createElement('div');box.className='fond-modal';const q=esc(n||T('une IA','an AI','una IA'));
 box.innerHTML=`<div class="modal"><h3>${T(`Autoriser ${q} à piloter ce PC ?`,`Allow ${q} to control this PC?`,`¿Permitir a ${q} controlar este PC?`)}</h3><div class="doux">${T(`Seulement si c'est toi qui viens de cliquer « Connecter » dans l'appli Claude. Avant chaque session, ${q} te demandera encore ton accord dans la bulle.`,`Only if you just clicked “Connect” in the Claude app. Before each session, ${q} will still ask for your consent in the bubble.`,`Solo si acabas de pulsar «Conectar» en la app de Claude. Antes de cada sesión, ${q} pedirá permiso en la burbuja.`)}</div><div class="doux" style="margin-top:8px">⚠ ${T('N\'autorise que si tu viens toi-même de connecter Pocketgeist dans ton appli d\'IA. Sinon, refuse : quelqu\'un d\'autre essaie de prendre la main sur ce PC.','Only allow if you yourself just connected Pocketgeist in your AI app. Otherwise, decline: someone else is trying to take control of this PC.','Permite solo si tú mismo acabas de conectar Pocketgeist en tu app de IA. Si no, rechaza: otra persona intenta tomar el control de este PC.')}</div><div class="doux petit" id="res" style="margin-top:10px"></div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Refuser','Decline','Rechazar')}</button><button class="b" id="oui">${T('Autoriser','Allow','Permitir')}</button></div></div>`;
 document.body.append(box);box.querySelector('#non').onclick=()=>{api('connecteur',{quoi:'refuser',demande:d});box.remove()};
 box.querySelector('#oui').onclick=async()=>{box.querySelector('#oui').disabled=true;const r=await api('connecteur',{quoi:'approuver',demande:d});
  if(r.erreur){box.querySelector('#res').textContent=T('Ça n\'a pas marché : ','It did not work: ','No funcionó: ')+r.erreur;box.querySelector('#oui').disabled=false;return}
  box.querySelector('.modal').innerHTML=`<h3>✓ ${T('C\'est branché !','Connected!','¡Conectado!')}</h3><div class="doux">${T('Retourne dans l\'appli Claude : elle peut maintenant piloter ce PC (avec ton accord dans la bulle à chaque session).','Go back to the Claude app: it can now control this PC (with your consent in the bubble each session).','Vuelve a la app de Claude: ya puede controlar este PC (con tu permiso en la burbuja en cada sesión).')}</div><div class="boutons" style="justify-content:flex-end"><button class="b" onclick="this.closest('.fond-modal').remove()">OK</button></div>`;rafraichir(true)}}
async function copierAdresse(b){try{await navigator.clipboard.writeText(E.connecteur.adresse+'/mcp');b.textContent='✓ '+T('Copiée','Copied','Copiada')}catch(e){}}
async function montrerCode(){const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal" style="text-align:center"><h3>${T('Code de connexion','Connection code','Código de conexión')}</h3><div class="doux petit">${T('Tape-le ou colle-le sur la page Pocketgeist ouverte par l\'appli Claude.','Type or paste it on the Pocketgeist page opened by the Claude app.','Escríbelo o pégalo en la página de Pocketgeist abierta por la app de Claude.')}</div><div id="code" style="font:700 44px Consolas,monospace;letter-spacing:6px;color:var(--accent);margin:18px 0 6px;padding:14px;border:1px solid var(--violet);border-radius:18px;background:var(--fond);user-select:text">··· ···</div><div class="doux petit" id="reste">${T('Je demande un code…','Getting a code…','Pido un código…')}</div><div class="boutons" style="justify-content:center"><button class="b" id="copier" disabled>${T('Copier le code','Copy the code','Copiar el código')}</button><button class="b second" id="fermer">${T('Fermer','Close','Cerrar')}</button></div></div>`;document.body.append(d);
 let fin=0,code='',tic;const fermer=()=>{clearInterval(tic);d.remove()};d.querySelector('#fermer').onclick=fermer;
 d.querySelector('#copier').onclick=async()=>{try{await navigator.clipboard.writeText(code);d.querySelector('#copier').textContent='✓ '+T('Copié','Copied','Copiado')}catch(e){}};
 try{const r=await api('connecteur',{quoi:'code'});if(!r.code)throw new Error(r.erreur||'?');code=r.code;fin=Date.now()+120000;d.querySelector('#code').textContent=code.slice(0,3)+' '+code.slice(3);d.querySelector('#copier').disabled=false;
  tic=setInterval(()=>{const s=Math.max(0,Math.round((fin-Date.now())/1000));d.querySelector('#reste').textContent=s?T(`Valable encore ${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`,`Valid for ${Math.floor(s/60)}:${String(s%60).padStart(2,'0')} more`,`Válido ${Math.floor(s/60)}:${String(s%60).padStart(2,'0')} más`):T('Code expiré : ferme et redemande-en un.','Code expired: close and get a new one.','Código caducado: cierra y pide otro.');if(!s){clearInterval(tic);d.querySelector('#code').style.opacity=.35}},500)}
 catch(e){d.querySelector('#reste').textContent=T('Pas de code : ','No code: ','Sin código: ')+e.message}}
function choix(cle,opts){return `<div class="choix">${opts.map(([v,t,d])=>`<label class="${R()[cle]==v?'on':''}"><input type="radio" name="${cle}" ${R()[cle]==v?'checked':''} onchange="regler('${cle}','${v}')"><div><b>${t}</b>${d?`<span>${d}</span>`:''}</div></label>`).join('')}</div>`}
const AVERT_CHOIX={accord_rien:T('L\'IA pourra commencer sans te demander ton accord, dès qu\'elle le décide. Active-le seulement si tu lui fais confiance.','The AI will be able to start without asking you, whenever it decides. Only turn this on if you trust it.','La IA podrá empezar sin preguntarte, cuando lo decida. Actívalo solo si confías en ella.'),quand_je_touche_rien:T('Tes gestes n\'arrêteront plus l\'IA : pour la couper, il restera ■ et Ctrl+Alt+S.','Your moves will no longer stop the AI: to stop it, only ■ and Ctrl+Alt+S remain.','Tus gestos ya no detendrán la IA: para pararla quedan ■ y Ctrl+Alt+S.')};
async function regler(cle,v){if(cle==='theme')appliquerTheme(v,true);const k=cle+'_'+v;if(AVERT_CHOIX[k]){AVERT[k]=AVERT_CHOIX[k];if(!(await avertir(k)))return rafraichir(true)}await api('regler',{[cle]:v});await rafraichir(true)}
async function action(q){await api('action',{quoi:q});setTimeout(()=>rafraichir(true),300)}
async function executer(){const p=$('#cmd');await api('action',{quoi:'executer',id:p?p.dataset.id:''});setTimeout(()=>rafraichir(true),300)} /* ▶ vaut pour la commande affichée */
async function asst(d){const r=await api('assistant',d);if(r.erreur==='cle')aller('accueil');await rafraichir(true);return r}

// ---- les pages ----
/* ---- Réglages (27/12/2026) : une liste courte ; sur une fenêtre large, le détail à côté ---- */
let RG=null;function reglage(p){RG=p;dessiner(true);$('#m').scrollTop=0}
const SECTIONS={
compte:()=>carteCompte(),
ia:()=>carteIA(),
applis:()=>{const c=E.connecteur,ias=(c.actif&&c.ias)||[];return `<div class="menu-r">${IAS.map(x=>`<button class="lm" onclick="${ias.includes(x)?`api('action',{quoi:'ia_site',ia:${js(x)}})`:`relierIA(${js(x)})`}">${ic(ias.includes(x)?'valider':'plus')}<b>${x}</b><span>${ias.includes(x)?T('Relié','Linked','Vinculado'):T('Relier','Link','Vincular')}</span>${ic('chevron')}</button>`).join('')}</div>
`+groupe('',interM('_connecteur',T('Piloter ce PC depuis ces applis','Control this PC from these apps','Controlar este PC desde estas apps'),!c.actif?T('Désactivé : ces applis ne peuvent pas joindre ce PC.','Off: these apps cannot reach this PC.','Desactivado: estas apps no pueden acceder a este PC.'):T('Ton accord te sera demandé dans la bulle à chaque session.','You will be asked in the bubble for each session.','Se te pedirá permiso en la burbuja en cada sesión.')),
 c.actif&&!c.connecte?`<div class="lm fixe">${ic(c.erreur?'aide':'actualiser')}<b>${T('Connexion…','Connecting…','Conectando…')}${c.erreur?`<small>${esc(c.erreur)}</small>`:''}</b></div>`:'',
 c.actif?`<button class="lm danger-texte" onclick="confirmer(T('Délier toutes les applis ? Elles n\\'ont plus accès à ce PC, et il quitte ton compte Pocketgeist. Il faudra le relier de nouveau.','Unlink all the apps? They lose access to this PC, and it leaves your Pocketgeist account. You will have to link it again.','¿Desvincular todas las apps? Pierden el acceso a este PC, y sale de tu cuenta de Pocketgeist. Tendrás que volver a vincularlo.'),()=>api('connecteur',{quoi:'revoquer'}))">${ic('sortie')}<b>${T('Délier toutes les applis','Unlink all the apps','Desvincular todas las apps')}</b></button>`:'')},
pilotage:()=>`<h6 class="sec">${T('Quand je touche la souris ou le clavier','When I touch the mouse or keyboard','Cuando toco el ratón o el teclado')}</h6>${choix('quand_je_touche',[['pause',T('L\'IA se met en pause (conseillé)','The AI pauses (recommended)','La IA se pausa (recomendado)'),T('▶ dans la bulle la relance.','▶ in the bubble resumes it.','▶ en la burbuja la reanuda.')],['a_deux',T('L\'IA continue','The AI carries on','La IA sigue'),T('Vous partagez la même souris : vos gestes peuvent se croiser.','You share the same mouse: your moves may cross.','Compartís el mismo ratón: los gestos pueden cruzarse.')]])}
 <h6 class="sec">${T('Avant que l\'IA commence','Before the AI starts','Antes de que la IA empiece')}</h6>${choix('accord',[['demander',T('Me demander (conseillé)','Ask me (recommended)','Preguntarme (recomendado)'),''],['rebours',T('Compte à rebours de 3 secondes','3-second countdown','Cuenta atrás de 3 segundos'),T('Elle commence si tu ne refuses pas.','It starts unless you decline.','Empieza si no rechazas.')],['rien',T('Commencer tout de suite','Start right away','Empezar enseguida'),'']])}
 `+groupe(T('Pour me prévenir','To let me know','Para avisarme'),interM('sons',T('Sons','Sounds','Sonidos'),T('Au début, à la fin, et quand l\'IA attend quelque chose de toi.','At the start, at the end, and when the AI is waiting for you.','Al empezar, al terminar y cuando la IA espera algo de ti.')),interM('notif_demandes',T('Notifications de Windows','Windows notifications','Notificaciones de Windows'),T('Quand l\'IA attend ton accord, un geste ou une réponse.','When the AI is waiting for your consent, a gesture or an answer.','Cuando la IA espera tu permiso, un gesto o una respuesta.'))),
protections:()=>{const r=R(),n=(r.applis_liste||[]).length;
 const resume=r.applis_mode==='sauf'&&!n?T('Aucune','None','Ninguna'):r.applis_mode==='sauf'?T(`Toutes sauf ${n}`,`All except ${n}`,`Todas menos ${n}`):T(`Seulement ${n}`,`Only ${n}`,`Solo ${n}`);
 return `<div class="doux intro">${T('Ce que l\'IA peut faire sans te demander. Tout le reste te sera demandé.','What the AI may do without asking you. It will ask for everything else.','Lo que la IA puede hacer sin preguntarte. Todo lo demás te lo preguntará.')}</div>`
 +groupe(T('Comptes et argent','Accounts and money','Cuentas y dinero'),interM('envoi_ia',T('Envoyer, payer, publier, supprimer','Send, pay, publish, delete','Enviar, pagar, publicar, borrar'),T('Désactivé : devant un de ces boutons, l\'IA te demande dans la bulle ou te laisse cliquer.','Off: at one of these buttons, the AI asks you in the bubble or lets you click.','Desactivado: ante uno de estos botones, la IA te pregunta en la burbuja o te deja pulsar.')),
 interM('connexion_ia',T('Se connecter à mes comptes','Sign in to my accounts','Entrar en mis cuentas'),T('Désactivé : sur une page de connexion, c\'est toi qui cliques sur « Se connecter ».','Off: on a sign-in page, you click “Sign in” yourself.','Desactivado: en una página de inicio de sesión, pulsas tú «Iniciar sesión».')),
 interM('mdp_ia',T('Taper mes mots de passe','Type my passwords','Escribir mis contraseñas'),T('Désactivé : l\'IA te demande de les taper toi-même.','Off: the AI asks you to type them yourself.','Desactivado: la IA te pide que las escribas tú.')))
 +groupe(T('Fichiers et pages web','Files and web pages','Archivos y páginas web'),interM('fichiers_lire',T('Lire mes fichiers','Read my files','Leer mis archivos'),T('Désactivé : avant de lire un fichier par une commande, l\'IA attend ton ▶.','Off: before reading a file with a command, the AI waits for your ▶.','Desactivado: antes de leer un archivo con un comando, la IA espera tu ▶.')),
 interM('console_ia',T('Lancer du code dans une page web','Run code in a web page','Ejecutar código en una página web'),T('Utile pour répéter une action des centaines de fois. Désactivé : l\'IA clique comme toi.','Useful to repeat an action hundreds of times. Off: the AI clicks like you do.','Útil para repetir una acción cientos de veces. Desactivado: la IA hace clic como tú.')))
 +groupe(T('Ordinateur','Computer','Ordenador'),interM('install_ia',T('Installer et désinstaller des programmes','Install and uninstall programs','Instalar y desinstalar programas'),T('Désactivé : dans un programme d\'installation, c\'est toi qui cliques.','Off: in an installer, you do the clicking.','Desactivado: en un instalador, los clics los haces tú.')),
 interM('reglages_ia',T('Modifier les réglages de Windows','Change Windows settings','Cambiar los ajustes de Windows'),T('Désactivé : l\'IA peut les lire, pas les changer.','Off: the AI can read them, not change them.','Desactivado: la IA puede leerlos, no cambiarlos.')),
 `<button class="lm" onclick="aller('applis')"><b>${T('Applis interdites ou calmes','Blocked or quiet apps','Apps prohibidas o tranquilas')}</b><span>${resume}</span>${ic('chevron')}</button>`)},
extension:()=>`<div class="menu-r"><div class="lm fixe">${ic('module')}<b>${(E.extension||{}).reliee?T('Reliée à ','Connected to ','Conectada a ')+esc((E.extension||{}).navigateur||'Chrome'):T('Pas installée','Not installed','No instalada')}</b></div></div>
 <div class="doux intro">${T('Avec elle, l\'IA lit et remplit les pages web plus vite et avec moins d\'erreurs. Elle est facultative.','With it, the AI reads and fills web pages faster and with fewer mistakes. It is optional.','Con ella, la IA lee y rellena las páginas web más rápido y con menos errores. Es opcional.')}</div>
 ${(E.extension||{}).reliee?'':`<div class="carte"><ol class="etapes">
 <li>${T('Ouvre les extensions de Chrome :','Open Chrome\'s extensions:','Abre las extensiones de Chrome:')} <button class="b second mini" onclick="api('action',{quoi:'extension_chrome'})">${ic('module')} ${T('Ouvrir','Open','Abrir')}</button></li>
 <li>${T('Active « Mode développeur » (en haut à droite).','Turn on “Developer mode” (top right).','Activa «Modo de desarrollador» (arriba a la derecha).')}</li>
 <li>${T('« Charger l\'extension non empaquetée », puis choisis ce dossier :','“Load unpacked”, then choose this folder:','«Cargar descomprimida» y elige esta carpeta:')} <button class="b second mini" onclick="api('action',{quoi:'extension_dossier'})">${ic('document')} ${T('Ouvrir le dossier','Open the folder','Abrir la carpeta')}</button></li>
 </ol></div>`}`,
apropos:()=>`<div class="carte">${carteMaj()}</div>`+groupe('',interM('maj_auto',T('Mises à jour automatiques','Automatic updates','Actualizaciones automáticas'),T('Installe les nouvelles versions en dehors des sessions.','Installs new versions outside sessions.','Instala las nuevas versiones fuera de las sesiones.')),`<button class="lm" onclick="aller('licences')"><b>${T('Licences des composants','Component licences','Licencias de los componentes')}</b>${ic('chevron')}</button>`),
avance:()=>{const c=E.connecteur;return carteCloud()+groupe(T('Applis reliées','Linked apps','Apps vinculadas'),`<button class="lm" onclick="feuilleConnecteur()">${ic('avance')}<b>${T('Mon propre connecteur','My own connector','Mi propio conector')}</b><span>${c.adresse_reglee?T('Réglé','Set','Configurado'):''}</span>${ic('chevron')}</button>`)+groupe(T('En cas de problème','If something goes wrong','Si algo falla'),`<button class="lm" onclick="action('journal')">${ic('document')}<b>${T('Ouvrir le journal','Open the log','Abrir el registro')}</b>${ic('chevron')}</button>`)}};
async function relierIA(x){if(!E.connecteur.actif){await api('connecteur',{quoi:'activer'});rafraichir(true)}
 const note=x==='ChatGPT'?T('ChatGPT ne le propose pas avec un compte gratuit.','ChatGPT does not offer this on a free account.','ChatGPT no lo ofrece con una cuenta gratuita.'):x==='Gemini'?T('Avec Gemini, l\'étape 2 se fait sur son site. Ça marche ensuite aussi dans l\'appli.','With Gemini, step 2 is done on its website. It then works in the app too.','Con Gemini, el paso 2 se hace en su sitio web. Después también funciona en la app.'):'';
 feuille(`<h3>${T('Relier','Link','Vincular')} ${x}</h3><ol class="etapes"><li>${T('Copie l\'adresse de Pocketgeist.','Copy the Pocketgeist address.','Copia la dirección de Pocketgeist.')} <button class="b mini" onclick="copierAdresse(this)">${T('Copier l\'adresse','Copy the address','Copiar la dirección')}</button></li>
 <li>${T('Dans '+x+', ajoute un connecteur personnalisé et colle l\'adresse.','In '+x+', add a custom connector and paste the address.','En '+x+', añade un conector personalizado y pega la dirección.')} <button class="b second mini" onclick="api('action',{quoi:'ia_aide',ia:${js(x)}})">${T('Où ?','Where?','¿Dónde?')}</button></li>
 <li>${T('Accepte ici quand Pocketgeist te le demande.','Accept here when Pocketgeist asks you.','Acepta aquí cuando Pocketgeist te lo pida.')}</li></ol>${note?`<div class="doux petit">${note}</div>`:''}
 <div class="actions"><button class="b second" onclick="fermerFeuille();montrerCode()">${T('Afficher un code','Show a code','Mostrar un código')}</button><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
function feuilleConnecteur(){const c=E.connecteur;feuille(`<h3>${T('Mon propre connecteur','My own connector','Mi propio conector')}</h3><div class="doux">${T('L\'adresse du connecteur que tu héberges toi-même. Vide : celui de Pocketgeist, commun à tous.','The address of the connector you host yourself. Empty: Pocketgeist\'s shared one.','La dirección del conector que alojas tú. Vacío: el de Pocketgeist, común a todos.')}</div>
 <div class="titre-champ">${T('Adresse','Address','Dirección')}</div><input type="text" id="adr_connecteur" placeholder="https://…" value="${esc(c.adresse_reglee||'')}" autocomplete="off" spellcheck="false"><div class="erreur" id="adr_err"></div>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" onclick="api('connecteur',{quoi:'adresse',adresse:$('#adr_connecteur').value}).then(r=>{if(r&&r.erreur){$('#adr_err').textContent=r.erreur;return}fermerFeuille();rafraichir(true)})">${T('Enregistrer','Save','Guardar')}</button></div>`)}
const NOMS_THEME=()=>({systeme:T('Système','System','Sistema'),clair:T('Clair','Light','Claro'),sombre:T('Sombre','Dark','Oscuro')});
const NOMS_LANGUE=()=>({auto:T('Celle de Windows','Windows language','La de Windows'),fr:'Français',en:'English',es:'Español'});
function pageReglages(){const large=LARGE.matches,ici=RG||(large?'compte':null),c=E.connecteur,a=A();
 const titres={compte:T('Compte','Account','Cuenta'),ia:T('IA connectée','Connected AI','IA conectada'),applis:T('Applis reliées','Linked apps','Apps vinculadas'),pilotage:T('Pendant le pilotage','While an AI is in control','Mientras una IA controla'),protections:T('Protections','Protections','Protecciones'),extension:T('Extension du navigateur','Browser extension','Extensión del navegador'),apropos:T('À propos','About','Acerca de'),avance:T('Avancé','Advanced','Avanzado')};
 const aucune=T('Aucune','None','Ninguna');
 const l=(icone,nom,val,clic,oui)=>`<button class="lm ${oui?'on':''}" onclick="${clic}">${ic(icone)}<b>${nom}</b><span>${esc(val||'')}</span>${ic('chevron')}</button>`;
 const s=(k,icone,val)=>l(icone,titres[k],val,`reglage('${k}')`,ici===k);
 const liste=`<div class="menu-r">${s('compte','compte',E.compte)}${s('ia','ia',a.configure?a.nom||T('Connectée','Connected','Conectada'):aucune)}${s('applis','lien',((c.actif&&c.ias)||[]).join(', ')||aucune)}</div>
 <div class="menu-r">${s('pilotage','main')}${s('protections','bouclier')}${s('extension','module',(E.extension||{}).reliee?T('Reliée','Connected','Conectada'):'')}</div>
 <div class="menu-r">${l('langue',T('Langue','Language','Idioma'),NOMS_LANGUE()[R().langue||'auto'],'feuilleLangue()')}${l('lune',T('Thème','Theme','Tema'),NOMS_THEME()[R().theme||'systeme'],'feuilleTheme()')}${l('aide',T('Aide','Help','Ayuda'),'','feuilleAide()')}${s('apropos','infos',versionCourte())}${s('avance','avance')}</div>`;
 if(large)return entete(T('Réglages','Settings','Ajustes'))+`<div class="deux"><div>${liste}</div><div class="detail">${SECTIONS[ici]()}</div></div>`;
 return ici?entete(titres[ici],'','reglage(null)')+SECTIONS[ici]():entete(T('Réglages','Settings','Ajustes'))+liste}
function feuilleChoix(cle,titre,noms){const v=R()[cle]||Object.keys(noms)[0];feuille(`<h3>${titre}</h3>${Object.entries(noms).map(([k,n])=>`<button class="b ${k===v?'':'second'} ligne-choix" onclick="fermerFeuille();regler('${cle}','${k}')">${ic(k===v?'valider':cle==='theme'?'lune':'langue')} ${n}</button>`).join('')}`)}
const feuilleLangue=()=>feuilleChoix('langue',T('Langue','Language','Idioma'),NOMS_LANGUE()),feuilleTheme=()=>feuilleChoix('theme',T('Thème','Theme','Tema'),NOMS_THEME());
function feuilleAide(){feuille(`<h3>${T('Aide','Help','Ayuda')}</h3><button class="b ligne-choix" id="tuto" onclick="fermerFeuille();action('tutoriel')" ${E.tutoriel?'disabled':''}>▶ ${T('Lancer le tutoriel','Start the tutorial','Iniciar el tutorial')}</button>
 <div class="titre-champ">${T('Raccourcis','Shortcuts','Atajos')}</div><div class="raccourcis">${[['Ctrl Alt P',T('pause, reprendre','pause, resume','pausa, reanudar')],['Ctrl Alt S',T('arrêter l\'IA','stop the AI','detener la IA')],['Ctrl Alt D',T('changer de mode','switch mode','cambiar de modo')],['Ctrl Alt B',T('boutons de la bulle','bubble buttons','botones de la burbuja')],['Ctrl Alt H',T('raccourcis à l\'écran','shortcuts on screen','atajos en pantalla')],['Ctrl Alt M',T('texte de la bulle','bubble text','texto de la burbuja')],['Ctrl Alt Y',T('autoriser','allow','permitir')],['Ctrl Alt N',T('refuser','refuse','rechazar')]].map(([k,t])=>`<kbd>${k}</kbd><span>${t}</span>`).join('')}</div>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
/* ---- Accueil (27/12/2026) : parler à son IA ; la connexion dit laquelle, on ne le demande jamais ---- */
const REPRENDRE=()=>(A().sessions||[]).slice(0,3);
const IAS=['Claude','ChatGPT','Gemini','Le Chat'];
function lignesConnexion(ici){const l=(icone,nom,sous,clic)=>`<button class="lm" onclick="${clic}">${ic(icone)}<b>${nom}<small>${sous}</small></b>${ic('chevron')}</button>`;
 return `<div class="menu-r">${ici?'':l('bulle',T('Depuis son appli','From its app','Desde su app'),T('Claude, ChatGPT, Gemini ou Le Chat','Claude, ChatGPT, Gemini or Le Chat','Claude, ChatGPT, Gemini o Le Chat'),"page='reglages';reglage('applis')")}${l('compte',T('Ici, avec mon abonnement','Here, with my subscription','Aquí, con mi suscripción'),T('Claude Code sur mon PC ou mon serveur','Claude Code on my PC or my server','Claude Code en mi PC o mi servidor'),'feuilleAbonnement()')}${l('cle',T('Ici, avec une clé d\'API','Here, with an API key','Aquí, con una clave de API'),'Claude, ChatGPT, Gemini, Groq…','feuilleCle()')}</div>`}
/* son IA est déjà reliée dans son appli : on y écrit ; écrire ici aussi est un choix, pas une étape qui manque */
function dejaReliee(ias){return `<div class="centre"><h1 class="q" style="margin-bottom:8px">${esc(ias.length===1?T(ias[0]+' est relié',ias[0]+' is linked',ias[0]+' está vinculado'):T(ias.join(', ')+' sont reliés',ias.join(', ')+' are linked',ias.join(', ')+' están vinculados'))}</h1><div class="doux" style="text-align:center;margin-bottom:18px">${T('Écris dans son appli : il agit sur tes appareils.','Write in its app: it acts on your devices.','Escribe en su app: actúa en tus dispositivos.')}</div>
 <div class="boutons" style="justify-content:center;margin:0 0 30px">${ias.filter(x=>IAS.includes(x)).map((x,i)=>`<button class="b ${i?'second':''}" onclick="api('action',{quoi:'ia_site',ia:${js(x)}})">${ic('bulle')} ${T('Ouvrir','Open','Abrir')} ${x}</button>`).join('')}</div>
 <div class="sec">${T('Écrire plutôt ici','Write here instead','Escribir aquí')}</div>${lignesConnexion(true)}</div>`}
function pageAccueil(enSeance){const a=A(),s=a.session,msgs=s?s.messages:[],ias=(E.connecteur.actif&&E.connecteur.ias)||[],pret=a.configure||ias.length;
 const haut=`<div class="haut"><button class="puce" onclick="page='reglages';reglage('ia')"><i class="pt ${a.en_cours?'act':pret?'ok':''}"></i>${a.en_cours?T('En train d\'agir…','Working…','Trabajando…'):pret?T('Prêt','Ready','Listo'):T('À configurer','To set up','Por configurar')}</button><span class="esp"></span>${a.sessions.length?`<button class="carre petit-ecran" title="${T('Conversations','Conversations','Conversaciones')}" onclick="aller('historique')">${ic('histo')}</button>`:''}${a.configure?`<button class="carre" title="${T('Nouvelle conversation','New conversation','Nueva conversación')}" onclick="asst({quoi:'nouvelle'})">${ic('plus')}</button>`:''}</div>`;
 if(!a.configure)return haut+enSeance+(ias.length?dejaReliee(ias):`<div class="centre"><h1 class="q">${T('Comment veux-tu parler à ton IA ?','How do you want to talk to your AI?','¿Cómo quieres hablar con tu IA?')}</h1>${lignesConnexion()}</div>`);
 const saisie=puceLieu()+`<div class="saisie-ia"><textarea id="ordre" rows="1" placeholder="${T('Écris ta demande…','Write your request…','Escribe tu petición…')}" oninput="ajuster(this)" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();envoyer()}"></textarea><div class="r"><button class="modele" onclick="feuilleModele()">${ic('ia')}${esc(a.nom||T('IA','AI','IA'))}${a.moteur==='cle'?' · '+esc((a.modeles[a.modele]||a.modele).replace(/^Claude /,'').replace(/ [\d.]+$/,'')):''}${ic('bas')}</button><span class="esp"></span>${a.en_cours?`<button class="env" title="${T('Arrêter','Stop','Detener')}" onclick="asst({quoi:'arreter'})">${ic('stop')}</button>`:`<button class="env" title="${T('Envoyer','Send','Enviar')}" onclick="envoyer()">${ic('envoyer')}</button>`}</div></div>`;
 if(msgs.length)return `<div class="talk-ia">${haut}${enSeance}<div class="fil" id="fil">${msgs.map(m=>`<div class="msg ${m.role}">${m.role==='ia'?gras(m.texte):esc(m.texte)}</div>`).join('')}${a.en_cours?`<div class="statut"><i></i>${esc(a.statut||T('Elle travaille…','Working…','Trabajando…'))}</div>${a.lieu_reel&&a.lieux.length>1?`<div class="ou">${T('Je le fais sur : ','I am doing it on: ','Lo hago en: ')}${esc(nomLieu(a.lieu_reel))}<button class="b second" onclick="feuilleLieu()">${ic('actualiser')} ${T('Changer','Change','Cambiar')}</button></div>`:''}`:''}</div>${saisie}</div>`;
 const rep=REPRENDRE();
 return haut+enSeance+`<div class="centre"><h1 class="q">${T('Que veux-tu faire ?','What do you want to do?','¿Qué quieres hacer?')}</h1>${saisie}${rep.length?`<div class="petit-ecran"><div class="titre-champ">${T('Reprendre','Resume','Continuar')}</div><div class="menu-r">${rep.map(x=>`<button class="lm" onclick="ouvrirConv(${js(x.id)})">${ic('bulle')}<b>${esc(x.titre||'…')}</b>${ic('chevron')}</button>`).join('')}</div></div>`:''}</div>`}
/* où l'IA travaille (27/12/2026, comme sur le téléphone) : montré seulement quand il y a le choix */
const gras=t=>esc(t).replace(/[*][*](.+?)[*][*]/g,'<b>$1</b>'); /* les « **mots** » d'une réponse */
const nomLieu=id=>id?((A().lieux.find(x=>x.id===id)||{}).nom||id.split(':').pop()):T('Automatique','Automatic','Automático');
const icLieu=id=>ic(!id?'ecran':id==='pc'?'pc':'globe');
function puceLieu(){const a=A();return a.en_cours||(a.lieux.length<2&&!a.lieu)?'':`<button class="lieu" title="${T('Où l\'IA doit-elle travailler ?','Where should the AI work?','¿Dónde debe trabajar la IA?')}" onclick="feuilleLieu()">${icLieu(a.lieu)}${esc(nomLieu(a.lieu))}${ic('bas')}</button>`}
function feuilleLieu(relu){const a=A(),ici=a.en_cours?a.lieu_reel:a.lieu;
 const l=(id,nom,sous,ok)=>`<button class="lm" ${ok?'':'disabled style="opacity:.45"'} onclick="fermerFeuille();${id===ici?'':`asst({quoi:'lieu',lieu:${js(id)}})`}">${id===ici?ic('valider'):icLieu(id)}<b>${esc(nom)}${sous?`<small>${sous}</small>`:''}</b></button>`;
 const f=feuille(`<h3>${T('Où l\'IA doit-elle travailler ?','Where should the AI work?','¿Dónde debe trabajar la IA?')}</h3><div class="menu-r" style="margin:10px 0 0">${a.en_cours?'':l('',nomLieu(''),T('L\'IA choisit d\'après ta demande.','The AI chooses based on your request.','La IA elige según tu petición.'),true)}${a.lieux.map(x=>l(x.id,x.nom,x.en_ligne?'':T('Hors ligne','Offline','Sin conexión'),x.en_ligne)).join('')}</div>`);
 if(!relu)asst({quoi:'lieux'}).then(()=>{if($('#feuille')&&$('#feuille .feuille h3').textContent===T('Où l\'IA doit-elle travailler ?','Where should the AI work?','¿Dónde debe trabajar la IA?'))feuilleLieu(true)})}
function ajuster(t){t.style.height='auto';t.style.height=Math.min(t.scrollHeight,180)+'px'}
function carteIA(){const a=A();if(!a.configure)return lignesConnexion();
 return `<div class="menu-r"><div class="lm fixe">${ic('ia')}<b>${esc(a.nom||T('IA connectée','Connected AI','IA conectada'))}<small>${a.moteur==='serveur'?esc(a.serveur):T('Clé d\'API','API key','Clave de API')}</small></b></div>${a.moteur==='cle'?`<button class="lm" onclick="feuilleModele()">${ic('avance')}<b>${T('Modèle','Model','Modelo')}</b><span>${esc(a.modeles[a.modele]||a.modele)}</span>${ic('chevron')}</button>`:''}
 <button class="lm" onclick="confirmer(T('Déconnecter cette IA ? Tes conversations restent.','Disconnect this AI? Your conversations stay.','¿Desconectar esta IA? Tus conversaciones se quedan.'),()=>asst({quoi:'deconnecter'}))">${ic('sortie')}<b>${T('Déconnecter cette IA','Disconnect this AI','Desconectar esta IA')}</b>${ic('chevron')}</button></div>`}
const DIT_MODELE=k=>/haiku/.test(k)?T('Le plus rapide, pour les tâches simples','The fastest, for simple tasks','El más rápido, para tareas simples'):/sonnet/.test(k)?T('Le meilleur équilibre, utilisé par défaut','The best balance, used by default','El mejor equilibrio, usado por defecto'):/opus/.test(k)?T('Plus fiable, plus lent','More reliable, slower','Más fiable, más lento'):'';
const AIDE_MODELE=()=>T('Haiku : rapide, pour une tâche simple. Sonnet : le bon choix pour la plupart des tâches. Opus : pour une tâche longue ou délicate ; il est plus lent et consomme plus.','Haiku: fast, for a simple task. Sonnet: the right choice for most tasks. Opus: for a long or tricky task; it is slower and uses more.','Haiku: rápido, para una tarea simple. Sonnet: la mejor opción para la mayoría de las tareas. Opus: para una tarea larga o delicada; es más lento y gasta más.');
function feuilleModele(){const a=A();if(a.moteur!=='cle'){page='reglages';reglage('ia');return}
 const l=Object.entries(a.modeles),r=k=>/haiku/.test(k)?0:/sonnet/.test(k)?1:2;if(a.claude)l.sort((x,y)=>r(x[0])-r(y[0]));
 feuille(`<h3>${T('Modèle','Model','Modelo')} ${a.claude?qm(T('Quel modèle choisir ?','Which model to choose?','¿Qué modelo elegir?'),AIDE_MODELE()):''}</h3><div class="menu-r" style="margin:10px 0 0;max-height:52vh;overflow:auto">${l.map(([k,n])=>`<button class="lm" onclick="fermerFeuille();regler('assistant_modele',${js(k)})">${ic(k===a.modele?'valider':'ia')}<b>${esc(n)}${DIT_MODELE(k)&&a.claude?`<small>${DIT_MODELE(k)}</small>`:''}</b></button>`).join('')}</div>`)}
function feuilleAbonnement(){feuille(`<h3>${T('Ici, avec mon abonnement','Here, with my subscription','Aquí, con mi suscripción')}</h3><div class="doux">${T('Claude Code, installé sur ton PC ou ton serveur et connecté à ton compte, répond à ce que tu écris ici. Donne son adresse.','Claude Code, installed on your PC or server and signed in to your account, answers what you write here. Give its address.','Claude Code, instalado en tu PC o servidor y conectado a tu cuenta, responde a lo que escribes aquí. Indica su dirección.')}</div>
 <div class="titre-champ">${T('Adresse','Address','Dirección')}</div><input type="text" id="ia_url" placeholder="http://100.64.0.1:8790" value="${esc(A().serveur||'')}" autocomplete="off" spellcheck="false">
 <div class="titre-champ">${T('Jeton, s\'il en a un','Token, if it has one','Token, si tiene')}</div><input type="password" id="ia_jeton" autocomplete="off">
 <div class="erreur" id="ia_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="ia_ok" onclick="connecterIA({quoi:'serveur',url:$('#ia_url').value,jeton:$('#ia_jeton').value})">${T('Connecter','Connect','Conectar')}</button></div>`);setTimeout(()=>$('#ia_url')&&$('#ia_url').focus(),260)}
function feuilleCle(){feuille(`<h3>${T('Ici, avec une clé d\'API','Here, with an API key','Aquí, con una clave de API')}</h3><div class="doux">${T('Colle une clé créée sur le site du service. Pocketgeist reconnaît le service ; la clé est chiffrée par Windows et reste sur ce PC. Certains services en donnent une gratuite, avec une limite par jour.','Paste a key made on the service\'s site. Pocketgeist recognises the service; the key is encrypted by Windows and stays on this PC. Some services give a free key, with a daily limit.','Pega una clave creada en el sitio del servicio. Pocketgeist reconoce el servicio; Windows cifra la clave y se queda en este PC. Algunos servicios dan una gratuita, con un límite diario.')}</div>
 <div class="titre-champ">${T('Clé d\'API','API key','Clave de API')}</div><input type="password" id="ia_cle" autocomplete="off">
 <div id="ia_adr" style="display:none"><div class="titre-champ">${T('Adresse du service','Service address','Dirección del servicio')}</div><input type="text" id="ia_adresse" placeholder="https://…/v1" autocomplete="off" spellcheck="false"></div>
 <div class="erreur" id="ia_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="ia_ok" onclick="connecterIA({quoi:'cle',cle:$('#ia_cle').value,adresse:$('#ia_adresse').value})">${T('Connecter','Connect','Conectar')}</button></div>`);setTimeout(()=>$('#ia_cle')&&$('#ia_cle').focus(),260)}
async function connecterIA(d){const b=$('#ia_ok');b.disabled=true;let r;try{r=await api('assistant',d)}catch(e){r={erreur:'reseau'}}
 if(r&&r.ok){fermerFeuille();await rafraichir(true);if(r.choisir)setTimeout(feuilleModele,300);toast(T(`${A().nom||'IA'} est connectée`,`${A().nom||'AI'} is connected`,`${A().nom||'IA'} está conectada`),2500);return}
 b.disabled=false;const er=(r||{}).erreur;if(er==='cle_inconnue')$('#ia_adr').style.display='';
 $('#ia_err').textContent=er==='cle_inconnue'?T('Cette clé n\'est pas reconnue : donne l\'adresse de son service.','This key is not recognised: give the address of its service.','No se reconoce esta clave: indica la dirección de su servicio.'):er==='cle_refusee'?T('Le service refuse cette clé, ou ne répond pas.','The service refused this key, or is not answering.','El servicio rechaza esta clave o no responde.'):T('Pas de réponse à cette adresse. Vérifie que l\'ordinateur est allumé et que le relais tourne.','No answer at this address. Check that the computer is on and the relay is running.','Sin respuesta en esta dirección. Comprueba que el ordenador está encendido y el relé en marcha.')}
const PAGES={
accueil(){const s=E.seance,q=esc(s.qui);let p='',titre,det,btn='';
 if(s.demande){p='attention vit';titre=s.distant?T(`${q} veut utiliser son navigateur dans le cloud`,`${q} wants to use its browser in the cloud`,`${q} quiere usar su navegador en la nube`):T(`${q} demande à piloter ce PC`,`${q} asks to control this PC`,`${q} pide controlar este PC`);det=T('Clique sur la bulle pour autoriser ou refuser.','Click the bubble to allow or decline.','Pulsa la burbuja para permitir o rechazar.')}
 else if(s.active&&s.pause){p='attention';titre=T(`${q} est en pause`,`${q} is paused`,`${q} está en pausa`);det=s.pause==='question'?T('Clique sur le bouton jaune Répondre dans la bulle.','Click the yellow Answer button in the bubble.','Pulsa el botón amarillo Responder en la burbuja.'):T('Clique sur ▶ dans la bulle ou ici quand elle peut reprendre.','Click ▶ in the bubble or here when it may resume.','Pulsa ▶ en la burbuja o aquí cuando pueda seguir.')}
 else if(s.active){p='ok vit';titre=s.distant?T(`${q} utilise son navigateur dans le cloud`,`${q} is using its browser in the cloud`,`${q} usa su navegador en la nube`):T(`${q} pilote ce PC`,`${q} is controlling this PC`,`${q} controla este PC`);det=s.distant?T('Ton PC reste libre. La bulle dit ce que fait l\'IA.','Your PC stays free. The bubble says what the AI is doing.','Tu PC queda libre. La burbuja dice lo que hace la IA.'):T('La bulle dit ce qu\'elle fait. Un clic ou une touche la met en pause pendant qu\'elle se sert de l\'écran.','The bubble says what it is doing. A click or a key pauses it while it is using the screen.','La burbuja dice lo que hace. Un clic o una tecla la pausa mientras usa la pantalla.')}
 else{titre=T('Prêt','Ready','Listo');det=T('Aucune IA ne pilote ce PC. Quand une IA voudra la main, la bulle te demandera ton accord.','No AI is controlling this PC. When one wants control, the bubble will ask for your consent.','Ninguna IA controla este PC. Cuando una quiera el control, la burbuja te pedirá permiso.')}
 if(s.active&&s.distant&&s.pause==='a_toi'){p='attention vit';titre=T('À toi','Your turn','Te toca');det=T('Va sur le navigateur de l\'IA. Quand c\'est fait : « J\'ai fini ».','Go to the AI\'s browser. When done: “I\'m done”.','Ve al navegador de la IA. Cuando acabes: «He terminado».')}
 else if(s.active&&s.distant&&!s.pause){p='ok vit';const N=esc((E.ecran&&E.ecran.nom)||T('appareil distant','remote device','dispositivo remoto'));titre=T(`${q} travaille ailleurs`,`${q} is working elsewhere`,`${q} trabaja en otro sitio`);det=T(`Sur : ${N}. Tu peux aller sur son navigateur à tout moment.`,`On: ${N}. You can go to its browser at any time.`,`En: ${N}. Puedes ir a su navegador en cualquier momento.`)}
 const vueB=s.active&&s.distant&&((E.ecran&&E.ecran.adresse)||(E.moncloud||{}).relie)?`<button class="b" onclick="ouvrirVue()">${ic('globe')} ${T('Navigateur de l\'IA','AI\'s browser','Navegador de la IA')}</button>`:'';
 if(s.active&&s.distant&&s.pause==='a_toi')btn=`<div class="boutons">${vueB}<button class="b second" onclick="action('fini')">✓ ${T('J\'ai fini','I\'m done','He terminado')}</button></div>`;
 else if(s.active)btn=`<div class="boutons">${vueB}<button class="b second" onclick="action('pause')">${s.pause?T('▶ Reprendre','▶ Resume','▶ Reanudar'):T('⏸ Pause','⏸ Pause','⏸ Pausa')}</button><button class="b danger" onclick="action('arreter')">${T('■ Arrêter l\'IA','■ Stop the AI','■ Detener la IA')}</button></div>`;
 const ann=s.active&&s.annonces.length?`<ul class="annonces">${s.annonces.slice(-6).map((a,i,t)=>`<li><b>${s.premier+s.annonces.length-t.length+i}</b>${esc(a)}</li>`).join('')}</ul>`:'';
 /* une séance en cours ou une demande : sa carte, au-dessus de tout */
 const enSeance=s.demande||s.active?`<div class="carte"><div class="etat"><div class="pastille ${p}"></div><div style="flex:1"><h2>${titre}</h2><div class="doux">${det}</div>${ann}${btn}</div></div></div>`:'';
 return pageAccueil(enSeance)},
historique(){const a=A();return entete(T('Conversations','Conversations','Conversaciones'),'','accueil')+
 (a.sessions.length?`<div class="menu-r">${a.sessions.map(x=>`<div class="lm" onclick="ouvrirConv(${js(x.id)})">${ic('bulle')}<b>${esc(x.titre||'…')}<small>${new Date(x.cree*1000).toLocaleString(L,{dateStyle:'medium',timeStyle:'short'})}</small></b><button class="qm" title="${T('Effacer','Delete','Borrar')}" onclick="event.stopPropagation();asst({quoi:'supprimer',id:${js(x.id)}})">${ic('corbeille')}</button></div>`).join('')}</div>
 <div class="boutons"><button class="b second" onclick="confirmer(T('Effacer toutes les conversations ?','Delete all conversations?','¿Borrar todas las conversaciones?'),()=>asst({quoi:'tout_effacer'}))">${T('Tout effacer','Delete all','Borrar todo')}</button></div>`:`<div class="vide">${T('Aucune conversation.','No conversation yet.','Ninguna conversación.')}</div>`)},
reglages(){return pageReglages()},
licences(){if(!LIC){api('licences').then(r=>{LIC=r.composants||[];dessiner(true)});return entete(T('Licences des composants','Component licences','Licencias de los componentes'),'',"page='reglages';reglage('apropos')")+'<div class="carte doux">…</div>'}
 /* chaque licence demande de garder sa mention, comme dans toutes les applis (27/11/2026) */
 return entete(T('Licences des composants','Component licences','Licencias de los componentes'),'',"page='reglages';reglage('apropos')")+
 '<div class="carte">'+LIC.map((c,i)=>`<details class="repli"><summary>${ic('document')} ${esc(c.nom)} ${c.version?`<span class="doux petit">${esc(c.version)}</span>`:''} <span class="doux petit">· ${esc(c.licence||'?')}</span></summary>${c.texte?`<pre class="licence">${esc(c.texte)}</pre>`:''}</details>`).join('')+'</div>'},
applis(){const r=R();return entete(T('Applis : ne pas déranger, interdites','Apps: do not disturb, forbidden','Apps: no molestar, prohibidas'),'',"page='reglages';reglage('protections')")+
 `<div class="carte"><div class="doux petit">${T('Toutes sauf celles que tu coches, ou seulement celles que tu coches. Dans une appli interdite, l\'IA ne lit ni n\'agit ; elle peut seulement en sortir. Ne pas déranger : dans ces applis (un jeu, par exemple), aucune demande de permission n\'apparaît, l\'IA attend que tu en sortes ; si tu as déjà accepté, la session continue.','All except the ones you tick, or only the ones you tick. In a forbidden app the AI neither reads nor acts; it can only leave. Do not disturb: in these apps (a game, for example) no permission request appears, the AI waits until you leave; if you already accepted, the session goes on.','Todas menos las que marques, o solo las que marques. No molestar: en estas apps (un juego, por ejemplo) no aparece ninguna petición de permiso, la IA espera a que salgas; si ya aceptaste, la sesión continúa.')}</div>
 ${choix('applis_mode',[['sauf',T('Toutes sauf celles cochées','All except the ticked ones','Todas menos las marcadas'),''],['seulement',T('Seulement celles cochées','Only the ticked ones','Solo las marcadas'),'']])}</div>
 <div class="carte"><input type="text" id="cherche" placeholder="${T('Chercher ou ajouter (ex. keepass.exe)','Search or add (e.g. keepass.exe)','Buscar o añadir (p. ej. keepass.exe)')}" oninput="filtrer()" onkeydown="if(event.key==='Enter')ajouter()"><div id="liste" style="margin-top:10px"><div class="vide">…</div></div></div>`},
question(){return pageTalk()},
commande(){const c=E.commande||{};
 if(!c.texte)return entete(T('Commande','Command','Comando'),T('Aucune commande n\'attend ton accord.','No command is waiting for you.','Ningún comando espera tu permiso.'),'accueil');
 return entete(T('Commande à autoriser','Command to allow','Comando por autorizar'),T(`${esc(E.seance.qui)} veut lancer cette commande sur ce PC. Elle peut modifier ou effacer quelque chose : lis-la en entier.`,`${esc(E.seance.qui)} wants to run this command on this PC. It may change or delete something: read all of it.`,`${esc(E.seance.qui)} quiere ejecutar este comando en este PC. Puede modificar o borrar algo: léelo entero.`),'accueil')+
 `<div class="carte"><pre class="cmd" id="cmd" data-id="${esc(c.id||'')}">${esc(c.texte)}</pre><div class="doux" style="margin-top:6px">${c.texte.length} ${T('caractères','characters','caracteres')}</div>
 <div class="boutons"><button class="b" onclick="executer()">▶ ${T('Exécuter','Run','Ejecutar')}</button><button class="b danger" onclick="action('arreter')">■ ${T('Arrêter l\'IA','Stop the AI','Detener la IA')}</button></div></div>`},
appareils(){return pageAppareils()},
ecran(){const v=E.ecran||{};const haloC=v=>!v.occupe?'':E.seance.pause?'moi':'ia'; /* comme sur mes appareils : violet quand l'IA s'en sert, orange quand c'est à moi */const s0=E.seance;const sous=s0.distant&&s0.pause==='a_toi'?T('À toi : quand c\'est fait, « J\'ai fini »','Your turn: when done, “I\'m done”','Te toca: cuando acabes, «He terminado»'):verrouV?(v.occupe&&!s0.pause?T('🔒 L\'IA s\'en sert · cadenas fermé : tes clics ne passent pas','🔒 The AI is using it · locked: your clicks do not go through','🔒 La IA lo está usando · candado cerrado: tus clics no pasan'):T('🔒 Cadenas fermé : tes clics ne passent pas','🔒 Locked: your clicks do not go through','🔒 Candado cerrado: tus clics no pasan'))
  :v.occupe&&!s0.pause?T('🔓 L\'IA s\'en sert · cadenas ouvert : tes clics passent','🔓 The AI is using it · unlocked: your clicks go through','🔓 La IA lo está usando · candado abierto: tus clics pasan'):T('🔓 Libre : tu peux t\'en servir','🔓 Free: you can use it','🔓 Libre: puedes usarlo');
 return `<div class="entete"><div class="rond retour" onclick="aller('appareils')">←</div><div><h1>${T('Navigateur de l\'IA','AI\'s browser','Navegador de la IA')}${v.nom?` <span class="doux" style="font-size:15px;font-weight:400">· ${esc(v.nom)}</span>`:''}</h1><div class="sous" id="sous-ecran">${sous}</div></div><div class="esp"></div><button class="b" id="fini-ecran" style="display:${s0.distant&&s0.pause==='a_toi'?'':'none'}" onclick="action('fini')">✓ ${T('J\'ai fini','I\'m done','He terminado')}</button><button class="b second" id="cadenas" onclick="basculerVerrou()" style="margin-left:8px">🔓</button></div>`+
  (v.adresse?`<iframe id="vue" data-src="${esc(v.adresse)}" src="${esc(v.adresse)}" allow="autoplay; clipboard-read; clipboard-write; fullscreen; keyboard-map" class="vue ${v.mains?'mains':''}"></iframe><div id="halo" class="halo ${haloC(v)}"></div><div id="attrape" class="vue" tabindex="-1" style="display:none;pointer-events:auto;background:transparent;outline:none" onmousedown="signalerVerrou()" onwheel="signalerVerrou()"></div><div id="voile" class="voile" style="display:none"><span id="voile-texte"></span> <button id="voile-bouton" class="b" style="margin-left:10px;padding:6px 12px" onclick="basculerVerrou()">🔓 ${T('Déverrouiller','Unlock','Desbloquear')}</button></div>`:`<div class="doux">${T('Aucun appareil distant n\'est relié.','No remote device is linked.','Ningún dispositivo remoto está vinculado.')}</div>`)},
};
let PROGS=[];
async function chargerProgs(){PROGS=(await api('programmes')).programmes||[];filtrer()}
function filtrer(){const f=($('#cherche')?.value||'').trim().toLowerCase(),r=R(),l=r.applis_liste||[],c=r.applis_calmes||[];const el=$('#liste');if(!el)return;
 const nom=r.applis_mode==='seulement'?T('Permise','Allowed','Permitida'):T('Interdite','Forbidden','Prohibida'),cal=T('Ne pas déranger','Do not disturb','No molestar');
 const t=PROGS.filter(p=>!f||p.includes(f)).sort((a,b)=>(l.includes(b)||c.includes(b))-(l.includes(a)||c.includes(a)));el.innerHTML=t.length?t.map(p=>`<div class="appli"><span>${esc(p)}</span><span class="doux petit" style="flex:none">${cal}</span><label class="inter"><input type="checkbox" ${c.includes(p)?'checked':''} onchange="cocher('applis_calmes',${js(p)},this.checked)"><i></i></label><span class="doux petit" style="flex:none">${nom}</span><label class="inter"><input type="checkbox" ${l.includes(p)?'checked':''} onchange="cocher('applis_liste',${js(p)},this.checked)"><i></i></label></div>`).join(''):`<div class="vide">${T('Entrée pour ajouter','Enter to add','Intro para añadir')} « ${esc(f)} »</div>`}
async function cocher(k,p,oui){const l=new Set(R()[k]||[]);oui?l.add(p):l.delete(p);await api('regler',{[k]:[...l]});E=await api('etat')}
async function ajouter(){let f=($('#cherche').value||'').trim().toLowerCase();if(!f)return;if(!f.endsWith('.exe'))f+='.exe';if(!PROGS.includes(f))PROGS.push(f);PROGS.sort();$('#cherche').value='';filtrer()}
const OUVERTS=new Set();function garderOuvert(d){d.open?OUVERTS.add(d.id):OUVERTS.delete(d.id)} /* une section ouverte le reste quand la page se redessine */
/* ---- « Parler à Claude » (page « question », refaite le 01/12/2026) ----
   Avant, toute la page était réécrite à chaque seconde : un clic tombait parfois entre deux dessins, les sections
   repliées se refermaient, tout apparaissait d'un coup. Maintenant : la page est construite une fois (pageTalk), puis
   chaque morceau est mis à jour à sa place (majTalk) ; ce qui apparaît ou disparaît glisse (blocs « .bloc »), les
   nouveaux messages et actions arrivent un par un, et prefers-reduced-motion coupe les animations. Hiérarchie : le champ
   et « Envoyer » d'abord ; « Reprendre » et « Arrêter l'IA » en dessous, de même taille ; puis les deux fils repliables
   (messages en bulles, actions en liste avec icônes), chacun seulement s'il a quelque chose à montrer. */
const REPLIS={msgs:true,acts:false}; /* ouvert ou fermé, gardé tant que la fenêtre est ouverte */
const CHEV='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>';
const MOINS_DE_MOUVEMENT=matchMedia('(prefers-reduced-motion: reduce)');
function cleTalk(){return L+'|'+((E&&E.seance&&E.seance.qui)||'')}
function repli(id,icone,titre,corps){return `<section class="carte t-repli ${REPLIS[id]?'ouvert':''}" id="r-${id}"><button class="t-tete" onclick="basculerRepli('${id}')" aria-expanded="${!!REPLIS[id]}"><span class="t-ic">${icone}</span><span class="t-titre">${titre}</span><span class="t-nb" id="nb-${id}">0</span><span class="t-chev">${CHEV}</span></button><div class="repliable"><div class="dedans">${corps}</div></div></section>`}
function basculerRepli(id){REPLIS[id]=!REPLIS[id];const r=$('#r-'+id);if(!r)return;r.classList.toggle('ouvert',REPLIS[id]);r.querySelector('.t-tete').setAttribute('aria-expanded',REPLIS[id])}
function montrerBloc(id,oui){const b=$('#'+id);if(!b)return;if(b.classList.contains('cache')===!oui)return;b.classList.toggle('cache',!oui);b.inert=!oui}
function pageTalk(){const qui=esc(E.seance.qui);
 return `<div id="talk" data-cle="${esc(cleTalk())}">
 <div class="entete"><button class="rond retour" onclick="aller('accueil')" title="${T('Retour','Back','Volver')}">←</button><div style="min-width:0"><h1>💬 ${T(`Parler à ${qui}`,`Talk with ${qui}`,`Hablar con ${qui}`)}</h1><div class="t-etat" id="t-etat"><i></i><span></span></div></div></div>
 <div class="bloc cache" id="b-attente"><div class="dedans"><div class="carte t-attente" id="t-attente"></div></div></div>
 <div class="bloc cache" id="b-vide"><div class="dedans"><div class="carte vide-etat"><div class="grand-icone" style="font-size:30px">💬</div><h2>${T('Aucune IA ne travaille','No AI is working','Ninguna IA está trabajando')}</h2><div class="doux">${T('Quand une IA pilote ce PC, tu peux lui écrire ici : elle reçoit ton message à sa prochaine action.','When an AI is controlling this PC, you can write to it here: it gets your message at its next action.','Cuando una IA controla este PC, puedes escribirle aquí: recibe tu mensaje en su próxima acción.')}</div></div></div></div>
 <div class="bloc cache" id="b-saisie"><div class="dedans"><div class="t-saisie-zone">
  <div class="carte t-saisie"><textarea id="reponse" rows="3" onkeydown="if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){event.preventDefault();envoyerTalk()}"></textarea>
  <div class="t-envoi"><span class="doux petit">🔒 ${T('Jamais de mot de passe ni de code ici','Never a password or a code here','Nunca una contraseña ni un código aquí')}</span><button class="b" id="t-envoyer" onclick="envoyerTalk()"><span class="ic">➤</span><span id="t-envoyer-lib">${T('Envoyer','Send','Enviar')}</span></button></div></div>
  <div class="t-secondaires" id="t-secondaires"></div></div></div></div>
 <div class="bloc cache" id="b-msgs"><div class="dedans">${repli('msgs','🗨️',T('Messages','Messages','Mensajes'),'<div class="fil-bulles" id="t-msgs"></div>')}</div></div>
 <div class="bloc cache" id="b-acts"><div class="dedans">${repli('acts','📋',T(`Ce que ${qui} a fait`,`What ${qui} did`,`Lo que ${qui} hizo`),'<ol class="t-acts" id="t-acts"></ol>')}</div></div>
 </div>`}
/* un texte qui change passe par un court fondu (pas de saut) */
function changerTexte(el,txt){if(!el||el.dataset.txt===txt)return;const premier=el.dataset.txt===undefined;el.dataset.txt=txt;
 if(premier||MOINS_DE_MOUVEMENT.matches){el.textContent=txt;return}el.classList.add('fondu-t');setTimeout(()=>{el.textContent=el.dataset.txt;el.classList.remove('fondu-t')},140)}
function iconeAction(a){const t=String(a).toLowerCase();
 if(/^(commande|command|comando)/.test(t))return '⌨️';if(/^(à toi|your turn|te toca)/.test(t))return '✋';if(/^(demande|request|petición)/.test(t))return '🔔';
 if(/(ouvr|open|abr|va sur|go to)/.test(t))return '↗️';if(/(cliqu|click|puls)/.test(t))return '🖱️';if(/(écri|ecri|tape|type|escrib)/.test(t))return '✏️';
 if(/(lis|lit|lire|read|lee|regard|look|mir|cherch|search|busc)/.test(t))return '👁️';return '▸'}
function statutMessage(x,q,qui){if(x[2]==='remis')return ['ok','✓',T(`Remis à ${qui}`,`Delivered to ${qui}`,`Entregado a ${qui}`)];
 if(x[2]==='')return ['ok','✓',T('Réponse envoyée','Answer sent','Respuesta enviada')];
 if(!q.en_seance)return ['att','⏳',T('Pas remis : la session est finie','Not delivered: the session ended','No entregado: la sesión terminó')];
 if(q.ia_attend)return ['att','⏳',T('Envoi…','Sending…','Enviando…')];
 if(q.outil_en_cours)return ['att','⏳',T(`Sera remis à ${qui} à la fin de son action`,`Will reach ${qui} when its current action ends`,`Llegará a ${qui} al terminar su acción`)];
 return ['att','⏳',T(`Sera remis à ${qui} à sa prochaine action`,`Will reach ${qui} at its next action`,`Llegará a ${qui} en su próxima acción`)]}
function majMsgs(ech,q,qui){const c=$('#t-msgs');if(!c)return;if(c.children.length>ech.length)c.innerHTML='';
 ech.forEach((x,i)=>{let r=c.children[i];
  if(!r){r=document.createElement('div');r.className='t-ech arrive';
   r.innerHTML=(x[0]?`<div class="t-qui">❓ ${T(`${esc(qui)} a demandé`,`${esc(qui)} asked`,`${esc(qui)} preguntó`)}</div><div class="bul ia">${esc(x[0])}</div>`:'')+`<div class="bul moi">${esc(x[1])}</div><div class="t-statut"><span class="i"></span><span class="t"></span></div>`;
   c.append(r)}
  const [cl,ic,txt]=statutMessage(x,q,qui),st=r.querySelector('.t-statut');if(st.dataset.cle!==cl+txt){st.dataset.cle=cl+txt;st.className='t-statut '+cl;st.querySelector('.i').textContent=ic;changerTexte(st.querySelector('.t'),txt)}});
 const nb=$('#nb-msgs');if(nb)nb.textContent=ech.length}
function majActs(s){const c=$('#t-acts');if(!c)return;const ann=s.annonces||[],premier=s.premier||1;
 const voulus=new Set(ann.map((a,i)=>String(premier+i)));[...c.children].forEach(li=>{if(!voulus.has(li.dataset.n))li.remove()});
 const la=new Set([...c.children].map(li=>li.dataset.n));
 ann.forEach((a,i)=>{const n=String(premier+i);if(la.has(n))return;const li=document.createElement('li');li.className='t-act arrive';li.dataset.n=n;
  li.innerHTML=`<span class="t-ic">${iconeAction(a)}</span><span class="t-txt">${esc(a)}</span><span class="t-num">${n}</span>`;c.prepend(li)}); /* la plus récente en haut */
 [...c.children].forEach((li,i)=>li.classList.toggle('derniere',i===0&&!!s.active));
 const nb=$('#nb-acts');if(nb)nb.textContent=ann.length?premier+ann.length-1:0}
function majTalk(){if(!$('#talk')||!E)return;const q=E.question||{},s=E.seance||{},qui=s.qui||'',Q=esc(qui),cmd=E.commande||{};
 /* l'état, en une ligne, avec quand le message arrivera */
 const quand=q.ia_attend?T('Ton message lui arrive tout de suite.','Your message reaches it right away.','Tu mensaje le llega enseguida.')
  :q.outil_en_cours?T('Ton message lui arrivera à la fin de son action en cours.','Your message will reach it when its current action ends.','Tu mensaje le llegará al terminar su acción actual.')
  :T('Ton message lui arrivera à sa prochaine action.','Your message will reach it at its next action.','Tu mensaje le llegará en su próxima acción.');
 let pt='',txt;
 if(!q.en_seance)txt=T('Aucune IA ne travaille en ce moment.','No AI is working right now.','Ninguna IA está trabajando ahora.');
 else if(q.attend){pt='att';txt=T(`${qui} attend ta réponse.`,`${qui} is waiting for your answer.`,`${qui} espera tu respuesta.`)}
 else if(q.pause==='a_toi'){pt='att';txt=(cmd.attend?T(`${qui} attend ton ▶ pour une commande.`,`${qui} is waiting for your ▶ on a command.`,`${qui} espera tu ▶ para un comando.`):T(`${qui} attend ton geste.`,`${qui} is waiting for your gesture.`,`${qui} espera tu gesto.`))+' '+quand}
 else if(s.demande){pt='att';txt=T(`${qui} attend ton accord dans la bulle.`,`${qui} is waiting for your consent in the bubble.`,`${qui} espera tu permiso en la burbuja.`)+' '+quand}
 else if(q.en_pause){pt='att';txt=(q.pause==='manuelle'?T(`${qui} est en pause pendant que tu écris.`,`${qui} is paused while you write.`,`${qui} está en pausa mientras escribes.`):T(`${qui} est en pause.`,`${qui} is paused.`,`${qui} está en pausa.`))+' '+quand}
 else{pt='ia';txt=(q.ia_attend?T(`${qui} attend.`,`${qui} is waiting.`,`${qui} espera.`):q.outil_en_cours?T(`${qui} agit.`,`${qui} is acting.`,`${qui} está actuando.`):T(`${qui} réfléchit.`,`${qui} is thinking.`,`${qui} está pensando.`))+' '+quand}
 const et=$('#t-etat');if(et){et.querySelector('i').className=pt;changerTexte(et.querySelector('span'),txt)}
 /* ce qui t'attend : sa question, son « À toi », une commande */
 let cle='',html='';
 if(q.attend){cle='q'+q.num;const num=['①','②','③','④','⑤','⑥'];
  html=`<div class="etiquette">❓ ${T('Sa question','Its question','Su pregunta')}</div><div class="qtexte">${esc(q.texte)}</div>${(q.choix||[]).length?`<div class="choix-liste">${q.choix.map((c,i)=>`<button class="b second choix" onclick="choisir(${i})"><span class="num">${num[i]||'•'}</span>${esc(c)}</button>`).join('')}</div>`:''}<div class="doux petit">${T('Choisis une réponse, ou écris la tienne ci-dessous.','Pick an answer, or write your own below.','Elige una respuesta o escribe la tuya abajo.')}</div>`}
 else if(q.pause==='a_toi'&&cmd.attend){cle='c'+cmd.id;
  html=`<div class="etiquette">⌨️ ${T('Commande à autoriser','Command to allow','Comando por autorizar')}</div><div class="doux">${T(`${Q} veut lancer une commande sur ce PC. Lis-la avant de l'autoriser.`,`${Q} wants to run a command on this PC. Read it before allowing it.`,`${Q} quiere ejecutar un comando en este PC. Léelo antes de autorizarlo.`)}</div><div class="boutons"><button class="b" onclick="aller('commande')">👁️ ${T('Voir la commande','See the command','Ver el comando')}</button></div>`}
 else if(q.pause==='a_toi'){cle='a'+q.a_toi;
  html=`<div class="etiquette">✋ ${T('À toi','Your turn','Te toca')}</div><div class="qtexte">${esc(q.a_toi)}</div><div class="doux petit">${T('Fais-le, puis appuie sur ▶. Si quelque chose bloque, écris-le ci-dessous : il le reçoit tout de suite.','Do it, then press ▶. If something blocks you, write it below: it gets it right away.','Hazlo y pulsa ▶. Si algo te bloquea, escríbelo abajo: lo recibe enseguida.')}</div><div class="boutons"><button class="b" onclick="action('pause')">▶ ${T('C\'est fait','Done','Hecho')}</button></div>`}
 const at=$('#t-attente');if(at&&at.dataset.cle!==cle){if(cle){at.innerHTML=html;at.classList.remove('arrive');void at.offsetWidth;at.classList.add('arrive')}at.dataset.cle=cle}
 montrerBloc('b-attente',!!cle);
 const ech=q.echanges||[];
 montrerBloc('b-vide',!q.en_seance&&!ech.length);
 montrerBloc('b-saisie',!!q.en_seance);
 const r=$('#reponse');if(r){const ph=q.attend?T('Ta réponse…','Your answer…','Tu respuesta…'):T(`Une question, une précision pour ${qui}… (Ctrl+Entrée pour envoyer)`,`A question or a detail for ${qui}… (Ctrl+Enter to send)`,`Una pregunta o una precisión para ${qui}… (Ctrl+Intro para enviar)`);if(r.placeholder!==ph)r.placeholder=ph}
 changerTexte($('#t-envoyer-lib'),q.attend?T('Répondre','Answer','Responder'):T('Envoyer','Send','Enviar'));
 /* les deux actions secondaires, de même taille, toujours dans le même ordre */
 const sec=[];if(q.en_seance&&q.en_pause&&!q.attend&&q.pause!=='a_toi')sec.push(`<button class="b second" onclick="action('reprendre')">▶ ${q.pause==='manuelle'?T('Reprendre sans écrire','Resume without writing','Reanudar sin escribir'):T('Reprendre','Resume','Reanudar')}</button>`);
 if(q.en_seance)sec.push(`<button class="b second danger-texte" onclick="action('arreter')">■ ${T('Arrêter l\'IA','Stop the AI','Detener la IA')}</button>`);
 const sc=$('#t-secondaires'),cs=sec.join('');if(sc&&sc.dataset.cle!==cs){sc.dataset.cle=cs;sc.innerHTML=cs}
 majMsgs(ech,q,qui);montrerBloc('b-msgs',ech.length>0);
 majActs(s);montrerBloc('b-acts',(s.annonces||[]).length>0)}
let envoiEnCours=false;
async function envoyerTalk(choisi){const q=E.question||{},r=$('#reponse'),t=(choisi||(r&&r.value)||'').trim(),qui=E.seance.qui;
 if(!t){if(r){r.focus();r.classList.remove('secoue');void r.offsetWidth;r.classList.add('secoue')}return}
 if(envoiEnCours)return;envoiEnCours=true;const b=$('#t-envoyer');if(b){b.disabled=true;b.classList.add('envoi')}
 let x;try{x=await api('action',q.attend?{quoi:'repondre_question',texte:t}:{quoi:'ecrire_ia',texte:t})}catch(e){x={erreur:T('Pocketgeist ne répond pas.','Pocketgeist is not answering.','Pocketgeist no responde.')}}
 envoiEnCours=false;if(b){b.disabled=false;b.classList.remove('envoi')}
 if(x&&x.erreur){toast('⚠ '+(x.erreur==='plus de question'?T('La question n\'attend plus de réponse.','The question no longer needs an answer.','La pregunta ya no espera respuesta.'):x.erreur));return}
 if(r)r.value='';
 REPLIS.msgs=true;const rm=$('#r-msgs');if(rm){rm.classList.add('ouvert');rm.querySelector('.t-tete').setAttribute('aria-expanded',true)}
 toast('✓ '+(q.attend?T(`Réponse envoyée à ${qui}`,`Answer sent to ${qui}`,`Respuesta enviada a ${qui}`):T(`Envoyé à ${qui}`,`Sent to ${qui}`,`Enviado a ${qui}`)),2200);
 await rafraichir(false);
 const der=$('#t-msgs')&&$('#t-msgs').lastElementChild;if(der)der.scrollIntoView({block:'nearest',behavior:MOINS_DE_MOUVEMENT.matches?'auto':'smooth'})}
function choisir(i){const c=((E.question||{}).choix||[])[i];if(c==null)return;const r=$('#reponse'),plus=(r&&r.value||'').trim();envoyerTalk(plus?c+' — '+plus:c)} /* un appui l'envoie tout de suite */
const ecrireIA=()=>envoyerTalk(),repondreQ=c=>envoyerTalk(c); /* anciens noms */
async function envoyer(){const t=$('#ordre').value.trim();if(!t||A().en_cours)return;$('#ordre').value='';await asst({quoi:'envoyer',texte:t})}
function confirmer(q,f){const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${q}</h3><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="oui">${T('Effacer','Delete','Borrar')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>d.remove();d.querySelector('#oui').onclick=()=>{d.remove();f()}}
function proposerTuto(){const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${T('Découvrir Pocketgeist ?','Discover Pocketgeist?','¿Descubrir Pocketgeist?')}</h3><div class="doux">${T('Veux-tu découvrir Pocketgeist en deux minutes ? Il te guide lui-même, étape par étape, par le texte sous la bulle. Tu pourras le refaire depuis les Réglages, Aide.','Would you like to discover Pocketgeist in two minutes? It guides you step by step with the text under the bubble. You can replay it from Settings, Help.','¿Quieres descubrir Pocketgeist en dos minutos? Te guía paso a paso con el texto bajo la burbuja.')}</div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Plus tard','Later','Más tarde')}</button><button class="b" id="oui">${T('Lancer le tutoriel','Start the tutorial','Iniciar el tutorial')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>d.remove();d.querySelector('#oui').onclick=()=>{d.remove();action('tutoriel')}}

// ---- Mon cloud (01/12/2026) : relier par code, ouvrir, changer ----
/* ---- Navigateur de ce PC, en séances (16/12/2026) : chacune son profil (connexions aux sites séparées) ---- */
const NAVS={brave:'Brave',edge:'Microsoft Edge',chrome:'Google Chrome'};
const NV={d:null,t:0,en_cours:false};
async function lireNav(){NV.en_cours=true;try{NV.d=await api('navigateur',{quoi:'liste'})}catch(e){NV.d=null}NV.en_cours=false;NV.t=Date.now();if(page==='appareils')dessiner(false);if(FN.ouverte)feuilleSeances()}
const FN={ouverte:false}; /* la feuille des séances est ouverte : elle suit les changements */
function seancesNav(){return ((NV.d||{}).seances||[]).map((s,i)=>({...s,i})).sort((a,b)=>(b.vue||0)-(a.vue||0))}
/* « Ouvrir » : la dernière séance utilisée, tout de suite (créée la première fois) */
async function ouvrirNavigateur(){if(!NV.d)await lireNav();const l=seancesNav();l.length?navAction('ouvrir',l[0].i):navAction('creer')}
function feuilleSeances(){const d=NV.d||{installes:[],choisi:'edge'},l=seancesNav();if(!NV.d&&!NV.en_cours)lireNav();
 const lignes=l.map(s=>`<div class="ligne-appareil">${ic('globe')}<div class="t"><b>${esc(s.nom)}</b></div>
  <button class="b mini" onclick="navAction('ouvrir',${s.i})">↗ ${T('Ouvrir','Open','Abrir')}</button><button class="b second mini" title="${T('Renommer ou supprimer','Rename or delete','Renombrar o eliminar')}" onclick="feuilleSeance(${s.i})">⋯</button></div>`).join('');
 const opts=['brave','edge','chrome'].map(n=>[n,NAVS[n],(d.installes||[]).includes(n)?'':T('Pas installé','Not installed','No instalado')]);
 if(!R().navigateur&&d.choisi)R().navigateur=d.choisi;
 feuille(`<h3>${T('Navigateur de Pocketgeist','Pocketgeist\'s browser','Navegador de Pocketgeist')}</h3><div class="doux petit">${T('L\'IA peut y travailler sans toucher à ton navigateur habituel. Chaque session a ses propres comptes.','The AI can work in this browser without touching your usual one. Each session has its own accounts.','La IA puede trabajar en él sin tocar tu navegador habitual. Cada sesión tiene sus propias cuentas.')}</div>
 ${lignes}<div class="boutons"><button class="b second" onclick="navAction('creer')">${ic('plus')} ${T('Nouvelle session vierge','New blank session','Nueva sesión en blanco')}</button></div>
 <div class="titre-champ">${T('Navigateur utilisé','Browser used','Navegador usado')}</div>${choix('navigateur',opts)}
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`);FN.ouverte=true}
async function navAction(quoi,i,extra){const s=((NV.d||{}).seances||[])[i]||{};let r;try{r=await api('navigateur',{quoi,id:s.id||'',...(extra||{})})}catch(e){r=null}
 if(r){NV.d=r;NV.t=Date.now()}if(quoi==='ouvrir'||quoi==='creer')fermerFeuille();dessiner(false);
 if(r&&r.erreur==='absent'){const nom=NAVS[r.navigateur]||r.navigateur;
  feuille(`<h3>${esc(T(nom+' n\'est pas installé',nom+' is not installed',nom+' no está instalado'))}</h3><div class="doux">${T('Télécharge-le depuis son site officiel et installe-le, puis rouvre la session. Ou choisis un autre navigateur dans la liste.','Download it from its official site and install it, then open the session again. Or choose another browser in the list.','Descárgalo de su sitio oficial e instálalo, y vuelve a abrir la sesión. O elige otro navegador de la lista.')}</div>
  <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button><button class="b" onclick="api('navigateur',{quoi:'telecharger',nom:${js(r.navigateur)}});fermerFeuille()">${ic('telecharger')} ${T('Page de téléchargement','Download page','Página de descarga')}</button></div>`)}
 else if(r&&r.erreur==='ouverte')toast('⚠ '+T('Ferme d\'abord la fenêtre de cette session.','Close this session\'s window first.','Cierra primero la ventana de esta sesión.'),5000);
 else if(r&&r.ok)toast('↗ '+T('La session s\'ouvre…','The session is opening…','La sesión se abre…'),2000)}
function feuilleSeance(i){const s=((NV.d||{}).seances||[])[i];if(!s)return;FN.ouverte=false;
 feuille(`<h3>${esc(s.nom)}</h3><div class="titre-champ">${T('Nom de la session','Session name','Nombre de la sesión')}</div><input type="text" id="nv_nom" value="${esc(s.nom)}" maxlength="40" onkeydown="if(event.key==='Enter'){navAction('renommer',${i},{nom:this.value}).then(feuilleSeances)}">
 <div class="actions"><button class="b danger" onclick="feuilleSupprimerSeance(${i})">${ic('corbeille')} ${T('Supprimer','Delete','Eliminar')}</button><button class="b" onclick="navAction('renommer',${i},{nom:$('#nv_nom').value}).then(feuilleSeances)">${ic('valider')} ${T('Enregistrer','Save','Guardar')}</button></div>`)}
function feuilleSupprimerSeance(i){const s=((NV.d||{}).seances||[])[i];if(!s)return;
 feuille(`<h3>${esc(T('Supprimer « '+s.nom+' » ?','Delete “'+s.nom+'”?','¿Eliminar «'+s.nom+'»?'))}</h3><div class="doux">${T('Ses connexions aux sites, son historique et ses cookies sont effacés. Les fichiers téléchargés restent.','Its sign-ins to websites, history and cookies are erased. Downloaded files stay.','Se borran sus inicios de sesión, su historial y sus cookies. Los archivos descargados se quedan.')}</div>
 <div class="actions"><button class="b second" onclick="feuilleSeances()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" onclick="navAction('supprimer',${i}).then(feuilleSeances)">${ic('corbeille')} ${T('Supprimer','Delete','Eliminar')}</button></div>`)}
/* ---- Compte Pocketgeist (16/12/2026) : e-mail + code reçu par mail ; les appareils du compte se voient ---- */
const CPT={d:null,t:0,en_cours:false};
async function lireCompte(){CPT.en_cours=true;try{CPT.d=await api('connecteur',{quoi:'compte_appareils'})}catch(e){CPT.d={erreur:'reseau'}}CPT.en_cours=false;CPT.t=Date.now();if(page==='appareils'||page==='reglages')dessiner(false)}
function suivreCompte(){if((E.compte||'')&&!CPT.en_cours&&Date.now()-CPT.t>30000)lireCompte()}
function nomAppareil(a){return a.nom||T('Appareil sans nom','Unnamed device','Dispositivo sin nombre')}
function erreurCompte(e){return ({adresse:T('Cette adresse e-mail n\'est pas valable.','This email address is not valid.','Esta dirección de correo no es válida.'),
 code:T('Code faux ou expiré.','Wrong or expired code.','Código incorrecto o caducado.'),trop:T('Trop de demandes : réessaie dans une heure.','Too many requests: try again in an hour.','Demasiadas solicitudes: vuelve a intentarlo dentro de una hora.'),
 envoi:T('L\'e-mail n\'a pas pu partir : réessaie plus tard.','The email could not be sent: try again later.','No se ha podido enviar el correo: inténtalo más tarde.')})[e]
 ||T('Pas de réponse du serveur de Pocketgeist : vérifie la connexion à Internet.','No answer from the Pocketgeist server: check your Internet connection.','Sin respuesta del servidor de Pocketgeist: comprueba la conexión a Internet.')}
/* Réglages → Compte : le seul endroit où il se gère (adresse, noms, retirer, se déconnecter) ; s'en servir, c'est l'onglet Appareils */
function carteCompte(){const c=E.compte||'',titre='';
 if(!c)return titre+`<div class="carte"><div class="doux petit">${T('Une adresse e-mail relie tes téléphones, tes PC et ton serveur.','One email address links your phones, PCs and server.','Un correo electrónico vincula tus teléfonos, PC y servidor.')}</div>
 <div class="boutons"><button class="b" onclick="feuilleCompte()">${ic('compte')} ${T('Se connecter','Sign in','Iniciar sesión')}</button></div></div>`;
 suivreCompte();const d=CPT.d||{},l=d.appareils||[];
 const liste=d.erreur?`<div class="doux petit">${esc(erreurCompte(d.erreur))}</div>`:!CPT.d?`<div class="doux petit">${T('Recherche des appareils du compte…','Looking for the account\'s devices…','Buscando los dispositivos de la cuenta…')}</div>`:
  l.map((a,i)=>({...a,i})).sort((a,b)=>!!b.moi-!!a.moi).map(a=>`<div class="ligne-appareil">${ic(a.genre==='pc'?'pc':a.genre==='cloud'?'nas':'tel')}<div class="t"><b>${esc(nomAppareil(a))}</b>${a.moi?`<span>${T('Ce PC','This PC','Este PC')}</span>`:''}</div><button class="b second mini" onclick="feuilleRenommer(${a.i})">${ic('crayon')} ${T('Renommer','Rename','Renombrar')}</button>${a.moi?'':`<button class="b second mini" onclick="feuilleRetirerAppareil(${a.i})">✕ ${T('Retirer','Remove','Quitar')}</button>`}</div>`).join('');
 return titre+`<div class="carte"><div class="compte-connecte"><span class="pastille ok"></span>${T('Connecté','Signed in','Sesión iniciada')} : <b>${esc(c)}</b></div>${liste}
 <div class="boutons"><button class="b second" onclick="feuilleDeconnexion()">${ic('sortie')} ${T('Se déconnecter','Sign out','Cerrar sesión')}</button></div></div>`}
/* ---- Appareils (27/12/2026) : tout ce que la personne peut utiliser d'ici, une carte par appareil ---- */
function pageAppareils(){const c=E.compte||'',m=E.moncloud||{},v=E.ecran||{};suivreCompte();if(!NV.d&&!NV.en_cours)lireNav();
 const d=c?(CPT.d||{}):{},l=(d.appareils||[]).map((a,i)=>({...a,i})),moi=l.find(a=>a.moi),nuages=l.filter(a=>a.genre==='cloud'),autres=l.filter(a=>!a.moi&&a.genre!=='cloud');
 const nav=T('Navigateur','Browser','Navegador'),tel=T('Téléphone','Phone','Teléfono');
 const pareil=(a,n)=>String(a||'').toLowerCase()===String(n||'').toLowerCase();
 /* le navigateur de l'IA, quand il n'est pas celui d'un cloud déjà dans la liste */
 const nomIA=!m.relie&&v.adresse?(v.nom||nomCloud()):'';
 const but=(icone,txt,clic)=>`<button onclick="${clic}">${ic(icone)}${txt}</button>`;
 const carte=(genre,nom,ok,options,...b)=>`<div class="ca ${ok?genre:'hl'}"><div class="n">${ic(genre==='cloud'?'nas':genre==='pc'?'pc':'tel')}<b>${esc(nom)}</b>${ok?'':`<span>${T('Hors ligne','Offline','Desconectado')}</span>`}${options?`<button class="pts" title="${T('Options','Options','Opciones')}" onclick="${options}">${ic('points')}</button>`:''}</div>${b.some(Boolean)?`<div class="a">${b.filter(Boolean).join('')}</div>`:''}</div>`;
 const direct=!!m.relie,ia=nomIA?but('ia',T('Navigateur IA','AI browser','Navegador IA'),"aller('ecran')"):'',cartes=[],ranger=(cle,html)=>cartes.push([cle,html]);
 for(const a of nuages){const d2=direct&&pareil(a.nom,m.nom)&&!a.en_ligne,clic=q=>d2?`ouvrirMC('${q}')`:`ouvrirCloudCompte(${a.i},'${q}')`;
  ranger(a.id,carte('cloud',nomAppareil(a),a.en_ligne||d2,`feuilleAppareil(${a.i})`,but('globe',nav,clic('navigateur')),but('tel',tel,clic('telephone')),nomIA&&pareil(a.nom,nomIA)?ia:''))}
 if(direct&&!nuages.some(a=>pareil(a.nom,m.nom)))ranger('cloud-direct',carte('cloud',nomCloud(),true,'feuilleCloud()',but('globe',nav,"ouvrirMC('navigateur')"),but('tel',tel,"ouvrirMC('telephone')")));
 if(nomIA&&!nuages.some(a=>pareil(a.nom,nomIA)))ranger('navigateur-ia',carte('cloud',nomIA,true,'feuilleCloud()',ia));
 for(const a of autres.sort((x,y)=>!!y.en_ligne-!!x.en_ligne))ranger(a.id,carte(a.genre==='pc'?'pc':'tel',nomAppareil(a),a.en_ligne,`feuilleAppareil(${a.i})`,but('ecran',T('Écran','Screen','Pantalla'),a.partage?`ouvrirCloudCompte(${a.i})`:`pasAutorise(${a.i})`)));
 const plus=[];if(!c)plus.push(['compte',T('Connecter tes appareils','Connect your devices','Conectar tus dispositivos'),'feuilleCompte()']);else plus.push(['plus',T('Ajouter un appareil','Add a device','Añadir un dispositivo'),'feuilleAjouter()']);
 if(!nuages.length&&!direct&&!m.distant)plus.push(['nas',T('Relier mon cloud','Link my cloud','Vincular mi nube'),'feuilleRelier()']);
 return entete(T('Appareils','Devices','Dispositivos'))+(d.erreur?`<div class="carte doux petit">⚠ ${esc(erreurCompte(d.erreur))}</div>`:'')+
  `<h6 class="sec">${T('Cet appareil','This device','Este dispositivo')}</h6><div class="grille-a">${carte('pc',moi?nomAppareil(moi):E.nom_pc||T('Ce PC','This PC','Este PC'),true,'feuilleIci()')}</div>
  <h6 class="sec">${T('Autres appareils','Other devices','Otros dispositivos')}</h6>${cartes.length?`<div class="grille-a" id="autres-a">${rangerCartes(cartes).map(([k,h])=>h.replace('<div class="ca',`<div${cartes.length>1?' draggable="true"':''} data-cle="${esc(k)}" class="ca`)).join('')}</div>`:''}<div class="menu-r etroit">${plus.map(([i,t,k])=>`<button class="lm" onclick="${k}">${ic(i)}<b>${t}</b>${ic('chevron')}</button>`).join('')}</div>`}
/* l'ordre des cartes : glisser, ou « Avancer » et « Reculer » sous « ⋯ » ; gardé sur ce PC ; un nouvel appareil va à la fin */
const ordreA=()=>R().ordre_appareils||[];
function rangerCartes(l){const o=ordreA(),n=k=>{const i=o.indexOf(k);return i<0?o.length:i};return l.map((x,i)=>[x,i]).sort((x,y)=>n(x[0][0])-n(y[0][0])||x[1]-y[1]).map(x=>x[0])}
const clesA=()=>[...document.querySelectorAll('#autres-a .ca')].map(c=>c.dataset.cle);
/* un appareil absent de l'écran garde sa place, juste après celui qu'il suivait */
function garderOrdre(cles){const r=[...cles],o=ordreA();o.forEach((k,i)=>{if(!r.includes(k))r.splice(i?r.indexOf(o[i-1])+1:0,0,k)});E.reglages.ordre_appareils=r;dessiner(true);api('regler',{ordre_appareils:r})}
function deplacerA(cle,pas){fermerFeuille();const l=clesA(),i=l.indexOf(cle),j=i+pas;if(i<0||j<0||j>=l.length)return;l.splice(i,1);l.splice(j,0,cle);garderOrdre(l)}
function boutonsOrdre(cle){const l=clesA(),i=l.indexOf(cle),b=(pas,icone,t)=>i<0||!l[i+pas]?'':`<button class="b second ligne-choix" onclick="deplacerA(${js(cle)},${pas})">${ic(icone)} ${t}</button>`;return b(-1,'haut',T('Avancer d\'une place','Move forward','Adelantar un puesto'))+b(1,'bas',T('Reculer d\'une place','Move back','Atrasar un puesto'))}
let tenueA=null;
document.addEventListener('dragstart',e=>{const c=e.target.closest&&e.target.closest('#autres-a .ca');if(!c)return;tenueA=c;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain','');setTimeout(()=>c.classList.add('tenue'),0)});
document.addEventListener('dragover',e=>{if(!tenueA)return;e.preventDefault();e.dataTransfer.dropEffect='move';
 const c=e.target.closest&&e.target.closest('#autres-a .ca');if(!c||c===tenueA||c.dataset.bouge)return;
 const l=[...c.parentNode.children],avant=new Map(l.map(x=>[x,x.getBoundingClientRect()]));
 if(l.indexOf(c)>l.indexOf(tenueA))c.after(tenueA);else c.before(tenueA);
 for(const x of l){if(x===tenueA)continue;const a=avant.get(x),b=x.getBoundingClientRect();if(a.left===b.left&&a.top===b.top)continue;x.dataset.bouge=1;
  x.animate([{transform:`translate(${a.left-b.left}px,${a.top-b.top}px)`},{transform:'none'}],{duration:180,easing:'ease-out'}).onfinish=()=>delete x.dataset.bouge}});
document.addEventListener('drop',e=>{if(tenueA)e.preventDefault()});
document.addEventListener('dragend',()=>{if(!tenueA)return;tenueA.classList.remove('tenue');tenueA=null;garderOrdre(clesA())});
/* « ⋯ » : les options d'un appareil ; celles de ce PC : qui peut le piloter, ses séances, son nom */
function feuilleIci(){const l=((CPT.d||{}).appareils||[]),i=l.findIndex(a=>a.moi);
 feuille(`<h3>${esc(i>=0?nomAppareil(l[i]):E.nom_pc||T('Ce PC','This PC','Este PC'))}</h3>${E.compte?`<div id="ici-partage">${partageIci()}</div>`:''}
 <button class="b second ligne-choix" onclick="feuilleSeances()">${ic('globe')} ${T('Navigateur de Pocketgeist','Pocketgeist\'s browser','Navegador de Pocketgeist')}</button>${i>=0?`<button class="b second ligne-choix" onclick="feuilleRenommer(${i})">${ic('crayon')} ${T('Renommer','Rename','Renombrar')}</button>`:''}
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
function partageIci(){return inter('partage_actif',T('Mes autres appareils peuvent piloter ce PC','My other devices can control this PC','Mis otros dispositivos pueden controlar este PC'),T('Depuis un autre appareil connecté à ton compte. Une demande s\'affiche ici à chaque fois. Écran principal seulement.','From another device signed in to your account. A request appears here each time. Main screen only.','Desde otro dispositivo conectado a tu cuenta. Cada vez aparece aquí una solicitud. Solo la pantalla principal.'))+
 (R().partage_actif?inter('partage_sans_demander',T('Sans demander','Without asking','Sin preguntar'),T('Pour piloter ce PC quand personne n\'est devant.','To control this PC when nobody is in front of it.','Para controlar este PC cuando no hay nadie delante.')):'')}
function feuilleAppareil(i){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;feuille(`<h3>${esc(nomAppareil(a))}</h3><button class="b second ligne-choix" onclick="feuilleRenommer(${i})">${ic('crayon')} ${T('Renommer','Rename','Renombrar')}</button>${boutonsOrdre(a.id)}<button class="b second ligne-choix danger-texte" onclick="feuilleRetirerAppareil(${i})">${ic('corbeille')} ${T('Retirer du compte','Remove from account','Quitar de la cuenta')}</button><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
function dire(titre,texte){feuille(`<h3>${titre}</h3><div class="doux">${texte}</div><div class="actions"><button class="b" onclick="fermerFeuille()">OK</button></div>`)}
function pasAutorise(i){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;if(!a.en_ligne)return dire(esc(nomAppareil(a)),T('Cet appareil n\'est pas en ligne : allume-le, puis réessaie.','This device is not online: turn it on, then try again.','Este dispositivo no está en línea: enciéndelo y vuelve a intentarlo.'));
 dire(T('Pas encore autorisé','Not allowed yet','Aún sin permiso'),T('Sur cet appareil, dans Pocketgeist : Appareils → « ⋯ » → « Mes autres appareils peuvent piloter… ».','On that device, in Pocketgeist: Devices → “⋯” → “My other devices can control…”.','En ese dispositivo, en Pocketgeist: Dispositivos → «⋯» → «Mis otros dispositivos pueden controlar…».'))}
function feuilleAjouter(){dire(T('Ajouter un appareil','Add a device','Añadir un dispositivo'),esc(T('Installe Pocketgeist sur l\'autre appareil, puis connecte-toi avec la même adresse ('+E.compte+') dans son onglet Appareils.','Install Pocketgeist on the other device, then sign in with the same address ('+E.compte+') in its Devices tab.','Instala Pocketgeist en el otro dispositivo y conéctate con la misma dirección ('+E.compte+') en su pestaña Dispositivos.')))}
/* Réglages → Avancé : le cloud relié par code (celui dont l'IA se sert depuis ce PC) */
function carteCloud(){const m=E.moncloud||{},a=m.adresse||m.distant||'';
 return groupe(T('Mon cloud','My cloud','Mi nube'),`<button class="lm" onclick="${a?'feuilleCloud()':'feuilleRelier()'}">${ic('nas')}<b>${a?`${esc(nomCloud())}<small>${esc(a)}</small>`:T('Relier mon cloud','Link my cloud','Vincular mi nube')}</b><span>${a?T('Relié','Linked','Vinculada'):''}</span>${ic('chevron')}</button>`)}
function feuilleRenommer(i){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;window.cpRenommer=a.id;
 feuille(`<h3>${T('Renommer','Rename','Renombrar')}</h3><div class="doux">${T('Ce nom s\'affiche sur tous tes appareils.','This name appears on all your devices.','Este nombre aparece en todos tus dispositivos.')}</div>
 <div class="titre-champ">${T('Nom de l\'appareil','Device name','Nombre del dispositivo')}</div><input type="text" id="cp_nom" value="${esc(a.nom||'')}" maxlength="40" autocomplete="off" spellcheck="false" onkeydown="if(event.key==='Enter')renommerAppareil()">
 <div class="erreur" id="cp_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="cp_ok" onclick="renommerAppareil()">${ic('valider')} ${T('Enregistrer','Save','Guardar')}</button></div>`);
 setTimeout(()=>{const n=$('#cp_nom');n&&n.select()},260)}
async function renommerAppareil(){const nom=($('#cp_nom').value||'').trim(),b=$('#cp_ok');if(!nom)return;b.disabled=true;
 let r;try{r=await api('connecteur',{quoi:'compte_renommer',appareil:window.cpRenommer,nom})}catch(e){r={erreur:'reseau'}}
 b.disabled=false;if(!r||!r.ok){$('#cp_err').textContent=erreurCompte(r&&r.erreur);return}fermerFeuille();await lireCompte()}
async function ouvrirCloudCompte(i,vue){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;let r;try{r=await api('connecteur',{quoi:'compte_ouvrir',appareil:a.id,vue:vue||''})}catch(e){r={erreur:'reseau'}}
 if(r&&r.ok)toast('↗ '+T('Ouverture…','Opening…','Abriendo…'),2500);
 else toast(r&&r.erreur==='hors_ligne'?T('Cet appareil n\'est pas en ligne.','This device is not online.','Este dispositivo no está en línea.'):erreurCompte(r&&r.erreur))}
/* le partage de ce PC (16/12/2026) : la demande d'un autre appareil, et le bandeau « … voit ce PC » avec « Arrêter » */
let demandePartage=null;
function demanderPartage(de){if(demandePartage)return;const box=document.createElement('div');box.className='fond-modal';const q=esc(de);demandePartage=box;
 box.innerHTML=`<div class="modal"><h3>👁 ${T(`« ${q} » veut voir et piloter ce PC`,`“${q}” wants to see and control this PC`,`«${q}» quiere ver y controlar este PC`)}</h3><div class="doux">${T('Cet appareil fait partie de ton compte Pocketgeist. Tant qu\'il regarde, un bandeau le montre ici, avec « Arrêter ».','This device belongs to your Pocketgeist account. While it watches, a banner shows it here, with “Stop”.','Este dispositivo pertenece a tu cuenta de Pocketgeist. Mientras mira, un aviso lo muestra aquí, con «Detener».')}</div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">✕ ${T('Refuser','Decline','Rechazar')}</button><button class="b" id="oui">✓ ${T('Accepter','Accept','Aceptar')}</button></div></div>`;
 document.body.append(box);const fin=oui=>{api('partage',{quoi:'repondre',oui});box.remove();demandePartage=null};box.querySelector('#non').onclick=()=>fin(false);box.querySelector('#oui').onclick=()=>fin(true)}
function majPartage(){const p=E.partage||{},noms=p.noms||[];if(demandePartage&&!p.demande){demandePartage.remove();demandePartage=null}
 let b=$('#partage-bandeau');if(!noms.length){if(b){b.classList.remove('vu');setTimeout(()=>{if(!(E.partage||{}).noms?.length)b.remove()},220)}return}
 const txt=noms.length===1?T(`« ${noms[0]} » voit ce PC`,`“${noms[0]}” sees this PC`,`«${noms[0]}» ve este PC`):T(`${noms.map(n=>'« '+n+' »').join(' et ')} voient ce PC`,`${noms.map(n=>'“'+n+'”').join(' and ')} see this PC`,`${noms.map(n=>'«'+n+'»').join(' y ')} ven este PC`);
 if(!b){b=document.createElement('div');b.id='partage-bandeau';b.className='partage-bandeau';b.innerHTML=`<span></span><button class="b second mini">■ ${T('Arrêter','Stop','Detener')}</button>`;b.querySelector('button').onclick=async()=>{await api('partage',{quoi:'arreter'});rafraichir(true)};document.body.append(b);requestAnimationFrame(()=>b.classList.add('vu'))}
 b.querySelector('span').textContent='👁 '+txt}
function feuilleCompte(err,email){
 feuille(`<h3>${T('Se connecter','Sign in','Iniciar sesión')}</h3><div class="doux">${T('Tu vas recevoir un code par e-mail. Pas de mot de passe.','You will receive a code by email. No password.','Recibirás un código por correo. Sin contraseña.')}</div>
 <div class="titre-champ">${T('Adresse e-mail','Email address','Correo electrónico')}</div><input type="email" id="cp_email" value="${esc(email||'')}" autocomplete="email" spellcheck="false" onkeydown="if(event.key==='Enter')envoyerCodeCompte()">
 <div class="erreur" id="cp_err">${esc(err||'')}</div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="cp_ok" onclick="envoyerCodeCompte()">${ic('compte')} ${T('Recevoir un code','Get a code','Recibir un código')}</button></div>`);
 setTimeout(()=>{const c=$('#cp_email');c&&c.focus()},260)}
async function envoyerCodeCompte(){const email=($('#cp_email').value||'').trim(),b=$('#cp_ok');if(b)b.disabled=true;
 let r;try{r=await api('connecteur',{quoi:'compte_code',email})}catch(e){r={erreur:'reseau'}}
 if(b)b.disabled=false;if(r&&r.ok)feuilleCodeCompte(email,r.compte);else $('#cp_err').textContent=erreurCompte(r&&r.erreur)}
function feuilleCodeCompte(email,masque,err){
 feuille(`<h3>${T('Code reçu par e-mail','Code received by email','Código recibido por correo')}</h3><div class="doux">${esc(T('Code envoyé à ','Code sent to ','Código enviado a ')+masque)}. ${T('Valable 10 minutes. Regarde aussi dans les courriers indésirables.','Valid for 10 minutes. Check your spam folder too.','Válido 10 minutos. Mira también en el correo no deseado.')}</div>
 <div class="titre-champ">${T('Code','Code','Código')}</div><input type="text" id="cp_code" class="code" placeholder="000 000" inputmode="numeric" maxlength="7" autocomplete="one-time-code" oninput="this.value=this.value.replace(/\\D/g,'').slice(0,6).replace(/^(\\d{3})(\\d)/,'$1 $2')" onkeydown="if(event.key==='Enter')validerCodeCompte()">
 <div class="erreur" id="cp_err">${esc(err||'')}</div><div class="actions"><button class="b second" onclick="feuilleCompte('',${JSON.stringify(email).replace(/"/g,'&quot;')})">✕ ${T('Retour','Back','Volver')}</button><button class="b" id="cp_ok" onclick="validerCodeCompte()">✓ ${T('Se connecter','Sign in','Iniciar sesión')}</button></div>`);
 window.cpEmail=email;window.cpMasque=masque;setTimeout(()=>{const c=$('#cp_code');c&&c.focus()},260)}
async function validerCodeCompte(){const code=($('#cp_code').value||'').replace(/\s/g,''),b=$('#cp_ok');if(b)b.disabled=true;
 let r;try{r=await api('connecteur',{quoi:'compte_connexion',email:window.cpEmail,code})}catch(e){r={erreur:'reseau'}}
 if(b)b.disabled=false;if(r&&r.ok){CPT.d=null;CPT.t=0;fermerFeuille();await rafraichir(true);return}
 if(r&&r.erreur==='code'){$('#cp_err').textContent=erreurCompte('code');return}feuilleCompte(erreurCompte(r&&r.erreur),window.cpEmail)}
function feuilleDeconnexion(){feuille(`<h3>${T('Se déconnecter','Sign out','Cerrar sesión')}</h3><div class="doux">${T('Ce PC quitte le compte : il ne verra plus tes autres appareils, et eux ne le verront plus. Tu pourras te reconnecter avec un nouveau code.','This PC leaves the account: it will no longer see your other devices, and they will no longer see it. You can sign in again with a new code.','Este PC sale de la cuenta: ya no verá tus otros dispositivos, ni ellos a él. Podrás volver a entrar con un código nuevo.')}</div>
 <div class="erreur" id="cp_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="cp_ok" onclick="retirerCompte()">${ic('sortie')} ${T('Se déconnecter','Sign out','Cerrar sesión')}</button></div>`)}
function feuilleRetirerAppareil(i){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;window.cpRetirer=a.id;const nom=a.nom||T('Appareil sans nom','Unnamed device','Dispositivo sin nombre');
 feuille(`<h3>✕ ${T('Retirer du compte','Remove from account','Quitar de la cuenta')}</h3><div class="doux">${esc(T('« '+nom+' » quitte le compte : il ne verra plus tes autres appareils. Il pourra revenir avec un nouveau code.','“'+nom+'” leaves the account: it will no longer see your other devices. It can come back with a new code.','«'+nom+'» sale de la cuenta: ya no verá tus otros dispositivos. Podrá volver con un código nuevo.'))}</div>
 <div class="erreur" id="cp_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="cp_ok" onclick="retirerCompte(window.cpRetirer)">✕ ${T('Retirer','Remove','Quitar')}</button></div>`)}
async function retirerCompte(appareil){const b=$('#cp_ok');if(b)b.disabled=true;let r;try{r=await api('connecteur',{quoi:'compte_retirer',appareil:appareil||''})}catch(e){r={erreur:'reseau'}}
 if(b)b.disabled=false;if(!r||!r.ok){$('#cp_err').textContent=erreurCompte(r&&r.erreur);return}CPT.d=null;CPT.t=0;fermerFeuille();await rafraichir(true)}
function nomCloud(){const m=(E&&E.moncloud)||{};return m.nom||T('Mon cloud','My cloud','Mi nube')}
async function ouvrirMC(vue){const r=await api('moncloud',{quoi:'ouvrir',vue:vue||''});if(r&&r.erreur)toast(T('Mon cloud ne s\'ouvre pas : ','Mon cloud does not open: ','Mon cloud no se abre: ')+r.erreur);else toast('↗ '+T('Ouverture…','Opening…','Abriendo…'),2500)}
function ouvrirVue(){(E.moncloud||{}).relie?ouvrirMC():aller('ecran')}
/* la feuille du bas : monte avec une courte animation, se ferme par ✕ ou en touchant le fond */
function feuille(html){const vieille=$('#feuille');if(vieille){vieille.querySelector('.feuille').innerHTML='<div class="poignee"></div>'+html;return vieille}
 const f=document.createElement('div');f.className='fond-feuille';f.id='feuille';f.innerHTML=`<div class="feuille"><div class="poignee"></div>${html}</div>`;
 f.addEventListener('mousedown',e=>{if(e.target===f)fermerFeuille()});document.body.append(f);f.offsetHeight;f.classList.add('ouverte');return f}
function fermerFeuille(){FN.ouverte=false;const f=$('#feuille');if(!f)return;f.id='';f.classList.remove('ouverte');setTimeout(()=>f.remove(),260)}
addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#feuille'))fermerFeuille()});
function feuilleRelier(autre){const m=E.moncloud||{};
 feuille(`<h3>${T('Relier mon cloud','Link my cloud','Vincular mi nube')}</h3>
 ${autre?`<div class="volet"><div class="doux petit">${T('L\'adresse du navigateur de l\'IA et le jeton (fichier .env du kit, ligne JETON=).','The AI browser\'s address and the token (the kit\'s .env file, line JETON=).','La dirección del navegador de la IA y el token (archivo .env del kit, línea JETON=).')}</div>
  <div class="titre-champ">${T('Adresse du navigateur de l\'IA','AI browser address','Dirección del navegador de la IA')}</div><input type="text" id="mc_distant" placeholder="http://100.64.0.1:8043" value="${esc(m.distant||'')}" autocomplete="off" spellcheck="false">
  <div class="titre-champ">${T('Jeton','Token','Token')}</div><input type="password" id="mc_jeton" placeholder="${m.distant?T('Inchangé si vide','Unchanged if empty','Sin cambios si está vacío'):T('Jeton donné par l\'installation','Token given by the installation','Token dado por la instalación')}" autocomplete="off" onkeydown="if(event.key==='Enter')enregistrerMain()"></div>`
 :`<div class="volet"><div class="doux petit">${T('Sur ton serveur, l\'installation du kit affiche l\'adresse de Mon cloud et un code à 6 chiffres.','On your server, the kit\'s installation shows the Mon cloud address and a 6-digit code.','En tu servidor, la instalación del kit muestra la dirección de Mon cloud y un código de 6 cifras.')}</div>
  <div class="titre-champ">${T('Adresse de Mon cloud','Mon cloud address','Dirección de Mon cloud')}</div><input type="text" id="mc_adresse" placeholder="http://100.64.0.1:8045" value="${esc(m.adresse||'')}" autocomplete="off" spellcheck="false">
  <div class="titre-champ">${T('Code','Code','Código')}</div><input type="text" id="mc_code" class="code" placeholder="000 000" inputmode="numeric" maxlength="7" autocomplete="one-time-code" oninput="this.value=this.value.replace(/\\D/g,'').slice(0,6).replace(/^(\\d{3})(\\d)/,'$1 $2')" onkeydown="if(event.key==='Enter')relierCloud()"></div>`}
 <div class="erreur" id="mc_err"></div>
 <button class="lien-b" onclick="feuilleRelier(${!autre})">${autre?'🔢 '+T('Avec un code','With a code','Con un código'):'⌨ '+T('Autre façon : adresse et jeton','Other way: address and token','Otra forma: dirección y token')}</button>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button>${autre?`<button class="b" id="mc_ok" onclick="enregistrerMain()">${ic('valider')} ${T('Enregistrer','Save','Guardar')}</button>`:`<button class="b" id="mc_ok" onclick="relierCloud()">${ic('lien')} ${T('Relier','Link','Vincular')}</button>`}</div>`);
 setTimeout(()=>{const c=$(autre?'#mc_distant':((E.moncloud||{}).adresse?'#mc_code':'#mc_adresse'));c&&c.focus()},260)}
async function envoyerMC(d){const b=$('#mc_ok'),e=$('#mc_err');if(b)b.disabled=true;if(e)e.textContent='';
 let r;try{r=await api('moncloud',d)}catch(x){r={erreur:T('Pocketgeist ne répond pas.','Pocketgeist is not answering.','Pocketgeist no responde.')}}
 if(b)b.disabled=false;if(!r||r.erreur){if(e)e.textContent=(r&&r.erreur)||'?';return}
 await rafraichir(true);
 feuille(`<div style="text-align:center;padding:10px 0 4px"><div class="grand-icone" style="color:var(--ok);font:700 32px 'Segoe UI',sans-serif">✓</div><h3 style="margin-top:12px">${T('Cloud relié','Cloud linked','Nube vinculada')}</h3>${r.avertissement?`<div class="doux" style="margin-top:6px">⚠ ${esc(r.avertissement)}</div>`:''}</div><div class="actions" style="justify-content:center"><button class="b" onclick="fermerFeuille()">✓ OK</button></div>`);
 if(!r.avertissement)setTimeout(fermerFeuille,1400)}
function relierCloud(){const a=($('#mc_adresse').value||'').trim(),c=($('#mc_code').value||'').replace(/\s/g,'');
 if(!a){$('#mc_err').textContent=T('Il manque l\'adresse.','The address is missing.','Falta la dirección.');$('#mc_adresse').focus();return}
 if(!/^\d{6}$/.test(c)){$('#mc_err').textContent=T('Le code a 6 chiffres.','The code has 6 digits.','El código tiene 6 cifras.');$('#mc_code').focus();return}
 envoyerMC({quoi:'appairer',adresse:a,code:c})}
function enregistrerMain(){envoyerMC({quoi:'a_la_main',adresse:($('#mc_distant').value||'').trim(),jeton:($('#mc_jeton').value||'').trim()})}
function feuilleCloud(){const m=E.moncloud||{};
 feuille(`<h3>${esc(nomCloud())}</h3><div class="adresse">${esc(m.adresse||m.distant||'')}</div>
 <button class="b second ligne-choix" onclick="feuilleRelier()">${ic('lien')} ${T('Relier de nouveau, ou un autre cloud','Link again, or another cloud','Vincular de nuevo, u otra nube')}</button>
 <button class="b second ligne-choix danger-texte" onclick="feuilleRetirer()">${ic('corbeille')} ${T('Retirer ce cloud de ce PC','Remove this cloud from this PC','Quitar esta nube de este PC')}</button>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
function feuilleRetirer(){feuille(`<h3>${T('Retirer ce cloud ?','Remove this cloud?','¿Quitar esta nube?')}</h3><div class="doux">${T('L\'IA ne pourra plus s\'en servir depuis ce PC. Rien n\'est effacé sur ton serveur : tu pourras le relier de nouveau avec un code.','The AI will no longer be able to use it from this PC. Nothing is erased on your server: you can link it again with a code.','La IA ya no podrá usarla desde este PC. No se borra nada en tu servidor: podrás vincularla de nuevo con un código.')}</div>
 <div class="erreur" id="mc_err"></div><div class="actions"><button class="b second" onclick="feuilleCloud()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="mc_ok" onclick="retirerCloud()">${ic('corbeille')} ${T('Retirer','Remove','Quitar')}</button></div>`)}
async function retirerCloud(){const r=await api('moncloud',{quoi:'oublier'});if(r&&r.erreur){$('#mc_err').textContent=r.erreur;return}fermerFeuille();await rafraichir(true)}
// ---- dessin et nouvelles ----
let derniere='',verrouV=false,travV=null;
function travaille(){const v=E.ecran||{};return !!(v.occupe&&!(E.seance&&E.seance.pause))}
/* le cadenas suit la séance : fermé quand l'IA se met à travailler, ouvert quand c'est à moi ou qu'elle a fini ; entre deux, mon choix reste */
function majVerrou(){const t=travaille();if(t!==travV){const avant=travV;travV=t;verrouV=t;
 if(avant!==null)setTimeout(()=>bandeau(t?T('🔒 L\'IA se met au travail : cadenas fermé','🔒 The AI starts working: locked','🔒 La IA empieza a trabajar: candado cerrado'):T('🔓 C\'est à toi : cadenas ouvert','🔓 Your turn: unlocked','🔓 Te toca: candado abierto'),false,2500),0)}const f=$('#vue'),libre=!!(E.ecran&&E.ecran.mains)&&!verrouV;
 const at=$('#attrape');if(at)at.style.display=libre?'none':''; /* d'abord le calque : il doit être affiché pour prendre le focus */
 if(f){f.classList.toggle('mains',libre);f.inert=!libre; /* inerte : ni clic ni clavier n'y entrent */
  if(!libre&&(document.activeElement===f||document.activeElement===document.body)){f.blur();if(at)at.focus()}} /* le clavier quitte le navigateur de l'IA */
 const b=$('#cadenas');if(b){b.textContent=verrouV?'🔒':'🔓';b.title=verrouV?T('Cadenas fermé : tes clics ne passent pas','Locked: your clicks do not go through','Candado cerrado: tus clics no pasan'):T('Cadenas ouvert : tu peux cliquer','Unlocked: you can click','Candado abierto: puedes hacer clic')}
 return libre}
let voileT=0;
/* cadenas fermé : une touche tapée le dit aussi (le clavier ne passe pas) */
addEventListener('keydown',e=>{if(page==='ecran'&&verrouV&&!['INPUT','TEXTAREA','BUTTON'].includes(e.target.tagName||'')){e.preventDefault();signalerVerrou()}},true);
/* le bandeau : quand j'essaie d'agir cadenas fermé (avec « Déverrouiller »), et à chaque fois que je bascule le cadenas */
function bandeau(txt,bouton,ms){const m=$('#voile');if(!m)return;$('#voile-texte').textContent=txt;$('#voile-bouton').style.display=bouton?'':'none';
 m.style.display='flex';clearTimeout(voileT);voileT=setTimeout(()=>{m.style.display='none'},ms||4000)}
function signalerVerrou(){bandeau(travaille()?T('🔒 Cadenas fermé : l\'IA travaille, tes clics et ton clavier ne passent pas','🔒 Locked: the AI is working, your clicks do not go through','🔒 Candado cerrado: la IA trabaja, tus clics no pasan')
 :T('🔒 Cadenas fermé : tes clics et ton clavier ne passent pas','🔒 Locked: your clicks and keys do not go through','🔒 Candado cerrado: tus clics y tu teclado no pasan'),true)}
function basculerVerrou(){verrouV=!verrouV;const libre=majVerrou();if(libre)$('#vue')&&$('#vue').focus();
 bandeau(libre?T('🔓 Cadenas ouvert : tes clics et ton clavier passent','🔓 Unlocked: your clicks go through','🔓 Candado abierto: tus clics pasan'):T('🔒 Cadenas fermé : tes clics et ton clavier ne passent plus','🔒 Locked: your clicks no longer go through','🔒 Candado cerrado: tus clics ya no pasan'),false,2000);
 const n=$('#sous-ecran');if(n){const t=document.createElement('div');t.innerHTML=PAGES.ecran();const x=t.querySelector('#sous-ecran');if(x)n.textContent=x.textContent}}
function dessiner(force){if(tenueA)return;dessinerOnglets();
 /* « Parler à Claude » : construite une fois, puis mise à jour par morceaux (les clics, la saisie et les sections ouvertes tiennent) */
 if(page==='question'&&$('#talk')&&$('#talk').dataset.cle===cleTalk()){majTalk();return}
 const html=(PAGES[page]||PAGES.accueil)();if(!force&&html===derniere)return;
 if(page==='ecran'&&$('#vue')&&E.ecran&&E.ecran.adresse){const f=$('#vue'),v=E.ecran;derniere=html; // même vue : on change seulement le mode
  if(f.dataset.src!==v.adresse){f.dataset.src=v.adresse;f.src=v.adresse}const libre=majVerrou(); // cadenas fermé : ni clics ni clavier
  const t=document.createElement('div');t.innerHTML=html;const n=t.querySelector('#sous-ecran');if(n)$('#sous-ecran').textContent=n.textContent;$('#halo')&&($('#halo').className='halo '+(!v.occupe?'':E.seance.pause?'moi':'ia'));$('#fini-ecran').style.display=E.seance.distant&&E.seance.pause==='a_toi'?'':'none';
  if(libre&&document.activeElement!==f)f.focus();return}
 if(!force&&['TEXTAREA','INPUT'].includes(document.activeElement?.tagName)&&document.activeElement.value)return; // on ne coupe pas la saisie
 const fil=$('#fil'),bas=fil?$('#m').scrollHeight-$('#m').scrollTop-$('#m').clientHeight<40:true;
 const ordre=$('#ordre')?.value,cherche=$('#cherche')?.value,rep=$('#reponse')?.value,actif=document.activeElement?.id;
 derniere=html;$('#m').innerHTML=html;
 if(ordre&&$('#ordre'))$('#ordre').value=ordre;if(rep&&$('#reponse'))$('#reponse').value=rep;if(cherche&&$('#cherche'))$('#cherche').value=cherche;if(actif&&$('#'+actif))$('#'+actif).focus();
 if(page==='ecran')majVerrou();if(page==='applis')filtrer();if(page==='question'){majTalk();setTimeout(()=>{const r=$('#reponse');if(r&&!r.closest('.cache')&&!(E.question||{}).attend)r.focus()},280)}if(page==='accueil'&&bas&&$('#fil'))$('#m').scrollTop=$('#m').scrollHeight}
let perdu=0;
function connexion(ok){const b=$('#perdu');if(ok){const revenue=perdu>=3||!!b;perdu=0;b&&b.remove();if(revenue)setTimeout(()=>dessiner(true),0);return} /* Pocketgeist relancé : la page se redessine d'elle-même */
 if(++perdu<3||b)return;const d=document.createElement('div');d.id='perdu';d.className='perdu';
 d.textContent=T('Connexion à Pocketgeist perdue : nouvelle tentative…','Connection to Pocketgeist lost: retrying…','Conexión con Pocketgeist perdida: reintentando…');document.body.append(d)}
async function rafraichir(force){let n;try{n=await api('etat')}catch(e){connexion(false);return}
 if(n.erreur){connexion(false);return}connexion(true);E=n;L=E.langue||'fr';document.documentElement.lang=L;appliquerTheme((E.reglages||{}).theme,true);
 if(E.aller_a){const a=E.aller_a==='assistant'?'accueil':E.aller_a;
  if(a.startsWith('approuver|')){const [,d,n]=a.split('|');page='accueil';force=true;setTimeout(()=>demanderApprobation(d,n),50)}
  else if(a.startsWith('partage|')){const de=a.slice(8);setTimeout(()=>demanderPartage(de),50)}
  else if(a==='code'){page='reglages';RG='applis';force=true;setTimeout(montrerCode,50)}
  else{page=a==='moncloud'?'appareils':a;force=true}}
 majPartage();
 if(page==='applis'&&force&&!PROGS.length)chargerProgs();
 dessiner(force)}
function cadre(el){if(!el)return null;const r=el.getBoundingClientRect(),k=devicePixelRatio; // pixels dans la fenêtre
 return [Math.round(r.left*k),Math.round(r.top*k),Math.round(r.right*k),Math.round(r.bottom*k)]}
async function nouvelles(){try{await api('nouvelles',{page,commande:$('#cmd')?$('#cmd').dataset.id:'',cibles:{reglages:cadre($('#roue')),tutoriel:cadre($('#tuto'))}})}catch(e){}}
(async()=>{$('#m').classList.add('anime');setTimeout(()=>$('#m').classList.remove('anime'),450);await rafraichir(true);if(!R().tuto_propose&&page==='accueil'){api('regler',{tuto_propose:true});proposerTuto()}
 setInterval(()=>rafraichir(false),1000);setInterval(nouvelles,500);nouvelles()})();
addEventListener('beforeunload',()=>navigator.sendBeacon&&0);
</script>
</body>
</html>
"""

# ---- les thèmes : les seules couleurs de la page ------------------------------------------------------------------
# bouton = fond des boutons principaux, sur-bouton = leur texte ; danger = fond du bouton d'arrêt ou d'effacement ;
# schema = « light » ou « dark » (champs, barres de défilement du moteur web).
THEMES = {
    "sombre": {"fond": "#13101E", "carte": "#1E1830", "carte2": "#251E3B", "bord": "#2E2645", "texte": "#EEE9FF",
               "doux": "#A69DC4", "accent": "#B39DFF", "violet": "#7C5CFA", "ok": "#5EE6A0", "alerte": "#FFB45E",
               "erreur": "#FF7A85", "bouton": "#7C5CFA", "sur-bouton": "#FFFFFF", "danger": "#E5484D", "schema": "dark"},
    "clair": {"fond": "#F6F3FF", "carte": "#FFFFFF", "carte2": "#EFEAFF", "bord": "#DDD5F5", "texte": "#1C1630",
              "doux": "#5E5680", "accent": "#6A4BE8", "violet": "#7C5CFA", "ok": "#0E9F62", "alerte": "#B86A00",
              "erreur": "#C62F3C", "bouton": "#6A4BE8", "sur-bouton": "#FFFFFF", "danger": "#C62F3C", "schema": "light"},
}
THEME_SYSTEME_CLAIR, THEME_SYSTEME_SOMBRE = "clair", "sombre"  # « Système » : Windows en clair, en sombre


def _variables(nom: str) -> str:
    t = THEMES[nom]
    return "".join(f"--{k}:{v};" for k, v in t.items() if k != "schema") + f"color-scheme:{t['schema']}"


def css_themes() -> str:
    """Une classe par thème sur <html> (theme-clair…) ; « theme-systeme » suit Windows ; sans classe : sombre."""
    css = [f":root,html.theme-systeme{{{_variables(THEME_SYSTEME_SOMBRE)}}}"]
    css += [f"html.theme-{n}{{{_variables(n)}}}" for n in THEMES]
    css.append(f"@media (prefers-color-scheme: light){{html.theme-systeme{{{_variables(THEME_SYSTEME_CLAIR)}}}}}")
    return "\n".join(css)


PAGE = PAGE.replace("/*THEMES*/", css_themes())

