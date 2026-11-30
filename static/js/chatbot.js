/* Mega Store · asistente virtual (widget). Vanilla JS, sin dependencias.
 * Principios: nunca lanzar errores al usuario, nunca usar innerHTML con texto del servidor,
 * timeout + reintento, y siempre dejar al usuario una salida (botones de reintento / chips). */
(function () {
  'use strict';
  var root = document.getElementById('mgb-root');
  if (!root || root.dataset.ready) return;
  root.dataset.ready = '1';

  var URLS = { hist: root.dataset.historyUrl, msg: root.dataset.messageUrl, reset: root.dataset.resetUrl };
  var TIMEOUT_MS = 15000, MAX_LEN = 500;
  var pending = false, loaded = false, lastSent = null;
  var el = {};

  // ── utilidades ────────────────────────────────────────────────────
  function store(k, v) { try { if (v === undefined) return sessionStorage.getItem(k); sessionStorage.setItem(k, v); } catch (e) { return null; } }
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function cookie(name) {
    var m = document.cookie.match('(?:^|; )' + name + '=([^;]*)'); return m ? decodeURIComponent(m[1]) : '';
  }
  function csrf() { return cookie('csrftoken') || root.dataset.csrf || ''; }

  // **negritas** y saltos de línea, construidos con nodos (seguro contra XSS)
  function fmt(parent, text) {
    String(text || '').split('\n').forEach(function (line, i) {
      if (i) parent.appendChild(document.createElement('br'));
      line.split(/(\*\*[^*]+\*\*)/).forEach(function (part) {
        if (/^\*\*[^*]+\*\*$/.test(part)) parent.appendChild(h('strong', '', part.slice(2, -2)));
        else if (part) parent.appendChild(document.createTextNode(part));
      });
    });
  }
  function scrollDown() { el.msgs.scrollTop = el.msgs.scrollHeight; }
  function safeUrl(u) { return typeof u === 'string' && (u.charAt(0) === '/' || /^https:\/\/www\.openstreetmap\.org\//.test(u)) ? u : null; }

  function updateCartBadge(n) {
    if (typeof n !== 'number') return;
    try {
      var badge = document.querySelector('.badge-cart');
      if (badge) { badge.textContent = n; badge.style.display = n > 0 ? 'flex' : 'none'; return; }
      if (n > 0) {
        var icon = document.querySelector('a[href*="envio"] .fa-shopping-cart');
        if (icon && icon.parentElement) { var s = h('span', 'badge-cart', n); icon.parentElement.appendChild(s); }
      }
    } catch (e) { /* cosmético */ }
  }

  // ── construcción de la interfaz ───────────────────────────────────
  function build() {
    var svgChat = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><circle cx="9" cy="12" r=".6"/><circle cx="12.5" cy="12" r=".6"/><circle cx="16" cy="12" r=".6"/></svg>';
    el.launcher = h('button', 'mgb-launcher'); el.launcher.type = 'button';
    el.launcher.setAttribute('aria-label', 'Abrir asistente virtual'); el.launcher.innerHTML = svgChat; // SVG estático propio

    el.panel = h('section', 'mgb-panel'); el.panel.setAttribute('role', 'dialog'); el.panel.setAttribute('aria-label', 'Asistente virtual Mega Store');
    var head = h('div', 'mgb-head');
    head.appendChild(h('div', 'mgb-avatar', 'M'));
    var t = h('div', 'mgb-title'); t.appendChild(h('b', '', 'Mega')); t.appendChild(h('small', '', 'Asistente de Mega Store'));
    head.appendChild(t);
    var bReset = h('button', 'mgb-btn', '↻'); bReset.type = 'button'; bReset.title = 'Reiniciar conversación'; bReset.setAttribute('aria-label', 'Reiniciar conversación');
    var bClose = h('button', 'mgb-btn', '✕'); bClose.type = 'button'; bClose.title = 'Cerrar'; bClose.setAttribute('aria-label', 'Cerrar asistente');
    head.appendChild(bReset); head.appendChild(bClose);

    el.msgs = h('div', 'mgb-msgs'); el.msgs.setAttribute('role', 'log'); el.msgs.setAttribute('aria-live', 'polite');
    el.chips = h('div', 'mgb-chips');
    el.form = h('form', 'mgb-form'); el.form.setAttribute('autocomplete', 'off');
    el.input = h('input', 'mgb-input'); el.input.type = 'text'; el.input.maxLength = MAX_LEN;
    el.input.placeholder = 'Escribe tu mensaje…'; el.input.setAttribute('aria-label', 'Escribe tu mensaje');
    el.send = h('button', 'mgb-send', '➤'); el.send.type = 'submit'; el.send.setAttribute('aria-label', 'Enviar');
    el.form.appendChild(el.input); el.form.appendChild(el.send);
    var foot = h('div', 'mgb-foot', 'Nunca compartas tarjetas ni contraseñas por este chat.');

    [head, el.msgs, el.chips, el.form, foot].forEach(function (n) { el.panel.appendChild(n); });
    root.appendChild(el.panel); root.appendChild(el.launcher);

    el.launcher.addEventListener('click', function () { toggle(!el.panel.classList.contains('mgb-open')); });
    bClose.addEventListener('click', function () { toggle(false); });
    bReset.addEventListener('click', resetChat);
    el.form.addEventListener('submit', function (e) { e.preventDefault(); var v = el.input.value.trim(); if (v) { el.input.value = ''; send(v); } });
    el.panel.addEventListener('keydown', function (e) { if (e.key === 'Escape') toggle(false); });
    document.addEventListener('mgb:close', function () { if (el.panel.classList.contains('mgb-open')) toggle(false); });

    if (store('mgb-open') === '1') toggle(true);
    else if (!store('mgb-nudged')) {
      setTimeout(function () {
        if (el.panel.classList.contains('mgb-open')) return;
        var n = h('div', 'mgb-nudge', '¿Te ayudo a encontrar algo? 👋'); root.appendChild(n); store('mgb-nudged', '1');
        setTimeout(function () { if (n.parentNode) n.parentNode.removeChild(n); }, 7000);
      }, 4000);
    }
  }

  function toggle(open) {
    el.panel.classList.toggle('mgb-open', open);
    document.documentElement.classList.toggle('mgb-chat-open', open);
    if (open) document.dispatchEvent(new Event('a11y:close'));   // un solo panel flotante a la vez
    el.launcher.setAttribute('aria-label', open ? 'Cerrar asistente virtual' : 'Abrir asistente virtual');
    store('mgb-open', open ? '1' : '0');
    var nudge = root.querySelector('.mgb-nudge'); if (nudge && nudge.parentNode) nudge.parentNode.removeChild(nudge);
    if (open) { if (!loaded) loadHistory(); setTimeout(function () { try { el.input.focus(); } catch (e) {} scrollDown(); }, 50); }
  }

  // ── render de mensajes ────────────────────────────────────────────
  function addUser(text) {
    var row = h('div', 'mgb-row mgb-u'); var b = h('div', 'mgb-bubble'); fmt(b, text); row.appendChild(b);
    el.msgs.appendChild(row); scrollDown();
  }

  function cardNode(c) {
    var card = h('div', 'mgb-card');
    var thumb;
    if (c.imagen && safeUrl(c.imagen)) { thumb = h('img', 'mgb-thumb'); thumb.src = c.imagen; thumb.alt = ''; thumb.loading = 'lazy'; thumb.onerror = function () { var p = h('div', 'mgb-thumb', '🛍️'); if (thumb.parentNode) thumb.parentNode.replaceChild(p, thumb); }; }
    else thumb = h('div', 'mgb-thumb', '🛍️');
    var info = h('div', 'mgb-info');
    info.appendChild(h('div', 'mgb-name', c.nombre));
    var meta = h('div', 'mgb-meta'); var price = h('span', 'mgb-price', c.precio); meta.appendChild(price);
    meta.appendChild(document.createTextNode(' · ' + (c.estrellas || 0) + '/5 ⭐'));
    if (c.agotado) meta.appendChild(h('span', 'mgb-tag out', 'Agotado'));
    else if (c.pocas) meta.appendChild(h('span', 'mgb-tag low', 'Quedan ' + c.stock));
    info.appendChild(meta);
    var acts = h('div', 'mgb-acts');
    if (!c.agotado) {
      var add = h('button', 'mgb-mini fill', 'Agregar'); add.type = 'button';
      add.addEventListener('click', function () { add.disabled = true; send('Agregar ' + c.nombre, { type: 'add', product_id: c.id }, function () { add.disabled = false; }); });
      acts.appendChild(add);
    }
    var more = h('button', 'mgb-mini', 'Ver'); more.type = 'button';
    more.addEventListener('click', function () { send('Ver ' + c.nombre, { type: 'info', product_id: c.id }); });
    acts.appendChild(more);
    if (c.url && safeUrl(c.url)) { var det = h('a', 'mgb-mini', 'Detalle'); det.href = c.url; det.style.textDecoration = 'none'; acts.appendChild(det); }
    info.appendChild(acts);
    card.appendChild(thumb); card.appendChild(info);
    return card;
  }

  function addBot(m, isError) {
    var row = h('div', 'mgb-row mgb-b' + (isError ? ' mgb-err' : ''));
    var b = h('div', 'mgb-bubble'); fmt(b, m.reply || m.t || ''); row.appendChild(b);
    var cards = m.cards || [];
    if (cards.length) { var cw = h('div', 'mgb-cards'); cards.slice(0, 5).forEach(function (c) { try { cw.appendChild(cardNode(c)); } catch (e) {} }); row.appendChild(cw); }
    var links = (m.links || []).filter(function (l) { return l && safeUrl(l.url); });
    if (links.length) {
      var lw = h('div', 'mgb-links');
      links.slice(0, 3).forEach(function (l) {
        var a = h('a', 'mgb-link', l.label); a.href = l.url;
        if (l.url.charAt(0) !== '/') { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
        lw.appendChild(a);
      });
      row.appendChild(lw);
    }
    el.msgs.appendChild(row); scrollDown();
    return row;
  }

  function setChips(list, handlers) {
    el.chips.textContent = '';
    (list || []).slice(0, 5).forEach(function (txt) {
      var c = h('button', 'mgb-chip', txt); c.type = 'button';
      c.addEventListener('click', function () { if (handlers && handlers[txt]) handlers[txt](); else send(txt); });
      el.chips.appendChild(c);
    });
    el.chips.style.display = (list && list.length) ? 'flex' : 'none';
  }

  function typing() { var r = h('div', 'mgb-row mgb-b'); var b = h('div', 'mgb-bubble mgb-typing'); b.appendChild(h('i')); b.appendChild(h('i')); b.appendChild(h('i')); r.appendChild(b); r.setAttribute('aria-label', 'Escribiendo'); el.msgs.appendChild(r); scrollDown(); return r; }

  // ── red ───────────────────────────────────────────────────────────
  function request(url, opts, cb, retried) {
    var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, TIMEOUT_MS) : null;
    var o = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } };
    if (ctrl) o.signal = ctrl.signal;
    if (opts.body) { o.method = 'POST'; o.body = JSON.stringify(opts.body); o.headers['Content-Type'] = 'application/json'; }
    if (o.method === 'POST') o.headers['X-CSRFToken'] = csrf();
    fetch(url, o).then(function (r) {
      if (timer) clearTimeout(timer);
      if (r.status === 403 && !retried) {                       // CSRF caducado: refrescar cookie y reintentar una vez
        return fetch(URLS.hist, { credentials: 'same-origin' }).then(function () { request(url, opts, cb, true); });
      }
      if (!r.ok) throw new Error('http ' + r.status);
      return r.json().then(function (j) { cb(null, j); });
    }).catch(function (err) { if (timer) clearTimeout(timer); cb(err || new Error('red')); });
  }

  function loadHistory() {
    request(URLS.hist, {}, function (err, data) {
      if (err || !data) {
        loaded = false;
        addBot({ reply: 'No pude cargar la conversación 😕, pero puedes escribirme igual.' }, true);
        setChips(['Ver productos', 'Ayuda']); return;
      }
      loaded = true; el.msgs.textContent = '';
      var hist = data.history || [], lastBot = null;
      hist.forEach(function (m) {
        if (m.r === 'u') addUser(m.t); else { addBot(m); lastBot = m; }
      });
      setChips(lastBot ? lastBot.chips : []);
      scrollDown();
    });
  }

  function send(text, action, done) {
    if (pending) { if (done) done(); return; }
    text = String(text || '').slice(0, MAX_LEN);
    pending = true; el.send.disabled = true; lastSent = { text: text, action: action };
    addUser(text); setChips([]);
    var t0 = Date.now(), tp = typing();
    request(URLS.msg, { body: { message: text, action: action || null } }, function (err, data) {
      var wait = Math.max(0, 350 - (Date.now() - t0));          // pequeña pausa natural
      setTimeout(function () {
        if (tp.parentNode) tp.parentNode.removeChild(tp);
        pending = false; el.send.disabled = false;
        if (err || !data || typeof data.reply !== 'string') {
          addBot({ reply: 'Parece que se cortó la conexión 📡. Tu mensaje no se perdió: ¿lo intento de nuevo?' }, true);
          setChips(['Reintentar', 'Ayuda'], { 'Reintentar': function () { var l = lastSent; if (l) { setChips([]); removeLastUser(); send(l.text, l.action); } } });
        } else {
          addBot(data, data.ok === false);
          setChips(data.chips);
          try { document.dispatchEvent(new CustomEvent('mgb:bot', { detail: { text: data.reply } })); } catch (e) {}
          updateCartBadge(data.cart_count);
        }
        if (done) done();
        try { el.input.focus(); } catch (e) {}
      }, wait);
    });
  }

  function removeLastUser() {
    var rows = el.msgs.querySelectorAll('.mgb-row.mgb-u'); var last = rows[rows.length - 1];
    if (last && last.parentNode) last.parentNode.removeChild(last);
  }

  function resetChat() {
    if (pending) return;
    request(URLS.reset, { method: 'POST', body: {} }, function (err, data) {
      if (err || !data) { addBot({ reply: 'No pude reiniciar ahora 😕. Inténtalo de nuevo.' }, true); return; }
      el.msgs.textContent = ''; (data.history || []).forEach(function (m) { if (m.r === 'u') addUser(m.t); else addBot(m); });
      var last = (data.history || []).slice(-1)[0]; setChips(last ? last.chips : []);
    });
  }

  try { build(); } catch (e) { /* un fallo del widget nunca debe afectar la página */ if (window.console) console.warn('chatbot:', e); }
})();
