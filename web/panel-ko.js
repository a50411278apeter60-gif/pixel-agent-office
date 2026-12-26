/* AI·직원 패널 — 원본 UI 위에 얹는 한국어 제어판.
   직원 추가/삭제, OpenAI 호환 모델(base_url·키·모델명) 설정, 서비스 연동을 담당한다. */
(function () {
  if (window.__paPanel) return;
  window.__paPanel = true;

  const API = location.origin;
  const css = `
  #pa-fab{position:fixed;right:12px;top:10px;z-index:99999;font:11px/1 "FS Pixel Sans",ui-monospace,monospace;
    background:rgba(27,27,42,.94);color:#e6e6f0;border:2px solid #4a4a68;padding:7px 9px;cursor:pointer;
    box-shadow:0 2px 0 #000;letter-spacing:.3px;border-radius:3px;opacity:.92}
  #pa-fab:hover{opacity:1;background:#2a2a40;color:#fff}
  /* 하단 채팅 막대 머리글 안에 들어간 모습(겹침 없음) */
  #pa-fab.in-dock{position:static;right:auto;top:auto;box-shadow:none;opacity:1;
    background:#3b5bdb;border-color:#5c7cfa;border-radius:3px;padding:6px 10px;margin-left:6px}
  #pa-fab.in-dock:hover{background:#4c6ef5}
  #pa-fab:hover{background:#2a2a40;color:#fff}
  #pa-panel{position:fixed;right:12px;top:48px;width:390px;max-width:calc(100vw - 24px);max-height:74vh;overflow:auto;z-index:100000;
    background:#14141f;color:#e6e6f0;border:2px solid #4a4a68;box-shadow:0 4px 0 #000;
    font:12px/1.5 "FS Pixel Sans",ui-monospace,monospace;display:none}
  #pa-panel.open{display:block}
  #pa-panel h3{margin:0;padding:9px 12px;background:#23233a;font-size:12px;letter-spacing:.5px;
    display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #4a4a68}
  #pa-panel .tabs{display:flex;border-bottom:2px solid #4a4a68}
  #pa-panel .tab{flex:1;padding:8px 6px;text-align:center;cursor:pointer;background:#1a1a2b;color:#9a9ab5}
  #pa-panel .tab.on{background:#2f2f4d;color:#fff}
  #pa-panel .body{padding:12px}
  #pa-panel .row{display:flex;gap:6px;margin-bottom:8px;align-items:center}
  #pa-panel label{display:block;color:#9a9ab5;margin:8px 0 3px;font-size:11px}
  #pa-panel input,#pa-panel select{flex:1;min-width:0;background:#0e0e17;color:#e6e6f0;border:2px solid #3c3c58;
    padding:6px;font:12px/1 "FS Pixel Sans",ui-monospace,monospace}
  #pa-panel button{background:#2f2f4d;color:#fff;border:2px solid #4a4a68;padding:6px 10px;cursor:pointer;
    font:12px/1 "FS Pixel Sans",ui-monospace,monospace;box-shadow:0 2px 0 #000}
  #pa-panel button:hover{background:#3d3d63}
  #pa-panel button.primary{background:#2b6cb0;border-color:#4a90d9}
  #pa-panel button.danger{background:#5a2430;border-color:#8a3a4a}
  #pa-panel .agent{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;
    border:2px solid #2c2c44;margin-bottom:6px;background:#191926}
  #pa-panel .agent small{color:#8f8fae;display:block}
  #pa-panel .note{color:#8f8fae;font-size:11px;line-height:1.5;margin:6px 0}
  #pa-panel .ok{color:#6fd08c}.err{color:#ff8080}
  #pa-panel .pill{display:inline-block;padding:1px 6px;border:1px solid #4a4a68;color:#9a9ab5;font-size:10px}
  #pa-panel .svc{display:flex;justify-content:space-between;gap:8px;align-items:center;padding:6px 0;
    border-bottom:1px dashed #2c2c44}
  #pa-out{white-space:pre-wrap;background:#0e0e17;border:2px solid #2c2c44;padding:8px;margin-top:8px;
    max-height:130px;overflow:auto;font-size:11px}
  `;
  const style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);

  const fab = document.createElement('button');
  fab.id = 'pa-fab';
  fab.textContent = '⚙ AI·직원';
  document.body.appendChild(fab);

  // 하단 채팅 막대 머리글에 버튼을 넣는다(없으면 잠시 뒤 재시도, 그래도 없으면 떠 있는 버튼 유지)
  function mountFab() {
    const head = document.querySelector('#pa-dock .pa-head');
    if (!head) return false;
    const fold = head.querySelector('#pa-chat-fold');
    fab.classList.add('in-dock');
    if (fold) head.insertBefore(fab, fold); else head.appendChild(fab);
    return true;
  }
  let tries = 0;
  (function place() {
    if (mountFab() || tries++ > 40) return;
    setTimeout(place, 250);
  })();

  const panel = document.createElement('div');
  panel.id = 'pa-panel';
  panel.innerHTML = `
    <h3><span>AI · 직원 관리</span><span style="cursor:pointer" id="pa-close">✕</span></h3>
    <div class="tabs">
      <div class="tab on" data-tab="staff">직원</div>
      <div class="tab" data-tab="ai">AI 모델</div>
      <div class="tab" data-tab="svc">서비스 연동</div>
      <div class="tab" data-tab="prompt">프롬프트</div>
      <div class="tab" data-tab="tools">도구</div>
      <div class="tab" data-tab="layout">레이아웃</div>
    </div>
    <div class="body" id="pa-body"></div>`;
  document.body.appendChild(panel);

  const body = panel.querySelector('#pa-body');
  const out = (html) => { const d = document.createElement('div'); d.innerHTML = html; return d; };
  let state = { agents: [], settings: null, presets: {} };

  async function api(path, opt) {
    const r = await fetch(API + path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opt || {}));
    try { return await r.json(); } catch (e) { return { ok: false, error: 'HTTP ' + r.status }; }
  }

  async function refresh() {
    const [a, s] = await Promise.all([api('/api/agents'), api('/api/ai/settings')]);
    if (a.agents) state.agents = a.agents;
    if (s.settings) { state.settings = s.settings; state.presets = s.presets || {}; }
    render();
  }

  function renderStaff() {
    const rows = state.agents.map((a) => `
      <div class="agent">
        <div><b>${a.name}</b> <span class="pill">${a.role || '직원'}</span>
          <small>${a.status === 'working' ? '작업 중' : a.status === 'waiting' ? '대기 중' : '대기'} · 좌석 ${a.seatId || '없음'}</small></div>
        <div style="display:flex;gap:4px">
          <button data-chat="${a.id}">대화</button>
          <button data-reset="${a.id}" title="이 직원과의 대화 기록 지우기">초기화</button>
          <button class="danger" data-del="${a.id}">내보내기</button>
        </div>
      </div>`).join('') || '<div class="note">직원이 없습니다. 아래에서 추가하세요.</div>';
    body.innerHTML = `
      <div class="note">현재 <b>${state.agents.length}명</b> 근무 중입니다.</div>
      ${rows}
      <label>이름 (비우면 자동)</label>
      <div class="row"><input id="pa-name" placeholder="예: 김하늘">
        <input id="pa-role" placeholder="역할 (예: 개발)" style="max-width:120px"></div>
      <div class="row"><button class="primary" id="pa-add">+ 직원 추가</button>
        <button id="pa-refresh">새로고침</button></div>
      <div class="note">원본 UI 의 <b>+</b> 버튼도 이제 동작합니다(서버가 launchAgent 를 처리).</div>`;
    body.querySelector('#pa-add').onclick = async () => {
      const name = body.querySelector('#pa-name').value.trim();
      const role = body.querySelector('#pa-role').value.trim();
      const r = await api('/api/agents', { method: 'POST', body: JSON.stringify({ name, role }) });
      if (r.ok) { await refresh(); } else { alert('추가 실패: ' + (r.error || '')); }
    };
    body.querySelector('#pa-refresh').onclick = refresh;
    body.querySelectorAll('[data-chat]').forEach((b) => {
      b.onclick = () => {
        const id = Number(b.dataset.chat);
        panel.classList.remove('open');
        window.dispatchEvent(new CustomEvent('pa-panel-open', { detail: { open: false } }));
        window.dispatchEvent(new CustomEvent('pa-chat-focus', { detail: { id } }));
      };
    });
    body.querySelectorAll('[data-reset]').forEach((b) => {
      b.onclick = async () => {
        const id = Number(b.dataset.reset);
        const nm = (state.agents.find((a) => a.id === id) || {}).name || ('직원 ' + id);
        if (!confirm(nm + ' 직원과의 대화 기록을 모두 지울까요?')) return;
        const r = await api('/api/agents/' + id + '/chat', { method: 'DELETE' });
        window.dispatchEvent(new CustomEvent('pa-chat-cleared', { detail: { id } }));
        b.textContent = r.ok ? '지움 ✓' : '실패';
        setTimeout(() => { b.textContent = '초기화'; }, 1400);
      };
    });
    body.querySelectorAll('[data-del]').forEach((b) => {
      b.onclick = async () => {
        await api('/api/agents', { method: 'DELETE', body: JSON.stringify({ id: Number(b.dataset.del) }) });
        await refresh();
      };
    });
  }

  async function openChat(id) {
    const data = await api('/api/agents/' + id + '/chat');
    const name = (state.agents.find((a) => a.id === id) || {}).name || ('직원 ' + id);
    const msgs = (data.messages || []).map((m) => `
      <div style="margin-bottom:6px"><span class="pill">${m.role === 'user' ? '나' : m.role === 'assistant' ? name : '오류'}</span>
      <div style="white-space:pre-wrap">${(m.text || '').replace(/</g, '&lt;')}</div></div>`).join('')
      || '<div class="note">대화 기록이 없습니다.</div>';
    body.innerHTML = `
      <div class="row"><button id="pa-back">← 목록</button><b>${name}</b>
        <button id="pa-reset-here" style="margin-left:auto">🗑 대화 초기화</button></div>
      <div id="pa-chat" style="max-height:34vh;overflow:auto;border:2px solid #2c2c44;padding:8px;background:#0e0e17">${msgs}</div>
      <div class="row" style="margin-top:8px"><input id="pa-msg" placeholder="메시지를 입력하세요">
        <button class="primary" id="pa-send">보내기</button></div>
      <div id="pa-out">모델 설정은 AI 모델 탭에서 하세요.</div>`;
    const box = body.querySelector('#pa-chat');
    box.scrollTop = box.scrollHeight;
    body.querySelector('#pa-back').onclick = render;
    body.querySelector('#pa-reset-here').onclick = async () => {
      if (!confirm(name + ' 직원과의 대화 기록을 모두 지울까요?')) return;
      await api('/api/agents/' + id + '/chat', { method: 'DELETE' });
      window.dispatchEvent(new CustomEvent('pa-chat-cleared', { detail: { id } }));
      openChat(id);
    };
    const send = async () => {
      const el = body.querySelector('#pa-msg');
      const text = el.value.trim();
      if (!text) return;
      el.value = '';
      const o = body.querySelector('#pa-out');
      o.textContent = '응답 대기 중…';
      const r = await api('/api/agents/' + id + '/chat', { method: 'POST', body: JSON.stringify({ text }) });
      if (r.ok) { openChat(id); }
      else { o.innerHTML = '<span class="err">실패: ' + (r.error || '') + '</span>'; }
    };
    body.querySelector('#pa-send').onclick = send;
    body.querySelector('#pa-msg').onkeydown = (e) => { if (e.key === 'Enter') send(); };
  }


  // ── 프롬프트 개인화: 원본 규칙 뒤에 내 설정을 붙인다 ──────────────
  async function renderPrompt() {
    const d = await api('/api/prompts');
    const agents = state.agents || [];
    const opts = agents.map((a) => `<option value="${a.id}">${a.name}${a.role ? ' · ' + a.role : ''}</option>`).join('');
    body.innerHTML = `
      <label>전체 공통 설정 (모든 직원에게 적용)</label>
      <textarea id="pa-prompt-global" rows="5" style="width:100%;background:#0e0e17;color:#e6e6f0;border:2px solid #2c2c44;padding:7px">${(d.global || '').replace(/</g, '&lt;')}</textarea>
      <div class="row" style="margin-top:6px"><button class="primary" id="pa-prompt-save-all">공통 저장</button>
        <span class="note">예: "항상 존댓말로, 보고는 3줄로"</span></div>
      <label>직원 선택</label>
      <select id="pa-prompt-who">${opts || '<option>직원 없음</option>'}</select>
      <label>이 직원에게만 적용할 설정</label>
      <textarea id="pa-prompt-agent" rows="5" style="width:100%;background:#0e0e17;color:#e6e6f0;border:2px solid #2c2c44;padding:7px"></textarea>
      <div class="row" style="margin-top:6px"><button class="primary" id="pa-prompt-save-one">직원 설정 저장</button>
        <button id="pa-prompt-clear">비우기</button></div>
      <div class="note" style="margin-top:8px">원본 규칙(도구 1개 이상 실행, 실제 출력만 보고 등)은 그대로 유지되고, 여기 적은 내용이 그 뒤에 추가됩니다.</div>
      <details style="margin-top:8px"><summary style="cursor:pointer;color:#9a9ab5">원본 기본 규칙 보기</summary>
        <pre style="white-space:pre-wrap;font-size:11px;color:#b9b9d0">${(d.base || '').replace(/</g, '&lt;')}</pre></details>
      <div id="pa-prompt-out" class="note"></div>`;
    const who = body.querySelector('#pa-prompt-who');
    const one = body.querySelector('#pa-prompt-agent');
    const fill = () => { one.value = (d.agents && d.agents[who.value]) || ''; };
    if (agents.length) { who.onchange = fill; fill(); }
    body.querySelector('#pa-prompt-save-all').onclick = async () => {
      const global = body.querySelector('#pa-prompt-global').value;
      const r = await api('/api/prompts', { method: 'POST', body: JSON.stringify({ global }) });
      body.querySelector('#pa-prompt-out').textContent = r.ok ? '공통 설정을 저장했습니다.' : ('실패: ' + (r.error || ''));
    };
    body.querySelector('#pa-prompt-save-one').onclick = async () => {
      const r = await api('/api/prompts', {
        method: 'POST',
        body: JSON.stringify({ agent_id: Number(who.value), text: one.value }),
      });
      body.querySelector('#pa-prompt-out').textContent = r.ok
        ? (one.value.trim() ? '직원 설정을 저장했습니다.' : '직원 설정을 비웠습니다.')
        : ('실패: ' + (r.error || ''));
    };
    body.querySelector('#pa-prompt-clear').onclick = () => { one.value = ''; };
  }

  // ── 도구: 실제로 실행되는 54종 목록 + 바로 실행 ──────────────────
  async function renderTools() {
    const d = await api('/api/tools');
    const list = d.tools || [];
    body.innerHTML = `
      <div class="row"><b>실제 실행 도구 ${d.count || list.length}개</b>
        <button id="pa-tools-refresh" style="margin-left:auto">새로고침</button></div>
      <div class="note">모두 실제 명령을 실행합니다(모의 응답 없음). 실패하면 실제 오류를 그대로 보여줍니다.</div>
      <label>도구 실행</label>
      <div class="row"><select id="pa-tool-pick" style="flex:1">${list.map((t) =>
        `<option value="${t.name}">${t.name} — ${t.desc}</option>`).join('')}</select></div>
      <div id="pa-tool-args"></div>
      <div class="row"><button class="primary" id="pa-tool-run">실행</button></div>
      <pre id="pa-tool-out" style="white-space:pre-wrap;max-height:26vh;overflow:auto;background:#0e0e17;border:2px solid #2c2c44;padding:8px;font-size:11px"></pre>
      <details style="margin-top:6px"><summary style="cursor:pointer;color:#9a9ab5">도구 목록 전체 보기</summary>
        <div style="max-height:24vh;overflow:auto;font-size:11px;color:#b9b9d0">${list.map((t) =>
          `<div>• <b>${t.name}</b> — ${t.desc}</div>`).join('')}</div></details>`;
    const pick = body.querySelector('#pa-tool-pick');
    const argsBox = body.querySelector('#pa-tool-args');
    const drawArgs = () => {
      const t = list.find((x) => x.name === pick.value);
      argsBox.innerHTML = (t && t.args || []).map((a) =>
        `<label>${a.name} — ${a.desc}</label><input data-arg="${a.name}" value="${String(a.default || '').replace(/"/g, '&quot;')}" style="width:100%">`).join('');
    };
    pick.onchange = drawArgs;
    drawArgs();
    body.querySelector('#pa-tools-refresh').onclick = renderTools;
    body.querySelector('#pa-tool-run').onclick = async () => {
      const args = {};
      argsBox.querySelectorAll('[data-arg]').forEach((i) => { args[i.dataset.arg] = i.value; });
      const out = body.querySelector('#pa-tool-out');
      out.textContent = '실행 중…';
      const r = await api('/api/tool/run', { method: 'POST', body: JSON.stringify({ name: pick.value, args }) });
      out.textContent = (r.cmd ? '$ ' + r.cmd + '\n' : '') + (r.output || r.error || '(출력 없음)');
    };
  }

  function renderAI() {
    const s = state.settings || {};
    const opts = Object.entries(state.presets)
      .map(([k, v]) => `<option value="${k}" ${s.provider === k ? 'selected' : ''}>${v.label}</option>`).join('');
    body.innerHTML = `
      <label>서비스</label>
      <div class="row"><select id="pa-prov">${opts}</select></div>
      <label>Base URL (OpenAI 호환)</label>
      <div class="row"><input id="pa-url" value="${s.base_url || ''}" placeholder="https://.../v1"></div>
      <label>API 키 ${s.api_key_set ? '(' + s.api_key_preview + ' 저장됨)' : '(없음)'}</label>
      <div class="row"><input id="pa-key" type="password" placeholder="sk-... (로컬 모델은 비워도 됨)"></div>
      <label>모델명</label>
      <div class="row"><input id="pa-model" value="${s.model || ''}" placeholder="예: gpt-4o-mini"></div>
      <div class="row"><button class="primary" id="pa-save">저장</button>
        <button id="pa-test">연결 테스트</button></div>
      <div id="pa-out">모델을 저장하고 연결 테스트를 눌러 실제 응답을 확인하세요.</div>
      <div class="note">키는 서버의 data/ai_settings.json 에만 저장되고 화면에는 가려서 표시됩니다.</div>`;
    const $ = (id) => body.querySelector(id);
    $('#pa-prov').onchange = () => {
      const p = state.presets[$('#pa-prov').value];
      if (p) { $('#pa-url').value = p.base_url || ''; $('#pa-model').value = p.model || ''; }
    };
    $('#pa-save').onclick = async () => {
      const r = await api('/api/ai/settings', { method: 'POST', body: JSON.stringify({
        provider: $('#pa-prov').value, base_url: $('#pa-url').value.trim(),
        model: $('#pa-model').value.trim(), api_key: $('#pa-key').value || undefined }) });
      state.settings = r.settings || state.settings;
      $('#pa-out').innerHTML = r.ok ? '<span class="ok">저장했습니다.</span>' : '<span class="err">저장 실패</span>';
    };
    $('#pa-test').onclick = async () => {
      $('#pa-out').textContent = '호출 중…';
      const r = await api('/api/ai/test', { method: 'POST', body: JSON.stringify({
        base_url: $('#pa-url').value.trim(), model: $('#pa-model').value.trim(),
        api_key: $('#pa-key').value || undefined }) });
      if (r.ok) {
        $('#pa-out').innerHTML = '<span class="ok">연결 성공</span> · ' + (r.model || '') + '\n응답: ' + (r.reply || '');
      } else {
        $('#pa-out').innerHTML = '<span class="err">실패 ' + (r.status || '') + '</span>\n' + (r.error || '') +
          (r.url ? '\nURL: ' + r.url : '');
      }
    };
  }

  function renderSvc() {
    const list = Object.entries(state.presets).map(([k, v]) => `
      <div class="svc"><div><b>${v.label}</b><br><span class="note">${v.base_url || '직접 입력'}${v.needs_key ? ' · 키 필요' : ' · 키 불필요'}</span></div>
        <button data-svc="${k}">적용</button></div>`).join('');
    body.innerHTML = `<div class="note">OpenAI 호환이면 무엇이든 붙습니다. 적용을 누르면 Base URL·모델이 채워집니다.</div>
      ${list}
      <div class="note">로컬 무료 모델(Ollama·LM Studio)은 서버가 돌아가는 기기에서 실행 중이어야 합니다.</div>`;
    body.querySelectorAll('[data-svc]').forEach((b) => {
      b.onclick = () => {
        const p = state.presets[b.dataset.svc];
        state.settings = Object.assign({}, state.settings, { provider: b.dataset.svc, base_url: p.base_url, model: p.model });
        document.querySelector('#pa-panel .tab[data-tab="ai"]').click();
      };
    });
  }


  // ── 레이아웃 선택·적용 ──
  async function renderLayout() {
    const body = panel.querySelector('.body');
    body.innerHTML = '<div id="pa-lay" style="color:#9a9ab5">레이아웃 목록을 불러오는 중…</div>';
    const o = body.querySelector('#pa-lay');
    let data = { layouts: [], current: '' };
    try {
      data = await (await fetch('/api/layouts')).json();
    } catch (e) {
      o.innerHTML = '<div style="color:#ff8080">목록을 불러오지 못했습니다: ' + e + '</div>';
      return;
    }
    const rows = (data.layouts || []).map(function (L) {
      const meta = L.builtin
        ? '기본 배치'
        : ((L.cols || '?') + '×' + (L.rows || '?') + ' · 가구 ' + (L.furniture == null ? '?' : L.furniture)
           + (L.areas && L.areas.length ? ' · ' + L.areas.join(' / ') : ''));
      return '<div class="row" style="justify-content:space-between;border-bottom:1px solid #2c2c44;padding-bottom:6px">' +
        '<div><div style="color:#eae7ff">' + L.name + '</div>' +
        '<div style="color:#8b8ba3;font-size:11px">' + meta + '</div></div>' +
        '<button data-apply="' + L.name + '" style="padding:5px 10px">적용</button></div>';
    }).join('');
    o.innerHTML =
      '<div style="margin-bottom:8px;color:#9a9ab5">지금 적용됨: <b id="pa-lay-cur" style="color:#ffe9a8">' +
      (data.current || '기본 사무실') + '</b></div>' + (rows || '<div>저장된 레이아웃이 없습니다.</div>') +
      '<div style="margin-top:10px;color:#8b8ba3;font-size:11px">테마 팩의 layout.json 을 외부 에셋으로 가져오면 여기에 쌓입니다.</div>';

    o.querySelectorAll('[data-apply]').forEach(function (b) {
      b.onclick = async function () {
        const name = b.getAttribute('data-apply');
        b.disabled = true; b.textContent = '적용 중…';
        try {
          const r = await fetch('/api/layouts/apply', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: name })
          });
          const j = await r.json();
          if (j.ok) {
            const cur = o.querySelector('#pa-lay-cur');
            if (cur) cur.textContent = j.applied;
            b.textContent = '적용됨';
            setTimeout(function () { b.disabled = false; b.textContent = '적용'; }, 1500);
          } else {
            b.textContent = '실패'; b.disabled = false;
            alert('적용 실패: ' + (j.error || '알 수 없는 오류'));
          }
        } catch (e) {
          b.textContent = '실패'; b.disabled = false;
          alert('적용 실패: ' + e);
        }
      };
    });
  }

  let tab = 'staff';
  function render() {
    if (tab === 'staff') renderStaff();
    else if (tab === 'ai') renderAI();
    else if (tab === 'prompt') renderPrompt();
    else if (tab === 'tools') renderTools();
    else if (tab === 'layout') renderLayout();
    else renderSvc();
  }

  panel.querySelectorAll('.tab').forEach((t) => {
    t.onclick = () => {
      panel.querySelectorAll('.tab').forEach((x) => x.classList.remove('on'));
      t.classList.add('on');
      tab = t.dataset.tab;
      render();
    };
  });
  fab.onclick = () => {
    panel.classList.toggle('open');
    const open = panel.classList.contains('open');
    // 채팅 막대와 겹치지 않게: 패널이 열리면 막대를 접는다
    window.dispatchEvent(new CustomEvent('pa-panel-open', { detail: { open } }));
    if (open) refresh();
  };
  panel.querySelector('#pa-close').onclick = () => panel.classList.remove('open');

  window.addEventListener('load', () => { setTimeout(refresh, 1500); });
})();
