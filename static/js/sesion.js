/* Mega Store · aviso de sesión por inactividad (session timeout).
 * El SERVIDOR es quien decide cuándo vence la sesión; esto solo avisa 1 minuto antes y deja «Seguir conectado».
 * Si el servidor no tiene estos endpoints (o no hay sesión), no hace nada. Sin dependencias, sin innerHTML. */
(function () {
  'use strict';
  var URL_E = '/accounts/sesion/estado/', URL_X = '/accounts/sesion/extender/', URL_OUT = '/accounts/logout/?expirada=inactividad';
  var st = { restante: 0, aviso: 60, timeout: 900, t0: 0, actividad: false, ultimoExt: 0, visible: false, auth: false }, el = {};

  function cookie(n) { var m = document.cookie.match('(?:^|; )' + n + '=([^;]*)'); return m ? decodeURIComponent(m[1]) : ''; }
  function api(url, post) {
    var o = { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } };
    if (post) { o.method = 'POST'; o.headers['X-CSRFToken'] = cookie('csrftoken'); }
    return fetch(url, o).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  function aplicar(d) {
    if (!d || !d.autenticado) { if (st.auth) salir(); return; }
    st.auth = true; st.restante = d.restante; st.timeout = d.timeout || st.timeout; st.aviso = d.aviso || st.aviso; st.t0 = Date.now();
  }
  function quedan() { return Math.max(0, st.restante - (Date.now() - st.t0) / 1000); }
  function salir() { window.location.href = URL_OUT; }
  function h(tag, cls, txt) { var n = document.createElement(tag); if (cls) n.className = cls; if (txt != null) n.textContent = txt; return n; }
  function fmt(s) { s = Math.ceil(s); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); }

  function construir() {
    el.wrap = h('div', 'sesion-modal'); el.wrap.setAttribute('role', 'alertdialog'); el.wrap.setAttribute('aria-modal', 'true');
    el.wrap.setAttribute('aria-labelledby', 'sesion-t'); el.wrap.setAttribute('aria-describedby', 'sesion-d'); el.wrap.hidden = true;
    var box = h('div', 'sesion-box');
    var t = h('h2', 'sesion-t', 'Tu sesión está por vencer'); t.id = 'sesion-t';
    el.d = h('p', 'sesion-d'); el.d.id = 'sesion-d';
    el.c = h('div', 'sesion-count'); el.c.setAttribute('aria-hidden', 'true');
    var row = h('div', 'sesion-row');
    el.stay = h('button', 'sesion-btn sesion-primary', 'Seguir conectado'); el.stay.type = 'button';
    el.out = h('button', 'sesion-btn', 'Cerrar sesión'); el.out.type = 'button';
    row.appendChild(el.stay); row.appendChild(el.out);
    [t, el.d, el.c, row].forEach(function (n) { box.appendChild(n); }); el.wrap.appendChild(box); document.body.appendChild(el.wrap);
    el.stay.addEventListener('click', extender);
    el.out.addEventListener('click', function () { window.location.href = '/accounts/logout/'; });
    el.wrap.addEventListener('keydown', function (e) {                // el foco no se escapa del aviso
      if (e.key === 'Tab') { var f = [el.stay, el.out], i = f.indexOf(document.activeElement); e.preventDefault(); f[(i + (e.shiftKey ? -1 : 1) + 2) % 2].focus(); }
    });
  }
  function mostrar() {
    if (st.visible) return; if (!el.wrap) construir();
    st.visible = true; el.wrap.hidden = false; el.prev = document.activeElement; actualizar();
    try { el.stay.focus(); } catch (e) {}
    try { document.dispatchEvent(new CustomEvent('mgb:bot', { detail: { text: 'Tu sesión está por vencer por inactividad. Pulsa Seguir conectado para continuar.' } })); } catch (e) {}
  }
  function ocultar() { st.visible = false; if (el.wrap) el.wrap.hidden = true; try { if (el.prev && el.prev.focus) el.prev.focus(); } catch (e) {} }
  function actualizar() { var q = quedan(); el.d.textContent = 'Por seguridad, cerraremos tu sesión por inactividad en ' + (q < 60 ? Math.ceil(q) + ' segundos.' : fmt(q) + ' minutos.'); el.c.textContent = fmt(q); }
  function extender() { api(URL_X, true).then(function (d) { aplicar(d); st.ultimoExt = Date.now(); st.actividad = false; ocultar(); }).catch(function () {}); }
  function poll() { api(URL_E).then(aplicar).catch(function () {}); }

  function tick() {
    if (!st.auth) return;
    var q = quedan();
    if (st.visible) { if (q <= 0) { salir(); return; } actualizar(); return; }
    if (q <= st.aviso) { poll(); mostrar(); return; }
    var cada = Math.min(30, st.timeout / 4) * 1000;                  // si hubo actividad, se avisa al servidor de vez en cuando
    if (st.actividad && Date.now() - st.ultimoExt >= cada) { st.actividad = false; st.ultimoExt = Date.now(); api(URL_X, true).then(aplicar).catch(function () {}); }
  }
  function actividad() { if (!st.visible) st.actividad = true; }

  function iniciar() {
    api(URL_E).then(function (d) {
      if (!d || !d.autenticado) return;
      aplicar(d); st.ultimoExt = Date.now();
      ['mousemove', 'mousedown', 'keydown', 'scroll', 'touchstart', 'click'].forEach(function (ev) { document.addEventListener(ev, actividad, { capture: true, passive: true }); });
      setInterval(tick, 1000); setInterval(poll, 15000);
      document.addEventListener('visibilitychange', function () { if (!document.hidden) poll(); });
    }).catch(function () { /* sin sesión o sin servicio: nada que hacer */ });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
