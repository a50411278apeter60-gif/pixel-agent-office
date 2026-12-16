import io
p='web/index.src.html'; s=io.open(p,encoding='utf-8').read()

# 1) 직원 추가 버튼 (로스터 하단)
s=s.replace('''<div id="roster"><div class="ttl">AI 직원 · 탭해서 대화</div><div id="whoList"></div>''',
'''<div id="roster"><div class="ttl">AI 직원 · 탭해서 대화</div><div id="whoList"></div>
  <button id="addAgent" style="width:100%;margin-top:4px;padding:5px 0;font-size:10px;cursor:pointer;
    background:#2b3a4a;color:#d8ecf8;border:1px solid #3d5470;border-radius:6px;">+ 직원 추가</button>''')

# 2) addAgent 구현 + 이름/직책 입력
s=s.replace('''setInterval(buildRoster,800);''','''setInterval(buildRoster,800);

/* 사람이 직접 직원을 추가한다 */
function addAgentManual(){
  const name=(prompt('새 직원 이름 (최대 10자)','새직원')||'').trim();
  if(!name) return;
  const roles=ROLES.map(r=>r[0]);
  const pick=(prompt('직책을 고르세요 (번호)\\n'+roles.map((r,i)=>`${i+1}. ${r}`).join('\\n'),'1')||'1');
  const ri=Math.max(0,Math.min(roles.length-1,(parseInt(pick,10)||1)-1));
  const i=agents.length;
  const look={name:name.slice(0,10),role:ri,skin:i%SKIN.length,hair:i%HAIR.length,
    shirt:i%SHIRT.length,acc:0,hair_style:i%HAIR_STYLE.length,outfit:i%OUTFIT.length};
  const desk=desks[i%desks.length]||null;
  const a=new Agent(i,look,desk);
  agents.push(a);
  if(typeof saveLooks==='function'){ try{ saveLooks(); }catch(e){} }
  buildRoster();
  toast(`${a.name}(${a.role}) 입사!`);
  openChat(agents.length-1);
}
document.addEventListener('DOMContentLoaded',()=>{
  const b=document.getElementById('addAgent');
  if(b) b.onclick=addAgentManual;
});
setTimeout(()=>{ const b=document.getElementById('addAgent'); if(b) b.onclick=addAgentManual; },300);''')

# 3) 웹 시스템 프롬프트 강화 (코드 품질)
s=s.replace('''규칙:
- 친근한 존댓말로 1~3문장만 말한다.''','''규칙:
- 친근한 존댓말로 1~3문장만 말한다.
- 코드를 말할 때는 문제 → 고칠 곳 → 확인 방법 순서로 말한다.
- 없는 함수/패키지를 지어내지 않는다. 확실하지 않으면 확인이 필요하다고 말한다.''')

# 4) 모델 속도: 스레드 최대 사용 + 컨텍스트 축소 + 워밍업
s=s.replace("""    await inst.loadModelFromUrl(M.url,{
      nThreads:1,""","""    await inst.loadModelFromUrl(M.url,{
      nThreads: Math.max(2, Math.min(8, (navigator.hardwareConcurrency||4) - 1)),
      nCtx: 1536,""")
s=s.replace("""    EMB.inst=inst; EMB.ready=true; EMB.busy=false; EMB.model=id;""","""    EMB.inst=inst; EMB.ready=true; EMB.busy=false; EMB.model=id;
    try{  /* 워밍업: 첫 답변이 느리지 않게 한 번 돌린다 */
      await inst.createChatCompletion({messages:[{role:'user',content:'hi'}],nPredict:1,sampling:{temp:0.1}});
    }catch(e){}""")
io.open(p,'w',encoding='utf-8').write(s)
print('web add-agent + speed ok')
