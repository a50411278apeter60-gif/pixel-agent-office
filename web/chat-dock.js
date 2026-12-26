/**
 * chat-dock.js — 화면 아래에 항상 떠 있는 채팅 입력창.
 *
 * 원본 UI에는 채팅 입력창이 없어서(터미널 패널이 그 역할) 직접 붙였다.
 * 직원을 고르고 메시지를 보내면 /api/agents/<id>/chat 으로 전달되고,
 * 기록은 서버 data/chat/agent-N.jsonl 에 남는다(앱을 꺼도 유지).
 */
(function () {
  'use strict';

  var STORE_KEY = 'pa.chat.agent';
  var OPEN_KEY = 'pa.chat.open';

  function api(path, opt) {
    return fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opt || {}))
      .then(function (r) { return r.json().catch(function () { return {}; }); })
      .catch(function (e) { return { ok: false, error: String(e && e.message ? e.message : e) }; });
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c];
    });
  }

  var css = document.createElement('style');
  css.textContent = [
    '#pa-dock{position:fixed;left:0;right:0;bottom:0;z-index:9997;background:#12121c;',
    'border-top:3px solid #3a3a56;color:#e6e6f0;font:13px/1.45 system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;',
    'box-shadow:0 -6px 20px rgba(0,0,0,.55)}',
    '#pa-dock.pa-closed .pa-log,#pa-dock.pa-closed .pa-row{display:none}',
    '#pa-dock .pa-head{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:7px 10px;background:#1b1b2b;border-bottom:2px solid #2c2c44}',
    '#pa-dock .pa-head b{font-size:13px;letter-spacing:.3px}',
    '#pa-dock select,#pa-dock input{background:#0e0e17;color:#e6e6f0;border:2px solid #3a3a56;border-radius:4px;',
    'padding:7px 9px;font:13px/1.3 inherit;outline:none}',
    '#pa-dock select:focus,#pa-dock input:focus{border-color:#7a7aff}',
    '#pa-dock button{background:#2a2a40;color:#e6e6f0;border:2px solid #4a4a6e;border-radius:4px;padding:7px 12px;',
    'font:600 13px/1.2 inherit;cursor:pointer}',
    '#pa-dock button:hover{background:#3a3a56}',
    '#pa-dock button.pa-send{background:#3b5bdb;border-color:#5c7cfa}',
    '#pa-dock button.pa-send:hover{background:#4c6ef5}',
    '#pa-dock .pa-note{opacity:.6;font-size:11px}','#pa-dock .pa-log{max-height:32vh;overflow:auto;padding:10px 12px;display:flex;flex-direction:column;gap:7px}',
    '#pa-dock .pa-msg{max-width:78%;padding:7px 10px;border-radius:7px;white-space:pre-wrap;word-break:break-word}',
    '#pa-dock .pa-me{align-self:flex-end;background:#3b5bdb;color:#fff}',
    '#pa-dock .pa-them{align-self:flex-start;background:#242438;border:1px solid #35354f}',
    '#pa-dock .pa-err{align-self:stretch;background:#4a1620;border:1px solid #a33;color:#ffc9d1;font-size:12px}',
    '#pa-dock .pa-who{font-size:11px;opacity:.65;margin-bottom:2px}',
    '#pa-dock .pa-row{display:flex;gap:8px;padding:9px 10px 11px;border-top:2px solid #2c2c44}',
    '#pa-dock .pa-row input{flex:1}',
    '#pa-dock .pa-hint{font-size:11px;opacity:.55;padding:0 12px 8px}',
    '#pa-dock .pa-perm{padding:0}',
    '#pa-dock .pa-bar{display:flex;gap:8px;align-items:center;padding:8px 10px;background:#4a3a10;border-top:2px solid #7a5f14;color:#ffe9a8;font-size:12px;line-height:1.35}',
    '#pa-dock .pa-bar + .pa-bar{border-top:1px solid #5d4a15}',
    'border-top:2px solid #7a5f14;color:#ffe9a8;font-size:12px;line-height:1.35}',
    '#pa-dock .pa-bar button{background:#7a5f14;border-color:#a8821c;color:#fff;padding:6px 10px;font-size:12px}',
    '@media(max-width:520px){#pa-dock .pa-log{max-height:26vh}'
      + '#pa-dock .pa-head b{display:none}'
      + '#pa-dock .pa-head button{padding:6px 8px;font-size:12px}'
      + '#pa-dock .pa-head select{max-width:120px}'
      + '#pa-dock .pa-hint{font-size:10px;padding:0 10px 7px}}'
  ].join('');
  document.head.appendChild(css);

  var dock = document.createElement('div');
  dock.id = 'pa-dock';
  dock.innerHTML =
    '<div class="pa-head">' +
      '<b>💬 채팅</b>' +
      '<select id="pa-chat-who"></select>' +
      '<button id="pa-chat-new" title="이 직원과의 대화 기록 지우기">🗑 초기화</button>' +
      '<button id="pa-chat-files" title="업무 결과물(project 폴더) 보기">📁 결과물</button>' +
      '<button id="pa-chat-layout" title="사무실 레이아웃 바꾸기(테마 포함)">🎨 레이아웃</button>' +
      '<button id="pa-chat-fold" style="margin-left:auto">접기</button>' +
    '</div>' +
    '<div class="pa-log" id="pa-chat-log"></div>' +
    '<div class="pa-perm" id="pa-perm" style="display:none"></div>' +
    '<div class="pa-row">' +
      '<input id="pa-chat-text" placeholder="메시지를 입력하고 Enter (예: 오늘 오피스 상태 알려줘)" autocomplete="off">' +
      '<button class="pa-send" id="pa-chat-send">보내기</button>' +
    '</div>' +
    '<div class="pa-hint" id="pa-chat-hint">AI 모델은 ⚙ AI·직원 → AI 모델 탭에서 연결합니다.</div>';
  document.body.appendChild(dock);
  // ── 🎨 레이아웃: 목록에서 골라 바로 적용 ──────────────────
  async function openLayoutPicker() {
    const old = document.getElementById('pa-lay-modal');
    if (old) old.remove();
    const box = document.createElement('div');
    box.id = 'pa-lay-modal';
    box.style.cssText = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:100050;' +
      'width:min(520px,92vw);max-height:76vh;overflow:auto;background:#1b1b26;border:2px solid #4a4a68;' +
      'border-radius:12px;box-shadow:0 18px 50px rgba(0,0,0,.55);color:#eceaf6;padding:14px 16px;' +
      'font-family:"Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;font-size:13px;';
    box.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">' +
      '<b style="font-size:14px">사무실 레이아웃</b>' +
      '<button id="pa-lay-x" style="padding:2px 8px">✕</button></div>' +
      '<div id="pa-lay-body" style="color:#9a9ab5">불러오는 중…</div>';
    document.body.appendChild(box);
    box.querySelector('#pa-lay-x').onclick = () => box.remove();
    const body = box.querySelector('#pa-lay-body');
    let data;
    try {
      data = await (await fetch('/api/layouts')).json();
    } catch (e) {
      body.innerHTML = '<span style="color:#ff8080">목록을 불러오지 못했습니다.</span>';
      return;
    }
    const rows = (data.layouts || []).map((L) => {
      const meta = L.builtin ? '기본 배치'
        : ((L.cols || '?') + '×' + (L.rows || '?') + ' · 가구 ' + (L.furniture == null ? '?' : L.furniture));
      return '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;' +
        'padding:7px 0;border-bottom:1px solid #2c2c44">' +
        '<div><div>' + L.name + '</div><div style="color:#8b8ba3;font-size:11px">' + meta + '</div></div>' +
        '<button data-lay="' + L.name + '" style="padding:4px 10px">적용</button></div>';
    }).join('');
    body.innerHTML = '<div style="margin-bottom:8px">지금 적용됨: <b id="pa-lay-cur" style="color:#ffe9a8">' +
      (data.current || '기본 사무실') + '</b></div>' + (rows || '<div>저장된 레이아웃이 없습니다.</div>');
    body.querySelectorAll('[data-lay]').forEach((b) => {
      b.onclick = async () => {
        b.disabled = true; b.textContent = '적용 중…';
        try {
          const j = await (await fetch('/api/layouts/apply', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: b.getAttribute('data-lay') })
          })).json();
          if (j.ok) {
            const cur = body.querySelector('#pa-lay-cur');
            if (cur) cur.textContent = j.applied;
            b.textContent = '적용됨';
            setTimeout(() => { b.disabled = false; b.textContent = '적용'; }, 1200);
          } else { b.textContent = '실패'; b.disabled = false; }
        } catch (e) { b.textContent = '실패'; b.disabled = false; }
      };
    });
  }

  // 레이아웃 버튼 연결(같은 스코프)
  {
    const layBtn = document.getElementById('pa-chat-layout');
    if (layBtn) layBtn.onclick = openLayoutPicker;
  }

  // 📁 결과물 버튼: project 폴더의 업무 산출물을 보고 미리보기
  (function () {
    var b = document.getElementById('pa-chat-files');
    if (b) b.onclick = function (e) { e.preventDefault(); openFiles(); };
  })();

  var log = dock.querySelector('#pa-chat-log');
  var who = dock.querySelector('#pa-chat-who');
  var text = dock.querySelector('#pa-chat-text');
  var sendBtn = dock.querySelector('#pa-chat-send');
  var hint = dock.querySelector('#pa-chat-hint');
  var foldBtn = dock.querySelector('#pa-chat-fold');
  var agents = [];
  var current = Number(localStorage.getItem(STORE_KEY) || 1) || 1;

  // ── 파일 저장 권한 확인 ────────────────────────────────
  var permBar = dock.querySelector('#pa-perm');
  // 안내 줄은 여러 개가 동시에 필요할 수 있다(저장소 권한 + Termux 설치). 서로 덮어쓰지 않게 모아서 그린다.
  var BARS = {};
  function renderBars() {
    if (!permBar) return;
    var keys = Object.keys(BARS);
    if (!keys.length) { permBar.style.display = 'none'; permBar.innerHTML = ''; return; }
    permBar.style.display = 'block';
    permBar.innerHTML = keys.map(function (k) {
      var b = BARS[k];
      return '<div class="pa-bar" data-bar="' + esc(k) + '"><span style="flex:1">' + esc(b.msg) + '</span>' +
        (b.btn ? '<button data-bar-go="' + esc(k) + '">' + esc(b.btn) + '</button>' : '') + '</div>';
    }).join('');
    keys.forEach(function (k) {
      var go = permBar.querySelector('[data-bar-go="' + k + '"]');
      if (go && BARS[k].onClick) go.onclick = BARS[k].onClick;
    });
  }
  function showBar(key, msg, btnText, onClick) {
    BARS[key] = { msg: msg, btn: btnText, onClick: onClick };
    renderBars();
  }
  function hideBar(key) { delete BARS[key]; renderBars(); }
  function showPermBar(msg) {
    showBar('perm', msg, '권한 설정', function () {
      this.textContent = '설정 여는 중…';
      fetch('/api/perm/request', { method: 'POST' }).catch(function () {});
    });
  }
  // Termux 가 없으면 설치 안내 배너(앱이 APK 를 내려받아 설치 화면까지 연결)
  function checkTermux() {
    fetch('/api/termux').then(function (r) { return r.json(); }).then(function (j) {
      if (!j || j.ok !== true) return;
      if (j.installed && j.permitted) { hideBar('termux'); hideBar('termux2'); return; }
      if (!j.installed) {
        showBar('termux', '터미널·파이썬·git 도구를 쓰려면 Termux 설치가 필요합니다. (내 기기: '
          + (j.abi || '') + ')', 'Termux 설치', function () {
          this.textContent = '여는 중…';
          fetch('/api/termux/install', { method: 'POST' }).catch(function () {});
        });
        return;
      }
      // 설치됨 + 명령 권한 없음 → 권한 허용 안내
      showBar('termux2', 'Termux 는 설치되어 있지만 이 앱에 명령 실행 권한이 없습니다.',
        '권한 설정', function () {
          this.textContent = '요청 중…';
          fetch('/api/termux/permission', { method: 'POST' }).catch(function () {});
          setTimeout(checkTermux, 2500);
        });
    }).catch(function () {});
  }
  function checkPerm() {
    fetch('/api/perm').then(function (r) { return r.json(); }).then(function (j) {
      if (!j || j.ok !== true) return;
      if (j.public) {
        if (permBar) permBar.style.display = 'none';
        return;
      }
      var where = j.root ? String(j.root) : '';
      showPermBar('파일 저장 권한이 없어 결과물을 앱 전용 폴더에 저장합니다'
        + (where ? ' (' + where + ')' : '')
        + '. 폰의 project 폴더에 저장하려면 권한을 켜 주세요.');
    }).catch(function () {});
  }
  checkPerm();
  setTimeout(checkPerm, 4000);
  checkTermux();
  setTimeout(checkTermux, 6000);
  setInterval(checkTermux, 60000);

  if (localStorage.getItem(OPEN_KEY) === '0') dock.classList.add('pa-closed');

  foldBtn.onclick = function () {
    var closed = dock.classList.toggle('pa-closed');
    localStorage.setItem(OPEN_KEY, closed ? '0' : '1');
  foldBtn.textContent = closed ? '펼치기' : '접기';
    applyReserve();
  };
  if (dock.classList.contains('pa-closed')) foldBtn.textContent = '펼치기';

  function renderLog(messages) {
    if (!messages || !messages.length) {
      log.innerHTML = '<div class="pa-hint" style="padding:0">아직 대화가 없습니다. 아래에 메시지를 입력해 보세요.</div>';
      return;
    }
    log.innerHTML = messages.map(function (m) {
      var mine = m.role === 'user';
      var cls = m.role === 'error' ? 'pa-err' : (mine ? 'pa-me' : 'pa-them');
      var name = m.role === 'assistant' ? agentName() : (m.role === 'error' ? '오류' : '나');
      return '<div class="pa-msg ' + cls + '"><div class="pa-who">' + esc(name) + '</div>' + esc(m.text) + '</div>';
    }).join('');
    log.scrollTop = log.scrollHeight;
  }

  function agentName() {
    for (var i = 0; i < agents.length; i++) if (agents[i].id === current) return agents[i].name;
    return '직원';
  }

  function loadHistory() {
    return api('/api/agents/' + current + '/chat').then(function (r) {
      renderLog(r && r.messages ? r.messages : []);
    });
  }

  function loadAgents() {
    return api('/api/agents').then(function (r) {
      agents = (r && r.agents) || [];
      if (!agents.length) {
        who.innerHTML = '<option>직원 없음</option>';
        hint.textContent = '직원이 없습니다. ⚙ AI·직원 → 직원 탭에서 추가하세요.';
        return;
      }
      if (!agents.some(function (a) { return a.id === current; })) current = agents[0].id;
      who.innerHTML = agents.map(function (a) {
        return '<option value="' + a.id + '"' + (a.id === current ? ' selected' : '') + '>' +
          esc(a.name) + (a.role ? ' · ' + esc(a.role) : '') + '</option>';
      }).join('');
    });
  }

  // ── 업무 결과물(project 폴더) 보기 ────────────────────────
  function closeFiles() {
    var el = document.getElementById('pa-files');
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }

  function showFile(rel, name) {
    api('/api/project/file?path=' + encodeURIComponent(rel)).then(function (r) {
      var body = document.getElementById('pa-files-body');
      if (!body) return;
      if (!r || !r.ok) { body.innerHTML = '<div style="color:#ff8f8f">' + esc((r && r.error) || '읽지 못했습니다') + '</div>'; return; }
      body.innerHTML = '<div style="font-weight:700;margin-bottom:6px">' + esc(name) + '</div>' +
        '<pre style="white-space:pre-wrap;word-break:break-all;background:#0f0f18;border:2px solid #2c2c44;' +
        'padding:8px;max-height:44vh;overflow:auto;font:12px/1.5 ui-monospace,Menlo,Consolas,monospace">' +
        esc(r.content || '') + '</pre>';
    });
  }

  function openFiles() {
    if (document.getElementById('pa-files')) return;
    var wrap = document.createElement('div');
    wrap.id = 'pa-files';
    wrap.style.cssText = 'position:fixed;inset:0;z-index:10004;background:rgba(6,6,12,.74);' +
      'display:flex;align-items:center;justify-content:center;padding:14px';
    wrap.innerHTML =
      '<div style="width:100%;max-width:380px;background:#161622;border:3px solid #3a3a56;color:#e6e6f0;' +
      'padding:12px;font:13px/1.5 system-ui,\'Apple SD Gothic Neo\',\'Malgun Gothic\',sans-serif">' +
      '<div style="display:flex;align-items:center;margin-bottom:8px">' +
      '<div style="font-weight:700;font-size:14px">📁 업무 결과물</div>' +
      '<button id="pa-files-close" style="margin-left:auto;padding:5px 10px;background:#22222f;color:#c9c9d8;' +
      'border:2px solid #3a3a56;cursor:pointer">닫기</button></div>' +
      '<div id="pa-files-root" style="font-size:11px;opacity:.7;margin-bottom:6px"></div>' +
      '<div id="pa-files-list" style="max-height:30vh;overflow:auto;margin-bottom:8px">불러오는 중…</div>' +
      '<div id="pa-files-body" style="color:#9a9ab0">파일을 선택하면 내용이 여기 보입니다.</div></div>';
    document.body.appendChild(wrap);
    document.getElementById('pa-files-close').onclick = closeFiles;
    wrap.addEventListener('click', function (e) { if (e.target === wrap) closeFiles(); });

    api('/api/project').then(function (r) {
      var list = document.getElementById('pa-files-list');
      var rootEl = document.getElementById('pa-files-root');
      if (rootEl && r && r.root) rootEl.textContent = '저장 위치 · ' + r.root;
      if (!list) return;
      var dirs = (r && r.dirs) || [];
      if (!dirs.length) {
        list.innerHTML = '<div style="color:#9a9ab0">아직 결과물이 없습니다. 업무가 끝나면 project 폴더에 저장됩니다.</div>';
        return;
      }
      list.innerHTML = dirs.map(function (d) {
        return '<div style="margin-bottom:8px"><div style="color:#8fd0ff;font-weight:700">' + esc(d.name) + '</div>' +
          (d.files || []).map(function (f) {
            var rel = d.name + '/' + f.name;
            return '<div><a href="#" data-file="' + esc(rel) + '" data-name="' + esc(f.name) + '"' +
              ' style="color:#e6e6f0;text-decoration:underline">' + esc(f.name) + '</a>' +
              ' <span style="color:#6f6f88">' + Math.max(1, Math.round(f.size / 1024)) + 'KB</span></div>';
          }).join('') + '</div>';
      }).join('');
      Array.prototype.forEach.call(list.querySelectorAll('a[data-file]'), function (a) {
        a.onclick = function (e) {
          e.preventDefault();
          showFile(a.getAttribute('data-file'), a.getAttribute('data-name'));
        };
      });
    });
  }

  // ── 원본 UI 의 + 카드 = 직원 추가(사용자가 직접 설정) ──────
  // 자동으로 이름·역할을 정하지 않는다. 누르면 입력 창을 띄우고
  // 이름·역할·개인 지시를 사용자가 채워야 직원이 만들어진다.
  var HIRE_ROLES = ['팀장', '백엔드', '프론트엔드', '디자인', 'QA', '데이터', '기획', '마케팅'];
  var FIELD_CSS = 'width:100%;margin-top:4px;padding:7px 8px;background:#0f0f18;color:#e6e6f0;' +
    'border:2px solid #3a3a56;border-radius:0;font:13px system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;box-sizing:border-box';

  function banner(text) {
    var el = document.getElementById('pa-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'pa-toast';
      el.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);bottom:calc(26vh + 14px);' +
        'z-index:10005;background:#1c1c2b;color:#e6e6f0;border:2px solid #3a3a56;padding:8px 12px;' +
        'border-radius:6px;font:13px system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;' +
        'box-shadow:0 6px 18px rgba(0,0,0,.5);max-width:86vw;text-align:center;display:none';
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.style.display = 'block';
    clearTimeout(el._t);
    el._t = setTimeout(function () { el.style.display = 'none'; }, 3000);
  }

  function closeHire() {
    var el = document.getElementById('pa-hire');
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }

  function openHireDialog() {
    if (document.getElementById('pa-hire')) return;
    var wrap = document.createElement('div');
    wrap.id = 'pa-hire';
    wrap.style.cssText = 'position:fixed;inset:0;z-index:10004;background:rgba(6,6,12,.74);' +
      'display:flex;align-items:center;justify-content:center;padding:16px;overflow:auto';
    var opts = HIRE_ROLES.map(function (r) {
      return '<option value="' + r + '">' + r + '</option>';
    }).join('');
    wrap.innerHTML =
      '<div style="width:100%;max-width:340px;background:#161622;border:3px solid #3a3a56;' +
      'box-shadow:0 12px 34px rgba(0,0,0,.65);color:#e6e6f0;padding:14px;' +
      'font:13px/1.5 system-ui,\'Apple SD Gothic Neo\',\'Malgun Gothic\',sans-serif">' +
      '<div style="font-weight:700;font-size:14px;margin-bottom:10px">직원 추가</div>' +
      '<label style="display:block;margin-bottom:9px">이름<input id="pa-hire-name" maxlength="12" ' +
      'placeholder="예: 수아" style="' + FIELD_CSS + '"></label>' +
      '<label style="display:block;margin-bottom:9px">역할<select id="pa-hire-role" style="' + FIELD_CSS + '">' +
      opts + '<option value="__custom">직접 입력</option></select></label>' +
      '<label id="pa-hire-role2-wrap" style="display:none;margin-bottom:9px">역할 직접 입력' +
      '<input id="pa-hire-role2" maxlength="16" placeholder="예: 보안" style="' + FIELD_CSS + '"></label>' +
      '<label style="display:block;margin-bottom:10px">개인 지시 (선택)<textarea id="pa-hire-prompt" rows="3" ' +
      'placeholder="이 직원에게만 적용할 지시" style="' + FIELD_CSS + ';resize:vertical"></textarea></label>' +
      '<div id="pa-hire-err" style="color:#ff8f8f;min-height:16px;margin-bottom:8px"></div>' +
      '<div style="display:flex;gap:8px;justify-content:flex-end">' +
      '<button id="pa-hire-cancel" style="padding:7px 12px;background:#22222f;color:#c9c9d8;' +
      'border:2px solid #3a3a56;cursor:pointer">취소</button>' +
      '<button id="pa-hire-ok" style="padding:7px 14px;background:#3b6ea8;color:#fff;' +
      'border:2px solid #3b6ea8;cursor:pointer;font-weight:700">추가</button></div></div>';
    document.body.appendChild(wrap);

    var nameEl = document.getElementById('pa-hire-name');
    var roleEl = document.getElementById('pa-hire-role');
    var role2El = document.getElementById('pa-hire-role2');
    var role2Wrap = document.getElementById('pa-hire-role2-wrap');
    var promptEl = document.getElementById('pa-hire-prompt');
    var errEl = document.getElementById('pa-hire-err');

    roleEl.onchange = function () {
      role2Wrap.style.display = roleEl.value === '__custom' ? 'block' : 'none';
      if (roleEl.value === '__custom') role2El.focus();
    };
    document.getElementById('pa-hire-cancel').onclick = closeHire;
    wrap.addEventListener('click', function (e) { if (e.target === wrap) closeHire(); });
    setTimeout(function () { nameEl.focus(); }, 60);

    document.getElementById('pa-hire-ok').onclick = function () {
      var name = (nameEl.value || '').trim();
      var role = roleEl.value === '__custom' ? (role2El.value || '').trim() : roleEl.value;
      var note = (promptEl.value || '').trim();
      if (!name) { errEl.textContent = '이름을 입력하세요.'; nameEl.focus(); return; }
      if (!role) { errEl.textContent = '역할을 입력하세요.'; role2El.focus(); return; }
      errEl.textContent = '';
      var okBtn = this;
      okBtn.disabled = true;
      okBtn.textContent = '추가 중…';
      api('/api/agents', { method: 'POST', body: JSON.stringify({ name: name, role: role }) })
        .then(function (r) {
          if (!r || !r.ok) {
            errEl.textContent = '추가하지 못했습니다: ' + ((r && r.error) || '알 수 없는 오류');
            okBtn.disabled = false;
            okBtn.textContent = '추가';
            return;
          }
          var done = function () {
            closeHire();
            banner(r.name + ' · ' + r.role + ' 님이 합류했습니다');
            setTimeout(function () { location.reload(); }, 900);
          };
          if (note) {
            api('/api/prompts', { method: 'POST', body: JSON.stringify({ agent_id: r.id, text: note }) })
              .then(done, done);
          } else done();
        });
    };
  }

  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var b = t.closest('button');
    if (!b) return;
    if (b.getAttribute('aria-label') === '직원 목록') return;  // 옆 화살표는 그대로
    var title = b.getAttribute('title') || '';
    if (title.indexOf('직원 시작') < 0) return;
    e.preventDefault();
    e.stopPropagation();
    openHireDialog();
  }, true);

  who.onchange = function () {
    current = Number(who.value) || 1;
    localStorage.setItem(STORE_KEY, String(current));
    loadHistory();
  };

  var busy = false;
  function send() {
    var value = (text.value || '').trim();
    if (!value || busy) return;
    busy = true;
    sendBtn.disabled = true;
    sendBtn.textContent = '…';
    var me = { role: 'user', text: value };
    var box = document.createElement('div');
    box.className = 'pa-msg pa-me';
    box.innerHTML = '<div class="pa-who">나</div>' + esc(value);
    if (log.querySelector('.pa-hint')) log.innerHTML = '';
    log.appendChild(box);
    var wait = document.createElement('div');
    wait.className = 'pa-msg pa-them';
    wait.innerHTML = '<div class="pa-who">' + esc(agentName()) + '</div>생각 중…';
    log.appendChild(wait);
    log.scrollTop = log.scrollHeight;
    text.value = '';
    // 화면이 직접 기다리지 않는다: 작업을 큐에 넣고(앱이 나가도 계속), 결과만 받아 온다.
    // 앱을 나갔다 와도 큐에 남은 작업이 이어지고, 돌아오면 결과가 표시된다.
    api('/api/chat/enqueue', { method: 'POST', body: JSON.stringify({ agent: current, text: value }) })
      .then(function (r) {
        if (!r || !r.ok) {
          wait.className = 'pa-msg pa-err';
          wait.innerHTML = '<div class="pa-who">오류</div>' + esc((r && (r.error || r.message)) || '요청을 접수하지 못했습니다');
          return null;
        }
        wait.setAttribute('data-job', r.id);   // 복귀 시 같은 작업을 두 번 붙이지 않게 표시
        wait.innerHTML = '<div class="pa-who">' + esc(agentName()) + '</div>생각 중… <span class="pa-note">앱을 나가도 계속 진행됩니다</span>';
        return pollJob(r.id, wait, value);
      })
      .then(function () {
        busy = false;
        sendBtn.disabled = false;
        sendBtn.textContent = '보내기';
        text.focus();
      });
  }

  /** 큐에 들어간 작업이 끝날 때까지 상태를 확인한다(탭이 백그라운드면 잠시 느려질 뿐 유지). */
  function pollJob(id, node, text) {
    var tries = 0;
    return new Promise(function (resolve) {
      function tick() {
        tries++;
        api('/api/chat/job?id=' + encodeURIComponent(id)).then(function (r) {
          var j = r && r.job;
          if (!j) { node.className = 'pa-msg pa-err'; node.innerHTML = '<div class="pa-who">오류</div>작업을 찾지 못했습니다'; return resolve(); }
          if (j.state === 'done') {
            node.innerHTML = '<div class="pa-who">' + esc(agentName()) + '</div>' + esc(j.reply || '(빈 응답)');
            log.scrollTop = log.scrollHeight;
            return resolve();
          }
          if (j.state === 'error') {
            node.className = 'pa-msg pa-err';
            node.innerHTML = '<div class="pa-who">오류</div>' + esc(j.error || '실패했습니다');
            log.scrollTop = log.scrollHeight;
            return resolve();
          }
          // queued / running → 계속 확인(최대 약 10분)
          if (tries > 400) {
            node.className = 'pa-msg pa-err';
            node.innerHTML = '<div class="pa-who">안내</div>아직 진행 중입니다. 잠시 뒤 [기록]을 다시 열면 결과가 보입니다.';
            return resolve();
          }
          setTimeout(tick, 1500);
        }).catch(function () {
          // 일시적인 연결 실패는 계속 시도(앱이 백그라운드면 응답이 늦을 수 있다)
          if (tries > 400) { resolve(); return; }
          setTimeout(tick, 2500);
        });
      }
      tick();
    });
  }

  // 앱을 나갔다 돌아왔을 때: 큐에 남아 있는 내 작업을 말풍선으로 다시 붙여 준다
  function resumePending() {
    api('/api/chat/jobs').then(function (r) {
      var jobs = (r && r.jobs) || [];
      jobs.forEach(function (j) {
        if (String(j.agent) !== String(current)) return;
        if (j.state !== 'queued' && j.state !== 'running') return;
        if (log.querySelector('[data-job="' + j.id + '"]')) return;
        var node = document.createElement('div');
        node.className = 'pa-msg pa-them';
        node.setAttribute('data-job', j.id);
        node.innerHTML = '<div class="pa-who">' + esc(agentName()) + '</div>생각 중… <span class="pa-note">앱을 나가도 계속 진행됩니다</span>';
        log.appendChild(node);
        log.scrollTop = log.scrollHeight;
        pollJob(j.id, node, j.text || '');
      });
    }).catch(function () { });
  }
  setTimeout(resumePending, 1200);
  setInterval(resumePending, 20000);

  sendBtn.onclick = send;
  text.onkeydown = function (e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  };

  dock.querySelector('#pa-chat-new').onclick = function () {
    if (!confirm(agentName() + ' 직원과의 대화 기록을 지울까요?')) return;
    api('/api/agents/' + current + '/chat', { method: 'DELETE' }).then(function () {
      renderLog([]);
    });
  };

  // 패널이 열리면 막대를 접어 겹침을 없앤다
  window.addEventListener('pa-panel-open', function (e) {
    // 패널이 열리면 막대는 '접기'만 한다 — 머리글의 버튼은 계속 보이도록
    if (e && e.detail && e.detail.open) {
      dock.classList.add('pa-closed');
      foldBtn.textContent = '펼치기';
    }
  });

  // 패널의 [대화] 버튼이 특정 직원을 지정해 부른다
  window.addEventListener('pa-chat-focus', function (e) {
    var id = Number(e && e.detail && e.detail.id);
    if (!id) return;
    current = id;
    localStorage.setItem(STORE_KEY, String(current));
    dock.style.display = '';
    dock.classList.remove('pa-closed');
    foldBtn.textContent = '접기';
    who.value = String(id);
    loadHistory();
    text.focus();
  });

  // 패널에서 초기화했을 때 현재 보고 있는 직원이면 화면도 비운다
  window.addEventListener('pa-chat-cleared', function (e) {
    if (Number(e && e.detail && e.detail.id) === current) renderLog([]);
  });

  // 원본 UI 의 하단 서랍(메뉴·설정·음악)이 열리면 우리 막대가 그 위를 덮는다.
  // 서랍이 보이는 동안은 막대를 완전히 숨겨서 '설정' 버튼이 눌리게 한다.
  // 원본 UI 의 메뉴 서랍은 '메뉴 닫기' 버튼을 화면 안에 그린다(닫혀 있을 때는 x<0 으로 밀어 둔다).
  // 이 신호만 쓰면 하단 툴바의 '설정' 과 헷갈리지 않는다.
  // 캐릭터 편집기·설정 같은 전체 화면 레이어(.chv-root 등)가 떠 있으면 그 화면의 하단 버튼을
  // 막대가 덮으므로 숨긴다. 화면의 절반 이상을 덮는 fixed/absolute 레이어만 인정한다.
  // 확인 줄(삭제/취소)이나 업로드 진행 줄이 화면 아래에 떠 있으면 막대가 그 버튼을 덮으므로 숨긴다.
  function confirmRowOpen() {
    var marks = ['[data-testid="external-asset-remove-confirm"]'];
    for (var m = 0; m < marks.length; m++) {
      var els = document.querySelectorAll(marks[m]);
      for (var i = 0; i < els.length; i++) {
        var el = els[i];
        if (dock.contains(el)) continue;
        var cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        var r = el.getBoundingClientRect();
        if (r.height > 0 && r.width > 0) return true;
      }
    }
    // 같은 줄에 삭제와 취소가 나란히 있는 경우(다른 이름의 확인 UI)
    var btns = document.querySelectorAll('button,[role=button]');
    for (var b = 0; b < btns.length; b++) {
      var t = (btns[b].innerText || '').trim();
      if (t !== '삭제' && t !== '제거 확인') continue;
      if (dock.contains(btns[b])) continue;
      var rr = btns[b].getBoundingClientRect();
      if (rr.width === 0 || rr.height === 0) continue;
      var box = btns[b].parentElement;
      if (box && /취소/.test(box.innerText || '')) return true;
    }
    return false;
  }

  function fullscreenLayerOpen() {
    if (confirmRowOpen()) return true;
    var vw = window.innerWidth || 400;
    var vh = window.innerHeight || 800;
    var roots = document.querySelectorAll('.chv-root, [role=dialog], [aria-modal=true]');
    for (var i = 0; i < roots.length; i++) {
      var el = roots[i];
      if (dock.contains(el)) continue;
      var cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      var r = el.getBoundingClientRect();
      if (r.width >= vw * 0.8 && r.height >= vh * 0.5) return true;
    }
    return false;
  }

  // 원본 앱은 설정·메뉴 화면에서도 오피스 캔버스를 그대로 둔 채 위에 화면을 얹는다.
  // 그래서 크기·z-index 같은 기하학만으로는 알아채지 못하고, 설정 화면에만 있는 탭 글자로 판별한다.
  function settingsScreenOpen() {
    // 원본 앱은 설정 화면을 닫아도 DOM 을 남겨 둔다(왼쪽으로 밀어 숨김).
    // 그래서 '글자가 있는지'가 아니라 '화면 안에 보이는지'로 판단해야 한다.
    var vw = window.innerWidth || 400, vh = window.innerHeight || 800;
    var els = document.querySelectorAll('div,section,main,aside');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (dock.contains(el)) continue;
      var cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      if (parseFloat(cs.opacity || '1') < 0.15) continue;
      var r = el.getBoundingClientRect();
      if (r.width < vw * 0.5 || r.height < vh * 0.5) continue;
      if (r.left < -5 || r.right > vw + 5 || r.top < -5) continue;      // 화면 안에 있어야 한다
      if (r.width * r.height < vw * vh * 0.5) continue;
      var txt = el.innerText || '';
      if (txt.indexOf('일반') >= 0 && (txt.indexOf('소리') >= 0 || txt.indexOf('사운드') >= 0)) return true;
    }
    return false;
  }

  function drawerOpen() {
    if (settingsScreenOpen()) return true;
    if (fullscreenLayerOpen()) return true;
    var vw = window.innerWidth || 400;
    var btns = document.querySelectorAll('button,[role=button]');
    for (var i = 0; i < btns.length; i++) {
      var b = btns[i];
      var t = (b.innerText || '') + ' ' + (b.getAttribute('aria-label') || '');
      if (t.indexOf('메뉴 닫기') < 0) continue;
      var r = b.getBoundingClientRect();
      if (r.width > 5 && r.height > 5 && r.left >= 0 && r.right <= vw + 1 && r.top >= 0) return true;
    }
    return false;
  }

  // 막대가 화면 아래를 덮지 않도록, 앱 화면(#root)에 막대 높이만큼 여백을 준다.
  // 이렇게 하면 원본 UI 의 하단 툴바(설정 등)가 막대 위로 올라와 그대로 눌린다.
  var reserved = -1;
  function applyReserve() {
    var root = document.getElementById('root');
    if (!root) return;
    var visible = dock.style.display !== 'none';
    var h = visible ? Math.round(dock.getBoundingClientRect().height) : 0;
    if (h === reserved) return;
    reserved = h;
    root.style.boxSizing = 'border-box';
    root.style.paddingBottom = h ? h + 'px' : '';
  }

  var drawerWasOpen = false;
  function syncDrawer() {
    var open = drawerOpen();
    if (open === drawerWasOpen) return;
    drawerWasOpen = open;
    dock.style.display = open ? 'none' : '';
    applyReserve();
  }
  try {
    setInterval(syncDrawer, 700);
    new MutationObserver(function () { syncDrawer(); })
      .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style'] });
  } catch (e) { /* 무시 */ }
  setInterval(syncDrawer, 600);
  setInterval(applyReserve, 800);
  window.addEventListener('resize', applyReserve);
  syncDrawer();

  loadAgents().then(loadHistory);

  // 30초마다 직원 목록만 조용히 갱신(추가·삭제 반영)
  setInterval(function () { loadAgents(); }, 30000);
})();

  // 외부 에셋을 가져오면 서버에는 저장되지만, 원본 UI 목록은 처음 받은 스냅샷만 보여 준다.
  // "Imported <이름>." 이 뜨는 순간 한 번 새로 고쳐 목록에 실제로 보이게 한다.
  function watchImportOnce() {
    var done = false;
    var check = function () {
      if (done) return;
      var t = document.body ? document.body.innerText : '';
      if (/Imported\s+\S|가져왔습니다/.test(t)) {
        done = true;
        try { sessionStorage.setItem('pa.assets.reloaded', String(Date.now())); } catch (e) {}
        setTimeout(function () { location.reload(); }, 900);
      }
    };
    try {
      new MutationObserver(check).observe(document.body, { childList: true, subtree: true, characterData: true });
    } catch (e) {}
    setInterval(check, 1500);
  }
  watchImportOnce();
