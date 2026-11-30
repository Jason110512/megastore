/* Mega Store · panel de accesibilidad. Vanilla JS, sin dependencias, sin innerHTML con datos.
 *
 * ESCALABLES (deslizadores):  tamaño de texto 100–200 %, contraste 100–200 %, cursor en 5 tamaños,
 *                             velocidad de lectura 50–200 %.
 * ACTIVAR / DESACTIVAR:       modo nocturno (tema oscuro real), escala de grises, guía de lectura,
 *                             lectura en voz alta automática, leer lo que señalo (mouse / teclado).
 * Las preferencias se guardan en el navegador (localStorage) y se aplican en todas las páginas. */
(function () {
  'use strict';
  if (window.MegaA11y) return;

  var KEY = 'megastore.a11y.v2';
  var DEFAULTS = { text: 100, contrast: 100, cursor: 0, dark: false, gray: false, guide: false, read: false, hover: false, rate: 100 };
  var CURSOR_PX = [0, 32, 48, 64, 80, 96];
  var BIG_TEXT_FROM = 150;
  var root = document.documentElement;
  var panelOpen = false, ui = {}, rows = [];

  // ══ estado y persistencia ═══════════════════════════════════════════════
  function clamp(v, min, max, step) {
    v = Number(v); if (!isFinite(v)) return null;
    v = Math.min(max, Math.max(min, v)); return Math.round(v / step) * step;
  }
  function sanitize(o) {
    o = (o && typeof o === 'object') ? o : {};
    var s = {}, t;
    t = clamp(o.text, 100, 200, 10); s.text = t === null ? DEFAULTS.text : t;
    t = clamp(o.contrast, 100, 200, 10); s.contrast = t === null ? DEFAULTS.contrast : t;
    t = clamp(o.cursor, 0, CURSOR_PX.length - 1, 1); s.cursor = t === null ? DEFAULTS.cursor : t;
    t = clamp(o.rate, 50, 200, 10); s.rate = t === null ? DEFAULTS.rate : t;
    ['dark', 'gray', 'guide', 'read', 'hover'].forEach(function (k) { s[k] = o[k] === true; });
    return s;
  }
  function load() { try { return sanitize(JSON.parse(localStorage.getItem(KEY))); } catch (e) { return sanitize(null); } }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* sin almacenamiento: solo vale en esta página */ } }
  var state = load();

  // ══ cursores escalables (SVG → data URI) ════════════════════════════════
  function uri(inner, px) {
    return 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="' + px + '" height="' + px +
      '" viewBox="0 0 32 32">' + inner + '</svg>');
  }
  var HAND = '<rect x="12" y="2.5" width="5.5" height="17" rx="2.75"/><rect x="17" y="11" width="4.5" height="10" rx="2.25"/>' +
    '<rect x="21" y="12.5" width="4.5" height="9" rx="2.25"/><rect x="8" y="13" width="17.5" height="16" rx="5.5"/>';
  var SHAPES = {
    arrow: { svg: '<path d="M3 2v23l6.2-5.6L13.6 30l4.4-2-4.4-9.8h8.6z" fill="#000" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>', x: 3, y: 2, fb: 'default' },
    hand: { svg: '<g fill="#000" stroke="#000" stroke-width="3.4" stroke-linejoin="round">' + HAND + '</g><g fill="#fff">' + HAND + '</g>', x: 14.7, y: 2.5, fb: 'pointer' },
    ibeam: { svg: '<path d="M10 3h12M16 3v26M10 29h12" stroke="#fff" stroke-width="6.4" stroke-linecap="round" fill="none"/>' +
      '<path d="M10 3h12M16 3v26M10 29h12" stroke="#000" stroke-width="2.6" stroke-linecap="round" fill="none"/>', x: 16, y: 16, fb: 'text' }
  };
  function applyCursor() {
    var px = CURSOR_PX[state.cursor];
    if (!px) {
      root.classList.remove('a11y-cursor');
      ['arrow', 'hand', 'ibeam'].forEach(function (k) { root.style.removeProperty('--a11y-cur-' + k); });
      return;
    }
    Object.keys(SHAPES).forEach(function (k) {
      var s = SHAPES[k];
      root.style.setProperty('--a11y-cur-' + k, 'url("' + uri(s.svg, px) + '") ' + Math.round(s.x * px / 32) + ' ' + Math.round(s.y * px / 32) + ', ' + s.fb);
    });
    root.classList.add('a11y-cursor');
  }

  // ══ MODO NOCTURNO: tema oscuro real (no es una inversión de colores) ═══
  // Recorre la página y, solo donde hace falta, cambia fondos claros por superficies oscuras, aclara los
  // textos oscuros conservando su color (tono) y atenúa degradados grandes. Funciona con cualquier plantilla.
  var SURF1 = { r: 62, g: 32, b: 72 };            // relieve ciruela #3e2048: la superficie oscura MÁS CLARA (si el texto cumple aquí, cumple en todas)
  var OVERLAY = { r: 58, g: 6, b: 36 };            // tinte ciruela para atenuar degradados de color
  var SKIP_DARK = 'script,style,link,meta,head,title,noscript,template,svg,svg *,.sesion-modal,.sesion-modal *,#mgb-root,#mgb-root *,.a11y-panel,.a11y-panel *,.a11y-launcher,.a11y-launcher *,.a11y-reader,.a11y-reader *,.a11y-guide';
  var DARK_ATTRS = ['data-a11y-ea', 'data-a11y-bg', 'data-a11y-bgc', 'data-a11y-fg', 'data-a11y-bd', 'data-a11y-noimg', 'data-a11y-dim'];
  function parseC(c) {
    var m = c && c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    var p = m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  }
  function lin(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
  function lum(c) { return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b); }
  function ratio(a, b) { var hi = Math.max(a, b), lo = Math.min(a, b); return (hi + 0.05) / (lo + 0.05); }
  var SURF1_LUM = lum(SURF1);
  function rgb2hsl(c) {
    var r = c.r / 255, g = c.g / 255, b = c.b / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) { s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn); h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h /= 6; }
    return { h: h, s: s, l: l };
  }
  function hsl2rgb(h, s, l) {
    function f(p, q, t) { if (t < 0) t += 1; if (t > 1) t -= 1; return t < 1 / 6 ? p + (q - p) * 6 * t : t < 1 / 2 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p; }
    if (!s) { var v = Math.round(l * 255); return { r: v, g: v, b: v }; }
    var q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
    return { r: Math.round(f(p, q, h + 1 / 3) * 255), g: Math.round(f(p, q, h) * 255), b: Math.round(f(p, q, h - 1 / 3) * 255) };
  }
  // Color legible sobre fondo oscuro (conserva el tono), o null si el original ya se lee bien.
  function lighten(c) {
    if (ratio(lum(c), SURF1_LUM) >= 4.5) return null;
    var hsl = rgb2hsl(c), L = hsl.l, S = hsl.s;
    if (S < 0.25) return L < 0.25 ? '#fdf2f8' : '#dcbfe0';        // neutros: texto principal / secundario
    if (L < 0.25) { L = 0.9; S = Math.min(S, 0.5); } else { L = Math.max(L, 0.5); }
    var out = hsl2rgb(hsl.h, S, L);
    for (var i = 0; i < 14 && ratio(lum(out), SURF1_LUM) < 5; i++) { L = Math.min(0.96, L + 0.04); out = hsl2rgb(hsl.h, S, L); }
    return 'rgb(' + out.r + ',' + out.g + ',' + out.b + ')';
  }
  function gradientStops(img) {
    var m = img.match(/rgba?\([^)]*\)/g) || [], out = [];
    m.forEach(function (s) { var c = parseC(s); if (c && c.a > 0.5) out.push(c); });
    return out;
  }
  function mixC(a, b, k) { return { r: a.r * (1 - k) + b.r * k, g: a.g * (1 - k) + b.g * k, b: a.b * (1 - k) + b.b * k }; }
  function fixBg(bg, txt) {                         // oscurece un fondo de color hasta lograr 4.6:1 con el texto claro
    var tl = lum(txt); if (ratio(tl, lum(bg)) >= 4.6) return null;
    var hsl = rgb2hsl(bg), L = hsl.l, out = bg;
    for (var i = 0; i < 25 && ratio(tl, lum(out)) < 4.6; i++) { L = Math.max(0.08, L - 0.02); out = hsl2rgb(hsl.h, hsl.s, L); }
    return 'rgb(' + out.r + ',' + out.g + ',' + out.b + ')';
  }
  function dimAlpha(stops, txt, min) {              // menor tinte ciruela con el que el texto cumple 4.6:1
    var tl = lum(txt), A = [0.12, 0.2, 0.28, 0.38, 0.46];
    for (var i = 0; i < A.length; i++) {
      if (A[i] < min) continue;
      if (stops.every(function (c) { return ratio(tl, lum(mixC(c, OVERLAY, A[i]))) >= 4.6; })) return A[i];
    }
    return A[A.length - 1];
  }
  function avgLum(stops) { return stops.length ? stops.reduce(function (s, c) { return s + lum(c); }, 0) / stops.length : 0.5; }
  function adaptEl(el, cs) {
    var pea = 'd';
    for (var a = el.parentElement; a; a = a.parentElement) { var v = a.getAttribute('data-a11y-ea'); if (v) { pea = v; break; } }
    var d = { el: el, bg: null, bgc: null, fg: null, bd: false, dim: null, dimA: null, noimg: false, ea: pea };
    var isPage = el === document.body || el === root;
    var bg = parseC(cs.backgroundColor), opaque = bg && bg.a >= 0.6;
    var img = cs.backgroundImage, hasGrad = img && img.indexOf('gradient(') >= 0, big = false;
    if (hasGrad || isPage) {
      var r = el.getBoundingClientRect();
      // "superficie grande" = panel, barra o menú; los botones (aunque tengan degradado) conservan su color vivo
      var isBtn = el.matches('button,input,select,[role="button"],a[class*="btn"],[class*="btn-"],.btn,.badge,[class*="badge"]');
      big = isPage || (!isBtn && (r.width * r.height >= 30000 || (r.width >= 240 && r.height >= 44)));
    }

    if (isPage) {
      d.bg = 0; d.ea = 'd';
      if (hasGrad) { var st = gradientStops(img); if (st.length) { if (avgLum(st) < 0.45) d.dim = img; else d.noimg = true; } }
    } else if (hasGrad && big) {
      var av = avgLum(gradientStops(img));
      if (av >= 0.45) { d.bg = av > 0.8 ? 1 : 2; d.noimg = true; d.ea = 'd'; }   // degradado claro o pastel → superficie oscura
      else { if (av >= 0.08) { d.dim = img; d.dimA = dimAlpha(gradientStops(img), { r: 255, g: 255, b: 255 }, 0.3); } d.ea = 'd'; }   // menú y barras: conservan el rosa vivo
    } else if (opaque) {
      var l = lum(bg);
      if (l > 0.55) { d.bg = l > 0.95 ? 1 : 2; d.ea = "d"; } else d.ea = l < 0.4 ? "d" : "l";
    }
    var color0 = parseC(cs.color);
    if (!isPage && d.bg === null && d.dim === null && color0 && color0.a === 1 && lum(color0) > 0.6) {
      if (opaque && lum(bg) <= 0.55) d.bgc = fixBg(bg, color0);
      else if (hasGrad && !big) { var gs = gradientStops(img); if (gs.length) { var ga = dimAlpha(gs, color0, 0); if (ga && !gs.every(function (c) { return ratio(lum(color0), lum(c)) >= 4.6; })) { d.dim = img; d.dimA = ga; } } }
    }
    var color = parseC(cs.color), fill = parseC(cs.webkitTextFillColor);
    var gradientText = fill && fill.a === 0;                      // texto con degradado (background-clip:text): no se toca
    if (color && d.ea === 'd' && !gradientText) {
      if (color.a < 1) {                                          // texto translúcido: se evalúa sobre el fondo oscuro
        var k = color.a;
        color = { r: color.r * k + SURF1.r * (1 - k), g: color.g * k + SURF1.g * (1 - k), b: color.b * k + SURF1.b * (1 - k), a: 1 };
      }
      d.fg = lighten(color);
    }
    if (!isPage) {
      var w = parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth) + parseFloat(cs.borderLeftWidth) + parseFloat(cs.borderRightWidth);
      if (w > 0) { var bc = parseC(cs.borderTopColor) || parseC(cs.borderLeftColor); if (bc && bc.a > 0.3 && lum(bc) > 0.7) d.bd = true; }
    }
    return d;
  }
  function darkAdapt(scope) {
    var nodes = (!scope || scope === document.body)
      ? [root, document.body].concat([].slice.call(document.body.querySelectorAll('*')))
      : [scope].concat([].slice.call(scope.querySelectorAll('*')));
    var decisions = [];
    for (var i = 0; i < nodes.length; i++) {          // 1) solo lecturas (evita recalcular estilos una y otra vez)
      var el = nodes[i];
      if (el.hasAttribute('data-a11y-ea') || (el.matches && el.matches(SKIP_DARK))) continue;
      var d = adaptEl(el, getComputedStyle(el));
      decisions.push(d);
      el.setAttribute('data-a11y-ea', d.ea);          // los hijos heredan la decisión de su padre
    }
    decisions.forEach(function (d) {                  // 2) escrituras
      var el = d.el;
      if (d.bg !== null) el.setAttribute('data-a11y-bg', d.bg);
      if (d.bgc) { el.setAttribute('data-a11y-bgc', ''); el.style.setProperty('--a11y-bgc', d.bgc); }
      if (d.fg) { el.setAttribute('data-a11y-fg', ''); el.style.setProperty('--a11y-fg', d.fg); }
      if (d.bd) el.setAttribute('data-a11y-bd', '');
      if (d.noimg) el.setAttribute('data-a11y-noimg', '');
      if (d.dim) { el.setAttribute('data-a11y-dim', ''); el.style.setProperty('--a11y-bgimg', d.dim); el.style.setProperty('--a11y-dima', d.dimA || 0.38); }
    });
  }
  function darkReset(el) {
    DARK_ATTRS.forEach(function (a) { el.removeAttribute(a); });
    el.style.removeProperty('--a11y-fg'); el.style.removeProperty('--a11y-bgimg'); el.style.removeProperty('--a11y-bgc'); el.style.removeProperty('--a11y-dima');
  }
  function darkClear() { [].forEach.call(document.querySelectorAll('[data-a11y-ea]'), darkReset); }
  var darkObs = null, darkQueue = [], darkTimer = 0;
  function darkWatch(on) {                            // contenido que aparece después (ventanas, mapa, filas nuevas...)
    if (!on) { if (darkObs) { darkObs.disconnect(); darkObs = null; } return; }
    if (darkObs || !window.MutationObserver) return;
    darkObs = new MutationObserver(function (muts) {
      muts.forEach(function (m) {
        [].forEach.call(m.addedNodes, function (n) { if (n.nodeType === 1 && !n.matches(SKIP_DARK)) darkQueue.push(n); });
        if (m.type === 'attributes' && m.target.nodeType === 1 && m.target.hasAttribute('data-a11y-ea') && !m.target.matches(SKIP_DARK)) {
          darkReset(m.target); darkQueue.push(m.target);
        }
      });
      if (darkQueue.length && !darkTimer) darkTimer = setTimeout(function () {
        darkTimer = 0; var q = darkQueue; darkQueue = [];
        q.forEach(function (n) { if (document.body.contains(n)) darkAdapt(n); });
      }, 120);
    });
    darkObs.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  }
  var darkAdapted = false;
  function ownTheme() { return !!(document.body && document.body.hasAttribute('data-a11y-own-theme')); }   // p. ej. el login: trae su diseño claro y oscuro
  function setDark(on) {
    root.classList.toggle('a11y-dark', on);
    if (ownTheme()) return;                                   // la página gestiona sus propios colores
    if (on && !darkAdapted) { darkAdapted = true; darkAdapt(document.body); darkWatch(true); }
    else if (!on && darkAdapted) { darkAdapted = false; darkWatch(false); darkClear(); }
  }


  // ══ CONTRASTE ESCALABLE: alto contraste real (no es un filtro de imagen) ═════
  // Nivel 100 % = sin cambios. Hacia 200 %: el texto se acerca a negro (o blanco en modo nocturno) hasta cumplir
  // 4.5:1 → 7:1; los fondos se limpian; las tarjetas, campos y botones ganan un borde visible; los botones de color
  // se profundizan lo justo para que su texto se lea; los enlaces se subrayan. Así NO se pierde la estructura.
  var C_ATTRS = ['data-a11y-cfg', 'data-a11y-cbg', 'data-a11y-cbd', 'data-a11y-cul', 'data-a11y-cdim'];
  var BLACK = { r: 0, g: 0, b: 0 }, WHITE = { r: 255, g: 255, b: 255 };
  var cEff = new Map();                                // elemento → { lo, hi }: fondo efectivo (más oscuro / más claro)
  var cTimer = 0, cObs = null, cQueue = [], cQTimer = 0;
  function cK() { return Math.max(0, Math.min(1, (state.contrast - 100) / 100)); }
  function lerp(c, t, k) { return { r: c.r + (t.r - c.r) * k, g: c.g + (t.g - c.g) * k, b: c.b + (t.b - c.b) * k }; }
  function rgbCss(c) { return 'rgb(' + Math.round(c.r) + ',' + Math.round(c.g) + ',' + Math.round(c.b) + ')'; }
  function over(c, bg) { var a = c.a == null ? 1 : c.a; return { r: c.r * a + bg.r * (1 - a), g: c.g * a + bg.g * (1 - a), b: c.b * a + bg.b * (1 - a) }; }
  function worst(tc, lo, hi) { var t = lum(tc); return Math.min(ratio(t, lum(lo)), ratio(t, lum(hi))); }
  function cResetEl(el) {
    C_ATTRS.forEach(function (a) { el.removeAttribute(a); });
    ['--a11y-cfg', '--a11y-cbgc', '--a11y-cbgimg', '--a11y-cdima'].forEach(function (p) { el.style.removeProperty(p); });
  }
  function contrastClear() { cEff.clear(); [].forEach.call(document.querySelectorAll('[data-a11y-cfg],[data-a11y-cbg],[data-a11y-cbd],[data-a11y-cul],[data-a11y-cdim]'), cResetEl); }
  function cHasText(el) {
    if (/^(INPUT|TEXTAREA|SELECT|BUTTON|I)$/.test(el.tagName)) return true;
    for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 3 && n.nodeValue.trim()) return true;
    return false;
  }
  function cParentEff(el, dark) {
    for (var a = el.parentElement; a; a = a.parentElement) { var e = cEff.get(a); if (e) return e; }
    var pg = dark ? { r: 31, g: 16, b: 36 } : WHITE; return { lo: pg, hi: pg };
  }
  function cPlan(el, cs, k, dark, T, need) {
    var pe = cParentEff(el, dark), d = { el: el, cfg: null, cbg: null, cbd: false, cul: false, cdim: null, img: null };
    var bg = parseC(cs.backgroundColor), img = cs.backgroundImage, hasG = img && img.indexOf('gradient(') >= 0;
    var lo = pe.lo, hi = pe.hi, surface = false, stops = null, tag = el.tagName, own = null;
    if (hasG) {
      stops = gradientStops(img);
      if (stops.length) { var ls = stops.map(lum); lo = stops[ls.indexOf(Math.min.apply(null, ls))]; hi = stops[ls.indexOf(Math.max.apply(null, ls))]; surface = true; own = { owner: el, g: { img: img, stops: stops }, solid: null }; } else stops = null;
    } else if (bg && bg.a > 0) {
      if (bg.a >= 0.95) { lo = hi = bg; } else { lo = over(bg, pe.lo); hi = over(bg, pe.hi); }
      surface = bg.a >= 0.6;
      if (surface && bg.a >= 0.95) {                   // fondos de color sólido: más limpios (claros → blanco, oscuros → negro)
        var L = lum(bg), nb = null;
        if (!dark && L > 0.8) nb = lerp(bg, WHITE, k * 0.75); else if (dark && L < 0.12) nb = lerp(bg, BLACK, k * 0.5);
        if (nb) { d.cbg = rgbCss(nb); lo = hi = nb; }
        own = { owner: el, g: null, solid: nb || bg };
      }
    }
    var fill = parseC(cs.webkitTextFillColor), ct = parseC(cs.color);
    if (cHasText(el) && ct && ct.a > 0 && !(fill && fill.a === 0)) {
      var avg = { r: (lo.r + hi.r) / 2, g: (lo.g + hi.g) / 2, b: (lo.b + hi.b) / 2 };
      if (ct.a < 1) ct = over(ct, avg);
      var textLight = lum(ct) > lum(avg), dir = textLight ? WHITE : BLACK, m = 0, out = ct;
      for (m = 0; m <= 1.0001; m += 0.05) { out = lerp(ct, dir, Math.min(1, m)); if (worst(out, lo, hi) >= T && m >= k * 0.5) break; }
      if (m > 1) m = 1;
      if (worst(out, lo, hi) < T) {                    // el texto solo no basta: se ajusta el fondo de color
        if (surface && !hasG && bg && bg.a >= 0.95) {
          var base = d.cbg ? parseC(d.cbg) : bg, opp = textLight ? BLACK : WHITE, nb2 = base;
          for (var j = 0; j <= 20 && worst(out, nb2, nb2) < T; j++) nb2 = lerp(base, opp, j * 0.05);
          d.cbg = rgbCss(nb2); lo = hi = nb2;
        } else if (hasG && stops && textLight) {         // degradados de color con texto claro: se atenúan con negro
          var A = 0.1;
          for (; A < 0.8; A += 0.05) { var okk = stops.every(function (c) { return ratio(lum(out), lum(lerp(c, BLACK, A))) >= T; }); if (okk) break; }
          d.cdim = A; d.img = img; lo = lerp(lo, BLACK, A); hi = lerp(hi, BLACK, A);
        } else if (!surface && pe.owner && need) {       // el fondo es de un contenedor (menú, barra, tarjeta): se corrige ese contenedor
          if (textLight && pe.g) {
            var A2 = 0.1;
            for (; A2 < 0.8; A2 += 0.05) { var ok2 = pe.g.stops.every(function (c) { return ratio(lum(out), lum(lerp(c, BLACK, A2))) >= T; }); if (ok2) break; }
            need.dim.set(pe.owner, Math.max(need.dim.get(pe.owner) || 0, A2)); need.img.set(pe.owner, pe.g.img);
            lo = lerp(lo, BLACK, A2); hi = lerp(hi, BLACK, A2);
          } else if (pe.solid) {
            var opp2 = textLight ? BLACK : WHITE, base2 = need.bg.get(pe.owner) || pe.solid, nb3 = base2;
            for (var j2 = 0; j2 <= 20 && worst(out, nb3, nb3) < T; j2++) nb3 = lerp(base2, opp2, j2 * 0.05);
            need.bg.set(pe.owner, nb3); lo = hi = nb3;
          }
        }
      }
      if (m > 0.02 && !(Math.abs(out.r - ct.r) + Math.abs(out.g - ct.g) + Math.abs(out.b - ct.b) < 3)) d.cfg = rgbCss(out);
    }
    if (k >= 0.1 && el !== document.body && el !== root) {   // borde visible en superficies y controles
      var isCtl = /^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(tag) || el.matches('[role="button"],.btn,[class*="btn-"],.badge,[class*="badge"],[class*="chip"],[class*="status"]');
      if (surface || isCtl) {
        var r = el.getBoundingClientRect();
        if (r.width >= 24 && r.height >= 16) {
          var pavg = (lum(pe.lo) + lum(pe.hi)) / 2, myl = (lum(lo) + lum(hi)) / 2;
          if (isCtl || hasG || ratio(myl, pavg) >= 1.02) d.cbd = true;
        }
      }
    }
    if (k >= 0.4 && tag === 'A' && el.hasAttribute('href') && !surface && /^inline/.test(cs.display)) d.cul = true;   // enlaces subrayados
    cEff.set(el, { lo: lo, hi: hi, owner: own ? own.owner : pe.owner, g: own ? own.g : pe.g, solid: own ? own.solid : pe.solid });
    return d;
  }
  function contrastApply(nodes) {
    var k = cK();
    if (!document.body) return;
    if (k <= 0) { contrastClear(); return; }
    var dark = root.classList.contains('a11y-dark'), T = 4.5 + 2.5 * k, full = !nodes, list;
    if (full) {
      contrastClear();
      var pg = parseC(getComputedStyle(document.body).backgroundColor) || parseC(getComputedStyle(root).backgroundColor);
      var page = dark ? { r: 31, g: 16, b: 36 } : (pg && pg.a > 0.5 ? pg : WHITE);
      cEff.set(root, { lo: page, hi: page, owner: null, g: null, solid: null }); cEff.set(document.body, { lo: page, hi: page, owner: null, g: null, solid: null });
      list = [].slice.call(document.body.querySelectorAll('*'));
    } else {
      list = []; nodes.forEach(function (n) { list.push(n); [].push.apply(list, [].slice.call(n.querySelectorAll('*'))); });
    }
    var plans = [], need = { dim: new Map(), img: new Map(), bg: new Map() };
    for (var i = 0; i < list.length; i++) {            // 1) solo lecturas
      var el = list[i];
      if (el.matches(SKIP_DARK)) continue;
      plans.push(cPlan(el, getComputedStyle(el), k, dark, T, need));
    }
    var byEl = new Map(); plans.forEach(function (d) { byEl.set(d.el, d); });
    function planOf(ow) { var d = byEl.get(ow); if (!d) { d = { el: ow, cfg: null, cbg: null, cbd: false, cul: false, cdim: null, img: null }; plans.push(d); byEl.set(ow, d); } return d; }
    need.dim.forEach(function (A, ow) { var d = planOf(ow); d.cdim = Math.max(d.cdim || 0, A); d.img = need.img.get(ow); });
    need.bg.forEach(function (c, ow) { planOf(ow).cbg = rgbCss(c); });
    plans.forEach(function (d) {                       // 2) escrituras
      var el = d.el;
      if (d.cfg) { el.setAttribute('data-a11y-cfg', ''); el.style.setProperty('--a11y-cfg', d.cfg); }
      if (d.cbg) { el.setAttribute('data-a11y-cbg', ''); el.style.setProperty('--a11y-cbgc', d.cbg); }
      if (d.cdim) { el.setAttribute('data-a11y-cdim', ''); el.style.setProperty('--a11y-cbgimg', d.img); el.style.setProperty('--a11y-cdima', d.cdim.toFixed(2)); }
      if (d.cbd) el.setAttribute('data-a11y-cbd', '');
      if (d.cul) el.setAttribute('data-a11y-cul', '');
    });
  }
  function scheduleContrast() { clearTimeout(cTimer); cTimer = setTimeout(function () { try { contrastApply(); } catch (e) { if (window.console) console.warn('a11y contraste:', e); } }, 70); }
  function contrastWatch(on) {                         // contenido que aparece después: se le aplica el mismo contraste
    if (!on) { if (cObs) { cObs.disconnect(); cObs = null; } return; }
    if (cObs || !window.MutationObserver || !document.body) return;
    cObs = new MutationObserver(function (muts) {
      muts.forEach(function (m) { [].forEach.call(m.addedNodes, function (n) { if (n.nodeType === 1 && !n.matches(SKIP_DARK)) cQueue.push(n); }); });
      if (cQueue.length && !cQTimer) cQTimer = setTimeout(function () {
        cQTimer = 0; var q = cQueue; cQueue = [];
        q = q.filter(function (n) { return document.body.contains(n); });
        if (q.length) { try { contrastApply(q); } catch (e) {} }
      }, 260);
    });
    cObs.observe(document.body, { childList: true, subtree: true });
  }
  function contrastVars() {
    var k = cK(), dark = root.classList.contains('a11y-dark');
    if (k <= 0) {
      root.removeAttribute('data-a11y-c');
      ['--a11y-ck', '--a11y-cbdc', '--a11y-cph', '--a11y-cfocus'].forEach(function (p) { root.style.removeProperty(p); });
      return;
    }
    root.setAttribute('data-a11y-c', String(state.contrast));
    root.style.setProperty('--a11y-ck', k.toFixed(2));
    root.style.setProperty('--a11y-cbdc', dark ? 'rgba(255,255,255,' + (0.4 + 0.5 * k).toFixed(2) + ')' : 'rgba(0,0,0,' + (0.4 + 0.5 * k).toFixed(2) + ')');
    root.style.setProperty('--a11y-cph', dark ? 'rgba(255,255,255,' + (0.7 + 0.3 * k).toFixed(2) + ')' : 'rgba(0,0,0,' + (0.6 + 0.35 * k).toFixed(2) + ')');
    root.style.setProperty('--a11y-cfocus', dark ? '#fde047' : '#1d4ed8');
  }

  // ══ guía de lectura (franja) ═════════════════════════════════════════════
  var gTop, gBot, gRaf = 0, gY = null;
  function ensureGuide() {
    if (gTop) return;
    gTop = document.createElement('div'); gTop.className = 'a11y-guide a11y-guide-top';
    gBot = document.createElement('div'); gBot.className = 'a11y-guide a11y-guide-bot';
    gTop.setAttribute('aria-hidden', 'true'); gBot.setAttribute('aria-hidden', 'true');
    document.body.appendChild(gTop); document.body.appendChild(gBot);
  }
  function drawGuide() {
    gRaf = 0; if (!gTop) return;
    var vh = window.innerHeight, y = gY == null ? vh / 2 : gY;
    var h = Math.round(parseFloat(getComputedStyle(root).fontSize) * 3.2);
    var top = Math.max(0, Math.min(vh - h, y - h / 2));
    gTop.style.height = top + 'px'; gBot.style.top = (top + h) + 'px';
  }
  function moveGuide(y) { gY = y; if (!gRaf) gRaf = requestAnimationFrame(drawGuide); }
  function setGuide(on) {
    if (on) { ensureGuide(); gTop.style.display = gBot.style.display = 'block'; drawGuide(); }
    else if (gTop) { gTop.style.display = gBot.style.display = 'none'; }
  }

  // ══ LECTURA EN VOZ ALTA (Web Speech API) ═════════════════════════════════
  var synth = window.speechSynthesis, SU = window.SpeechSynthesisUtterance;
  var canSpeak = !!(synth && SU);
  var R = { chunks: [], i: -1, active: false, paused: false, token: 0, started: false, waiting: false, el: null, bar: null };
  var SKIP_READ = 'script,style,noscript,template,[hidden],[aria-hidden="true"],select,option,.sesion-modal,#mgb-root,.a11y-panel,.a11y-launcher,.a11y-reader,.a11y-guide';

  document.addEventListener('mousemove', function (e) { if (state.guide && !R.active) moveGuide(e.clientY); }, { passive: true });
  document.addEventListener('touchmove', function (e) { if (state.guide && !R.active && e.touches[0]) moveGuide(e.touches[0].clientY); }, { passive: true });
  window.addEventListener('resize', function () { if (state.guide) moveGuide(gY); });

  function clean(t) {
    return String(t || '')
      .replace(/\$\s?(\d[\d,]*(?:\.\d+)?)/g, function (_, n) { return n.replace(/,/g, '') + ' pesos'; })
      .replace(/(\d)\s*\/\s*5\b/g, '$1 de 5')
      .replace(/[\u{1F000}-\u{1FAFF}\u{2190}-\u{21FF}\u{2300}-\u{23FF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\uFE0F\u200D]/gu, ' ')
      .replace(/[•·|▪►]/g, ', ').replace(/\s+/g, ' ').trim();
  }
  function pickVoice() {
    var vs = []; try { vs = synth.getVoices() || []; } catch (e) {}
    var pref = ['es-MX', 'es-US', 'es-419', 'es-ES'], i, j;
    for (i = 0; i < pref.length; i++) for (j = 0; j < vs.length; j++) if (vs[j].lang && vs[j].lang.replace('_', '-') === pref[i]) return vs[j];
    for (j = 0; j < vs.length; j++) if (vs[j].lang && vs[j].lang.toLowerCase().indexOf('es') === 0) return vs[j];
    return null;
  }
  function pieces(text) {                             // fragmentos cortos: las voces se cortan con textos largos
    var parts = text.match(/[^.!?¿¡;:]+[.!?;:]*\s*/g) || [text], out = [], cur = '';
    parts.forEach(function (p) {
      if ((cur + p).length <= 180) { cur += p; return; }
      if (cur) out.push(cur.trim());
      while (p.length > 180) { var cut = p.lastIndexOf(' ', 180); if (cut < 60) cut = 180; out.push(p.slice(0, cut).trim()); p = p.slice(cut); }
      cur = p;
    });
    if (cur.trim()) out.push(cur.trim());
    return out.filter(function (s) { return s; });
  }
  // Habla `text`; llama a done() al terminar (solo si el token sigue vigente).
  function utter(text, token, done) {
    var ps = pieces(text); if (!ps.length) { if (done) done(); return; }
    var v = pickVoice();
    ps.forEach(function (p, idx) {
      var u = new SU(p);
      u.lang = v ? v.lang : 'es-MX'; if (v) u.voice = v;
      u.rate = Math.min(2, Math.max(0.5, state.rate / 100)); u.pitch = 1;
      u.onstart = function () { if (token === R.token) { R.started = true; if (R.waiting) setWaiting(false); } };
      u.onerror = function (e) {
        if (token !== R.token) return;
        var err = e && e.error;
        if (err === 'not-allowed') { setWaiting(true); return; }
        if (err === 'canceled' || err === 'interrupted') return;
        if (idx === ps.length - 1 && done) done();    // otro error: se salta al siguiente
      };
      if (idx === ps.length - 1) u.onend = function () { if (token === R.token && done) done(); };
      try { synth.speak(u); } catch (e) { /* sin voz disponible */ }
    });
  }
  function stopSpeech() { R.token++; try { synth.cancel(); } catch (e) {} }

  function blockOf(el) {
    while (el && el !== document.body) { var d = getComputedStyle(el).display; if (d.indexOf('inline') !== 0 && d !== 'contents') return el; el = el.parentElement; }
    return el;
  }
  function visible(el) { return el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden'; }
  function buildChunks() {
    var base = document.querySelector('main, [role="main"], .main-content') || document.body;
    var map = new Map(), out = [];
    var tw = document.createTreeWalker(base, NodeFilter.SHOW_TEXT, { acceptNode: function (n) {
      if (!n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
      var p = n.parentElement; return (!p || p.closest(SKIP_READ)) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; } });
    var n;
    while ((n = tw.nextNode())) {
      var b = blockOf(n.parentElement); if (!b || !visible(b)) continue;
      if (!map.has(b)) { var c = { el: b, text: '' }; map.set(b, c); out.push(c); }
      map.get(b).text += ' ' + n.nodeValue;
    }
    // campos sin etiqueta, botones de imagen o con solo ícono: se leen por su aria-label / placeholder / valor
    [].forEach.call(base.querySelectorAll('input,textarea,button,a[aria-label],[role="button"]'), function (el) {
      if (el.closest(SKIP_READ) || !visible(el) || el.type === 'hidden') return;
      var t = '';
      if (el.matches('input[type=submit],input[type=button]')) t = el.value;
      else if ((el.textContent || '').trim()) return;
      else t = el.getAttribute('aria-label') || '';
      if (!t && el.matches('input,textarea') && !(el.labels && el.labels.length)) t = el.getAttribute('aria-label') || el.placeholder || '';
      if (t) out.push({ el: el, text: t });
    });
    out.sort(function (a, b) { return a.el === b.el ? 0 : (a.el.compareDocumentPosition(b.el) & 4 ? -1 : 1); });
    out.forEach(function (c) { c.text = clean(c.text); });
    out = out.filter(function (c) { return c.text.length >= 2 && /[\wáéíóúñ]/i.test(c.text); });
    var title = clean(document.title);
    if (title) out.unshift({ el: null, text: title });
    return out;
  }

  function mark(el) {
    if (R.el) R.el.classList.remove('a11y-reading');
    R.el = el;
    if (el) {
      el.classList.add('a11y-reading');
      try { el.scrollIntoView({ block: 'center', behavior: 'auto' }); } catch (e) {}
      if (state.guide) { var r = el.getBoundingClientRect(); moveGuide(r.top + r.height / 2); }
    }
  }
  function ensureBar() {
    if (R.bar) return R.bar;
    var bar = document.createElement('div'); bar.className = 'a11y-reader'; bar.setAttribute('role', 'toolbar');
    bar.setAttribute('aria-label', 'Control de lectura en voz alta'); bar.hidden = true;
    function btn(label, path, fn) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'a11y-rb'; b.setAttribute('aria-label', label); b.title = label;
      b.innerHTML = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">' + path + '</svg>';   // SVG estático propio
      b.addEventListener('click', fn); return b;
    }
    R.bPrev = btn('Párrafo anterior', '<path d="M6 6h2v12H6zM9.5 12L18 18V6z"/>', function () { readFrom(Math.max(0, R.i - 1)); });
    R.bPlay = btn('Pausar', '<path d="M6 5h4v14H6zM14 5h4v14h-4z"/>', togglePause);
    R.bNext = btn('Párrafo siguiente', '<path d="M16 6h2v12h-2zM14.5 12L6 18V6z"/>', function () { readFrom(R.i + 1); });
    R.bStop = btn('Detener lectura', '<path d="M6 6h12v12H6z"/>', function () { stopReading(); });
    R.label = document.createElement('span'); R.label.className = 'a11y-rl'; R.label.setAttribute('aria-live', 'polite');
    [R.bPrev, R.bPlay, R.bNext, R.bStop, R.label].forEach(function (x) { bar.appendChild(x); });
    document.body.appendChild(bar); R.bar = bar; return bar;
  }
  function barUpdate(msg) {
    var bar = ensureBar(); bar.hidden = !R.active && !R.waiting;
    R.label.textContent = msg || (R.active ? 'Leyendo ' + Math.max(1, R.i + 1) + ' de ' + R.chunks.length : '');
    R.bPlay.setAttribute('aria-label', R.paused ? 'Reanudar' : 'Pausar'); R.bPlay.title = R.paused ? 'Reanudar' : 'Pausar';
    R.bPlay.firstChild.innerHTML = R.paused ? '<path d="M7 5v14l12-7z"/>' : '<path d="M6 5h4v14H6zM14 5h4v14h-4z"/>';
  }
  function speakChunk(i, token) {
    if (token !== R.token || !R.active) return;
    if (i >= R.chunks.length) { stopReading(true); return; }
    R.i = i; var c = R.chunks[i];
    mark(c.el); barUpdate();
    utter(c.text, token, function () { speakChunk(i + 1, token); });
  }
  function readFrom(i) {
    if (!canSpeak) return;
    if (!R.chunks.length) R.chunks = buildChunks();
    if (i >= R.chunks.length) { stopReading(true); return; }
    stopSpeech(); R.active = true; R.paused = false; R.started = false; R.i = i;
    var tk = R.token;
    setTimeout(function () { speakChunk(i, tk); }, 60);   // pequeña pausa tras cancelar (algunos navegadores lo necesitan)
    setTimeout(function () { if (tk === R.token && R.active && !R.started && !R.paused) setWaiting(true); }, 2500);
    barUpdate(); root.classList.add('a11y-reading-on');
  }
  function startReading() { R.chunks = buildChunks(); readFrom(0); }
  function stopReading(finished) {
    stopSpeech(); R.active = false; R.paused = false; R.waiting = false; R.chunks = []; R.i = -1;
    mark(null); root.classList.remove('a11y-reading-on');
    if (R.bar) { barUpdate(finished ? 'Lectura terminada' : ''); R.bar.hidden = !finished; if (finished) setTimeout(function () { if (!R.active) R.bar.hidden = true; }, 1800); }
  }
  function togglePause() {
    if (!R.active) return;
    R.paused = !R.paused;
    try { if (R.paused) synth.pause(); else synth.resume(); } catch (e) {}
    barUpdate(R.paused ? 'En pausa' : null);
  }
  // Algunos navegadores solo permiten hablar tras un clic o tecla: se avisa y se arranca al primer toque.
  var gestureArmed = false;
  function setWaiting(on) {
    R.waiting = on;
    if (on) {
      R.active = true; barUpdate('Toca la pantalla o pulsa una tecla para escuchar');
      if (!gestureArmed) {
        gestureArmed = true;
        var go = function () {
          ['pointerdown', 'keydown', 'touchend'].forEach(function (ev) { document.removeEventListener(ev, go, true); });
          gestureArmed = false; if (R.waiting) { R.waiting = false; readFrom(Math.max(0, R.i)); }
        };
        ['pointerdown', 'keydown', 'touchend'].forEach(function (ev) { document.addEventListener(ev, go, true); });
      }
    } else barUpdate();
  }
  function speakOnce(text) {                          // respuestas del chat, etiquetas al enfocar...
    if (!canSpeak) return;
    text = clean(text); if (!text) return;
    if (R.active) stopReading();
    stopSpeech(); var tk = R.token;
    setTimeout(function () { utter(text, tk, null); }, 60);
  }
  function labelOf(el) {
    if (!el || el === document.body || el === root) return '';
    var t = el.getAttribute ? (el.getAttribute('aria-label') || '') : '';
    if (!t && el.labels && el.labels.length) t = el.labels[0].textContent;
    if (!t && el.matches && el.matches('input[type=submit],input[type=button]')) t = el.value;
    if (!t && el.alt) t = el.alt;
    if (!t) { var x = (el.innerText || el.textContent || '').trim(); if (x.length <= 240) t = x; }
    if (!t && el.placeholder) t = el.placeholder;
    if (!t && el.title) t = el.title;
    var role = el.getAttribute ? el.getAttribute('role') : '';
    var kind = el.tagName === 'A' ? 'enlace' : (el.tagName === 'BUTTON' || role === 'button') ? 'botón' :
      (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') ? 'campo de texto' : '';
    t = clean(t); if (!t) return '';
    return kind ? t + ', ' + kind : t;
  }
  var hoverTimer = 0, lastSaid = '';
  document.addEventListener('focusin', function (e) {
    if (!canSpeak || !(state.hover || state.read)) return;
    if (e.target.closest && e.target.closest('.a11y-reader, .mgb-input')) return;   // la caja del chat se enfoca sola tras cada respuesta
    try { if (e.target.matches && !e.target.matches(':focus-visible')) return; } catch (x) {}   // un clic de mouse en un botón no se lee; el foco de teclado (Tab) sí
    var t = labelOf(e.target); if (t) { lastSaid = t; speakOnce(t); }
  });
  document.addEventListener('mouseover', function (e) {
    if (!canSpeak || !state.hover || R.active) return;
    clearTimeout(hoverTimer);
    var el = e.target.closest ? e.target.closest('a,button,[role="button"],input,textarea,label,h1,h2,h3,h4,h5,h6,p,li,td,th,dt,dd,img[alt],.mgb-bubble,.badge,div,span') : null;
    hoverTimer = setTimeout(function () {
      var t = labelOf(el); if (t && t !== lastSaid) { lastSaid = t; speakOnce(t); }
    }, 450);
  });
  document.addEventListener('mouseout', function () { clearTimeout(hoverTimer); lastSaid = ''; });
  document.addEventListener('mgb:bot', function (e) { if (state.read && e.detail && e.detail.text) speakOnce(e.detail.text); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && R.active && !panelOpen) stopReading(); });
  window.addEventListener('pagehide', function () { try { synth.cancel(); } catch (e) {} });

  // ══ aplicar todo ═════════════════════════════════════════════════════════
  function apply() {
    if (state.text === 100) root.style.removeProperty('font-size'); else root.style.fontSize = state.text + '%';
    if (state.text >= BIG_TEXT_FROM) root.setAttribute('data-a11y-big', ''); else root.removeAttribute('data-a11y-big');
    if (state.gray) root.style.filter = 'grayscale(1)'; else root.style.removeProperty('filter');   // el contraste ya no usa filtros
    applyCursor();
    if (document.body) {
      if (root.classList.contains('a11y-dark') !== state.dark) contrastClear();    // los colores base van a cambiar
      setDark(state.dark); setGuide(state.guide);
      contrastVars(); contrastWatch(cK() > 0); scheduleContrast();
    }
  }

  // ══ interfaz ═════════════════════════════════════════════════════════════
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function sliderRow(id, label, min, max, step, getVal, fmt, setVal) {
    var row = h('div', 'a11y-row'), top = h('div', 'a11y-row-top');
    var lab = h('label', 'a11y-label', label); lab.setAttribute('for', id);
    var out = h('output', 'a11y-out'); out.setAttribute('for', id);
    top.appendChild(lab); top.appendChild(out);
    var input = h('input', 'a11y-range'); input.type = 'range'; input.id = id; input.min = min; input.max = max; input.step = step;
    function sync() { var v = getVal(); input.value = v; out.textContent = fmt(v); input.setAttribute('aria-valuetext', fmt(v)); }
    input.addEventListener('input', function () { setVal(Number(input.value)); sync(); });
    row.appendChild(top); row.appendChild(input); row._sync = sync; sync(); return row;
  }
  function switchRow(id, label, desc, getVal, setVal, disabled) {
    var row = h('div', 'a11y-row a11y-switch-row'), txt = h('div', 'a11y-sw-text');
    var lab = h('span', 'a11y-label', label); lab.id = id + '-l'; txt.appendChild(lab);
    if (desc) txt.appendChild(h('small', 'a11y-desc', desc));
    var b = h('button', 'a11y-switch'); b.type = 'button'; b.id = id; b.setAttribute('role', 'switch'); b.setAttribute('aria-labelledby', id + '-l');
    b.appendChild(h('span', 'a11y-knob')); if (disabled) b.disabled = true;
    function sync() { var on = getVal(); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.classList.toggle('on', on); }
    b.addEventListener('click', function () { setVal(!getVal()); sync(); });
    row.appendChild(txt); row.appendChild(b); row._sync = sync; sync(); return row;
  }
  function section(t) { return h('h3', 'a11y-sec', t); }
  function change(k, v) { state[k] = v; save(); apply(); }

  function build() {
    var svg = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<circle cx="12" cy="4.2" r="1.7" fill="currentColor"/><path d="M5 8.2l7 1.6 7-1.6M12 10v5m0 0l-3.2 6M12 15l3.2 6"/></svg>';
    ui.launcher = h('button', 'a11y-launcher'); ui.launcher.type = 'button'; ui.launcher.title = 'Accesibilidad';
    ui.launcher.setAttribute('aria-label', 'Abrir opciones de accesibilidad'); ui.launcher.setAttribute('aria-expanded', 'false');
    ui.launcher.setAttribute('aria-controls', 'a11y-panel');
    ui.launcher.innerHTML = svg;                      // SVG estático propio

    ui.panel = h('section', 'a11y-panel'); ui.panel.id = 'a11y-panel'; ui.panel.hidden = true;
    ui.panel.setAttribute('role', 'dialog'); ui.panel.setAttribute('aria-label', 'Opciones de accesibilidad');
    var head = h('div', 'a11y-head'); head.appendChild(h('b', 'a11y-title', 'Accesibilidad'));
    var close = h('button', 'a11y-x', '✕'); close.type = 'button'; close.setAttribute('aria-label', 'Cerrar accesibilidad'); head.appendChild(close);
    var body = h('div', 'a11y-body');

    var fx = {
      text: sliderRow('a11y-text', 'Tamaño del texto', 100, 200, 10, function () { return state.text; }, function (v) { return v + '%'; }, function (v) { change('text', v); }),
      contrast: sliderRow('a11y-contrast', 'Contraste', 100, 200, 10, function () { return state.contrast; }, function (v) { return v === 100 ? 'Normal' : v + '%'; }, function (v) { change('contrast', v); }),
      cursor: sliderRow('a11y-cursor', 'Tamaño del cursor', 0, CURSOR_PX.length - 1, 1, function () { return state.cursor; }, function (v) { return v === 0 ? 'Normal' : CURSOR_PX[v] + ' px'; }, function (v) { change('cursor', v); }),
      dark: switchRow('a11y-dark', 'Modo nocturno', 'Tema oscuro, menos brillo', function () { return state.dark; }, function (v) { change('dark', v); }),
      gray: switchRow('a11y-gray', 'Escala de grises', 'Quita los colores', function () { return state.gray; }, function (v) { change('gray', v); }),
      guide: switchRow('a11y-guide', 'Guía de lectura', 'Franja que resalta la línea que lees', function () { return state.guide; }, function (v) { change('guide', v); }),
      read: switchRow('a11y-read', 'Leer en voz alta', canSpeak ? 'Lee la página automáticamente' : 'Tu navegador no admite lectura en voz alta',
        function () { return state.read; }, function (v) { api.set('read', v); }, !canSpeak),
      hover: switchRow('a11y-hover', 'Leer lo que señalo', 'Lee botones, enlaces y textos al pasar el mouse o con Tab',
        function () { return state.hover; }, function (v) { change('hover', v); }, !canSpeak),
      rate: sliderRow('a11y-rate', 'Velocidad de lectura', 50, 200, 10, function () { return state.rate; }, function (v) { return v + '%'; },
        function (v) { state.rate = v; save(); if (R.active && !R.paused && R.i >= 0 && !R.waiting) readFrom(R.i); })
    };
    rows = [fx.text, fx.contrast, fx.cursor, fx.dark, fx.gray, fx.guide, fx.read, fx.hover, fx.rate];
    [section('Visión'), fx.text, fx.contrast, fx.cursor, fx.dark, fx.gray, section('Lectura'), fx.guide, fx.read, fx.hover, fx.rate]
      .forEach(function (x) { body.appendChild(x); });

    var foot = h('div', 'a11y-foot'); var reset = h('button', 'a11y-reset', 'Restablecer todo'); reset.type = 'button'; foot.appendChild(reset);
    [head, body, foot].forEach(function (x) { ui.panel.appendChild(x); });
    document.body.appendChild(ui.panel); document.body.appendChild(ui.launcher);

    ui.launcher.addEventListener('click', function () { setOpen(!panelOpen); });
    close.addEventListener('click', function () { setOpen(false); ui.launcher.focus(); });
    reset.addEventListener('click', function () { api.reset(); });
    ui.panel.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { setOpen(false); ui.launcher.focus(); }
      else if (e.key === 'Tab') {
        var f = ui.panel.querySelectorAll('button:not([disabled]), input'); if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
    document.addEventListener('a11y:close', function () { if (panelOpen) setOpen(false); });
  }
  function setOpen(open) {
    panelOpen = open; ui.panel.hidden = !open;
    ui.launcher.setAttribute('aria-expanded', open ? 'true' : 'false');
    ui.launcher.setAttribute('aria-label', open ? 'Cerrar opciones de accesibilidad' : 'Abrir opciones de accesibilidad');
    root.classList.toggle('a11y-open', open);
    if (open) {
      document.dispatchEvent(new Event('mgb:close'));   // un solo panel flotante a la vez (cierra el chat)
      var first = ui.panel.querySelector('input, button'); if (first) setTimeout(function () { try { first.focus(); } catch (e) {} }, 30);
    }
  }

  // ══ arranque y API ═══════════════════════════════════════════════════════
  var api = {
    get: function () { return JSON.parse(JSON.stringify(state)); },
    set: function (k, v) {
      if (!(k in DEFAULTS)) return;
      var o = Object.assign({}, state); o[k] = v; var prevRead = state.read; state = sanitize(o); save(); apply();
      rows.forEach(function (r) { r._sync(); });
      if (k === 'read' && state.read !== prevRead) { if (state.read) startReading(); else stopReading(); }
    },
    reset: function () {
      var wasRead = state.read; state = sanitize(null); save(); apply(); rows.forEach(function (r) { r._sync(); });
      if (wasRead) stopReading();
    },
    open: function () { setOpen(true); }, close: function () { setOpen(false); },
    readNow: function () { startReading(); }, stopReading: function () { stopReading(); },
    contrastNow: function () { clearTimeout(cTimer); contrastApply(); },
    reading: function () { return { active: R.active, paused: R.paused, waiting: R.waiting, index: R.i, total: R.chunks.length }; }
  };
  window.MegaA11y = api;

  apply();                                            // texto, filtros y cursor se aplican de inmediato
  function init() {
    try {
      build(); apply();
      if (state.read && canSpeak) setTimeout(startReading, 700);   // lectura automática al abrir cada página
    } catch (e) { if (window.console) console.warn('a11y:', e); }
  }
  if (document.body) init(); else document.addEventListener('DOMContentLoaded', init);
})();
