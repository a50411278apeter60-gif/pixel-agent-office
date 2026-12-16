import io
p='web/index.src.html'; s=io.open(p,encoding='utf-8').read()

# 1) 모달 마크업 + 스타일
if 'id="addModal"' not in s:
    s = s.replace('''<div id="hint">''','''<div id="addModal">
  <div class="amCard">
    <h3>직원 추가</h3>
    <label>이름<input id="amName" maxlength="10" placeholder="예: 수민"></label>
    <label>직책<select id="amRole"></select></label>
    <div class="amBtns">
      <button id="amCancel" class="ghost">취소</button>
      <button id="amOk">추가</button>
    </div>
  </div>
</div>

<div id="hint">''')
    s = s.replace('''  #chat{position:fixed;z-index:30;''','''  #addModal{position:fixed;inset:0;z-index:80;display:none;align-items:center;justify-content:center;
    background:rgba(8,10,18,.72);backdrop-filter:blur(3px);}
  #addModal.show{display:flex;}
  #addModal .amCard{width:min(340px,88vw);background:#1a1e2c;border:1px solid #33405a;border-radius:14px;
    padding:16px 16px 12px;box-shadow:0 18px 50px rgba(0,0,0,.55);font-size:13px;color:#dfe8f4;}
  #addModal h3{margin:0 0 10px;font-size:14px;color:#8fd8f0;letter-spacing:.3px;}
  #addModal label{display:block;font-size:11px;color:#93a2b8;margin:9px 0 0;}
  #addModal input,#addModal select{width:100%;margin-top:4px;padding:7px 9px;font-size:13px;
    background:#11151f;color:#e8f0fa;border:1px solid #33405a;border-radius:8px;box-sizing:border-box;}
  #addModal .amBtns{display:flex;gap:8px;justify-content:flex-end;margin-top:14px;}
  #addModal button{padding:7px 14px;font-size:12px;border-radius:8px;cursor:pointer;
    background:#2f6f8a;color:#eaf7ff;border:1px solid #4b93b0;}
  #addModal button.ghost{background:#222838;color:#b9c6d8;border-color:#3a4560;}

  #chat{position:fixed;z-index:30;''')

# 2) prompt() 대신 모달 사용 + 이벤트 위임
old_start = s.index('/* 사람이 직접 직원을 추가한다 */')
old_end = s.index('/* ----------------------------- 채팅 ----------------------------- */')
new_js = '''/* 사람이 직접 직원을 추가한다 (prompt() 는 WebView 에서 막히므로 자체 모달 사용) */
function addAgentWith(name, roleIndex){
  const i = agents.length;
  const ri = Math.max(0, Math.min(ROLES.length - 1, roleIndex | 0));
  const look = {name:(name||'새직원').slice(0,10), role:ri, skin:i%SKIN.length, hair:i%HAIR.length,
    shirt:i%SHIRT.length, acc:0, hair_style:i%HAIR_STYLE.length, outfit:i%OUTFIT.length};
  const desk = (typeof desks!=='undefined' && desks.length) ? desks[i%desks.length] : null;
  const a = new Agent(i, look, desk);
  agents.push(a);
  try { saveLooks(); } catch(e) {}
  buildRoster();
  toast(`${a.name}(${a.role}) 입사!`);
  try { openChat(agents.length-1); } catch(e) {}
  return a;
}

function openAddAgent(){
  const sel = $('amRole');
  if (sel) sel.innerHTML = ROLES.map((r,i)=>`<option value="${i}">${r[0]}</option>`).join('');
  const nm = $('amName');
  if (nm) { nm.value = '새직원' + (agents.length + 1); }
  const m = $('addModal');
  if (m) m.classList.add('show');
  setTimeout(()=>{ try{ if(nm){ nm.focus(); nm.select(); } }catch(e){} }, 60);
}
function closeAddAgent(){ const m=$('addModal'); if(m) m.classList.remove('show'); }
function confirmAddAgent(){
  const name = (($('amName')&&$('amName').value)||'').trim() || ('새직원'+(agents.length+1));
  const ri = parseInt(($('amRole')&&$('amRole').value)||'0', 10) || 0;
  addAgentWith(name, ri);
  closeAddAgent();
}
function addAgentManual(){ openAddAgent(); }   /* 예전 이름 호환 */

/* 클릭 위임: 버튼이 다시 그려져도 항상 동작한다 */
document.addEventListener('click', (e)=>{
  const el = e.target;
  if (!el) return;
  const id = el.id;
  if (id === 'addAgent') { e.preventDefault(); e.stopPropagation(); openAddAgent(); return; }
  if (id === 'amOk')     { e.preventDefault(); confirmAddAgent(); return; }
  if (id === 'amCancel') { e.preventDefault(); closeAddAgent(); return; }
  if (id === 'addModal') { closeAddAgent(); return; }
}, true);
document.addEventListener('keydown', (e)=>{
  const m = $('addModal');
  if (!m || !m.classList.contains('show')) return;
  if (e.key === 'Escape') closeAddAgent();
  if (e.key === 'Enter')  { e.preventDefault(); confirmAddAgent(); }
});

'''
s = s[:old_start] + new_js + s[old_end:]
io.open(p,'w',encoding='utf-8').write(s)
print('add-agent modal installed')
