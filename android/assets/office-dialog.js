/*
 * office-dialog.js — 원본 pixel-agents 의 'MessageDialogs'(대화창) 이식.
 *
 * 원본은 에이전트가 다른 에이전트에게 한 말(agentMessageShow)을 오피스 아래쪽에
 * 말풍선 상자로 띄운다: 발화자 얼굴+이름, 한 줄 요지가 타자기처럼 찍히고,
 * 잠시 뒤 사라지며, 마우스를 올리면 멈추고, 누르면 닫힌다. 최대 3개.
 *
 * 여기서는 같은 동작을 DOM 으로 구현한다(원본 React 번들이 이미 그리고 있으면
 * 중복을 피하려고 우리 것은 띄우지 않는다). 하단 채팅 막대의 버튼들은 그대로.
 */
(function () {
  'use strict';

  var LINGER_MS = 7000;       // 원본 MESSAGE_DIALOG_LINGER_MS 근처
  var HOVER_GRACE_MS = 1400;  // 마우스가 떠난 뒤 여유
  var MAX_SHOWN = 3;
  var TYPE_MS_PER_LETTER = 26;

  var PALETTE_HUE = [0, 28, -32, 62, -74, 120, 180];

  var host = null;
  var dialogs = [];
  var seq = 0;
  var agents = [];   // [{id,name,role,palette}]

  function ensureHost() {
    if (host && document.body.contains(host)) return host;
    host = document.createElement('div');
    host.id = 'pa-dialog-host';
    host.setAttribute('aria-live', 'polite');
    document.body.appendChild(host);
    return host;
  }

  function injectStyle() {
    if (document.getElementById('pa-dialog-style')) return;
    var css = document.createElement('style');
    css.id = 'pa-dialog-style';
    css.textContent = [
      '#pa-dialog-host{position:fixed;left:0;right:0;bottom:0;display:flex;flex-direction:column;',
      '  align-items:center;gap:8px;padding:0 12px 10px;z-index:10020;pointer-events:none;}',
      '.pa-dialog{pointer-events:auto;width:min(560px,100%);background:#1b1b24;border:2px solid #3a3a4e;',
      '  border-radius:10px;box-shadow:0 10px 26px rgba(0,0,0,.45);color:#f2f0e8;',
      '  font-family:"Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;font-size:13px;',
      '  padding:10px 12px 12px;cursor:pointer;animation:pa-dlg-in .16s ease-out;}',
      '@keyframes pa-dlg-in{from{transform:translateY(8px);opacity:0}to{transform:none;opacity:1}}',
      '.pa-dialog-head{display:flex;align-items:center;gap:8px;margin-bottom:6px;}',
      '.pa-dialog-face{width:22px;height:22px;border-radius:5px;image-rendering:pixelated;',
      '  box-shadow:inset 0 -6px 0 rgba(0,0,0,.25);}',
      '.pa-dialog-name{font-weight:700;color:#ffe9a8;letter-spacing:.2px;}',
      '.pa-dialog-arrow{color:#8b8ba3;}',
      '.pa-dialog-to{color:#a9c7ff;}',
      '.pa-dialog-text{line-height:1.5;word-break:break-word;}',
      '.pa-dialog-caret{display:inline-block;width:7px;height:13px;background:#ffe9a8;',
      '  margin-left:2px;vertical-align:-2px;animation:pa-caret .8s steps(1) infinite;}',
      '@keyframes pa-caret{50%{opacity:0}}',
      '.pa-dialog-foot{margin-top:6px;font-size:11px;color:#7d7d95;}'
    ].join('\n');
    document.head.appendChild(css);
  }

  function faceColor(id) {
    var a = agents.filter(function (x) { return x.id === id; })[0];
    var hue = PALETTE_HUE[(a && a.palette) || (id % PALETTE_HUE.length)];
    var h = ((hue % 360) + 360) % 360;
    return 'linear-gradient(160deg,hsl(' + h + ',55%,58%),hsl(' + ((h + 24) % 360) + ',48%,42%))';
  }

  function nameOf(id) {
    var a = agents.filter(function (x) { return x.id === id; })[0];
    return a ? a.name : (id ? '직원 ' + id : '나');
  }

  function removeDialog(d) {
    var i = dialogs.indexOf(d);
    if (i >= 0) dialogs.splice(i, 1);
    if (d.el && d.el.parentNode) d.el.parentNode.removeChild(d.el);
  }

  function schedule(d) {
    clearTimeout(d.timer);
    d.timer = setTimeout(function () {
      if (d.hovered) return schedule(d);           // 올려두면 계속 남는다
      removeDialog(d);
    }, d.hovered ? HOVER_GRACE_MS : LINGER_MS);
  }

  function typeOut(el, text, d) {
    var i = 0;
    (function tick() {
      if (!el.parentNode) return;
      i += 1;
      el.textContent = text.slice(0, i);
      if (i < text.length) d.typer = setTimeout(tick, TYPE_MS_PER_LETTER);
      else {
        var caret = el.parentNode.querySelector('.pa-dialog-caret');
        if (caret) caret.remove();
      }
    })();
  }

  function show(msg) {
    injectStyle();
    // 원본 번들이 이미 대화창을 그리고 있으면 중복하지 않는다
    if (document.querySelector('[data-testid="message-dialog"]')) return;

    var fromId = Number(msg.fromId || msg.id || 0);
    var toIds = Array.isArray(msg.toIds) ? msg.toIds : [];
    var text = String(msg.gist || msg.text || '').trim();
    if (!text) return;

    var d = { key: ++seq, hovered: false, timer: null, typer: null };
    var el = document.createElement('div');
    el.className = 'pa-dialog';
    el.setAttribute('role', 'status');
    el.title = '눌러서 닫기';

    var head = document.createElement('div');
    head.className = 'pa-dialog-head';
    var face = document.createElement('div');
    face.className = 'pa-dialog-face';
    face.style.background = faceColor(fromId);
    var nm = document.createElement('span');
    nm.className = 'pa-dialog-name';
    nm.textContent = nameOf(fromId);
    head.appendChild(face);
    head.appendChild(nm);
    if (toIds.length) {
      var arrow = document.createElement('span');
      arrow.className = 'pa-dialog-arrow';
      arrow.textContent = '→';
      var to = document.createElement('span');
      to.className = 'pa-dialog-to';
      to.textContent = toIds.map(nameOf).join(', ');
      head.appendChild(arrow);
      head.appendChild(to);
    }

    var body = document.createElement('div');
    body.className = 'pa-dialog-text';
    var caret = document.createElement('span');
    caret.className = 'pa-dialog-caret';
    body.appendChild(caret);

    var foot = document.createElement('div');
    foot.className = 'pa-dialog-foot';
    foot.textContent = '눌러서 닫기';

    el.appendChild(head);
    el.appendChild(body);
    el.appendChild(foot);
    el.addEventListener('pointerenter', function () { d.hovered = true; clearTimeout(d.timer); });
    el.addEventListener('pointerleave', function () { d.hovered = false; schedule(d); });
    el.addEventListener('click', function () { clearTimeout(d.typer); removeDialog(d); });

    ensureHost().appendChild(el);
    d.el = el;
    dialogs.push(d);
    while (dialogs.length > MAX_SHOWN) removeDialog(dialogs[0]);
    typeOut(body, text, d);
    schedule(d);
  }

  // ── 직원 정보(얼굴 색·이름)는 한 번 받아 캐시한다 ──
  function loadAgents() {
    try {
      fetch('/api/agents').then(function (r) { return r.json(); }).then(function (j) {
        agents = (j.agents || []).map(function (a, i) {
          return { id: a.id || i + 1, name: a.name, role: a.role, palette: a.palette == null ? i : a.palette };
        });
      }).catch(function () {});
    } catch (e) { /* 무시 */ }
  }

  // ── 원본 WS 를 직접 구독해 agentMessageShow 를 받아 대화창으로 띄운다 ──
  var ws = null, retry = 0;
  function connect() {
    try {
      var token = new URLSearchParams(location.search).get('token') || '';
      var url = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws' +
                (token ? '?token=' + encodeURIComponent(token) : '');
      ws = new WebSocket(url);
      ws.onopen = function () { retry = 0; };
      ws.onmessage = function (ev) {
        var msg;
        try { msg = JSON.parse(ev.data); } catch (e) { return; }
        if (!msg || !msg.type) return;
        if (msg.type === 'agentMessageShow') show(msg);
        else if (msg.type === 'existingAgents' && Array.isArray(msg.agents)) {
          // 스냅샷에 실린 명단으로 얼굴·이름을 즉시 맞춘다
          agents = msg.agents.map(function (id) {
            var meta = (msg.agentMeta || {})[id] || {};
            var nm = (msg.nicknames || {})[id] || ('직원 ' + id);
            return { id: id, name: nm, palette: meta.palette == null ? id - 1 : meta.palette };
          });
        }
      };
      ws.onclose = function () {
        retry += 1;
        setTimeout(connect, Math.min(15000, 800 * retry));
      };
      ws.onerror = function () { try { ws.close(); } catch (e) {} };
    } catch (e) {
      setTimeout(connect, 3000);
    }
  }

  function boot() {
    injectStyle();
    loadAgents();
    connect();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  window.__paDialogShow = show;   // 테스트·수동 호출용
})();
