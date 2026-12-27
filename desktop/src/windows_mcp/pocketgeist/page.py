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
.fil-bulles{display:flex;flex-direction:column;gap:8px}.bul{max-width:85%;padding:9px 12px;border-radius:14px;line-height:1.4;animation:apparait .18s ease}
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
.retour{font-size:20px}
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
.choix label{display:flex;gap:12px;padding:12px 14px;border:1px solid var(--bord);border-radius:14px;cursor:pointer;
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
.msg{max-width:88%;padding:11px 14px;border-radius:16px;white-space:pre-wrap;user-select:text;animation:monte .25s ease both}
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
/* la barre d'onglets du bas : Appareils, Accueil, Réglages (comme l'appli du téléphone) */
.onglets{display:flex;background:var(--carte);border-top:1px solid var(--bord);padding:6px 6px 8px;flex:none}
.onglets.cache{display:none}
.onglet{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;border:0;background:transparent;color:var(--doux);cursor:pointer;
font:500 12.5px "Segoe UI",sans-serif;padding:2px 0;border-radius:14px;min-height:52px;justify-content:center}
.onglet .pas{width:60px;height:32px;border-radius:16px;display:grid;place-items:center;transition:background .18s,transform .18s}
.onglet svg{width:22px;height:22px}.onglet:hover .pas{background:color-mix(in srgb,var(--texte) 5%,transparent)}
.onglet.actif{color:var(--texte);font-weight:700}.onglet.actif svg{color:var(--accent)}.onglet.actif .pas{background:var(--carte2);animation:pastille .18s ease}
@keyframes pastille{from{transform:scaleX(.6);opacity:.4}}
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
.onglets .marque{display:none}
/* ordinateur (fenêtre large, souris) : le menu à gauche comme Mon cloud, le contenu centré, les feuilles au milieu
   (27/12/2026 : sinon, l'écran du téléphone étiré sur toute la largeur) */
@media (min-width:900px) and (hover:hover){
 body{flex-direction:row-reverse}
 .onglets{flex-direction:column;justify-content:flex-start;gap:6px;width:260px;border-top:0;border-right:1px solid var(--bord);padding:18px 14px}
 .onglets .marque{display:flex;align-items:center;gap:10px;font:700 19px "Segoe UI Variable Display","Segoe UI",sans-serif;padding:2px 8px 16px;
  margin-bottom:6px;border-bottom:1px solid var(--bord);color:var(--texte)}
 .onglets .marque img{width:30px;height:30px}
 .onglet{flex:none;flex-direction:row;justify-content:flex-start;gap:12px;font-size:15px;min-height:48px;padding:0 10px;text-align:left;
  transition:background .15s}
 .onglets .marque{order:-2}.onglet.o-accueil{order:-1}
 .onglet .pas{width:34px;height:34px;border-radius:11px}
 .onglet:hover{background:color-mix(in srgb,var(--texte) 5%,transparent)}.onglet:hover .pas{background:transparent}
 .onglet.actif{background:var(--carte2)}.onglet.actif .pas{background:transparent;animation:none}
 main{padding:34px 48px 40px}
 main>*,main>.entete,main>.section,main>.carte{max-width:1040px;margin-left:auto;margin-right:auto}
 main>.section{padding:0 4px}
 .entete img{display:none}
 .choix{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
 .fond-feuille{align-items:center}
 .feuille{border-bottom:1px solid var(--bord);border-radius:22px;transform:translateY(14px) scale(.98);opacity:0;
  transition:transform .2s cubic-bezier(.2,.8,.2,1),opacity .2s;box-shadow:0 20px 60px #0006}
 .fond-feuille.ouverte .feuille{opacity:1}
 .feuille .poignee{display:none}.feuille{padding:22px 24px}
 .partage-bandeau{left:280px}
 .grille{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px;align-items:start}.grille .carte{margin-bottom:0}
}
.feuille h3{margin:0 0 6px;font-size:19px}.feuille .titre-champ{font-weight:600;font-size:13.5px;margin:14px 2px 6px}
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
 const bouton=m.disponible?`<button class="b" ${occupe?'disabled':''} onclick="majAction('installer')">⬇ ${T(`Installer la version ${n}`,`Install version ${n}`,`Instalar la versión ${n}`)}</button>`
  :`<button class="b second" ${occupe?'disabled':''} onclick="majAction('verifier')">🔄 ${T('Rechercher une mise à jour','Check for updates','Buscar actualizaciones')}</button>`;
 return `<div class="ligne"><div class="t"><b>Pocketgeist Desktop ${esc(versionCourte())}</b>${etat?`<span>${esc(etat)}</span>`:''}</div></div><div style="padding:0 0 10px">${bouton}</div>`}
async function majAction(quoi){MAJ=await api('maj',{quoi});dessiner(true);clearInterval(MAJ_SUIVI);let n=0;
 MAJ_SUIVI=setInterval(async()=>{n++;try{MAJ=await api('maj')}catch(e){}dessiner(true);if(n>120||!['recherche','telechargement'].includes((MAJ||{}).etat))clearInterval(MAJ_SUIVI)},1000)}
async function api(nom,d){const r=await fetch('/pocketgeist/api/'+nom,{method:d?'POST':'GET',headers:{'X-Pocketgeist-Jeton':J,'Content-Type':'application/json'},body:d?JSON.stringify(d):undefined});return r.json()}
const R=()=>E.reglages, A=()=>E.assistant;
const ROUE='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>';
const MAISON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z"/></svg>';
/* les onglets ont remplacé la roue dentée de l'en-tête (comme sur le téléphone) : seules les pages du dessous ont ← */
function entete(titre,sous,retour){return `<div class="entete">${retour?`<div class="rond retour" onclick="aller('${retour}')">←</div>`:page==='accueil'?'<img src="/pocketgeist/icone.png" alt="">':''}<div><h1>${titre}</h1>${sous?`<div class="sous">${sous}</div>`:''}</div></div>`}
const ECRANS='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><rect x="2.5" y="4.5" width="14" height="10" rx="1.5"/><path d="M6.5 18.5h6"/><rect x="15.5" y="9.5" width="6" height="11" rx="1.5" fill="var(--carte)"/></svg>';
/* Appareils, Accueil au milieu, Réglages (27/12/2026), comme sur le téléphone ; dans le menu de gauche, Accueil est en haut */
const ONGLETS=[['appareils',ECRANS,()=>T('Appareils','Devices','Dispositivos')],['accueil',MAISON,()=>T('Accueil','Home','Inicio')],['reglages',ROUE,()=>T('Réglages','Settings','Ajustes')]];
function dessinerOnglets(){const n=$('#onglets');if(!n)return;const vu=ONGLETS.some(o=>o[0]===page);n.classList.toggle('cache',!vu);if(!vu)return;
 const cle=L+'|'+page;if(n.dataset.cle===cle)return;n.dataset.cle=cle;
 /* la roue garde son id « roue » : le tutoriel l'entoure (fenetre.cible("reglages")) */
 n.innerHTML='<div class="marque"><img src="/pocketgeist/icone.png" alt="">Pocketgeist</div>'+ONGLETS.map(([p,ic,t])=>`<button class="onglet o-${p} ${p===page?'actif':''}" ${p==='reglages'?'id="roue"':''} onclick="aller('${p}')"><span class="pas">${ic}</span>${t()}</button>`).join('')}
function aller(p){page=p;const m=$('#m');m.classList.add('anime');dessiner(true);m.scrollTop=0;setTimeout(()=>m.classList.remove('anime'),450)}
function inter(cle,titre,detail){return `<div class="ligne" onclick="basculer('${cle}')"><div class="t"><b>${titre}</b>${detail?`<span>${detail}</span>`:''}</div><label class="inter" onclick="event.preventDefault()"><input type="checkbox" ${(cle==='_connecteur'?E.connecteur.actif:R()[cle])?'checked':''}><i></i></label></div>`}
const AVERT={partage_sans_demander:T('Tout appareil connecté à ton compte Pocketgeist pourra voir et piloter ce PC sans que tu aies à accepter. Garde ton adresse e-mail à l\'abri.','Any device signed in to your Pocketgeist account will be able to see and control this PC without you accepting. Keep your email address safe.','Cualquier dispositivo conectado a tu cuenta de Pocketgeist podrá ver y controlar este PC sin que tengas que aceptar. Protege tu correo.'),console_ia:T('L\'IA pourra lancer du code dans une page où tu es connecté : ce code agit avec ton compte (supprimer, envoyer, payer…). Active-le seulement si tu fais confiance à l\'IA que tu utilises, et lis ce qu\'elle annonce avant de l\'autoriser.','The AI will be able to run code in a page where you are signed in: that code acts with your account (delete, send, pay…). Only turn this on if you trust the AI you use, and read what it announces before allowing it.','La IA podrá ejecutar código en una página donde has iniciado sesión: ese código actúa con tu cuenta (borrar, enviar, pagar…). Actívalo solo si confías en la IA que usas y lee lo que anuncia antes de permitirlo.'),install_ia:T('L\'IA pourra agir dans les installations sans te demander. Un programme peut lire tes données ou coûter de l\'argent : active-le seulement si tu fais confiance à l\'IA que tu utilises.','The AI will be able to act in installers without asking you. A program can read your data or cost money: only turn this on if you trust the AI you use.','La IA podrá actuar en las instalaciones sin preguntarte. Un programa puede leer tus datos o costar dinero: actívalo solo si confías en la IA que usas.'),
 mdp_ia:T('L\'IA pourra taper des mots de passe. Elle les verra, et le service qui la fait tourner aussi. Active-le seulement si tu lui fais confiance ; le mieux reste de les taper toi-même.','The AI will be able to type passwords. It will see them, and so will the service that runs it. Only turn this on if you trust it; typing them yourself is best.','La IA podrá escribir contraseñas. Las verá, y también el servicio que la ejecuta. Actívalo solo si confías en ella; lo mejor es escribirlas tú.'),
 envoi_ia:T('L\'IA pourra envoyer des messages, payer, supprimer et publier sans te demander. Une page ou un message peut contenir des consignes cachées qui la détournent : active-le seulement si tu fais confiance à l\'IA que tu utilises.','The AI will be able to send messages, pay, delete and publish without asking you. A page or a message can hide instructions that mislead it: only turn this on if you trust the AI you use.','La IA podrá enviar mensajes, pagar, borrar y publicar sin preguntarte. Una página o un mensaje puede esconder instrucciones que la desvíen: actívalo solo si confías en la IA que usas.'),
 fichiers_lire:T('L\'IA pourra lire le contenu de tes fichiers sans te demander, et le recopier ailleurs si une consigne cachée l\'y pousse.','The AI will be able to read your files\' content without asking, and copy it elsewhere if a hidden instruction pushes it to.','La IA podrá leer el contenido de tus archivos sin preguntarte, y copiarlo en otro sitio si una instrucción oculta la empuja.'),
 connexion_ia:T('L\'IA pourra se connecter à tes comptes (mails, banque, réseaux sociaux…) et y agir à ta place. Active-le seulement si tu fais confiance à l\'IA que tu utilises.','The AI will be able to sign in to your accounts (mail, bank, social networks…) and act in them on your behalf. Only turn this on if you trust the AI you use.','La IA podrá iniciar sesión en tus cuentas (correo, banco, redes sociales…) y actuar en ellas por ti. Actívalo solo si confías en la IA que usas.'),
 reglages_ia:T('L\'IA pourra changer les réglages de Windows (réseau, sécurité, comptes, programmes). Un mauvais changement peut être difficile à défaire.','The AI will be able to change Windows settings (network, security, accounts, programs). A wrong change can be hard to undo.','La IA podrá cambiar los ajustes de Windows (red, seguridad, cuentas, programas). Un cambio equivocado puede ser difícil de deshacer.')};
function avertir(cle){return new Promise(ok=>{const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${T('Tu es sûr ?','Are you sure?','¿Seguro?')}</h3><div class="doux">${AVERT[cle]}</div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="oui">${T('Activer','Turn on','Activar')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>{d.remove();ok(false)};d.querySelector('#oui').onclick=()=>{d.remove();ok(true)}})}
async function basculer(cle){if(AVERT[cle]&&!R()[cle]&&!(await avertir(cle)))return;if(cle==='_connecteur'){await api('connecteur',{quoi:E.connecteur.actif?'desactiver':'activer'});return setTimeout(()=>rafraichir(true),400)}const rr=await api('regler',{[cle]:!R()[cle]});if(rr&&rr.erreur)alert(rr.erreur);await rafraichir(true)}
function demanderApprobation(d,n){const box=document.createElement('div');box.className='fond-modal';const q=esc(n||T('une IA','an AI','una IA'));
 box.innerHTML=`<div class="modal"><h3>${T(`Autoriser ${q} à piloter ce PC ?`,`Allow ${q} to control this PC?`,`¿Permitir a ${q} controlar este PC?`)}</h3><div class="doux">${T(`Seulement si c'est toi qui viens de cliquer « Connecter » dans l'appli Claude. Avant chaque séance, ${q} te demandera encore ton accord dans la bulle.`,`Only if you just clicked “Connect” in the Claude app. Before each session, ${q} will still ask for your consent in the bubble.`,`Solo si acabas de pulsar «Conectar» en la app de Claude. Antes de cada sesión, ${q} pedirá permiso en la burbuja.`)}</div><div class="doux" style="margin-top:8px">⚠ ${T('N\'autorise que si tu viens toi-même de connecter Pocketgeist dans ton appli d\'IA. Sinon, refuse : quelqu\'un d\'autre essaie de prendre la main sur ce PC.','Only allow if you yourself just connected Pocketgeist in your AI app. Otherwise, decline: someone else is trying to take control of this PC.','Permite solo si tú mismo acabas de conectar Pocketgeist en tu app de IA. Si no, rechaza: otra persona intenta tomar el control de este PC.')}</div><div class="doux petit" id="res" style="margin-top:10px"></div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Refuser','Decline','Rechazar')}</button><button class="b" id="oui">${T('Autoriser','Allow','Permitir')}</button></div></div>`;
 document.body.append(box);box.querySelector('#non').onclick=()=>{api('connecteur',{quoi:'refuser',demande:d});box.remove()};
 box.querySelector('#oui').onclick=async()=>{box.querySelector('#oui').disabled=true;const r=await api('connecteur',{quoi:'approuver',demande:d});
  if(r.erreur){box.querySelector('#res').textContent=T('Ça n\'a pas marché : ','It did not work: ','No funcionó: ')+r.erreur;box.querySelector('#oui').disabled=false;return}
  box.querySelector('.modal').innerHTML=`<h3>✓ ${T('C\'est branché !','Connected!','¡Conectado!')}</h3><div class="doux">${T('Retourne dans l\'appli Claude : elle peut maintenant piloter ce PC (avec ton accord dans la bulle à chaque séance).','Go back to the Claude app: it can now control this PC (with your consent in the bubble each session).','Vuelve a la app de Claude: ya puede controlar este PC (con tu permiso en la burbuja en cada sesión).')}</div><div class="boutons" style="justify-content:flex-end"><button class="b" onclick="this.closest('.fond-modal').remove()">OK</button></div>`;rafraichir(true)}}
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
async function asst(d){const r=await api('assistant',d);if(r.erreur==='cle')aller('assistant');await rafraichir(true);return r}

// ---- les pages ----
const PAGES={
accueil(){const s=E.seance,q=esc(s.qui);let p='',titre,det,btn='';
 if(s.demande){p='attention vit';titre=s.distant?T(`${q} veut utiliser son navigateur dans le cloud`,`${q} wants to use its browser in the cloud`,`${q} quiere usar su navegador en la nube`):T(`${q} demande à piloter ce PC`,`${q} asks to control this PC`,`${q} pide controlar este PC`);det=T('Clique sur la bulle pour autoriser ou refuser.','Click the bubble to allow or decline.','Pulsa la burbuja para permitir o rechazar.')}
 else if(s.active&&s.pause){p='attention';titre=T(`${q} est en pause`,`${q} is paused`,`${q} está en pausa`);det=s.pause==='question'?T('Clique sur le bouton jaune Répondre dans la bulle.','Click the yellow Answer button in the bubble.','Pulsa el botón amarillo Responder en la burbuja.'):T('Clique sur ▶ dans la bulle ou ici quand elle peut reprendre.','Click ▶ in the bubble or here when it may resume.','Pulsa ▶ en la burbuja o aquí cuando pueda seguir.')}
 else if(s.active){p='ok vit';titre=s.distant?T(`${q} utilise son navigateur dans le cloud`,`${q} is using its browser in the cloud`,`${q} usa su navegador en la nube`):T(`${q} pilote ce PC`,`${q} is controlling this PC`,`${q} controla este PC`);det=s.distant?T('Ton PC reste libre. La bulle dit ce que fait l\'IA.','Your PC stays free. The bubble says what the AI is doing.','Tu PC queda libre. La burbuja dice lo que hace la IA.'):T('La bulle dit ce qu\'elle fait. Un clic ou une touche la met en pause pendant qu\'elle se sert de l\'écran.','The bubble says what it is doing. A click or a key pauses it while it is using the screen.','La burbuja dice lo que hace. Un clic o una tecla la pausa mientras usa la pantalla.')}
 else{titre=T('Prêt','Ready','Listo');det=T('Aucune IA ne pilote ce PC. Quand une IA voudra la main, la bulle te demandera ton accord.','No AI is controlling this PC. When one wants control, the bubble will ask for your consent.','Ninguna IA controla este PC. Cuando una quiera el control, la burbuja te pedirá permiso.')}
 if(s.active&&s.distant&&s.pause==='a_toi'){p='attention vit';titre=T('À toi','Your turn','Te toca');det=T('Va sur le navigateur de l\'IA. Quand c\'est fait : « J\'ai fini ».','Go to the AI\'s browser. When done: “I\'m done”.','Ve al navegador de la IA. Cuando acabes: «He terminado».')}
 else if(s.active&&s.distant&&!s.pause){p='ok vit';const N=esc((E.ecran&&E.ecran.nom)||T('appareil distant','remote device','dispositivo remoto'));titre=T(`${q} travaille ailleurs`,`${q} is working elsewhere`,`${q} trabaja en otro sitio`);det=T(`Sur : ${N}. Tu peux aller sur son navigateur à tout moment.`,`On: ${N}. You can go to its browser at any time.`,`En: ${N}. Puedes ir a su navegador en cualquier momento.`)}
 const vueB=s.active&&s.distant&&((E.ecran&&E.ecran.adresse)||(E.moncloud||{}).relie)?`<button class="b" onclick="ouvrirVue()">🌐 ${T('Navigateur de l\'IA','AI\'s browser','Navegador de la IA')}</button>`:'';
 if(s.active&&s.distant&&s.pause==='a_toi')btn=`<div class="boutons">${vueB}<button class="b second" onclick="action('fini')">✓ ${T('J\'ai fini','I\'m done','He terminado')}</button></div>`;
 else if(s.active)btn=`<div class="boutons">${vueB}<button class="b second" onclick="action('pause')">${s.pause?T('▶ Reprendre','▶ Resume','▶ Reanudar'):T('⏸ Pause','⏸ Pause','⏸ Pausa')}</button><button class="b danger" onclick="action('arreter')">${T('■ Arrêter l\'IA','■ Stop the AI','■ Detener la IA')}</button></div>`;
 const ann=s.active&&s.annonces.length?`<ul class="annonces">${s.annonces.slice(-6).map((a,i,t)=>`<li><b>${s.premier+s.annonces.length-t.length+i}</b>${esc(a)}</li>`).join('')}</ul>`:'';
 const a=A();
 return entete('Pocketgeist Desktop',T('Une IA voit et pilote ce PC, avec ton accord','An AI sees and controls this PC, with your consent','Una IA ve y controla este PC, con tu permiso'))+
 `<div class="carte"><div class="etat"><div class="pastille ${p}"></div><div style="flex:1"><h2>${titre}</h2><div class="doux">${det}</div>${ann}${btn}</div></div></div>
 ${aRelier()?`<div class="carte relier"><b style="font-size:16px">🔗 ${T('Relier ton IA','Connect your AI','Conectar tu IA')}</b><div class="doux petit" style="margin:4px 0 10px">${T('Avec l\'appli Claude (ton abonnement, sans clé d\'API) :','With the Claude app (your subscription, no API key):','Con la app de Claude (tu suscripción, sin clave de API):')}</div>
 <ol class="etapes"><li>${T('Dans l\'appli Claude : Réglages → Connecteurs → « Ajouter un connecteur personnalisé », colle cette adresse :','In the Claude app: Settings → Connectors → “Add custom connector”, paste this address:','En la app de Claude: Ajustes → Conectores → «Añadir conector personalizado», pega esta dirección:')} <button class="b second mini" onclick="copierAdresse(this)">📋 ${T('Copier l\'adresse','Copy the address','Copiar la dirección')}</button></li>
 <li>${T('Sur la page qui s\'ouvre, tape le code :','On the page that opens, type the code:','En la página que se abre, escribe el código:')} <button class="b mini" onclick="montrerCode()">🔢 ${T('Afficher le code','Show the code','Mostrar el código')}</button></li>
 <li>${T('Demande à Claude : « regarde mon écran ». La bulle te demandera ton accord.','Ask Claude: “look at my screen”. The bubble will ask for your consent.','Pide a Claude: «mira mi pantalla». La burbuja te pedirá permiso.')}</li></ol>
 <div class="doux petit" style="margin-top:8px">${T('Une autre IA (clé d\'API, ton serveur) : Avancé → Assistant.','Another AI (API key, your server): Advanced → Assistant.','Otra IA (clave de API, tu servidor): Avanzado → Asistente.')}</div></div>`:''}
 <div class="grille"><div class="carte"><div class="ligne" onclick="aller('assistant')"><div class="t"><b>💬 ${T('Donner un ordre à ton IA','Give your AI an order','Dar una orden a tu IA')}</b><span>${a.configure?T('Marche avec ','Runs on ','Funciona con ')+(a.moteur==='serveur'?T('mon serveur','my server','mi servidor'):esc(a.modeles[a.modele]||a.modele)):T('Pas encore réglé : une clé d\'API ou ton serveur','Not set up yet: an API key or your server','Aún sin configurar: una clave de API o tu servidor')}</span></div><div class="chev">›</div></div></div><div class="carte"><b style="font-size:16px">${T('Découvrir Pocketgeist','Discover Pocketgeist','Descubrir Pocketgeist')}</b><div class="doux petit" style="margin-top:4px">${T('Deux minutes pour essayer la bulle, l\'accord, le texte, la pause et l\'arrêt, comme si une IA pilotait le PC.','Two minutes to try the bubble, consent, text, pause and stop, as if an AI were controlling the PC.','Dos minutos para probar la burbuja, el permiso, el texto, la pausa y la parada, como si una IA controlara el PC.')}</div><div class="boutons"><button class="b" id="tuto" onclick="action('tutoriel')" ${E.tutoriel?'disabled':''}>${E.tutoriel?T('Tutoriel en cours…','Tutorial running…','Tutorial en curso…'):'▶ '+T('Lancer le tutoriel','Start the tutorial','Iniciar el tutorial')}</button></div></div></div>
 <div class="section">${T('Raccourcis','Shortcuts','Atajos')}</div><div class="carte"><div class="doux petit">Ctrl+Alt+P : ${T('pause / reprendre','pause / resume','pausa / reanudar')}<br>Ctrl+Alt+S : ${T('arrêter l\'IA','stop the AI','detener la IA')}<br>Ctrl+Alt+D : ${T('changer de mode (pause / à deux)','switch mode (pause / together)','cambiar de modo (pausa / a dos)')}<br>Ctrl+Alt+B : ${T('montrer / cacher les boutons','show / hide the buttons','mostrar / ocultar los botones')}<br>Ctrl+Alt+H : ${T('montrer / cacher les raccourcis','show / hide the shortcuts','mostrar / ocultar los atajos')}<br>Ctrl+Alt+Y / N : ${T('autoriser / refuser','allow / refuse','permitir / rechazar')}<br>Ctrl+Alt+M : ${T('montrer / cacher le texte de la bulle','show / hide the bubble text','mostrar / ocultar el texto de la burbuja')}<br>${T('Échap : pause pendant un geste de l\'IA','Esc: pause during an AI gesture','Esc: pausa durante un gesto de la IA')}</div></div>
 <div class="pied">Pocketgeist Desktop ${esc(versionCourte())}</div>`},
assistant(){const a=A();
 if(!a.configure)return entete(T('Assistant','Assistant','Asistente'),'', 'accueil')+
 `<div class="carte"><b style="font-size:16px">${T('Brancher ton IA','Connect your AI','Conectar tu IA')}</b><div class="doux petit" style="margin:6px 0 14px">${T('L\'assistant a besoin d\'une IA : ta clé d\'API Claude (facturée à l\'usage par Anthropic, sur console.anthropic.com). Elle est chiffrée par Windows sur ce PC et ne sert qu\'à parler à Claude. Sans clé, parle plutôt à ton IA dans son appli (Claude, ChatGPT…), reliée à Pocketgeist.','The assistant needs an AI: your Claude API key (billed per use by Anthropic, at console.anthropic.com). It is encrypted by Windows on this PC and only used to talk to Claude. Without a key, talk to your AI in its own app (Claude, ChatGPT…), connected to Pocketgeist.','El asistente necesita una IA: tu clave de API de Claude (facturada por uso por Anthropic, en console.anthropic.com). Windows la cifra en este PC y solo sirve para hablar con Claude.')}</div>
 <input type="password" id="cle" placeholder="sk-ant-…" autocomplete="off"><div class="boutons"><button class="b" onclick="asst({quoi:'cle',cle:$('#cle').value}).then(()=>asst({quoi:'moteur',moteur:'cle'}))">${T('Enregistrer la clé','Save the key','Guardar la clave')}</button></div></div>
 <div class="carte"><b style="font-size:16px">${T('Ou : mon serveur','Or: my server','O: mi servidor')}</b><div class="doux petit" style="margin:6px 0 14px">${T('Ton abonnement Claude, sans clé d\'API : le relais Pocketgeist, sur ton ordinateur ou ton serveur, fait la tâche avec Claude Code. Donne son adresse (ex. http://100.64.0.1:8790) et son jeton s\'il en a un.','Your Claude subscription, without an API key: the Pocketgeist relay, on your computer or server, does the task with Claude Code. Give its address (e.g. http://100.64.0.1:8790) and its token if it has one.','Tu suscripción de Claude, sin clave de API: el relé Pocketgeist, en tu ordenador o servidor, hace la tarea con Claude Code.')}</div>
 <input type="text" id="url" placeholder="http://100.64.0.1:8790" autocomplete="off" style="margin-bottom:8px"><input type="password" id="jeton" placeholder="${T('Jeton (facultatif)','Token (optional)','Token (opcional)')}" autocomplete="off">
 <div class="boutons"><button class="b second" onclick="asst({quoi:'serveur',url:$('#url').value,jeton:$('#jeton').value})">${T('Utiliser mon serveur','Use my server','Usar mi servidor')}</button></div></div>`;
 const s=a.session,msgs=s?s.messages:[];
 const moteurTxt=a.moteur==='serveur'?T('Mon serveur','My server','Mi servidor')+' ('+esc(a.serveur)+')':esc(a.modeles[a.modele]||a.modele);
 return entete(T('Assistant','Assistant','Asistente'),T('Marche avec ','Runs on ','Funciona con ')+moteurTxt,'accueil')+
 `<div class="boutons" style="margin:0 0 14px"><button class="b second" onclick="asst({quoi:'nouvelle'})" ${a.en_cours?'disabled':''}>＋ ${T('Nouvelle session','New session','Nueva sesión')}</button><button class="b second" onclick="aller('historique')">${T('Historique','History','Historial')}</button></div>
 <div class="carte">${msgs.length?`<div class="fil" id="fil">${msgs.map(m=>`<div class="msg ${m.role}">${esc(m.texte)}</div>`).join('')}</div>`:`<div class="vide">${T('Dis à ton IA ce qu\'elle doit faire sur ce PC.<br>Les ordres d\'une même session gardent le contexte.','Tell your AI what to do on this PC.<br>Orders in one session keep their context.','Dile a tu IA qué hacer en este PC.<br>Las órdenes de una sesión conservan el contexto.')}</div>`}
 ${a.en_cours?`<div class="statut"><i></i>${esc(a.statut||T('Elle travaille…','Working…','Trabajando…'))}</div>`:''}</div>
 <div class="carte"><textarea id="ordre" placeholder="${T('Que dois-je faire ?','What should I do?','¿Qué debo hacer?')}" onkeydown="if(event.key==='Enter'&&event.ctrlKey)envoyer()"></textarea>
 <div class="boutons">${a.en_cours?`<button class="b danger" onclick="asst({quoi:'arreter'})">■ ${T('Arrêter','Stop','Detener')}</button>`:`<button class="b" onclick="envoyer()">${T('Envoyer','Send','Enviar')}</button><span class="doux petit" style="align-self:center">Ctrl+Entrée</span>`}</div></div>`},
historique(){const a=A();return entete(T('Historique','History','Historial'),'','assistant')+
 `<div class="carte">${a.sessions.length?a.sessions.map(x=>`<div class="histo"><div class="t" onclick="asst({quoi:'ouvrir',id:'${x.id}'}).then(()=>aller('assistant'))"><b style="font-weight:500">${esc(x.titre||'…')}</b><div class="doux petit">${new Date(x.cree*1000).toLocaleString(L)} · ${x.n} ${T('messages','messages','mensajes')}</div></div><span class="x" title="${T('Effacer','Delete','Borrar')}" onclick="asst({quoi:'supprimer',id:'${x.id}'})">✕</span></div>`).join(''):`<div class="vide">${T('Aucune session pour l\'instant.','No session yet.','Ninguna sesión todavía.')}</div>`}</div>
 ${a.sessions.length?`<div class="boutons"><button class="b second" onclick="confirmer(T('Effacer tout l\\'historique de l\\'assistant ?','Delete the whole assistant history?','¿Borrar todo el historial del asistente?'),()=>asst({quoi:'tout_effacer'}))">${T('Tout effacer','Delete all','Borrar todo')}</button></div>`:''}`},
reglages(){const r=R(),a=A(),n=(r.applis_liste||[]).length;
 const resume=r.applis_mode==='sauf'&&!n?T('Toutes les applis sont permises','All apps are allowed','Todas las apps están permitidas'):r.applis_mode==='sauf'?T(`Toutes sauf ${n}`,`All except ${n}`,`Todas menos ${n}`):T(`Seulement ${n}`,`Only ${n}`,`Solo ${n}`);
 return entete(T('Réglages','Settings','Ajustes'),'','')+carteCompte()+
 `<div class="section">${T('Pendant le pilotage','While an AI is in control','Mientras una IA controla')}</div><div class="carte">
 <div class="titre-r">${T('Quand je touche la souris ou le clavier','When I touch the mouse or keyboard','Cuando toco el ratón o el teclado')}</div>${choix('quand_je_touche',[['pause',T('Je reprends la main (conseillé)','I take over (recommended)','Retomo el control (recomendado)'),T('Un clic ou une touche met l\'IA en pause : ce premier clic ne touche à rien, et ▶ dans la bulle la relance. Bouger la souris ne fait rien : l\'IA attend juste qu\'elle soit immobile pour agir.','A click or a key pauses the AI: that first click does nothing else, and ▶ in the bubble resumes it. Moving the mouse does nothing: the AI just waits until it is still to act.','Un clic o una tecla pausa la IA: ese primer clic no toca nada, y ▶ en la burbuja la reanuda. Mover el ratón no hace nada: la IA solo espera a que esté quieto para actuar.')],['a_deux',T('À deux','Together','A dos'),T('Souris et clavier libres, l\'IA continue. Il n\'y a qu\'une souris : vos gestes peuvent se croiser.','Mouse and keyboard free, the AI carries on. There is only one mouse: your moves may cross.','Ratón y teclado libres, la IA sigue. Solo hay un ratón: vuestros gestos pueden cruzarse.')]])}
 <div class="titre-r">${T('Avant que l\'IA commence','Before the AI starts','Antes de que la IA empiece')}</div>${choix('accord',[['demander',T('Me demander (conseillé)','Ask me (recommended)','Preguntarme (recomendado)'),T('La bulle demande ✓ Autoriser ou ✕ Refuser.','The bubble asks ✓ Allow or ✕ Decline.','La burbuja pregunta ✓ Permitir o ✕ Rechazar.')],['rebours',T('Compte à rebours de 3 s','3-second countdown','Cuenta atrás de 3 s'),T('Elle commence seule si tu ne refuses pas.','It starts by itself unless you decline.','Empieza sola si no rechazas.')],['rien',T('Tout de suite','Right away','Enseguida'),'']])}
 <div style="margin-top:10px">${inter('sons',T('Sons du pilotage','Control sounds','Sonidos del control'),T('Au début, à la fin, à une demande d\'accord, et quand c\'est à toi d\'agir.','Two notes at the start and end, one when consent is asked.','Dos notas al empezar y al terminar, una cuando se pide permiso.'))}${inter('notif_demandes',T('Notifications des demandes de l\'IA','Notifications of the AI\'s requests','Notificaciones de las peticiones de la IA'),T('Une notification de Windows quand l\'IA attend ton accord, ton geste, ta réponse ou ton ▶ ; elle s\'efface dès que c\'est fait.','A Windows notification when the AI is waiting for your consent, gesture, answer or ▶; it goes away once done.','Una notificación de Windows cuando la IA espera tu permiso, tu gesto, tu respuesta o tu ▶; desaparece en cuanto está hecho.'))}</div></div>
 <div class="section">${T('Protections','Protections','Protecciones')}</div><div class="carte"><div class="doux petit">${T('Protégé par défaut : l\'IA te demande alors de faire le geste toi-même (« À toi »).','Protected by default: the AI then asks you to do the gesture yourself (“Your turn”).','Protegido por defecto: la IA te pide entonces que hagas el gesto tú («Te toca»).')}</div>
 ${inter('mdp_ia',T('L\'IA peut écrire dans les mots de passe','The AI may type passwords','La IA puede escribir contraseñas'),T('Désactivé : dans un champ mot de passe, l\'IA te demande de le taper toi-même.','Off: in a password field, the AI asks you to type it yourself.','Desactivado: en un campo de contraseña, la IA te pide que la escribas tú.'))}
 ${inter('reglages_ia',T('L\'IA peut agir dans les réglages de Windows','The AI may act in Windows settings','La IA puede actuar en los ajustes de Windows'),T('Paramètres, Panneau de configuration, Gestionnaire des tâches… (lire reste possible).','Settings, Control Panel, Task Manager… (reading stays possible).','Configuración, Panel de control… (leer sigue siendo posible).'))}
 ${inter('connexion_ia',T('L\'IA peut se connecter à tes comptes','The AI may sign in to your accounts','La IA puede iniciar sesión en tus cuentas'),T('Désactivé : sur une page de connexion, l\'IA te demande de cliquer toi-même sur « Se connecter ».','Off: on a sign-in page, the AI asks you to click “Sign in” yourself.','Desactivado: en una página de inicio de sesión, la IA te pide que pulses tú «Iniciar sesión».'))}
 ${inter('console_ia',T('L\'IA peut lancer du code dans une page web','The AI may run code in a web page','La IA puede ejecutar código en una página web'),T('Pour les tâches répétitives (des milliers de clics en quelques minutes). Désactivé : l\'IA n\'ouvre pas la console du navigateur.','For repetitive tasks (thousands of clicks in a few minutes). Off: the AI does not open the browser console.','Para tareas repetitivas (miles de clics en unos minutos). Desactivado: la IA no abre la consola del navegador.'))}
 ${inter('envoi_ia',T('L\'IA peut envoyer, payer, supprimer et publier seule','The AI may send, pay, delete and publish on its own','La IA puede enviar, pagar, borrar y publicar sola'),T('Désactivé : devant un bouton Envoyer, Payer, Supprimer ou Publier, l\'IA te demande dans la bulle ou te laisse cliquer toi-même.','Off: before a Send, Pay, Delete or Publish button, the AI asks you in the bubble or lets you click it yourself.','Desactivado: ante un botón Enviar, Pagar, Borrar o Publicar, la IA te pregunta en la burbuja o te deja pulsarlo a ti.'))}
 ${inter('fichiers_lire',T('L\'IA peut lire tes fichiers sans te demander','The AI may read your files without asking','La IA puede leer tus archivos sin preguntarte'),T('Désactivé : avant de lire le contenu d\'un fichier par une commande, l\'IA attend ton ▶.','Off: before reading a file\'s content with a command, the AI waits for your ▶.','Desactivado: antes de leer el contenido de un archivo con un comando, la IA espera tu ▶.'))}
 ${inter('install_ia',T('L\'IA peut agir dans les installations','The AI may act in installers','La IA puede actuar en las instalaciones'),T('Désactivé : dans un programme d\'installation, l\'IA te demande de cliquer toi-même.','Off: in an installer, the AI asks you to click yourself.','Desactivado: en un instalador, la IA te pide que hagas clic tú.'))}
 <div class="ligne" onclick="aller('applis')"><div class="t"><b>${T('Applis : ne pas déranger, interdites','Apps: do not disturb, forbidden','Apps: no molestar, prohibidas')}</b><span>${resume}</span></div><div class="chev">›</div></div></div>
 <div class="section">${T('Langue','Language','Idioma')}</div><div class="carte">${choix('langue',[['auto',T('Celle de Windows','Windows language','La de Windows'),''],['fr','Français',''],['en','English',''],['es','Español','']])}</div>
 <div class="section">${T('Thème','Theme','Tema')}</div><div class="carte">${choix('theme',[['systeme','🖥 '+T('Comme Windows','Like Windows','Como Windows'),T('Clair ou sombre, comme Windows','Light or dark, like Windows','Claro u oscuro, como Windows')],['clair','☀ '+T('Clair','Light','Claro'),''],['sombre','🌙 '+T('Sombre','Dark','Oscuro'),'']])}</div>
 <details class="plus" ${window.plusOuvert?'open':''} ontoggle="window.plusOuvert=this.open"><summary>${T('Avancé','Advanced','Avanzado')}</summary>
 ${carteCloud()}
 <div class="section">${T('Extension du navigateur','Browser extension','Extensión del navegador')}</div><div class="carte">
 <div class="ligne"><div class="t"><b>🧩 ${(E.extension||{}).reliee?T('Reliée','Connected','Conectada')+' · '+esc((E.extension||{}).navigateur||'Chrome'):T('Pas installée','Not installed','No instalada')}</b><span>${T('Facultative : l\'IA lit et remplit les pages web directement, plus vite et plus juste. Sans elle, Pocketgeist marche aussi.','Optional: the AI reads and fills web pages directly, faster and more accurately. Pocketgeist also works without it.','Opcional: la IA lee y rellena las páginas web directamente, más rápido y con más precisión. Pocketgeist también funciona sin ella.')}</span></div></div>
 ${(E.extension||{}).reliee?'':`<ol class="etapes">
 <li>${T('Ouvre les extensions de Chrome :','Open Chrome\'s extensions:','Abre las extensiones de Chrome:')} <button class="b second mini" onclick="api('action',{quoi:'extension_chrome'})">🧩 ${T('Ouvrir','Open','Abrir')}</button></li>
 <li>${T('Active « Mode développeur » (en haut à droite).','Turn on “Developer mode” (top right).','Activa «Modo de desarrollador» (arriba a la derecha).')}</li>
 <li>${T('« Charger l\'extension non empaquetée », puis choisis ce dossier :','“Load unpacked”, then choose this folder:','«Cargar descomprimida» y elige esta carpeta:')} <button class="b second mini" onclick="api('action',{quoi:'extension_dossier'})">📁 ${T('Ouvrir le dossier','Open the folder','Abrir la carpeta')}</button></li>
 </ol>`}</div>
 <div class="section">${T('Appli Claude','Claude app','App de Claude')}</div><div class="carte">
 <div class="doux petit">${T('Le plus simple : parle à Claude dans son appli (ton abonnement, sans clé d\'API), et il pilote ce PC.','The simplest: talk to Claude in its app (your subscription, no API key), and it controls this PC.','Lo más sencillo: habla con Claude en su app (tu suscripción, sin clave de API) y controla este PC.')}</div>
 ${inter('_connecteur',T('Brancher ce PC au connecteur','Connect this PC to the connector','Conectar este PC al conector'),E.connecteur.actif?(E.connecteur.connecte?'● '+T('Connecté','Connected','Conectado'):T('Connexion…','Connecting…','Conectando…')+(E.connecteur.erreur?' ('+esc(E.connecteur.erreur)+')':'')):T('Une connexion sortante et sûre ; rien à ouvrir chez toi.','A safe outgoing connection; nothing to open on your side.','Una conexión saliente y segura; nada que abrir.'))}
 <ol class="etapes">
 <li>${T('Copie l\'adresse de Pocketgeist :','Copy the Pocketgeist address:','Copia la dirección de Pocketgeist:')} <button class="b second mini" onclick="copierAdresse(this)">${T('Copier l\'adresse','Copy the address','Copiar la dirección')}</button></li>
 <li>${T('Ouvre les connecteurs de Claude :','Open Claude\'s connectors:','Abre los conectores de Claude:')} <button class="b second mini" onclick="api('action',{quoi:'lien',url:'https://claude.ai/settings/connectors'})">${T('Ouvrir Claude','Open Claude','Abrir Claude')}</button></li>
 <li>${T('« Ajouter un connecteur personnalisé », colle l\'adresse, puis « Connecter ».','“Add custom connector”, paste the address, then “Connect”.','«Añadir conector personalizado», pega la dirección y «Conectar».')}</li>
 <li>${T('Sur la page Pocketgeist qui s\'ouvre : « Ouvrir Pocketgeist pour autoriser », puis Autoriser. C\'est tout.','On the Pocketgeist page that opens: “Open Pocketgeist to allow”, then Allow. That\'s all.','En la página de Pocketgeist que se abre: «Abrir Pocketgeist para permitir» y Permitir. Eso es todo.')}</li></ol>
 <div class="doux petit">${T('Sans le bouton (autre appareil) : ','Without the button (another device): ','Sin el botón (otro dispositivo): ')}<a class="lien" onclick="montrerCode()">${T('afficher un code','show a code','mostrar un código')}</a></div>
 <div class="titre-r">${T('Adresse du connecteur','Connector address','Dirección del conector')}</div><div class="doux petit" style="margin-bottom:8px">${E.connecteur.adresse_reglee?T('Ton connecteur','Your connector','Tu conector'):T('Connecteur commun de Pocketgeist','Pocketgeist shared connector','Conector común de Pocketgeist')}</div>
 <input type="text" id="adr_connecteur" placeholder="${T('Connecteur commun','Shared connector','Conector común')}" value="${esc(E.connecteur.adresse_reglee||'')}" autocomplete="off" style="margin-bottom:8px"><div class="boutons"><button class="b second" onclick="api('connecteur',{quoi:'adresse',adresse:$('#adr_connecteur').value}).then(r=>{if(r&&r.erreur)alert(r.erreur);rafraichir(true)})">✓ ${T('Enregistrer l\'adresse','Save the address','Guardar la dirección')}</button>${E.connecteur.adresse_reglee?`<button class="b second" onclick="api('connecteur',{quoi:'adresse',adresse:''}).then(()=>rafraichir(true))">↺ ${T('Connecteur commun','Shared connector','Conector común')}</button>`:''}</div>
 ${E.connecteur.actif?`<div class="doux petit" style="margin-top:8px"><a class="lien" onclick="confirmer(T('Les comptes Claude reliés à ce PC perdent l\\'accès et ce PC est effacé du connecteur. Il faudra le relier de nouveau.','Every Claude account linked to this PC loses access, and this PC is erased from the connector. You will have to link it again.','Las cuentas de Claude vinculadas a este PC pierden el acceso y este PC se borra del conector. Tendrás que vincularlo de nuevo.'),()=>api('connecteur',{quoi:'revoquer'}))">${T('Déconnecter l\'appli Claude','Disconnect the Claude app','Desconectar la app de Claude')}</a></div>`:''}</div>
 <div class="section">${T('Assistant','Assistant','Asistente')}</div><div class="carte">
 <div class="titre-r" style="margin-top:0">${T('Moteur','Engine','Motor')}</div>${choix('assistant_moteur',[['cle',T('Ma clé d\'API Claude','My Claude API key','Mi clave de API de Claude'),T('Facturée à l\'usage par Anthropic.','Billed per use by Anthropic.','Facturada por uso por Anthropic.')],['serveur',T('Mon serveur','My server','Mi servidor'),a.serveur?esc(a.serveur):T('Le relais Pocketgeist, avec ton abonnement (adresse à donner dans la page Assistant).','The Pocketgeist relay, with your subscription (address in the Assistant page).','El relé Pocketgeist, con tu suscripción.')]])}
 <div class="titre-r">${T('Modèle','Model','Modelo')}</div>${choix('assistant_modele',Object.entries(a.modeles).map(([v,t])=>[v,t,v==='claude-sonnet-5-5'?T('Bon et peu coûteux (conseillé)','Good and inexpensive (recommended)','Bueno y económico (recomendado)'):v==='claude-opus-5-5'?T('Le plus capable, plus cher','Most capable, more expensive','El más capaz, más caro'):T('Le plus rapide et le moins cher','Fastest and cheapest','El más rápido y barato')]))}
 ${a.configure?`<div class="boutons"><button class="b second" onclick="confirmer(T('Oublier la clé d\\'API de ce PC ?','Forget the API key on this PC?','¿Olvidar la clave de API de este PC?'),()=>asst({quoi:'oublier_cle'}))">${T('Oublier la clé d\'API','Forget the API key','Olvidar la clave de API')}</button></div>`:''}</div>
 <div class="section">${T('Dépannage','Troubleshooting','Solución de problemas')}</div><div class="carte">
 <div class="ligne" onclick="action('journal')"><div class="t"><b>${T('Ouvrir le journal','Open the log','Abrir el registro')}</b></div><div class="chev">›</div></div></div></details>
 <div class="section">${T('À propos','About','Acerca de')}</div><div class="carte">${carteMaj()}${inter('maj_auto',T('Mises à jour automatiques','Automatic updates','Actualizaciones automáticas'),T('Installe les nouvelles versions en dehors des séances.','Installs new versions outside sessions.','Instala las nuevas versiones fuera de las sesiones.'))}<div class="ligne" onclick="aller('licences')"><div class="t"><b>📄 ${T('Licences des composants','Component licences','Licencias de los componentes')}</b><span>${T('Les composants libres de Pocketgeist Desktop et leurs licences','The free components of Pocketgeist Desktop and their licences','Los componentes libres de Pocketgeist Desktop y sus licencias')}</span></div><div class="chev">›</div></div></div>`},
licences(){if(!LIC){api('licences').then(r=>{LIC=r.composants||[];dessiner(true)});return entete(T('Licences des composants','Component licences','Licencias de los componentes'),'','reglages')+'<div class="carte doux">…</div>'}
 /* chaque licence demande de garder sa mention, comme dans toutes les applis (27/11/2026) */
 return entete(T('Licences des composants','Component licences','Licencias de los componentes'),T('Composants libres utilisés par Pocketgeist Desktop','Free components used by Pocketgeist Desktop','Componentes libres usados por Pocketgeist Desktop'),'reglages')+
 '<div class="carte">'+LIC.map((c,i)=>`<details class="repli"><summary>📄 ${esc(c.nom)} ${c.version?`<span class="doux petit">${esc(c.version)}</span>`:''} <span class="doux petit">· ${esc(c.licence||'?')}</span></summary>${c.texte?`<pre class="licence">${esc(c.texte)}</pre>`:''}</details>`).join('')+'</div>'},
applis(){const r=R();return entete(T('Applis : ne pas déranger, interdites','Apps: do not disturb, forbidden','Apps: no molestar, prohibidas'),'','reglages')+
 `<div class="carte"><div class="doux petit">${T('Comme les applis de Tailscale : toutes sauf celles que tu coches, ou seulement celles que tu coches. Dans une appli interdite, l\'IA ne lit ni n\'agit ; elle peut seulement en sortir. Ne pas déranger : dans ces applis (un jeu, par exemple), aucune demande de permission n\'apparaît, l\'IA attend que tu en sortes ; si tu as déjà accepté, la séance continue.','Like Tailscale\'s apps: all except the ones you tick, or only the ones you tick. In a forbidden app the AI neither reads nor acts; it can only leave. Do not disturb: in these apps (a game, for example) no permission request appears, the AI waits until you leave; if you already accepted, the session goes on.','Como las apps de Tailscale: todas menos las que marques, o solo las que marques. No molestar: en estas apps (un juego, por ejemplo) no aparece ninguna petición de permiso, la IA espera a que salgas; si ya aceptaste, la sesión continúa.')}</div>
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
 const t=PROGS.filter(p=>!f||p.includes(f)).sort((a,b)=>(l.includes(b)||c.includes(b))-(l.includes(a)||c.includes(a)));el.innerHTML=t.length?t.map(p=>`<div class="appli"><span>${esc(p)}</span><span class="doux petit" style="flex:none">${cal}</span><label class="inter"><input type="checkbox" ${c.includes(p)?'checked':''} onchange="cocher('applis_calmes','${esc(p)}',this.checked)"><i></i></label><span class="doux petit" style="flex:none">${nom}</span><label class="inter"><input type="checkbox" ${l.includes(p)?'checked':''} onchange="cocher('applis_liste','${esc(p)}',this.checked)"><i></i></label></div>`).join(''):`<div class="vide">${T('Entrée pour ajouter','Enter to add','Intro para añadir')} « ${esc(f)} »</div>`}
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
 if(!q.en_seance)return ['att','⏳',T('Pas remis : la séance est finie','Not delivered: the session ended','No entregado: la sesión terminó')];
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
async function envoyer(){const t=$('#ordre').value.trim();if(!t)return;$('#ordre').value='';await asst({quoi:'envoyer',texte:t})}
function confirmer(q,f){const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${q}</h3><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="oui">${T('Effacer','Delete','Borrar')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>d.remove();d.querySelector('#oui').onclick=()=>{d.remove();f()}}
function proposerTuto(){const d=document.createElement('div');d.className='fond-modal';d.innerHTML=`<div class="modal"><h3>${T('Découvrir Pocketgeist ?','Discover Pocketgeist?','¿Descubrir Pocketgeist?')}</h3><div class="doux">${T('Veux-tu découvrir Pocketgeist en deux minutes ? Il te guide lui-même, étape par étape, par le texte sous la bulle. Tu pourras le refaire depuis l\'accueil.','Would you like to discover Pocketgeist in two minutes? It guides you step by step with the text under the bubble. You can replay it from the home page.','¿Quieres descubrir Pocketgeist en dos minutos? Te guía paso a paso con el texto bajo la burbuja.')}</div><div class="boutons" style="justify-content:flex-end"><button class="b second" id="non">${T('Plus tard','Later','Más tarde')}</button><button class="b" id="oui">${T('Lancer le tutoriel','Start the tutorial','Iniciar el tutorial')}</button></div></div>`;document.body.append(d);d.querySelector('#non').onclick=()=>d.remove();d.querySelector('#oui').onclick=()=>{d.remove();action('tutoriel')}}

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
 const lignes=l.map(s=>`<div class="ligne-appareil"><span class="ic">🌐</span><div class="t"><b>${esc(s.nom)}</b></div>
  <button class="b mini" onclick="navAction('ouvrir',${s.i})">↗ ${T('Ouvrir','Open','Abrir')}</button><button class="b second mini" title="${T('Renommer ou supprimer','Rename or delete','Renombrar o eliminar')}" onclick="feuilleSeance(${s.i})">⋯</button></div>`).join('');
 const opts=['brave','edge','chrome'].map(n=>[n,NAVS[n],(d.installes||[]).includes(n)?'':T('Pas installé','Not installed','No instalado')]);
 if(!R().navigateur&&d.choisi)R().navigateur=d.choisi;
 feuille(`<h3>🌐 ${T('Séances du navigateur','Browser sessions','Sesiones del navegador')}</h3><div class="doux petit">${T('Chaque séance a ses propres connexions aux sites, séparées des autres séances et de ton navigateur habituel.','Each session has its own sign-ins to websites, separate from the other sessions and from your usual browser.','Cada sesión tiene sus propios inicios de sesión, separados de las otras sesiones y de tu navegador habitual.')}</div>
 ${lignes}<div class="boutons"><button class="b second" onclick="navAction('creer')">➕ ${T('Nouvelle séance vierge','New blank session','Nueva sesión en blanco')}</button></div>
 <div class="titre-champ">${T('Navigateur utilisé','Browser used','Navegador usado')}</div>${choix('navigateur',opts)}
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`);FN.ouverte=true}
async function navAction(quoi,i,extra){const s=((NV.d||{}).seances||[])[i]||{};let r;try{r=await api('navigateur',{quoi,id:s.id||'',...(extra||{})})}catch(e){r=null}
 if(r){NV.d=r;NV.t=Date.now()}if(quoi==='ouvrir'||quoi==='creer')fermerFeuille();dessiner(false);
 if(r&&r.erreur==='absent'){const nom=NAVS[r.navigateur]||r.navigateur;
  feuille(`<h3>⬇ ${esc(T(nom+' n\'est pas installé',nom+' is not installed',nom+' no está instalado'))}</h3><div class="doux">${T('Télécharge-le depuis son site officiel et installe-le, puis rouvre la séance. Ou choisis un autre navigateur dans la liste.','Download it from its official site and install it, then open the session again. Or choose another browser in the list.','Descárgalo de su sitio oficial e instálalo, y vuelve a abrir la sesión. O elige otro navegador de la lista.')}</div>
  <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button><button class="b" onclick="api('navigateur',{quoi:'telecharger',nom:'${esc(r.navigateur)}'});fermerFeuille()">⬇ ${T('Page de téléchargement','Download page','Página de descarga')}</button></div>`)}
 else if(r&&r.ok)toast('↗ '+T('La séance s\'ouvre…','The session is opening…','La sesión se abre…'),2000)}
function feuilleSeance(i){const s=((NV.d||{}).seances||[])[i];if(!s)return;FN.ouverte=false;
 feuille(`<h3>🌐 ${esc(s.nom)}</h3><div class="titre-champ">${T('Nom de la séance','Session name','Nombre de la sesión')}</div><input type="text" id="nv_nom" value="${esc(s.nom)}" maxlength="40" onkeydown="if(event.key==='Enter'){navAction('renommer',${i},{nom:this.value}).then(feuilleSeances)}">
 <div class="actions"><button class="b danger" onclick="feuilleSupprimerSeance(${i})">🗑 ${T('Supprimer','Delete','Eliminar')}</button><button class="b" onclick="navAction('renommer',${i},{nom:$('#nv_nom').value}).then(feuilleSeances)">💾 ${T('Enregistrer','Save','Guardar')}</button></div>`)}
function feuilleSupprimerSeance(i){const s=((NV.d||{}).seances||[])[i];if(!s)return;
 feuille(`<h3>🗑 ${esc(T('Supprimer « '+s.nom+' » ?','Delete “'+s.nom+'”?','¿Eliminar «'+s.nom+'»?'))}</h3><div class="doux">${T('Ses connexions aux sites, son historique et ses cookies sont effacés. Les fichiers téléchargés restent.','Its sign-ins to websites, history and cookies are erased. Downloaded files stay.','Se borran sus inicios de sesión, su historial y sus cookies. Los archivos descargados se quedan.')}</div>
 <div class="actions"><button class="b second" onclick="feuilleSeances()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" onclick="navAction('supprimer',${i}).then(feuilleSeances)">🗑 ${T('Supprimer','Delete','Eliminar')}</button></div>`)}
/* ---- Compte Pocketgeist (16/12/2026) : e-mail + code reçu par mail ; les appareils du compte se voient ---- */
const CPT={d:null,t:0,en_cours:false};
async function lireCompte(){CPT.en_cours=true;try{CPT.d=await api('connecteur',{quoi:'compte_appareils'})}catch(e){CPT.d={erreur:'reseau'}}CPT.en_cours=false;CPT.t=Date.now();if(page==='appareils'||page==='reglages')dessiner(false)}
function suivreCompte(){if((E.compte||'')&&!CPT.en_cours&&Date.now()-CPT.t>30000)lireCompte()}
function nomAppareil(a){return a.nom||T('Appareil sans nom','Unnamed device','Dispositivo sin nombre')}
const icAppareil=a=>a.genre==='pc'?'💻':a.genre==='cloud'?'☁️':'📱';
function erreurCompte(e){return ({adresse:T('Cette adresse e-mail n\'est pas valable.','This email address is not valid.','Esta dirección de correo no es válida.'),
 code:T('Code faux ou expiré.','Wrong or expired code.','Código incorrecto o caducado.'),trop:T('Trop de demandes : réessaie dans une heure.','Too many requests: try again in an hour.','Demasiadas solicitudes: vuelve a intentarlo dentro de una hora.'),
 envoi:T('L\'e-mail n\'a pas pu partir : réessaie plus tard.','The email could not be sent: try again later.','No se ha podido enviar el correo: inténtalo más tarde.')})[e]
 ||T('Pas de réponse du serveur de Pocketgeist : vérifie la connexion à Internet.','No answer from the Pocketgeist server: check your Internet connection.','Sin respuesta del servidor de Pocketgeist: comprueba la conexión a Internet.')}
/* Réglages → Compte : le seul endroit où il se gère (adresse, noms, retirer, se déconnecter) ; s'en servir, c'est l'onglet Appareils */
function carteCompte(){const c=E.compte||'',titre=`<div class="section">${T('Compte Pocketgeist','Pocketgeist account','Cuenta de Pocketgeist')}</div>`;
 if(!c)return titre+`<div class="carte"><div class="doux petit">${T('Une adresse e-mail relie tes téléphones, tes PC et ton serveur.','One email address links your phones, PCs and server.','Un correo electrónico vincula tus teléfonos, PC y servidor.')}</div>
 <div class="boutons"><button class="b" onclick="feuilleCompte()">✉️ ${T('Se connecter','Sign in','Iniciar sesión')}</button></div></div>`;
 suivreCompte();const d=CPT.d||{},l=d.appareils||[];
 const liste=d.erreur?`<div class="doux petit">${esc(erreurCompte(d.erreur))}</div>`:!CPT.d?`<div class="doux petit">${T('Recherche des appareils du compte…','Looking for the account\'s devices…','Buscando los dispositivos de la cuenta…')}</div>`:
  l.map((a,i)=>({...a,i})).sort((a,b)=>!!b.moi-!!a.moi).map(a=>`<div class="ligne-appareil"><span class="ic">${icAppareil(a)}</span><div class="t"><b>${esc(nomAppareil(a))}</b>${a.moi?`<span>${T('Ce PC','This PC','Este PC')}</span>`:''}</div><button class="b second mini" onclick="feuilleRenommer(${a.i})">✏️ ${T('Renommer','Rename','Renombrar')}</button>${a.moi?'':`<button class="b second mini" onclick="feuilleRetirerAppareil(${a.i})">✕ ${T('Retirer','Remove','Quitar')}</button>`}</div>`).join('');
 return titre+`<div class="carte"><div class="compte-connecte"><span class="pastille ok"></span>${T('Connecté','Signed in','Sesión iniciada')} : <b>${esc(c)}</b></div>${liste}
 <div class="boutons"><button class="b second" onclick="feuilleDeconnexion()">🚪 ${T('Se déconnecter','Sign out','Cerrar sesión')}</button></div></div>`}
/* ---- Appareils (27/12/2026) : tout ce que la personne peut utiliser d'ici, une carte par appareil ---- */
function teteAppareil(ic,nom,sous,ok){return `<div class="tete-appareil"><div class="ic">${ic}</div><div class="t"><h2>${esc(nom)}</h2>${sous?`<span class="${ok?'en-ligne':''}">${sous}</span>`:''}</div></div>`}
function ligneOuvrir(ic,nom,detail,clic,options){return `<div class="ligne-appareil"><span class="ic">${ic}</span><div class="t"><b>${nom}</b>${detail?`<span>${detail}</span>`:''}</div><button class="b mini" onclick="${clic}">${T('Ouvrir','Open','Abrir')}</button>${options||''}</div>`}
function pageAppareils(){const c=E.compte||'',m=E.moncloud||{},v=E.ecran||{};suivreCompte();if(!NV.d&&!NV.en_cours)lireNav();
 const d=c?(CPT.d||{}):{},l=(d.appareils||[]).map((a,i)=>({...a,i})),moi=l.find(a=>a.moi),nuages=l.filter(a=>a.genre==='cloud'),autres=l.filter(a=>!a.moi&&a.genre!=='cloud');
 const nav=T('Navigateur','Browser','Navegador'),tel=T('Téléphone virtuel','Virtual phone','Teléfono virtual'),etat=a=>a.en_ligne?T('En ligne','Online','En línea'):T('Hors ligne','Offline','Desconectado');
 const pareil=(a,n)=>String(a||'').toLowerCase()===String(n||'').toLowerCase();
 /* le navigateur de l'IA, quand il n'est pas celui d'un cloud déjà dans la liste */
 const nomIA=!m.relie&&v.adresse?(v.nom||nomCloud()):'';
 const ligneIA=ligneOuvrir('🤖',T('Navigateur de l\'IA','AI\'s browser','Navegador de la IA'),v.occupe?T('L\'IA s\'en sert en ce moment','The AI is using it right now','La IA lo está usando ahora'):T('Là où l\'IA fait ses tâches sur le web','Where the AI does its web tasks','Donde la IA hace sus tareas en la web'),"aller('ecran')");
 const carte=(tete,corps)=>`<div class="carte">${tete}${corps}</div>`,cartes=[];
 cartes.push(carte(teteAppareil('💻',moi?nomAppareil(moi):E.nom_pc||T('Ce PC','This PC','Este PC'),T('Ce PC','This PC','Este PC')),
  ligneOuvrir('🌐',nav,T('Séparé de ton navigateur habituel','Separate from your usual browser','Separado de tu navegador habitual'),'ouvrirNavigateur()',`<button class="b second mini" title="${T('Séances du navigateur','Browser sessions','Sesiones del navegador')}" onclick="feuilleSeances()">⋯</button>`)+
  (c?inter('partage_actif','🖱️ '+T('Mes autres appareils peuvent piloter ce PC','My other devices can control this PC','Mis otros dispositivos pueden controlar este PC'),T('Une demande s\'affiche ici à chaque fois. Écran principal seulement.','A request appears here each time. Main screen only.','Cada vez aparece aquí una solicitud. Solo la pantalla principal.'))+
   (R().partage_actif?inter('partage_sans_demander','🔓 '+T('Sans demander','Without asking','Sin preguntar'),T('Pour piloter ce PC quand personne n\'est devant.','To control this PC when nobody is in front of it.','Para controlar este PC cuando no hay nadie delante.')):''):'')));
 const directVu=m.relie&&!nuages.some(a=>pareil(a.nom,m.nom));
 for(const a of nuages){const direct=m.relie&&pareil(a.nom,m.nom)&&!a.en_ligne,clic=q=>direct?`ouvrirMC('${q}')`:`ouvrirCloudCompte(${a.i},'${q}')`;
  cartes.push(carte(teteAppareil('☁️',nomAppareil(a),etat(a),a.en_ligne),ligneOuvrir('🌐',nav,'',clic('navigateur'))+ligneOuvrir('📱',tel,'',clic('telephone'))+(nomIA&&pareil(a.nom,nomIA)?ligneIA:'')))}
 if(directVu)cartes.push(carte(teteAppareil('☁️',nomCloud(),''),ligneOuvrir('🌐',nav,'',"ouvrirMC('navigateur')")+ligneOuvrir('📱',tel,'',"ouvrirMC('telephone')")));
 if(nomIA&&!nuages.some(a=>pareil(a.nom,nomIA)))cartes.push(carte(teteAppareil('☁️',nomIA,''),ligneIA));
 for(const a of autres)cartes.push(carte(teteAppareil(icAppareil(a),nomAppareil(a),etat(a),a.en_ligne),a.partage?`<div class="boutons"><button class="b" onclick="ouvrirCloudCompte(${a.i})">🖱️ ${T('Piloter l\'écran','Control the screen','Controlar la pantalla')}</button></div>`
  :a.en_ligne?`<div class="doux petit">${a.genre==='pc'?T('Pour le piloter d\'ici, active « Mes autres appareils peuvent piloter ce PC » dans son onglet Appareils.','To control it from here, turn on “My other devices can control this PC” in its Devices tab.','Para controlarlo desde aquí, activa «Mis otros dispositivos pueden controlar este PC» en su pestaña Dispositivos.')
   :T('Pour le piloter d\'ici, active « Mes autres appareils peuvent piloter ce téléphone » dans son onglet Appareils.','To control it from here, turn on “My other devices can control this phone” in its Devices tab.','Para controlarlo desde aquí, activa «Mis otros dispositivos pueden controlar este teléfono» en su pestaña Dispositivos.')}</div>`:''));
 if(!c)cartes.push(`<div class="carte"><div class="tete-appareil"><div class="ic">✉️</div><div class="t"><h2>${T('Connecter tes appareils','Connect your devices','Conectar tus dispositivos')}</h2></div></div><div class="doux petit">${T('Tes téléphones, tes PC et ton serveur s\'affichent ici, et tu t\'en sers depuis ce PC. Une adresse e-mail suffit.','Your phones, PCs and server show up here, and you can use them from this PC. An email address is enough.','Tus teléfonos, PC y servidor aparecen aquí y los usas desde este PC. Basta con un correo electrónico.')}</div><div class="boutons"><button class="b" onclick="feuilleCompte()">✉️ ${T('Se connecter','Sign in','Iniciar sesión')}</button></div></div>`);
 if(!nuages.length&&!m.relie&&!m.distant&&(!c||(CPT.d&&!CPT.d.erreur)))cartes.push(`<div class="carte"><div class="tete-appareil"><div class="ic">☁️</div><div class="t"><h2>${T('Mon cloud','My cloud','Mi nube')}</h2></div></div><div class="doux petit">${T('Un navigateur et un téléphone virtuel, sur ton propre serveur. L\'IA s\'en sert sans toucher à ce PC.','A browser and a virtual phone, on your own server. The AI uses them without touching this PC.','Un navegador y un teléfono virtual, en tu propio servidor. La IA los usa sin tocar este PC.')}</div><div class="boutons"><button class="b second" onclick="feuilleRelier()">🔗 ${T('Relier mon cloud','Link my cloud','Vincular mi nube')}</button></div></div>`);
 return entete(T('Appareils','Devices','Dispositivos'),T('Tout ce que tu peux utiliser d\'ici','Everything you can use from here','Todo lo que puedes usar desde aquí'),'')+
  (d.erreur?`<div class="carte doux petit">⚠ ${esc(erreurCompte(d.erreur))}</div>`:'')+`<div class="grille">${cartes.join('')}</div>`}
/* Réglages → Avancé : le cloud relié par code (celui dont l'IA se sert depuis ce PC) */
function carteCloud(){const m=E.moncloud||{},a=m.adresse||m.distant||'';
 return `<div class="section">${T('Mon cloud','My cloud','Mi nube')}</div><div class="carte"><div class="doux petit">${a?`${T('Relié','Linked','Vinculada')} : ${esc(nomCloud())} · <span class="adresse">${esc(a)}</span>`:T('Aucun cloud relié par code.','No cloud linked with a code.','Ninguna nube vinculada con código.')}</div>
 <div class="boutons"><button class="b second" onclick="${a?'feuilleCloud()':'feuilleRelier()'}">${a?'⚙ '+T('Changer','Change','Cambiar'):'🔗 '+T('Relier mon cloud','Link my cloud','Vincular mi nube')}</button></div></div>`}
function feuilleRenommer(i){const a=((CPT.d||{}).appareils||[])[i];if(!a)return;window.cpRenommer=a.id;
 feuille(`<h3>✏️ ${T('Renommer','Rename','Renombrar')}</h3><div class="doux">${T('Ce nom s\'affiche sur tous tes appareils.','This name appears on all your devices.','Este nombre aparece en todos tus dispositivos.')}</div>
 <div class="titre-champ">${T('Nom de l\'appareil','Device name','Nombre del dispositivo')}</div><input type="text" id="cp_nom" value="${esc(a.nom||'')}" maxlength="40" autocomplete="off" spellcheck="false" onkeydown="if(event.key==='Enter')renommerAppareil()">
 <div class="erreur" id="cp_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="cp_ok" onclick="renommerAppareil()">💾 ${T('Enregistrer','Save','Guardar')}</button></div>`);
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
 feuille(`<h3>✉️ ${T('Se connecter','Sign in','Iniciar sesión')}</h3><div class="doux">${T('Tu vas recevoir un code par e-mail. Pas de mot de passe.','You will receive a code by email. No password.','Recibirás un código por correo. Sin contraseña.')}</div>
 <div class="titre-champ">${T('Adresse e-mail','Email address','Correo electrónico')}</div><input type="email" id="cp_email" value="${esc(email||'')}" autocomplete="email" spellcheck="false" onkeydown="if(event.key==='Enter')envoyerCodeCompte()">
 <div class="erreur" id="cp_err">${esc(err||'')}</div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b" id="cp_ok" onclick="envoyerCodeCompte()">✉️ ${T('Recevoir un code','Get a code','Recibir un código')}</button></div>`);
 setTimeout(()=>{const c=$('#cp_email');c&&c.focus()},260)}
async function envoyerCodeCompte(){const email=($('#cp_email').value||'').trim(),b=$('#cp_ok');if(b)b.disabled=true;
 let r;try{r=await api('connecteur',{quoi:'compte_code',email})}catch(e){r={erreur:'reseau'}}
 if(b)b.disabled=false;if(r&&r.ok)feuilleCodeCompte(email,r.compte);else $('#cp_err').textContent=erreurCompte(r&&r.erreur)}
function feuilleCodeCompte(email,masque,err){
 feuille(`<h3>🔢 ${T('Code reçu par e-mail','Code received by email','Código recibido por correo')}</h3><div class="doux">${esc(T('Code envoyé à ','Code sent to ','Código enviado a ')+masque)}. ${T('Valable 10 minutes. Regarde aussi dans les courriers indésirables.','Valid for 10 minutes. Check your spam folder too.','Válido 10 minutos. Mira también en el correo no deseado.')}</div>
 <div class="titre-champ">${T('Code','Code','Código')}</div><input type="text" id="cp_code" class="code" placeholder="000 000" inputmode="numeric" maxlength="7" autocomplete="one-time-code" oninput="this.value=this.value.replace(/\\D/g,'').slice(0,6).replace(/^(\\d{3})(\\d)/,'$1 $2')" onkeydown="if(event.key==='Enter')validerCodeCompte()">
 <div class="erreur" id="cp_err">${esc(err||'')}</div><div class="actions"><button class="b second" onclick="feuilleCompte('',${JSON.stringify(email).replace(/"/g,'&quot;')})">✕ ${T('Retour','Back','Volver')}</button><button class="b" id="cp_ok" onclick="validerCodeCompte()">✓ ${T('Se connecter','Sign in','Iniciar sesión')}</button></div>`);
 window.cpEmail=email;window.cpMasque=masque;setTimeout(()=>{const c=$('#cp_code');c&&c.focus()},260)}
async function validerCodeCompte(){const code=($('#cp_code').value||'').replace(/\s/g,''),b=$('#cp_ok');if(b)b.disabled=true;
 let r;try{r=await api('connecteur',{quoi:'compte_connexion',email:window.cpEmail,code})}catch(e){r={erreur:'reseau'}}
 if(b)b.disabled=false;if(r&&r.ok){CPT.d=null;CPT.t=0;fermerFeuille();await rafraichir(true);return}
 if(r&&r.erreur==='code'){$('#cp_err').textContent=erreurCompte('code');return}feuilleCompte(erreurCompte(r&&r.erreur),window.cpEmail)}
function feuilleDeconnexion(){feuille(`<h3>🚪 ${T('Se déconnecter','Sign out','Cerrar sesión')}</h3><div class="doux">${T('Ce PC quitte le compte : il ne verra plus tes autres appareils, et eux ne le verront plus. Tu pourras te reconnecter avec un nouveau code.','This PC leaves the account: it will no longer see your other devices, and they will no longer see it. You can sign in again with a new code.','Este PC sale de la cuenta: ya no verá tus otros dispositivos, ni ellos a él. Podrás volver a entrar con un código nuevo.')}</div>
 <div class="erreur" id="cp_err"></div><div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="cp_ok" onclick="retirerCompte()">🚪 ${T('Se déconnecter','Sign out','Cerrar sesión')}</button></div>`)}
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
 feuille(`<h3>🔗 ${T('Relier mon cloud','Link my cloud','Vincular mi nube')}</h3>
 ${autre?`<div class="volet"><div class="doux petit">${T('L\'adresse du navigateur de l\'IA et le jeton (fichier .env du kit, ligne JETON=).','The AI browser\'s address and the token (the kit\'s .env file, line JETON=).','La dirección del navegador de la IA y el token (archivo .env del kit, línea JETON=).')}</div>
  <div class="titre-champ">${T('Adresse du navigateur de l\'IA','AI browser address','Dirección del navegador de la IA')}</div><input type="text" id="mc_distant" placeholder="http://100.64.0.1:8043" value="${esc(m.distant||'')}" autocomplete="off" spellcheck="false">
  <div class="titre-champ">${T('Jeton','Token','Token')}</div><input type="password" id="mc_jeton" placeholder="${m.distant?T('Inchangé si vide','Unchanged if empty','Sin cambios si está vacío'):T('Jeton donné par l\'installation','Token given by the installation','Token dado por la instalación')}" autocomplete="off" onkeydown="if(event.key==='Enter')enregistrerMain()"></div>`
 :`<div class="volet"><div class="doux petit">${T('Sur ton serveur, l\'installation du kit affiche l\'adresse de Mon cloud et un code à 6 chiffres.','On your server, the kit\'s installation shows the Mon cloud address and a 6-digit code.','En tu servidor, la instalación del kit muestra la dirección de Mon cloud y un código de 6 cifras.')}</div>
  <div class="titre-champ">${T('Adresse de Mon cloud','Mon cloud address','Dirección de Mon cloud')}</div><input type="text" id="mc_adresse" placeholder="http://100.64.0.1:8045" value="${esc(m.adresse||'')}" autocomplete="off" spellcheck="false">
  <div class="titre-champ">${T('Code','Code','Código')}</div><input type="text" id="mc_code" class="code" placeholder="000 000" inputmode="numeric" maxlength="7" autocomplete="one-time-code" oninput="this.value=this.value.replace(/\\D/g,'').slice(0,6).replace(/^(\\d{3})(\\d)/,'$1 $2')" onkeydown="if(event.key==='Enter')relierCloud()"></div>`}
 <div class="erreur" id="mc_err"></div>
 <button class="lien-b" onclick="feuilleRelier(${!autre})">${autre?'🔢 '+T('Avec un code','With a code','Con un código'):'⌨ '+T('Autre façon : adresse et jeton','Other way: address and token','Otra forma: dirección y token')}</button>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Annuler','Cancel','Cancelar')}</button>${autre?`<button class="b" id="mc_ok" onclick="enregistrerMain()">💾 ${T('Enregistrer','Save','Guardar')}</button>`:`<button class="b" id="mc_ok" onclick="relierCloud()">🔗 ${T('Relier','Link','Vincular')}</button>`}</div>`);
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
 feuille(`<h3>☁ ${esc(nomCloud())}</h3><div class="adresse">${esc(m.adresse||m.distant||'')}</div>
 <button class="b second ligne-choix" onclick="feuilleRelier()">🔗 ${T('Relier de nouveau, ou un autre cloud','Link again, or another cloud','Vincular de nuevo, u otra nube')}</button>
 <button class="b second ligne-choix danger-texte" onclick="feuilleRetirer()">🗑 ${T('Retirer ce cloud de ce PC','Remove this cloud from this PC','Quitar esta nube de este PC')}</button>
 <div class="actions"><button class="b second" onclick="fermerFeuille()">✕ ${T('Fermer','Close','Cerrar')}</button></div>`)}
function feuilleRetirer(){feuille(`<h3>🗑 ${T('Retirer ce cloud ?','Remove this cloud?','¿Quitar esta nube?')}</h3><div class="doux">${T('L\'IA ne pourra plus s\'en servir depuis ce PC. Rien n\'est effacé sur ton serveur : tu pourras le relier de nouveau avec un code.','The AI will no longer be able to use it from this PC. Nothing is erased on your server: you can link it again with a code.','La IA ya no podrá usarla desde este PC. No se borra nada en tu servidor: podrás vincularla de nuevo con un código.')}</div>
 <div class="erreur" id="mc_err"></div><div class="actions"><button class="b second" onclick="feuilleCloud()">✕ ${T('Annuler','Cancel','Cancelar')}</button><button class="b danger" id="mc_ok" onclick="retirerCloud()">🗑 ${T('Retirer','Remove','Quitar')}</button></div>`)}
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
function dessiner(force){dessinerOnglets();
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
 if(page==='ecran')majVerrou();if(page==='applis')filtrer();if(page==='question'){majTalk();setTimeout(()=>{const r=$('#reponse');if(r&&!r.closest('.cache')&&!(E.question||{}).attend)r.focus()},280)}if(page==='assistant'&&bas)$('#m').scrollTop=$('#m').scrollHeight}
let perdu=0;
function connexion(ok){const b=$('#perdu');if(ok){const revenue=perdu>=3||!!b;perdu=0;b&&b.remove();if(revenue)setTimeout(()=>dessiner(true),0);return} /* Pocketgeist relancé : la page se redessine d'elle-même */
 if(++perdu<3||b)return;const d=document.createElement('div');d.id='perdu';d.className='perdu';
 d.textContent=T('Connexion à Pocketgeist perdue : nouvelle tentative…','Connection to Pocketgeist lost: retrying…','Conexión con Pocketgeist perdida: reintentando…');document.body.append(d)}
async function rafraichir(force){let n;try{n=await api('etat')}catch(e){connexion(false);return}
 if(n.erreur){connexion(false);return}connexion(true);E=n;L=E.langue||'fr';document.documentElement.lang=L;appliquerTheme((E.reglages||{}).theme,true);
 if(E.aller_a){const a=E.aller_a;
  if(a.startsWith('approuver|')){const [,d,n]=a.split('|');page='accueil';force=true;setTimeout(()=>demanderApprobation(d,n),50)}
  else if(a.startsWith('partage|')){const de=a.slice(8);setTimeout(()=>demanderPartage(de),50)}
  else if(a==='code'){page='reglages';force=true;setTimeout(montrerCode,50)}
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

