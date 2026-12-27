(function () {
  if (window.__paAiSpeed) return;
  window.__paAiSpeed = true;
  var css = [
    '#pa-speed-btn{background:#1d2b45;color:#cfe3ff;border:2px solid #3a5a8c;border-radius:4px;',
    '  font:600 12px "FS Pixel Sans",sans-serif;padding:4px 8px;cursor:pointer}',
    '#pa-speed-btn:hover{background:#26406b}',
    '#pa-speed-mask{position:fixed;inset:0;background:rgba(4,6,12,.62);z-index:10050;display:flex;',
    '  align-items:center;justify-content:center}',
    '#pa-speed-box{width:min(92vw,420px);background:#141422;border:2px solid #3a3a56;border-radius:6px;',
    '  padding:16px;color:#e6e6f0;font:13px "FS Pixel Sans",sans-serif;box-shadow:0 10px 40px #0008}',
    '#pa-speed-box h3{margin:0 0 10px;font-size:15px}',
    '#pa-speed-box label{display:block;margin:10px 0 4px;color:#9fb3d1}',
    '#pa-speed-box select,#pa-speed-box input{width:100%;background:#0e0e17;color:#e6e6f0;',
    '  border:2px solid #3a3a56;border-radius:4px;padding:7px;font:13px "FS Pixel Sans",sans-serif}',
    '#pa-speed-box .hint{color:#7f8aa3;font-size:12px;margin-top:6px;line-height:1.5}',
    '#pa-speed-box .row{display:flex;gap:8px;margin-top:14px}',
    '#pa-speed-box button{flex:1;padding:8px;border-radius:4px;border:2px solid #3a3a56;background:#1b1b2b;',
    '  color:#e6e6f0;font:600 13px "FS Pixel Sans",sans-serif;cursor:pointer}',
    '#pa-speed-box button.pri{background:#26406b;border-color:#3a5a8c;color:#dceaff}'
  ].join('\n');
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  function box(html) {
    var m = document.createElement('div'); m.id = 'pa-speed-mask';
    m.innerHTML = '<div id="pa-speed-box">' + html + '</div>';
    m.addEventListener('click', function (e) { if (e.target === m) m.remove(); });
    document.body.appendChild(m); return m;
  }

  async function open() {
    var r = await fetch('/api/ai/settings').then(function (x) { return x.json(); }).catch(function () { return {}; });
    var s = (r && r.settings) || {};
    var local = /localhost|127\.0\.0\.1|192\.168\.|10\.|\.local/.test(String(s.base_url || ''));
    var mode = s.prompt_mode || 'auto';
    var to = s.timeout || (local ? 300 : 120);
    var m = box([
      '<h3>⚡ AI 속도 설정</h3>',
      '<label>프롬프트 모드</label>',
      '<select id="pa-mode">',
      '<option value="auto">자동 (로컬이면 간결, 원격이면 전체)</option>',
      '<option value="lite">간결 (빠름 · 도구 8개)</option>',
      '<option value="full">전체 (원본 프롬프트 · 도구 73개)</option>',
      '</select>',
      '<label>응답 대기 시간(초)</label>',
      '<input id="pa-timeout" type="number" min="30" max="900" step="30" value="' + to + '">',
      '<div class="hint">간결 모드는 프롬프트를 325자로 줄여 로컬 모델의 첫 응답이 훨씬 빨라집니다. ' +
      '전체 모드는 원본 규칙과 모든 도구를 쓰지만 프롬프트 처리에 시간이 더 걸립니다.</div>',
      '<div class="row"><button id="pa-cancel">취소</button><button id="pa-save" class="pri">저장</button></div>'
    ].join(''));
    m.querySelector('#pa-mode').value = mode;
    m.querySelector('#pa-cancel').onclick = function () { m.remove(); };
    m.querySelector('#pa-save').onclick = async function () {
      var body = { prompt_mode: m.querySelector('#pa-mode').value,
                   timeout: parseInt(m.querySelector('#pa-timeout').value, 10) || to };
      await fetch('/api/ai/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                        body: JSON.stringify(body) });
      m.remove();
      var t = document.createElement('div');
      t.textContent = '저장했습니다 · ' + (body.prompt_mode === 'lite' ? '간결' : body.prompt_mode === 'full' ? '전체' : '자동') +
                      ' · ' + body.timeout + '초';
      t.style.cssText = 'position:fixed;left:50%;bottom:110px;transform:translateX(-50%);z-index:10060;' +
        'background:#1d2b45;color:#cfe3ff;border:2px solid #3a5a8c;border-radius:4px;padding:8px 14px;' +
        'font:600 13px "FS Pixel Sans",sans-serif';
      document.body.appendChild(t); setTimeout(function () { t.remove(); }, 2200);
    };
  }

  function addButton() {
    if (document.getElementById('pa-speed-btn')) return;
    var head = document.querySelector('#pa-dock .pa-head');
    if (!head) return;
    var b = document.createElement('button');
    b.id = 'pa-speed-btn'; b.type = 'button'; b.textContent = '⚡ AI 속도';
    b.onclick = open;
    head.appendChild(b);
  }
  addButton();
  setInterval(addButton, 1500);
  new MutationObserver(addButton).observe(document.body, { childList: true, subtree: true });
})();
