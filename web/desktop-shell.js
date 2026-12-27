/*
 * desktop-shell.js — 데스크톱에서 원본(Claude Code + pixel-agents)과 같은 3단 레이아웃.
 *
 *   [왼쪽] 대화 목록 사이드바(원본 ConversationSidebar, 260px)
 *   [가운데] 사무실 화면
 *   [오른쪽] 대화 패널(원본 Claude Code 패널 자리, 380px)
 *
 * 원본 UI 는 이미 사이드바·하단 툴바·음악 플레이어를 갖고 있으므로, 우리가 얹은
 * 하단 채팅 막대를 오른쪽 세로 패널로 옮기고 사무실이 가려지지 않게 폭을 비켜 준다.
 * 좁은 화면(휴대폰)에서는 예전처럼 하단 막대로 남는다.
 */
(function () {
  'use strict';

  var PANEL_W = 380;
  var SIDEBAR_KEY = 'pixel-agents.conversationSidebarOpen';

  /* 원본 사이드바는 이 브라우저가 마지막으로 연 상태를 기억한다. 처음이면 열어 둔다. */
  try {
    if (localStorage.getItem(SIDEBAR_KEY) === null) localStorage.setItem(SIDEBAR_KEY, '1');
  } catch (e) { /* 저장 못 해도 무시 */ }

  var style = document.createElement('style');
  style.id = 'pa-desktop-shell-style';
  style.textContent = [
    '@media (min-width:1100px){',
    '  #pa-dock{left:auto !important;right:0 !important;top:0 !important;bottom:0 !important;',
    '    width:' + PANEL_W + 'px !important;max-width:none !important;height:100vh !important;',
    '    border-top:0 !important;border-left:2px solid #3a3a56 !important;border-radius:0 !important;',
    '    box-shadow:-8px 0 24px rgba(0,0,0,.5) !important;display:flex !important;flex-direction:column !important;}',
    '  #pa-dock .pa-log{flex:1 1 auto !important;max-height:none !important;min-height:0 !important;overflow:auto !important;}',
    '  #pa-dock .pa-msg{max-width:92% !important;}',
    '  #pa-dock .pa-head{border-bottom:2px solid #2c2c44 !important;}',
    '  #pa-dock .pa-row{border-top:2px solid #2c2c44 !important;background:#151522;}',
    '  #pa-dock .pa-hint{padding-bottom:10px !important;}',
    '  #root{padding-right:' + PANEL_W + 'px !important;padding-bottom:0 !important;',
    '    box-sizing:border-box !important;height:100vh !important;}',
    '  #root > div{height:100% !important;}',
    '  #pa-panel{right:' + (PANEL_W + 12) + 'px !important;}',
    '}',
    '#pa-dock .pa-meta{display:flex;align-items:center;gap:6px;padding:6px 10px;background:#0f0f19;',
    '  border-bottom:1px solid #26263a;color:#9a9ab5;font-size:11px;letter-spacing:.2px;white-space:nowrap;overflow:hidden}',
    '#pa-dock .pa-meta b{color:#c9c9e0;font-weight:600}',
    '#pa-dock .pa-meta .pa-dot{width:6px;height:6px;border-radius:50%;background:#51cf66;flex:0 0 auto}',
    '#pa-dock .pa-row .pa-caret{color:#7a7aff;font-weight:700;font-size:14px;flex:0 0 auto;align-self:center}',
    '#pa-dock .pa-foot{padding:4px 10px 8px;color:#6f6f8a;font-size:10.5px;display:flex;justify-content:space-between}'
  ].join('\n');
  if (!document.getElementById('pa-desktop-shell-style')) {
    (document.head || document.documentElement).appendChild(style);
  }

  /* 패널 머리(모델·경로)와 입력 프롬프트를 붙인다 */
  function decorate() {
    var dock = document.getElementById('pa-dock');
    if (!dock) return false;
    var head = dock.querySelector('.pa-head');
    if (head && !dock.querySelector('.pa-meta')) {
      var meta = document.createElement('div');
      meta.className = 'pa-meta';
      meta.innerHTML = '<span class="pa-dot"></span><b id="pa-meta-model">AI 연결 확인 중…</b>' +
        '<span id="pa-meta-dir" style="opacity:.7"></span>';
      head.parentNode.insertBefore(meta, head);
      fetch('/api/ai/settings').then(function (r) { return r.json(); }).then(function (j) {
        var m = document.getElementById('pa-meta-model');
        if (!m) return;
        var model = (j && (j.model || (j.settings && j.settings.model))) || '모델 미설정';
        var prov = (j && (j.provider || (j.settings && j.settings.provider))) || '';
        m.textContent = prov ? (prov + ' · ' + model) : model;
      }).catch(function () {});
      fetch('/api/agents').then(function (r) { return r.json(); }).then(function (j) {
        var d = document.getElementById('pa-meta-dir');
        if (d && j && j.agents) d.textContent = '· 직원 ' + j.agents.length + '명';
      }).catch(function () {});
    }
    var row = dock.querySelector('.pa-row');
    if (row && !row.querySelector('.pa-caret')) {
      var caret = document.createElement('span');
      caret.className = 'pa-caret';
      caret.textContent = '>';
      row.insertBefore(caret, row.firstChild);
    }
    if (!dock.querySelector('.pa-foot')) {
      var foot = document.createElement('div');
      foot.className = 'pa-foot';
      foot.innerHTML = '<span>Enter 전송 · Shift+Enter 줄바꿈</span><span>원본 pixel-agents</span>';
      dock.appendChild(foot);
    }
    return true;
  }


  /* 남아 있는 영어 UI 문구를 한국어로 바꾼다(원본 번들에 하드코딩된 것들). */
  var KO = {
    'Search conversations': '대화 검색',
    'Search': '검색',
    'See all': '전체 보기',
    'RECENT': '최근',
    'BY DIRECTORY': '폴더별',
    'Settings': '설정',
    'Idle': '대기',
    'Working': '작업 중',
    'Waiting': '대기',
    'Layout': '배치',
    'New agent': '새 직원',
    'Agents': '직원',
    'Music': '음악',
    'Volume': '음량',
    'Mute': '음소거'
  };
  function translateText() {
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
    var node, changed = 0;
    while ((node = walker.nextNode())) {
      var v = node.nodeValue;
      if (!v) continue;
      var t = v.trim();
      if (!t || !KO[t]) continue;
      node.nodeValue = v.replace(t, KO[t]);
      changed += 1;
    }
    return changed;
  }
  setInterval(translateText, 800);

  var tries = 0;
  var timer = setInterval(function () {
    tries += 1;
    if (decorate() || tries > 60) clearInterval(timer);
  }, 250);
  window.addEventListener('load', function () { setTimeout(decorate, 300); });
  window.__paDesktopShell = decorate;
  window.__paTranslate = translateText;
})();
