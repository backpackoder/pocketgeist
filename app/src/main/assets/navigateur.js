// La page où l'IA travaille en arrière-plan (NavigateurFond) : lire ce qui s'y touche, et dire ce qu'est un élément avant
// d'y toucher. Rien n'est changé dans la page. Remis à chaque page neuve ; renvoie toujours du JSON.
(() => {
  if (window.__pocketgeist) return;
  const BOUTON = 'button,a,input,summary,label,[role=button],[role=menuitem],[role=option],[role=tab],[onclick]';
  const SEL = 'a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=textbox],[role=checkbox],[role=radio],' +
    '[role=option],[role=menuitem],[role=tab],[role=combobox],[role=switch],[contenteditable=""],[contenteditable=true],[onclick],[tabindex="0"]';
  let vus = [];
  const net = (s) => String(s || '').replace(/\s+/g, ' ').trim();
  const cadre = (f) => { try { return f.contentDocument && f.contentDocument.body ? f.contentDocument : null } catch (e) { return null } };
  const estCadre = (e) => !!e && (e.tagName === 'IFRAME' || e.tagName === 'FRAME');
  const visible = (e) => {
    const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    const s = e.ownerDocument.defaultView.getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0' };
  // la place de l'élément dans la fenêtre entière, même dans un cadre du même site
  const place = (e) => {
    const r = e.getBoundingClientRect(); let x = r.left, y = r.top, w = e.ownerDocument.defaultView;
    while (w !== window && w.frameElement) { const f = w.frameElement, q = f.getBoundingClientRect(); x += q.left + f.clientLeft; y += q.top + f.clientTop; w = w.parent }
    return { x, y, l: r.width, h: r.height } };
  const vise = (e) => (e && e.tagName === 'LABEL' && e.control) || e;
  const estSaisie = (e) => e.isContentEditable || e.tagName === 'TEXTAREA' || e.getAttribute('role') === 'textbox' ||
    (e.tagName === 'INPUT' && !['button', 'submit', 'reset', 'image', 'checkbox', 'radio', 'file', 'range', 'color'].includes(e.type));
  // une liste ou un calendrier d'Android : sa fenêtre ne peut pas s'ouvrir sans écran
  const natif = (e) => e.tagName === 'SELECT' ? 'liste' : e.tagName === 'INPUT' && ['date', 'time', 'month', 'week', 'datetime-local', 'color'].includes(e.type) ? e.type :
    e.tagName === 'INPUT' && e.type === 'file' ? 'fichier' : null;
  // le texte d'une étiquette, sans les options de la liste qu'elle entoure
  const texteEtiquette = (l) => { if (!l.querySelector('select,textarea')) return l.innerText; const k = l.cloneNode(true); k.querySelectorAll('select,textarea').forEach((x) => x.remove()); return k.textContent };
  const etiquette = (e) => net((e.labels && e.labels.length && texteEtiquette(e.labels[0])) || e.getAttribute('aria-label') ||
    (e.getAttribute('aria-labelledby') || '').split(' ').map((i) => { const x = i && e.ownerDocument.getElementById(i); return x ? x.innerText : '' }).join(' ') || e.placeholder || e.title || e.name);
  const nom = (e) => net(estSaisie(e) || e.tagName === 'SELECT' || ['checkbox', 'radio'].includes(e.type) ? etiquette(e) :
    e.innerText || (['submit', 'button', 'reset'].includes(e.type) && e.value) || etiquette(e) || (e.querySelector && e.querySelector('img[alt]') || {}).alt).slice(0, 100);
  // un champ de mot de passe, même quand le site l'affiche en clair (« voir le mot de passe » change son type)
  const mdp = new WeakSet();
  const passe = (e) => { if (!e || e.tagName !== 'INPUT') return false; if (e.type === 'password') { mdp.add(e); return true }
    return mdp.has(e) || ['text', 'tel'].includes(e.type) && (/(current|new)-password/i.test(e.getAttribute('autocomplete') || '') || /passw|passwd|pwd|mot.?de.?passe|contrase/i.test((e.name || '') + ' ' + (e.id || ''))) };
  // ces champs dans le formulaire, ou dans la page qui l'entoure (racine d'un composant comprise)
  const aPasse = (zones) => zones.some((z) => z && z.querySelectorAll && [...z.querySelectorAll('input')].some(passe));
  const zones = (b) => { const f = b.closest && b.closest('form'); return f ? [f] : [b.ownerDocument, b.getRootNode && b.getRootNode()] };
  // un mot de passe qui a son propre bouton de connexion (menu « Log in » d'un site) ne concerne pas les autres boutons de la
  // page (30/12/2026 : « CONTINUE » d'un enregistrement de vol était refusé). Au moindre doute, le bouton reste protégé.
  const MOT_CO = /connect|connexion|identifi|log ?-?in|sign ?-?in|log ?on|iniciar|acceder|entrar|ingresar|anmelden|einloggen|accedi|giri[sş]/i;
  const PAS_CO = /oubli|forgot|olvid|affich|show|mostrar|voir|annul|cancel|ferm|close|cr[ée]er|create|sign ?-?up|register|inscri|regist|google|apple|facebook/i;
  const dit = (b) => String(b.innerText || b.value || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  const aSonBouton = (p, b) => { for (let z = p.parentElement; z; z = z.parentElement) {
      if (z.contains(b)) return false;
      if ([...z.querySelectorAll('button,input[type=submit],[role=button]')].some((x) => { const t = dit(x), r = x.getBoundingClientRect(); return t && r.width > 1 && !PAS_CO.test(t) && (MOT_CO.test(t) || x.type === 'submit' && !!x.form && x.form === p.form) })) return true }
    return false };
  const connecte = (zones, b) => zones.some((z) => z && z.querySelectorAll && [...z.querySelectorAll('input')].some((p) => passe(p) && (MOT_CO.test(dit(b)) || !aSonBouton(p, b))));
  const libelles = (e) => [e, e.closest && e.closest(BOUTON)].filter(Boolean)
    .flatMap((y) => [y.innerText, y.getAttribute('aria-label'), estSaisie(y) ? '' : y.value, y.title]).map(net).filter(Boolean).map((s) => s.slice(0, 200));
  const info = (e0) => {
    if (!e0) return { rien: true };
    if (estCadre(e0)) return { etranger: true, nom: net(e0.title || e0.src).slice(0, 100) };
    const e = vise(e0), b = (e.closest && e.closest(BOUTON)) || e;
    return { nom: nom(e), libelles: [...new Set([...libelles(e0), ...libelles(e)])], saisie: estSaisie(e), passe: passe(e), natif: natif(e),
      plusieurs: e.tagName === 'TEXTAREA' || !!e.isContentEditable, desactive: !!e.disabled, valeur: passe(e) ? '' : net(e.value !== undefined ? e.value : e.isContentEditable ? e.innerText : '').slice(0, 300),
      connexion: connecte(zones(b), b) && (b.type === 'submit' || b.tagName === 'BUTTON' || b.getAttribute('role') === 'button') } };
  const sous = (x, y) => {
    let d = document, e = null;
    for (let i = 0; i < 8; i++) {
      e = d.elementFromPoint(x, y);
      while (e && e.shadowRoot) { const f = e.shadowRoot.elementFromPoint(x, y); if (!f || f === e) break; e = f }
      const c = estCadre(e) && cadre(e); if (!c) return e;
      const r = e.getBoundingClientRect(); x -= r.left + e.clientLeft; y -= r.top + e.clientTop; d = c }
    return e };
  const actif = () => { let e = document.activeElement;
    for (let i = 0; e && i < 8; i++) { if (e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement; else { const c = estCadre(e) && cadre(e); if (!c) break; e = c.activeElement } }
    return e };
  const parent = (a, b) => { for (let e = b; e; e = e.parentNode || e.host) if (e === a) return true; return false };
  // un point de la page (en points CSS) en fraction de ce qui est affiché : la taille de la vue et le zoom n'y changent rien
  const fraction = (x, y) => { const v = window.visualViewport; return v ? { fx: (x - v.offsetLeft) / v.width, fy: (y - v.offsetTop) / v.height } : { fx: x / innerWidth, fy: y / innerHeight } };

  const chercher = (n, t) => {
    if (n) { const e = vus[n - 1]; return e && e.isConnected ? e : null }
    t = net(t).toLowerCase(); if (!t) return null;
    lire();
    const l = vus.filter(Boolean).map((e) => [e, nom(e).toLowerCase()]);
    return (l.find((x) => x[1] === t) || l.find((x) => x[1].includes(t)) || [null])[0] };
  const lire = () => {
    vus = []; const els = [], cadres = []; let texte = '';
    const passer = (racine, prof) => {
      for (const e of racine.querySelectorAll('*')) {
        if (vus.length >= 300) return;
        if (estCadre(e)) { if (!visible(e)) continue; const c = cadre(e);
          if (c && prof < 4) { texte += '\n\n[cadre]\n' + (c.body.innerText || '').slice(0, 3000); passer(c, prof + 1) }
          else if (!c) cadres.push(net(e.title || e.src).slice(0, 100)); continue }
        if (e.shadowRoot) { passer(e.shadowRoot, prof); continue }
        if (!e.matches(SEL) || e.type === 'hidden') continue;
        // une case dessinée par le site cache souvent la vraie : son étiquette se touche à sa place
        const cochable = e.type === 'checkbox' || e.type === 'radio';
        if (!visible(e) && !(cochable && e.labels && e.labels.length && visible(e.labels[0]))) continue;
        const t = nom(e); vus.push(e);
        const p = place(e), o = { n: vus.length, type: natif(e) || (e.tagName === 'INPUT' ? e.type : e.tagName === 'A' ? 'lien' : estSaisie(e) ? 'champ' : e.getAttribute('role') || e.tagName.toLowerCase()), texte: t };
        if (estSaisie(e) && !passe(e) || natif(e) && e.tagName !== 'SELECT') o.valeur = net(e.value !== undefined ? e.value : e.innerText).slice(0, 120);
        if (e.tagName === 'SELECT') { o.valeur = net(e.selectedOptions[0] && e.selectedOptions[0].label); o.options = [...e.options].slice(0, 60).map((x) => net(x.label).slice(0, 60)) }
        if (cochable || e.getAttribute('aria-checked')) o.coche = cochable ? e.checked : e.getAttribute('aria-checked') === 'true';
        if (e.disabled || e.getAttribute('aria-disabled') === 'true') o.desactive = true;
        if (p.y + p.h < 0 || p.y > innerHeight) o.hors_vue = true;
        els.push(o) } };
    const corps = document.body ? (document.body.innerText || '').replace(/\n{3,}/g, '\n\n').slice(0, 9000) : '';
    if (document.body) passer(document, 0);
    return { titre: document.title, adresse: location.href, texte: corps + texte, elements: els, cadres, mot_de_passe: aPasse([document]) } };
  const poser = (e, v) => {   // comme le site l'attend : la valeur, puis ses événements
    const w = e.ownerDocument.defaultView, P = e.tagName === 'SELECT' ? w.HTMLSelectElement : e.tagName === 'TEXTAREA' ? w.HTMLTextAreaElement : w.HTMLInputElement;
    Object.getOwnPropertyDescriptor(P.prototype, 'value').set.call(e, v);
    e.dispatchEvent(new w.Event('input', { bubbles: true })); e.dispatchEvent(new w.Event('change', { bubbles: true })) };
  const api = {
    lire,
    etat: () => ({ pret: document.readyState === 'complete', adresse: location.href }),
    // l'élément amené au milieu de la page, ce qu'il est, où le toucher, et ce qui recevrait vraiment l'appui
    cible: (n, t) => { let e = chercher(n, t); if (!e) return { absent: true };
      if (!visible(e) && e.labels && e.labels.length) e = e.labels[0];
      e.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
      const p = place(e), x = p.x + Math.min(p.l / 2, Math.max(p.l - 4, 1)), y = p.y + p.h / 2, s = sous(x, y), r = info(e);
      const meme = s && (parent(e, s) || parent(s, e) || vise(s) === vise(e) || (s.closest && e.closest && s.closest(BOUTON) && s.closest(BOUTON) === e.closest(BOUTON)));
      return Object.assign(r, fraction(x, y), { dessous: info(s), couvert: !meme }) },
    sous: (fx, fy) => { const v = window.visualViewport; return info(sous(v ? v.offsetLeft + fx * v.width : fx * innerWidth, v ? v.offsetTop + fy * v.height : fy * innerHeight)) },
    // le champ prend le clavier, tout son texte choisi (ce qui est tapé le remplace)
    champ: (n, t, garder) => { const e = vise(chercher(n, t)); if (!e) return { absent: true };
      e.scrollIntoView({ block: 'center', behavior: 'instant' }); const r = info(e);
      if (r.saisie && !r.natif) { e.focus();
        if (e.select && !garder) e.select(); else if (e.isContentEditable) { const s = e.ownerDocument.getSelection(); s.selectAllChildren(e); if (garder) s.collapseToEnd() }
        else if (garder && e.value !== undefined) try { e.setSelectionRange(e.value.length, e.value.length) } catch (x) {} }
      return Object.assign(r, { actif: actif() === e }) },
    poser: (n, t, v) => { const e = vise(chercher(n, t)); if (!e) return { absent: true }; e.focus(); poser(e, v); return info(e) },
    choisir: (n, t, o) => { const e = vise(chercher(n, t)); if (!e) return { absent: true }; if (e.tagName !== 'SELECT') return { pas_liste: true };
      const v = net(o).toLowerCase(), l = [...e.options], x = l.filter((y) => net(y.label).toLowerCase() === v || y.value.toLowerCase() === v), y = x.length ? x : l.filter((z) => net(z.label).toLowerCase().includes(v));
      if (!x.length && y.length !== 1) return { options: (y.length ? y : l).slice(0, 60).map((z) => net(z.label)) };
      e.focus(); poser(e, y[0].value); return info(e) },
    // Entrée : ce qui a le clavier, et les boutons que le formulaire actionnerait
    actif: () => { const e = actif(); if (!e || e === document.body) return { rien: true }; const r = info(e); if (r.etranger) return r;
      const zone = e.form || e.ownerDocument;
      r.recherche = /search|recherch|busc|combobox|\bq\b/i.test([e.type, e.getAttribute('role'), e.name, e.id, e.placeholder, e.getAttribute('aria-label'), e.form && e.form.getAttribute('role'), e.form && e.form.getAttribute('action')].join(' '));
      r.page_connexion = connecte(e.form ? [e.form] : zones(e), e);
      r.boutons = [...zone.querySelectorAll('button,input[type=submit],input[type=image],[role=button]')].filter(visible).slice(0, 400).flatMap((b) => [b.innerText, b.getAttribute('aria-label'), b.value, b.title]).map(net).filter(Boolean).map((s) => s.slice(0, 200));
      return r },
    defiler: (vers) => { let e = sous(innerWidth / 2, innerHeight / 2);
      while (e && e !== document.body && e !== document.documentElement) { const s = getComputedStyle(e); if (e.scrollHeight > e.clientHeight + 20 && /auto|scroll/.test(s.overflowY)) break; e = e.parentElement || (e.getRootNode && e.getRootNode().host) || null }
      const z = e && e !== document.body && e !== document.documentElement ? e : document.scrollingElement || document.documentElement, avant = z.scrollTop, pas = Math.round(z.clientHeight * 0.8);
      z.scrollTo({ top: vers === 'debut' ? 0 : vers === 'fin' ? z.scrollHeight : avant + (vers === 'haut' ? -pas : pas), behavior: 'instant' });
      return { bouge: Math.abs(z.scrollTop - avant) > 1 } },
    // où sont les mots de passe remplis : noircis dans la capture donnée à l'IA
    secrets: () => { const l = []; const voir = (d, prof) => { for (const e of d.querySelectorAll('*')) {
        if (estCadre(e)) { const c = cadre(e); if (c && prof < 4) voir(c, prof + 1) } else if (e.shadowRoot) voir(e.shadowRoot, prof);
        else if (passe(e) && e.value && visible(e)) { const p = place(e), a = fraction(p.x, p.y), b = fraction(p.x + p.l, p.y + p.h); l.push([a.fx, a.fy, b.fx, b.fy]) } } };
      voir(document, 0); return { zones: l } },
    argent: () => ({ texte: (document.body ? document.body.innerText : '').slice(0, 20000) }),
  };
  Object.defineProperty(window, '__pocketgeist', { value: api, enumerable: false });
  // un calendrier ou une liste d'Android ouverts par le site lui-même : pas de fenêtre sans écran
  for (const P of [HTMLInputElement, window.HTMLSelectElement]) if (P && P.prototype.showPicker) { const vrai = P.prototype.showPicker;
    P.prototype.showPicker = function () { if (window.__pocketgeistVu) return vrai.call(this) } }
})();
