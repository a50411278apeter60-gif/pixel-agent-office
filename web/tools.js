/* =========================================================================
   tools.js — AI 직원 도구 50개 (웹 버전)
   · 파이썬 tools.py + tool_agent.py 를 그대로 이식
   · 도구는 진짜로 사무실 상태를 바꾼다 (이동/말풍선/보드/빌드/서버/커피)
   · 모델이 없어도 규칙 기반 계획으로 100% 동작, 모델이 있으면 JSON 으로 추가 호출
   ========================================================================= */

function agentOpenTasks(a) {
  try {
    const name = a && a.name;
    return ((typeof WORLD !== 'undefined' && WORLD.tasks) || []).filter(t => t && !t.done && t.owner === name);
  } catch (e) { return []; }
}
function agentAllTasks(a) {
  try {
    const name = a && a.name;
    return ((typeof WORLD !== 'undefined' && WORLD.tasks) || []).filter(t => t && t.owner === name);
  } catch (e) { return []; }
}

/* TOOL_META 정리: 혹시 섞여든 빈 항목 제거 (undefined.n 오류 방지) */
try {
  if (typeof TOOL_META !== 'undefined' && Array.isArray(TOOL_META)) {
    const _ok = TOOL_META.filter(x => x && x.n);
    if (_ok.length !== TOOL_META.length) { TOOL_META.length = 0; _ok.forEach(x => TOOL_META.push(x)); }
  }
} catch (e) {}

function TPAR(t) { return (t && Array.isArray(t.p)) ? t.p : []; }

const WORLD = {
  tasks: [], meetings: [], notes: [], tickets: [], prs: [], minutes: [],
  builds: [], worklog: [], focus: {}, log: [],
  coffee: 78, plantT: 0, ideaI: 0,
  server: { up: true, load: 21, restarts: 0, version: '1.4.2' },
  notice: '', noticeT: 0, t: 0,
  taskNo: 1, meetingNo: 1, ticketNo: 431, prNo: 88, buildNo: 12,
  seeded: false
};
const CAT_DESC = {
  '이동': '직원을 실제로 걸어가게 만든다 (A* 길찾기)',
  '대화': '말풍선 · 귓속말 · 전원 공지 · 동료 AI 호출',
  '업무': '업무 보드 · 메모 · 집중 타이머',
  '회의': '회의 예약 · 참석 · 회의록',
  '개발': '빌드 · 테스트 · 배포 · PR · 서버',
  '휴식': '커피 · 휴식 · 화분',
  '정보': '시각 · 현황 · 직원 · 계산'
};
const PRIORITIES = ['낮음', '보통', '높음', '긴급'];
const MOODS = ['평온', '집중', '신남', '피곤', '짜증', '뿌듯'];

/* ------------------------------- 유틸 ------------------------------- */
const pad2 = n => String(n).padStart(2, '0');
const nowHM = () => { const d = new Date(); return pad2(d.getHours()) + ':' + pad2(d.getMinutes()); };
const rnd = (a, b) => a + Math.random() * (b - a);
const rint = (a, b) => Math.floor(rnd(a, b + 1));
const pick = arr => arr[Math.floor(Math.random() * arr.length)];
const norm = s => String(s == null ? '' : s).replace(/\s+/g, '').toLowerCase();

function findAgent(who, caller) {
  if (who == null || ['', '나', 'me', 'self', '본인'].includes(norm(who))) return caller || null;
  const key = norm(who);
  const cands = [key];
  for (const suf of ['에게', '한테', '님', '씨', '이', '가', '은', '는', '야', '아', '도', '만']) {
    if (key.endsWith(suf) && key.length > suf.length) cands.push(key.slice(0, -suf.length));
  }
  for (const c of cands) for (const a of agents) if (norm(a.name) === c) return a;
  for (const c of cands) for (const a of agents) if (c && norm(a.name).startsWith(c)) return a;
  for (const c of cands) for (const a of agents) if (c.length >= 2 && norm(a.role).includes(c)) return a;
  return null;
}
function findAgentIn(text) {
  const t = String(text || '');
  for (const a of agents) if (a.name && t.includes(a.name)) return a;
  for (const a of agents) if (a.name && a.name.length > 1 && t.includes(a.name.slice(0, -1))) return a;
  return null;
}
const agentTile = a => [Math.floor(a.px / TILE), Math.floor(a.py / TILE)];
function walkTo(a, tile, state) {
  if (!a || !tile) return false;
  a.goTo(tile, state || 'walk');
  return true;
}
function firstNum(t) { const m = String(t).match(/(\d+(?:\.\d+)?)/); return m ? Number(m[1]) : null; }
const JUNK = new Set(['이', '가', '은', '는', '을', '를', '해', '줘', '좀', '해줘', 'pr', 'pr 올려',
  '올려', '빌드', '배포', '테스트', '회의', '메모', '티켓', '계산', '공지', '말해']);

function stripTriggers(text, w) {
  let t = String(text || '');
  for (const pat of [/^(할 ?일|태스크|업무)\s*(로|을|를|:)?\s*/,
    /(추가|등록|만들어|생성|해줘|해|줘|좀|부탁해|이라고|라고|로)\s*$/,
    /^(메모|노트|기록)\s*(로|을|를|:)?\s*/,
    /^(?:회의록|회의|공지|말해|외쳐|라고|이라고)\s*/]) t = t.replace(pat, '').trim();
  for (const a of agents) if (a.name && t.includes(a.name)) t = t.split(a.name).join(' ');
  t = t.replace(/(에게|한테|님|씨|이|가|은|는|을|를)\s*/g, ' ');
  t = t.replace(/\s*(칭찬해줘|칭찬해|칭찬|공지해|공지|말해줘|찾아|검색해)\s*/g, ' ');
  t = t.replace(/\s*['"“”‘’]?\s*(?:이)?라고\s*(?:말해|말)?\s*$/g, ' ');
  t = t.replace(/^\s*['"“”‘’]+|['"“’‘]+\s*$/g, ' ');
  t = t.replace(/\s+/g, ' ').trim().replace(/^['"“”‘’\[\](){}.,!?]+|['"“”‘’\[\](){},.!?]+$/g, '');
  if (JUNK.has(t.toLowerCase())) return '';
  return t.slice(0, 60);
}

/* ------------------------------ 도구 구현 ------------------------------ */
const RUN = {
  /* ---- 이동 ---- */
  move_to_desk(a) { walkTo(a, a.home, 'work'); a.say('자리로 돌아갑니다 💻'); return { ok: true, msg: `${a.name}이(가) 책상으로 복귀했어요.` }; },
  move_to_coffee(a) { walkTo(a, coffeePoint(), 'coffee'); a.say('커피 타러 갑니다 ☕'); return { ok: true, msg: `${a.name}이(가) 커피 머신으로 이동했어요.` }; },
  move_to_meeting(a) { walkTo(a, meetingPoint(), 'meeting'); a.say('회의실로 이동합니다 🚶'); return { ok: true, msg: `${a.name}이(가) 회의실로 이동했어요.` }; },
  move_to_agent(a, x) {
    const t = findAgent(x.agent, null);
    if (!t || t === a) return { ok: false, msg: '그 직원을 찾지 못했어요.' };
    walkTo(a, nearestWalkable(agentTile(t)), 'walk');
    a.say(`${t.name}님 옆으로 갑니다 👋`);
    return { ok: true, msg: `${a.name}이(가) ${t.name} 옆으로 이동했어요.` };
  },
  wander(a) { walkTo(a, randomWalkable(), 'walk'); a.say('잠깐 사무실 한 바퀴 돌아볼게요.'); return { ok: true, msg: `${a.name}이(가) 사무실을 배회 중이에요.` }; },
  go_to_xy(a, x) {
    let gx = Math.max(1, Math.min(COLS - 2, Math.round(x.x || 12)));
    let gy = Math.max(2, Math.min(ROWS - 2, Math.round(x.y || 8)));
    if (!walkable(gx, gy)) [gx, gy] = nearestWalkable([gx, gy]);
    walkTo(a, [gx, gy], 'walk');
    return { ok: true, msg: `${a.name}이(가) (${gx}, ${gy}) 로 이동 중이에요.` };
  },

  /* ---- 대화 ---- */
  say(a, x) { const t = x.text || '안녕하세요!'; a.say(t, 8); return { ok: true, msg: `${a.name}: “${t}”` }; },
  whisper(a, x) {
    const t = findAgent(x.agent, null);
    if (!t) return { ok: false, msg: '대상 직원을 찾지 못했어요.' };
    const msg = x.text || '잠깐 얘기 좀 할 수 있어요?';
    t.say(`(속닥) ${msg}`, 7);
    return { ok: true, msg: `${a.name} → ${t.name} 귓속말: “${msg}”` };
  },
  broadcast(a, x) {
    const t = x.text || '다들 잠깐 손 비워주세요!';
    agents.forEach(g => g.say(`📢 ${t}`, 8));
    WORLD.notice = `📢 ${t}`; WORLD.noticeT = 6;
    return { ok: true, msg: `전원 공지: “${t}” (${agents.length}명)` };
  },
  async ask_colleague(a, x) {
    const t = findAgent(x.agent, null);
    if (!t || t === a) return { ok: false, msg: '물어볼 동료를 찾지 못했어요.' };
    const q = x.question || '지금 뭐 하고 있어요?';
    a.say(`${t.name}님, ${q}`, 5);
    let reply = '';
    try {
      const r = await askAI([{ role: 'system', content: `너는 픽셀 오피스의 ${t.name}(${t.role})이다. 성격: ${t.persona}. 동료 ${a.name}의 질문에 한국어 존댓말 1~2문장으로 답한다.` },
        { role: 'user', content: q }], q);
      reply = (r.text || '').trim();
    } catch (e) { reply = ''; }
    if (!reply || reply.length > 200) reply = pick(['지금 확인해볼게요!', '그건 제가 보고 있을게요.', '조금만 기다려 주세요, 거의 다 됐어요.']);
    t.say(reply, 9);
    return { ok: true, msg: `${t.name}: “${reply}”` };
  },
  set_mood(a, x) {
    const m = MOODS.includes(x.mood) ? x.mood : '평온';
    a.mood = m;
    const face = { 평온: '😌', 집중: '🧠', 신남: '😄', 피곤: '😪', 짜증: '😤', 뿌듯: '😎' }[m];
    a.say(`기분 ${m} ${face}`, 5);
    return { ok: true, msg: `${a.name}의 기분이 '${m}' 이(가) 되었어요.` };
  },
  compliment(a, x) {
    const t = findAgent(x.agent, null) || a;
    const msg = x.text || '오늘 작업 정말 깔끔했어요!';
    t.mood = '뿌듯';
    t.say(`칭찬 감사합니다! ${pick(['힘이 나네요 😊', '더 잘할게요!', '뿌듯하네요 ✨'])}`, 7);
    return { ok: true, msg: `${a.name} → ${t.name} 칭찬: “${msg}”` };
  },

  /* ---- 업무 ---- */
  create_task(a, x) {
    const title = cleanTitle(x.title, '새 업무');
    if (!title || isJunkTitle(title)) return { ok: false, msg: '제목이 지시문이라 업무로 만들지 않았어요.' };
    if (openCount(a) >= MAX_OPEN_PER_AGENT) return { ok: false, msg: `${a.name}님은 진행 중인 업무가 ${MAX_OPEN_PER_AGENT}건이라 더 만들지 않았어요.` };
    if ((a.tasks || []).some(t => t && !t.done && normTitle(t.title) === normTitle(title))) return { ok: false, msg: `이미 같은 업무가 있어요: ${title}` };
    if (totalOpen() >= MAX_OPEN_TOTAL) return { ok: false, msg: '전체 진행 업무가 상한이라 새로 만들지 않았어요.' };
    const t = { id: WORLD.taskNo++, title, priority: x.priority || '보통', owner: a.name, done: false, depth: 1 };
    WORLD.tasks.push(t);
    a.tasks = a.tasks || []; a.tasks.push(t);
    a.say(`할 일 추가: ${t.title} (${t.priority})`);
    return { ok: true, msg: `할 일 #${t.id} '${t.title}' 추가했어요. (${t.priority})` };
  },
  list_tasks(a) {
    const items = WORLD.tasks.filter(t => !t.done);
    if (!items.length) return { ok: true, msg: '할 일이 하나도 없어요. 깔끔하네요!' };
    const txt = items.slice(0, 6).map(t => `#${t.id} ${t.title}(${t.priority})`).join(' / ');
    a.say(`할 일 ${items.length}개: ${txt.slice(0, 70)}`, 9);
    return { ok: true, msg: `할 일 ${items.length}개 — ${txt}` };
  },
  complete_task(a, x) {
    const t = findTask(x.task);
    if (!t) return { ok: false, msg: '완료할 할 일이 없어요.' };
    const lastReply = (a.history || []).filter(m => m.role === 'assistant').slice(-1)[0];
    t.done = true; t.doneAt = nowHM();
    t.result = String(x.result || (lastReply && lastReply.content) || '완료 처리됨').slice(0, 400);
    a.say(`'${t.title}' 완료! ✅`);
    try { if (typeof notifyWork === 'function') notifyWork(t, a); } catch (e) {}
    return { ok: true, msg: `할 일 #${t.id} '${t.title}' 완료 처리했어요.` };
  },
  assign_task(a, x) {
    const t = findTask(x.task), who = findAgent(x.agent, null);
    if (!t || !who) return { ok: false, msg: '할 일이나 담당자를 찾지 못했어요.' };
    t.owner = who.name; who.say(`'${t.title}' 제가 맡을게요!`);
    return { ok: true, msg: `할 일 #${t.id} → ${who.name} 배정 완료.` };
  },
  set_priority(a, x) {
    const t = findTask(x.task);
    if (!t) return { ok: false, msg: '해당 할 일이 없어요.' };
    t.priority = PRIORITIES.includes(x.priority) ? x.priority : '높음';
    return { ok: true, msg: `할 일 #${t.id} 우선순위 → ${t.priority}.` };
  },
  delete_task(a, x) {
    const t = findTask(x.task);
    if (!t) return { ok: false, msg: '지울 할 일이 없어요.' };
    WORLD.tasks = WORLD.tasks.filter(z => z !== t);
    return { ok: true, msg: `할 일 #${t.id} '${t.title}' 삭제했어요.` };
  },
  start_focus(a, x) {
    const m = Math.max(1, Math.min(180, Math.round(x.minutes || 25)));
    WORLD.focus[a.i] = { until: Date.now() + m * 60000, minutes: m, who: a.name };
    walkTo(a, a.home, 'work');
    a.say(`${m}분 집중 시작! 🔥`);
    return { ok: true, msg: `${a.name}이(가) ${m}분 집중 모드에 들어갔어요.` };
  },
  stop_focus(a) {
    if (!WORLD.focus[a.i]) return { ok: false, msg: '지금은 집중 모드가 아니에요.' };
    const f = WORLD.focus[a.i]; delete WORLD.focus[a.i];
    a.say(`집중 ${f.minutes}분 종료. 수고했어요!`);
    return { ok: true, msg: `${a.name}의 집중 모드를 종료했어요.` };
  },
  log_work(a, x) {
    const m = Math.max(1, Math.min(600, Math.round(x.minutes || 30)));
    const what = String(x.what || '').replace(/^\s*\d+\s*분\s*(동안)?\s*/, '').trim() || '일반 작업';
    WORLD.worklog.push({ agent: a.name, minutes: m, what: what.slice(0, 40), at: nowHM() });
    const total = WORLD.worklog.reduce((s, z) => s + z.minutes, 0);
    return { ok: true, msg: `${what} ${m}분 기록. 누적 ${total}분.` };
  },
  write_note(a, x) {
    const text = String(x.text || '').trim() || '메모';
    const n = { id: WORLD.notes.length + 1, text: text.slice(0, 80), by: a.name, at: nowHM() };
    WORLD.notes.push(n);
    a.say(`메모 저장 📝 ${text.slice(0, 26)}`);
    return { ok: true, msg: `메모 #${n.id} 저장: “${n.text}”` };
  },
  read_notes(a) {
    if (!WORLD.notes.length) return { ok: true, msg: '메모가 아직 없어요.' };
    const txt = WORLD.notes.slice(-5).map(n => `#${n.id} ${n.text}`).join(' / ');
    a.say(`메모 ${WORLD.notes.length}개: ${txt.slice(0, 70)}`, 9);
    return { ok: true, msg: `메모 ${WORLD.notes.length}개 — ${txt}` };
  },
  search_notes(a, x) {
    const q = String(x.query || '').toLowerCase();
    const hits = WORLD.notes.filter(n => q && n.text.toLowerCase().includes(q));
    if (!hits.length) return { ok: true, msg: `'${x.query}' 가 들어간 메모는 없어요.` };
    return { ok: true, msg: `'${x.query}' 검색 결과 ${hits.length}건 — ${hits.slice(0, 5).map(n => `#${n.id} ${n.text}`).join(' / ')}` };
  },

  /* ---- 회의 ---- */
  book_meeting(a, x) {
    const topic = (x.topic || '').trim() || '정기 회의';
    const m = { id: WORLD.meetingNo++, topic: topic.slice(0, 40), at: x.at || '15:00', minutes: Math.round(x.minutes || 30), by: a.name, joined: [] };
    WORLD.meetings.push(m);
    a.say(`회의 예약: ${m.at} '${m.topic}' 📅`);
    return { ok: true, msg: `회의 #${m.id} '${m.topic}' ${m.at} (${m.minutes}분) 예약했어요.` };
  },
  list_meetings(a) {
    if (!WORLD.meetings.length) return { ok: true, msg: '예약된 회의가 없어요.' };
    const txt = WORLD.meetings.slice(0, 6).map(m => `#${m.id} ${m.at} ${m.topic}(${m.joined.length}명)`).join(' / ');
    a.say(`회의 ${WORLD.meetings.length}건: ${txt.slice(0, 70)}`, 9);
    return { ok: true, msg: `회의 ${WORLD.meetings.length}건 — ${txt}` };
  },
  cancel_meeting(a, x) {
    if (!WORLD.meetings.length) return { ok: false, msg: '취소할 회의가 없어요.' };
    const s = String(x.meeting || '');
    let m = WORLD.meetings[WORLD.meetings.length - 1];
    for (const z of WORLD.meetings) if ((s && String(z.id) === s) || (s && z.topic.toLowerCase().includes(s.toLowerCase()))) m = z;
    WORLD.meetings = WORLD.meetings.filter(z => z !== m);
    return { ok: true, msg: `회의 #${m.id} '${m.topic}' 취소했어요.` };
  },
  join_meeting(a, x) {
    if (!WORLD.meetings.length) return { ok: false, msg: '참석할 회의가 없어요.' };
    let m = WORLD.meetings[WORLD.meetings.length - 1];
    const s = String(x.meeting || '');
    for (const z of WORLD.meetings) if (s && String(z.id) === s) m = z;
    if (!m.joined.includes(a.name)) m.joined.push(a.name);
    walkTo(a, meetingPoint(), 'meeting');
    a.say(`'${m.topic}' 회의 참석합니다 🙋`);
    return { ok: true, msg: `${a.name}이(가) '${m.topic}' 회의에 참석했어요. (${m.joined.length}명)` };
  },
  write_minutes(a, x) {
    const text = String(x.text || '').trim() || '회의 내용 정리';
    const rec = { topic: WORLD.meetings.length ? WORLD.meetings[WORLD.meetings.length - 1].topic : '회의', text: text.slice(0, 80), by: a.name, at: nowHM() };
    WORLD.minutes.push(rec);
    a.say(`회의록 저장 📋 ${text.slice(0, 24)}`);
    return { ok: true, msg: `회의록 저장: “${rec.text}”` };
  },

  /* ---- 개발: 모두 실제 명령 실행 (시뮬레이션 없음) ---- */
  async run_build(a, x) {
    const custom = safeCmd(x.cmd);
    const cmd = custom || 'if [ -f package.json ]; then npm run build; elif [ -f pyproject.toml ] || [ -f setup.py ]; then python3 -m build; elif [ -f Makefile ]; then make; else echo "NO_BUILD_SYSTEM"; exit 2; fi';
    try {
      const st = await paoExec(cmd, safeCwd(x.cwd), 300);
      const out = String((st && st.stdout) || '').trim();
      const err = String((st && st.stderr) || '').trim();
      const ok = st && st.exitCode === 0;
      const tail = (ok ? out : (err || out)).split('\n').slice(-4).join(' | ').slice(0, 300);
      a.say(ok ? '빌드 성공 ✅' : '빌드 실패 ❌', 6);
      WORLD.log.push({ tool: 'run_build', ok, at: nowHM(), agent: a.name, args: { cmd }, msg: tail || ('exit ' + (st && st.exitCode)) });
      return { ok, msg: (ok ? '빌드 성공' : '빌드 실패(exit ' + (st && st.exitCode) + ')') + ' · ' + (tail || '출력 없음') };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async run_tests(a, x) {
    const custom = safeCmd(x.cmd);
    const cmd = custom || 'if [ -f pytest.ini ] || [ -d tests ] || [ -f pyproject.toml ]; then python3 -m pytest -q; elif [ -f package.json ]; then npm test --silent; else echo "NO_TEST_SETUP"; exit 2; fi';
    try {
      const st = await paoExec(cmd, safeCwd(x.cwd), 300);
      const out = String((st && st.stdout) || '').trim();
      const err = String((st && st.stderr) || '').trim();
      const ok = st && st.exitCode === 0;
      const tail = (ok ? out : (err || out)).split('\n').slice(-4).join(' | ').slice(0, 300);
      a.say(ok ? '테스트 통과 ✅' : '테스트 실패 ❌', 6);
      WORLD.log.push({ tool: 'run_tests', ok, at: nowHM(), agent: a.name, args: { cmd }, msg: tail || ('exit ' + (st && st.exitCode)) });
      return { ok, msg: (ok ? '테스트 통과' : '테스트 실패(exit ' + (st && st.exitCode) + ')') + ' · ' + (tail || '출력 없음') };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async check_ci(a, x) {
    const cmd = safeCmd(x.cmd) || 'gh run list --limit 5 2>&1 || echo "NO_GH"';
    try {
      const st = await paoExec(cmd, '', 60);
      const out = String((st && st.stdout) || (st && st.stderr) || '').trim();
      const ok = st && st.exitCode === 0 && !/NO_GH/.test(out);
      return { ok, msg: ok ? ('CI: ' + out.split('\n').slice(0, 3).join(' | ').slice(0, 240)) : 'CI 정보를 가져오지 못했어요(gh CLI 필요): ' + out.slice(0, 120) };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async deploy(a, x) {
    const cmd = safeCmd(x.cmd);
    if (!cmd) return { ok: false, msg: '실제 배포는 명령이 필요해요. 예: cmd="docker compose up -d" 또는 "npm run deploy". 가짜 배포는 하지 않습니다.' };
    try {
      const st = await paoExec(cmd, safeCwd(x.cwd), 600);
      const ok = st && st.exitCode === 0;
      const tail = String((st && (st.stdout || st.stderr)) || '').split('\n').slice(-4).join(' | ').slice(0, 260);
      return { ok, msg: (ok ? '배포 명령 성공' : '배포 명령 실패(exit ' + (st && st.exitCode) + ')') + ' · ' + (tail || '출력 없음') };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async open_pr(a, x) {
    const title = String(x.title || '').trim() || '작업 내용';
    try {
      const st = await paoExec('git rev-parse --is-inside-work-tree 2>/dev/null && gh pr create --fill --title ' + JSON.stringify(title) + ' 2>&1 || echo NO_GH', '', 120);
      const out = String((st && st.stdout) || (st && st.stderr) || '').trim();
      if (/NO_GH/.test(out) || !out) return { ok: false, msg: 'PR을 만들려면 git 저장소와 gh CLI 로그인이 필요해요.' };
      return { ok: true, msg: 'PR: ' + out.split('\n').slice(0, 3).join(' | ').slice(0, 240) };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async review_pr(a, x) {
    const pr = String(x.pr || '').trim();
    if (!pr) return { ok: false, msg: 'PR 번호가 필요해요.' };
    try {
      const st = await paoExec('gh pr view ' + JSON.stringify(pr) + ' --json title,state,mergeable 2>&1', '', 60);
      const out = String((st && st.stdout) || '').trim();
      return { ok: !!(st && st.exitCode === 0), msg: out ? out.slice(0, 240) : 'PR 정보를 가져오지 못했어요(gh CLI 필요)' };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async merge_pr(a, x) {
    const pr = String(x.pr || '').trim();
    if (!pr) return { ok: false, msg: 'PR 번호가 필요해요.' };
    try {
      const st = await paoExec('gh pr merge ' + JSON.stringify(pr) + ' --squash 2>&1', '', 120);
      const out = String((st && st.stdout) || (st && st.stderr) || '').trim();
      return { ok: !!(st && st.exitCode === 0), msg: out.slice(0, 240) || '결과 없음' };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async restart_server(a, x) {
    const cmd = safeCmd(x.cmd);
    if (!cmd) return { ok: false, msg: '재시작할 서비스 명령이 필요해요. 예: cmd="pm2 restart all" 또는 "sudo systemctl restart nginx"' };
    try {
      const st = await paoExec(cmd, '', 120);
      return { ok: !!(st && st.exitCode === 0), msg: 'exit ' + (st && st.exitCode) + ' · ' + String((st && (st.stdout || st.stderr)) || '').slice(0, 200) };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  async check_server(a, x) {
    const url = String(x.url || '').trim() || 'http://127.0.0.1:8080';
    try {
      const st = await paoExec('curl -s -o /dev/null -w "%{http_code}" --max-time 8 ' + JSON.stringify(url), '', 20);
      const code = String((st && st.stdout) || '').trim();
      return { ok: code && code !== '000', msg: url + ' → HTTP ' + (code || '응답 없음') };
    } catch (e) { return { ok: false, msg: String(e.message || e) }; }
  },
  create_ticket(a, x) {
    const title = (x.title || '').trim() || '새 이슈';
    const t = { id: WORLD.ticketNo++, title: title.slice(0, 50), priority: x.priority || '보통', status: '열림', by: a.name };
    WORLD.tickets.push(t);
    a.say(`티켓 #${t.id} 생성 🎫 ${t.title.slice(0, 18)}`);
    return { ok: true, msg: `티켓 #${t.id} '${t.title}' 생성했어요. (${t.priority})` };
  },
  close_ticket(a, x) {
    const open = WORLD.tickets.filter(t => t.status === '열림');
    if (!open.length) return { ok: false, msg: '닫을 티켓이 없어요.' };
    let t = open[open.length - 1];
    for (const z of open) if (String(x.ticket || '') === String(z.id)) t = z;
    t.status = '닫힘'; a.say(`티켓 #${t.id} 닫았어요 ✅`);
    return { ok: true, msg: `티켓 #${t.id} '${t.title}' 닫았어요.` };
  },

  /* ---- 휴식 ---- */
  brew_coffee(a) {
    const before = WORLD.coffee; WORLD.coffee = 100;
    walkTo(a, coffeePoint(), 'coffee');
    a.say('새 커피 내렸어요 ☕ (100%)', 6);
    return { ok: true, msg: `커피를 새로 내렸어요. 잔량 ${before}% → 100%.` };
  },
  drink_coffee(a) {
    if (WORLD.coffee < 10) return { ok: false, msg: '커피가 다 떨어졌어요. 먼저 내려야 해요.' };
    WORLD.coffee = Math.max(0, WORLD.coffee - 12); a.mood = '신남';
    a.say(`커피 한 잔 ☕ (남은 양 ${WORLD.coffee}%)`, 6);
    return { ok: true, msg: `${a.name}이(가) 커피를 마셨어요. 남은 잔량 ${WORLD.coffee}%.` };
  },
  take_break(a, x) {
    const m = Math.max(1, Math.round(x.minutes || 10));
    a.path = []; a.state = 'idle'; a.timer = Math.max(3, Math.min(60, m * 2));
    a.say(`${m}분 쉬는 중... 😌`, 8);
    return { ok: true, msg: `${a.name}이(가) ${m}분 휴식에 들어갔어요.` };
  },
  stretch(a) { a.mood = '평온'; a.say('기지개 쭉~ 🧘', 6); return { ok: true, msg: `${a.name}이(가) 스트레칭으로 몸을 풀었어요.` }; },
  water_plant(a) { WORLD.plantT = Date.now(); a.say('화분에 물 줬어요 🌱', 6); return { ok: true, msg: '화분에 물을 줬어요. 잎이 반짝여요.' }; },

  /* ---- 정보 ---- */
  get_time(a) {
    const d = new Date(), days = '월화수목금토일'[d.getDay() === 0 ? 6 : d.getDay() - 1];
    const m = `지금 ${pad2(d.getHours())}:${pad2(d.getMinutes())} (${days}요일) 이에요.`;
    a.say(m, 5);
    return { ok: true, msg: m };
  },
  office_stats(a) {
    const m = `직원 ${agents.length}명 · 열린 업무 ${WORLD.tasks.filter(t => !t.done).length}개 · 회의 ${WORLD.meetings.length}건 · 빌드 ${WORLD.builds.length}회 · 서버 ${WORLD.server.up ? WORLD.server.load : '다운'} · 커피 ${WORLD.coffee}%`;
    a.say(m.slice(0, 78), 9);
    return { ok: true, msg: m };
  },
  list_agents(a) {
    const m = agents.map(g => `${g.name}(${g.role})`).join(' / ');
    a.say(`${agents.length}명: ${m.slice(0, 66)}`, 9);
    return { ok: true, msg: `${agents.length}명 — ${m}` };
  },
  agent_info(a, x) {
    const t = findAgent(x.agent, a);
    if (!t) return { ok: false, msg: '직원을 찾지 못했어요.' };
    const m = `${t.name}(${t.role}) · ${t.stateLabel()} · 기분 ${t.mood || '평온'}`;
    a.say(m, 7);
    return { ok: true, msg: m };
  },
  calc(a, x) {
    const e = String(x.expr || '').replace(/x/gi, '*').replace(/×/g, '*').replace(/÷/g, '/').trim();
    if (!e || !/^[\d\s.+\-*/%()]+$/.test(e)) return { ok: false, msg: `'${e}' 는 계산할 수 없는 식이에요.` };
    let v;
    try { v = Function('"use strict";return (' + e + ')')(); } catch (err) { return { ok: false, msg: `'${e}' 계산에 실패했어요.` }; }
    if (typeof v !== 'number' || !isFinite(v)) return { ok: false, msg: `'${e}' 계산에 실패했어요.` };
    if (Number.isInteger(v)) v = String(v); else v = String(Math.round(v * 1e6) / 1e6);
    const m = `${e} = ${v}`;
    a.say(m, 6);
    return { ok: true, msg: m };
  }
};

/* =========================================================================
   모바일 실행 브리지 — 안드로이드 앱에서도 셸/파이썬/pip 이 실제로 돈다
   · window.PAO (MainActivity 의 Bridge + TermuxBridge)
   · Termux 가 없으면 앱 저장소 파일 기능만 동작하고, 실행 도구는 안내 문구를 돌려준다
   ========================================================================= */
const PAO_OK = !!(window.PAO && window.PAO.isNative && window.PAO.isNative());
const PAO_NO_TERMUX = '안드로이드에서 실행하려면 Termux 설치 후 ' +
  'echo "allow-external-apps=true" >> ~/.termux/termux.properties 를 한 번 실행해 주세요.';

function paoHasTermux() {
  try { return PAO_OK && window.PAO.termuxAvailable(); } catch (e) { return false; }
}

function execEnvInfo() {
  try {
    const P = window.PAO || null;
    if (!P) return { kind: 'browser', text: '브라우저(명령 실행 불가)' };
    if (P.shInfo) { try { const j = JSON.parse(P.shInfo() || '{}'); if (j.termux) return { kind: 'termux', text: 'Termux(셸·python·git)' }; if (j.sh) return { kind: 'appsh', text: '앱 내부 셸 ' + (j.paths && j.paths[0] ? j.paths[0] : 'sh') }; return { kind: 'none', text: '셸 없음' }; } catch (e) {} }
    if (P.termuxAvailable && P.termuxAvailable()) return { kind: 'termux', text: 'Termux(셸·python·git)' };
    if (P.shell) return { kind: 'appsh', text: '앱 내부 셸(sh)' };
    return { kind: 'none', text: '셸 없음' };
  } catch (e) { return { kind: 'none', text: '셸 없음' }; }
}
window.__execEnvInfo = execEnvInfo;

function safeCmd(v) {
  let t = String(v == null ? '' : v).trim();
  if (!t) return '';
  if (/^(값|예|선택|없음|none|null|undefined|-|—|예:|예시)$/i.test(t)) return '';
  t = t.replace(/^예\s*[:：]\s*/, '');
  if (/^(빌드 돌려봐|테스트 돌려|배포해|PR 올려)$/.test(t)) return '';
  return t;
}
window.__safeCmd = safeCmd;

function safeCwd(v) {
  const t = String(v == null ? '' : v).trim();
  if (!t) return '';
  if (/^(값|예|선택|예:|없음|none|null|-|—)$/i.test(t)) return '';
  if (!/^(\/|[A-Za-z]:[\\/])/.test(t)) return '';
  return t;
}
window.__safeCwd = safeCwd;

/* 실제 명령 실행: Termux → 앱 내부 셸(Java) → 로컬 서버(/api/exec) */
async function paoExec(cmd, cwd, timeoutSec) {
  const to = Math.min(300, Number(timeoutSec) || 60);
  const c = String(cmd || '');
  const cw = safeCwd(cwd);
  const P = window.PAO || null;
  if (P && P.termuxRun && P.termuxAvailable && P.termuxAvailable()) {
    const id = 'sh' + Date.now() + Math.floor(Math.random() * 999);
    try { P.termuxRun(id, c, cw, to); } catch (e) {}
    const deadline = Date.now() + to * 1000;
    while (Date.now() < deadline) {
      await new Promise(r => setTimeout(r, 250));
      let st = null;
      try { st = JSON.parse(P.termuxPoll(id) || '{}'); } catch (e) {}
      if (st && st.done) return st;
    }
    return { done: true, stdout: '', stderr: '시간 초과 (' + to + 's)', exitCode: 124 };
  }
  if (P && P.shell) {
    try { return JSON.parse(P.shell(c, cw, to) || '{}'); }
    catch (e) { return { done: true, stdout: '', stderr: String(e.message || e), exitCode: 1 }; }
  }
  try {
    const r = await fetchTO('/api/exec', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cmd: c, cwd: cw, timeout: to }) }, to * 1000 + 5000);
    if (r.ok) return await r.json();
  } catch (e) {}
  throw new Error('실행 환경이 없어요. 도구 패널의 [터미널 준비] 버튼으로 Termux 설치 화면을 열 수 있어요. 설치 후 Termux에서 한 번: echo "allow-external-apps=true" >> ~/.termux/termux.properties');
}
window.__paoExec = paoExec;

async function paoTermux(cmd, timeoutSec = 60) {
  return paoExec(cmd, '', timeoutSec);
}

function paoWsPath(p) {
  const ws = (PAO_OK && window.PAO.workspacePath) ? window.PAO.workspacePath() : '';
  if (!p) return ws;
  return /^(\/|[A-Za-z]:)/.test(p) ? p : (ws ? ws + '/' + p : p);
}

async function paoRunPython(code, timeoutSec = 60) {
  const P = window.PAO || null;
  /* 앱 저장소에 파일을 쓸 수 있으면 파일 실행, 아니면 heredoc 으로 바로 실행 */
  if (P && P.fileWrite) {
    try {
      const f = paoWsPath('runs/run_' + Date.now() + '.py');
      if (P.fileWrite(f, code)) return paoExec('python3 ' + JSON.stringify(f), '', timeoutSec);
    } catch (e) {}
  }
  return paoExec('python3 - <<\'PYEOF\'\n' + code + '\nPYEOF', '', timeoutSec);
}

function paoTermuxMsg(name, st) {
  const out = ((st.stdout || '') + (st.stderr ? '\n[stderr]\n' + st.stderr : '')).trim();
  return { ok: (st.exitCode === 0), msg: `${name} (exit ${st.exitCode})\n${out}`.slice(0, 900) };
}

/* ---------- 실행 계열 ---------- */
RUN.run_command = async (a, x) => {
  const cmd = String(x.cmd || '').trim();
  if (!cmd) return { ok: false, msg: '실행할 명령어가 없어요.' };
  try { const st = await paoTermux(cmd, Math.min(300, Number(x.timeout) || 60)); return paoTermuxMsg('$ ' + cmd, st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.run_python = async (a, x) => {
  const code = String(x.code || '').trim();
  if (!code) return { ok: false, msg: '실행할 코드가 없어요.' };
  try { const st = await paoRunPython(code, Math.min(600, Number(x.timeout) || 60)); return paoTermuxMsg('python', st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.pip_install = async (a, x) => {
  const pkg = String(x.package || '').trim();
  if (!/^[\w.\-=<>\[\],]+$/.test(pkg)) return { ok: false, msg: '패키지 이름이 올바르지 않아요.' };
  try { const st = await paoTermux('pip install ' + pkg, 300); return paoTermuxMsg('pip install ' + pkg, st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.run_pytest = async (a, x) => {
  try { const st = await paoTermux('python3 -m pytest -q ' + (x.path || '.'), 300); return paoTermuxMsg('pytest', st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.env_info = async () => ({ ok: true, msg: PAO_OK ? ('Android 앱 · 작업폴더 ' + paoWsPath('') + (paoHasTermux() ? ' · Termux 연결됨' : ' · Termux 없음')) : '브라우저 모드' });

/* ---------- 파일 계열 ---------- */
RUN.file_write = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 파일을 저장할 수 있어요.' };
  const ok = window.PAO.fileWrite(paoWsPath(x.path), String(x.content == null ? '' : x.content));
  return ok ? { ok: true, msg: `저장 완료: ${x.path}` } : { ok: false, msg: '저장 실패' };
};
RUN.file_append = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 파일을 저장할 수 있어요.' };
  const cur = window.PAO.fileRead(paoWsPath(x.path), 200000) || '';
  const ok = window.PAO.fileWrite(paoWsPath(x.path), cur + String(x.content || '') + '\n');
  return ok ? { ok: true, msg: `덧붙임: ${x.path}` } : { ok: false, msg: '저장 실패' };
};
RUN.file_read = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 파일을 읽을 수 있어요.' };
  const txt = window.PAO.fileRead(paoWsPath(x.path), Math.min(20000, (Number(x.lines) || 200) * 120));
  return txt ? { ok: true, msg: `${x.path}\n${txt.slice(0, 900)}` } : { ok: false, msg: `파일이 없어요: ${x.path}` };
};
RUN.file_list = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 폴더를 볼 수 있어요.' };
  const raw = window.PAO.fileList(paoWsPath(x.path || ''));
  if (!raw) return { ok: true, msg: '폴더가 비어 있어요.' };
  const rows = raw.trim().split('\n').slice(0, 40).map(l => {
    const [size, name] = l.split('\t');
    return (size === 'DIR' ? '📁 ' : '📄 ') + name + (size === 'DIR' ? '' : ` (${size}B)`);
  });
  return { ok: true, msg: rows.join('\n') };
};
RUN.file_mkdir = async (a, x) => {
  try { const st = await paoTermux('mkdir -p ' + JSON.stringify(paoWsPath(x.path)), 30); return { ok: st.exitCode === 0, msg: `폴더: ${x.path}` }; }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.file_delete = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 삭제할 수 있어요.' };
  const ok = window.PAO.fileDelete(paoWsPath(x.path));
  return ok ? { ok: true, msg: `삭제: ${x.path}` } : { ok: false, msg: `없는 경로예요: ${x.path}` };
};
RUN.file_info = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 볼 수 있어요.' };
  const txt = window.PAO.fileRead(paoWsPath(x.path), 4);
  return { ok: true, msg: `${x.path} · ${txt.length > 0 ? '읽기 가능' : '비어 있거나 없음'} · ${paoWsPath(x.path)}` };
};

/* ---------- 미리보기 ---------- */
RUN.preview_html = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 미리보기를 열 수 있어요.' };
  const f = paoWsPath('preview/' + (x.name || 'preview') + '.html');
  const html = String(x.html || '');
  const code = html.includes('<') ? html : `<!doctype html><meta charset="utf-8"><pre>${html}</pre>`;
  if (!window.PAO.fileWrite(f, code)) return { ok: false, msg: '저장 실패' };
  const opened = window.PAO.openExternal(f);
  return { ok: true, msg: (opened ? '미리보기 열었어요: ' : '미리보기 저장: ') + f };
};
RUN.preview_file = async (a, x) => {
  if (!PAO_OK) return { ok: false, msg: '앱에서만 열 수 있어요.' };
  const opened = window.PAO.openExternal(paoWsPath(x.path));
  return { ok: opened, msg: opened ? `열었어요: ${x.path}` : '열기 실패' };
};

/* ---------- 깃 ---------- */
RUN.git_status = async (a, x) => {
  try { const st = await paoTermux('git status --short --branch', 30); return paoTermuxMsg('git status', st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.git_diff = async (a, x) => {
  try { const st = await paoTermux('git diff --stat', 30); return paoTermuxMsg('git diff', st); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.git_commit = async (a, x) => {
  try {
    const st = await paoTermux('git add -A && git commit -m ' + JSON.stringify(String(x.message || 'update')), 60);
    return paoTermuxMsg('git commit', st);
  } catch (e) { return { ok: false, msg: String(e.message || e) }; }
};


function findTask(ref) {
  if (!WORLD.tasks.length) return null;
  const s = String(ref == null ? '' : ref).trim();
  if (/^\d+$/.test(s)) { const hit = WORLD.tasks.find(t => t.id === Number(s)); if (hit) return hit; }
  const byTitle = WORLD.tasks.find(t => s && t.title.toLowerCase().includes(s.toLowerCase()));
  return byTitle || WORLD.tasks[0];
}

/* ------------------------------ 계획 엔진 ------------------------------ */
function argFor(tool, p, text, m) {
  const name = p[0];
  if (name === 'agent' || name === 'who') { const hit = findAgentIn(text); return hit ? hit.name : null; }
  if (name === 'query') {
    const qq = text.match(/(?:에서|중에서)\s*([\w가-힣]+)/);
    if (qq) return qq[1];
    const q3 = text.match(/(?:검색|찾아|find)\s*:?\s*(.+)$/);
    if (q3) return q3[1].trim();
  }
  if (name === 'x' && m && m[1] != null) return Math.round(Number(m[1]));
  if (name === 'y' && m && m[2] != null) return Math.round(Number(m[2]));
  if (name === 'mood') return MOODS.find(x => text.includes(x)) || null;
  if (name === 'priority') return PRIORITIES.find(x => text.includes(x)) || null;
  if (['minutes', 'n', 'count', 'level'].includes(name)) { const v = firstNum(text); return v == null ? p[4] : Math.round(v); }
  if (['x', 'y', 'id', 'pr', 'ticket', 'task', 'meeting'].includes(name)) { const v = firstNum(text); return v == null ? p[4] : v; }
  if (name === 'at') {
    const tm = text.match(/(\d{1,2})\s*(?:시|:)\s*(\d{2})?/);
    return tm ? `${pad2(Number(tm[1]))}:${tm[2] || '00'}` : p[4];
  }
  if (name === 'expr') { const ex = text.match(/[\d.+\-*/() ]{3,}/); return ex ? ex[0].trim() : p[4]; }
  const q = text.match(/['"“”‘’](.+?)['"“”‘’]/);
  if (q) return q[1];
  if (name === 'question') {
    const q2 = text.match(/(?:물어|질문)\s*(?:봐|해|:)?\s*(.+)/);
    if (q2) return q2[1].trim();
  }
  return stripTriggers(text) || p[4] || null;
}


/* =========================================================================
   직업별 업무 라우팅 — 코드 작업은 거의 항상 팀원에게 배정한다
   ========================================================================= */
const TEAM_ROUTES = [
  ['백엔드', ['API','api','서버','DB','db','쿼리','엔드포인트','로그인','결제','웹훅','마이그레이션','크론'], ['백엔드 엔지니어']],
  ['프론트엔드', ['UI','ui','화면','버튼','레이아웃','CSS','css','스타일','컴포넌트','프론트','페이지','모달'], ['프론트엔드 엔지니어','디자이너']],
  ['테스트', ['테스트','버그','QA','qa','재현','검증','리그레션','커버리지'], ['QA 엔지니어']],
  ['배포', ['배포','CI','ci','CD','도커','docker','파이프라인','모니터링','릴리스'], ['DevOps']],
  ['데이터', ['데이터','지표','분석','리포트','SQL','sql','대시보드','집계','통계'], ['데이터 분석가']],
  ['모바일', ['앱','안드로이드','android','iOS','ios','모바일','APK','apk','웹뷰'], ['모바일 개발자']],
  ['ML', ['모델','학습','추론','프롬프트','임베딩','LLM','llm','파인튜닝'], ['ML 엔지니어']],
  ['보안', ['보안','권한','토큰','취약','암호','해시','시크릿'], ['보안 엔지니어']],
  ['문서', ['문서','README','readme','가이드','주석','설명서','튜토리얼'], ['테크니컬 라이터']],
  ['디자인', ['디자인','색','여백','아이콘','폰트','시안','스프라이트'], ['디자이너']],
  ['마케팅', ['마케팅','문구','광고','카피','SNS','sns','랜딩','홍보'], ['마케터']],
  ['고객지원', ['문의','고객','장애 대응','응대','환불'], ['고객지원']],
  ['리서치', ['조사','리서치','근거','자료','벤치마크'], ['리서처']],
  ['채용', ['채용','온보딩','평가','컨디션','면접'], ['HR 매니저']],
  ['영업', ['영업','제안서','견적','고객사'], ['영업']],
  ['사운드', ['사운드','음악','효과음','오디오','BGM','bgm'], ['사운드 디자이너']],
  ['기획', ['기획','일정','로드맵','우선순위','스프린트','요구사항'], ['PM']],
];
const CODE_VERBS = ['구현','만들어','작성해','고쳐','수정해','리팩터','리팩토링','추가해','붙여','짜줘',
  '개발해','연동해','연결해','테스트해','검증해','배포해','커밋','리뷰','최적화','디버그','에러','버그',
  '정리','점검','개선','보완','올려','정비','고도화'];
const CODE_NOUNS = ['코드','함수','클래스','모듈','API','api','버그','테스트','빌드','배포','리팩터',
  '쿼리','스키마','엔드포인트','UI','화면','컴포넌트','스크립트','패치','릴리스','커밋','PR','pr'];
const NOT_CODE = ['커피','인사','농담','기분','점심','공지'];

function routeFor(text) {
  const low = String(text || '');
  let best = { hits: 0, kind: '일반', roles: [] };
  for (const [kind, keys, roles] of TEAM_ROUTES) {
    const hits = keys.reduce((n, k) => n + (low.includes(k) ? 1 : 0), 0);
    if (hits > best.hits) best = { hits, kind, roles };
  }
  return best;
}
function isCodeWork(text) {
  const low = String(text || '');
  if (NOT_CODE.some(x => low.includes(x))) return false;
  const v = CODE_VERBS.reduce((n, x) => n + (low.includes(x) ? 1 : 0), 0);
  const nn = CODE_NOUNS.reduce((n, x) => n + (low.includes(x) ? 1 : 0), 0);
  return (v >= 1 && nn >= 1) || v >= 2;
}
function openTaskCount(name) {
  return (WORLD.tasks || []).filter(t => t.owner === name && !t.done).length;
}
function pickTeammate(caller, text) {
  const { kind, roles } = routeFor(text);
  const pool = (typeof agents !== 'undefined' ? agents : []).filter(a => a !== caller);
  if (!pool.length) return { tgt: null, kind, why: '배정할 동료가 없어요.' };
  for (const role of roles) {
    const cand = pool.filter(a => a.role === role).sort((x, y) => openTaskCount(x.name) - openTaskCount(y.name));
    if (cand.length) return { tgt: cand[0], kind, why: role + ' 담당' };
  }
  if (caller && roles.includes(caller.role)) return { tgt: caller, kind, why: '본인 담당' };
  const devs = pool.filter(a => /엔지니어|개발|DevOps/.test(a.role))
    .sort((x, y) => openTaskCount(x.name) - openTaskCount(y.name));
  if (!devs.length) return { tgt: caller || null, kind, why: '담당 없음(본인 처리)' };
  return { tgt: devs[0], kind, why: '개발 담당(직업 미지정)' };
}
function autoDelegateArgs(caller, text) {
  if (!isCodeWork(text)) return null;
  const { tgt, kind } = pickTeammate(caller, text);
  if (!tgt || tgt === caller) return null;
  if (kind !== '일반' && tgt.role === caller.role) return null;
  return { task: String(text).slice(0, 60), to: tgt.name, priority: '보통' };
}

/* 도구: delegate_work */
RUN.delegate_work = (a, x) => {
  const task = String(x.task || '').trim().slice(0, 60) || '새 업무';
  let tgt = null, why = '지정';
  if (x.to) { tgt = findAgent(x.to, null); }
  if (!tgt) { const r = pickTeammate(a, task); tgt = r.tgt; why = r.why; }
  if (!tgt || tgt === a) return { ok: false, msg: '배정할 동료를 찾지 못했어요.' };
  const { kind } = routeFor(task);
  const item = { id: WORLD.taskNo++, title: task, priority: x.priority || '보통', owner: tgt.name, done: false, by: a.name, kind };
  WORLD.tasks.push(item);
  tgt.state = 'work'; tgt.pose = 'sit'; tgt.timer = 8;
  a.say(`${tgt.name}님, '${task}' 부탁드려요. (${why})`, 7);
  tgt.say(`네, ${kind} 건은 제가 맡을게요.`, 7);
  WORLD.notice = `${a.name} → ${tgt.name} : ${task}`; WORLD.noticeT = 5;
  return { ok: true, msg: `${tgt.name}(${tgt.role}) ← #${item.id} ${task} · ${kind} · ${item.priority}` };
};


/* 도구: dispatch_orders — 상사가 직원들에게 명령을 내린다 */
function splitGoal(caller, goal) {
  const text = String(goal || '').trim();
  const parts = [];
  const push = (name, title) => { if (name && title && !parts.some(p => p.to === name)) parts.push({ to: name, title: title.slice(0, 70) }); };
  // 1) 직업별 키워드로 나누기
  const rules = [
    [/api|서버|db|데이터베이스|쿼리|백엔드|로그인|결제|인증/i, '백엔드 엔지니어'],
    [/ui|화면|버튼|디자인|색|레이아웃|css|스타일/i, '프론트엔드 엔지니어'],
    [/테스트|버그|검증|qa|오류|에러/i, 'QA 엔지니어'],
    [/배포|서버 ?올리|도커|ci|릴리즈|운영/i, 'DevOps'],
    [/데이터|분석|지표|통계|리포트/i, '데이터 분석가'],
    [/안드로이드|모바일|앱|apk|ios/i, '모바일 개발자'],
    [/문서|가이드|readme|설명서|정리/i, '테크니컬 라이터'],
    [/보안|권한|취약|암호화/i, '보안 엔지니어'],
    [/마케팅|홍보|광고|sns/i, '마케터'],
    [/회의|일정|계획|우선순위/i, 'PM']
  ];
  const hits = rules.filter(([re]) => re.test(text)).map(([, role]) => role);
  for (const role of hits.slice(0, 4)) {
    const who = agents.find(x => x.role === role && x !== caller) ||
                agents.find(x => x.role.indexOf(role.split(' ')[0]) >= 0 && x !== caller);
    if (who) push(who.name, text);
  }
  // 2) 아무도 못 찾으면 가장 한가한 직원 2명에게
  if (!parts.length) {
    /* 키워드가 없으면 실제 개발 직군 3명에게 역할별 파트로 나눠 배정 */
    const prefer = ['백엔드 엔지니어', '프론트엔드 엔지니어', 'QA 엔지니어', '디자이너', 'DevOps', '모바일 개발자'];
    let pool = prefer.map(r => agents.find(x => x.role === r && x !== caller)).filter(Boolean);
    if (!pool.length) pool = agents.filter(x => x !== caller).slice(0, 2);
    pool.slice(0, 3).forEach(x => push(x.name, `${text} · ${x.role} 파트`));
  }
  return parts;
}

const ROLE_SPEC = {
  '백엔드 엔지니어': ['요구사항을 API 계약(경로·메서드·요청/응답 스키마)으로 정리', 'DB 스키마와 마이그레이션 작성', '핵심 로직 구현(검증·에러 처리 포함)', '로그·모니터링 포인트 추가', '단위 테스트와 curl 예시로 검증'],
  '프론트엔드 엔지니어': ['화면 흐름(와이어프레임)과 상태 정의', '컴포넌트 구조와 스타일 작성', 'API 연동과 로딩·에러·빈 상태 처리', '반응형/모바일 레이아웃 점검', '접근성(키보드·라벨) 확인'],
  'QA 엔지니어': ['핵심 시나리오와 경계값 목록 작성', '수동 테스트 케이스 실행', '버그 재현 절차와 로그 정리', '회귀 테스트 체크리스트 갱신', '릴리스 판정 의견 작성'],
  'DevOps': ['빌드·배포 스크립트 점검', '환경 변수와 시크릿 분리 확인', '헬스체크와 롤백 절차 문서화', '로그 수집·알림 설정', '배포 후 스모크 테스트'],
  '데이터 분석가': ['필요 지표와 데이터 소스 정의', '쿼리 작성 및 데이터 정합성 확인', '대시보드/리포트 형태로 정리', '인사이트 3줄 요약', '재현 가능한 스크립트 저장'],
  'PM': ['요구사항을 작업 단위로 분해', '우선순위와 일정 정리', '담당자별 인수인계 문서 작성', '리스크와 의존성 정리', '진행 상황 추적 항목 정의'],
  '디자이너': ['레퍼런스 수집과 무드 정리', '레이아웃 시안 작성', '컬러·타이포 토큰 정의', '컴포넌트 상태(기본/호버/비활성) 정의', '개발 인수인계 노트 작성'],
  '모바일 개발자': ['화면 구조와 네비게이션 설계', 'API 연동과 캐시 처리', '권한·파일 접근 처리', '오프라인/에러 상태 처리', '실기기 테스트'],
  '보안 엔지니어': ['입력 검증·인증 흐름 점검', '민감정보 저장·전송 확인', '취약점 후보 목록화', '완화 조치 적용', '점검 결과 보고'],
  '테크니컬 라이터': ['대상 독자와 목차 정의', '사용 흐름 단계별 작성', '예제 코드·스크린샷 추가', '용어 통일 검토', '리뷰 반영'],
  '마케터': ['타깃과 메시지 정의', '채널별 카피 초안', '랜딩 문구·CTA 정리', '측정 지표 설정', 'A/B 테스트안 제안'],
  'ML 엔지니어': ['데이터 준비와 전처리', '모델 선택과 학습 설정', '평가 지표와 검증', '추론 경로 최적화', '결과 리포트'],
  '상사(팀장)': ['목표를 작업 단위로 쪼개기', '담당자 배정과 우선순위', '마일스톤과 보고 시점 정의', '리스크 점검', '결과 취합·보고']
};
function deliverableFor(role){
  const map={'백엔드 엔지니어':'API 코드 + 스키마/마이그레이션 + 테스트','프론트엔드 엔지니어':'화면 컴포넌트 코드 + 스타일 + 동작 확인 캡처','QA 엔지니어':'테스트 케이스 목록 + 버그 리포트','DevOps':'배포 스크립트/체크리스트 + 스모크 테스트 결과','데이터 분석가':'쿼리/스크립트 + 지표 요약','PM':'작업 분해표 + 일정표','디자이너':'시안 + 디자인 토큰','모바일 개발자':'앱 화면 코드 + 실기기 테스트 결과','보안 엔지니어':'점검 리포트 + 완화 패치','테크니컬 라이터':'문서 초안','마케터':'카피 세트 + 지표안','ML 엔지니어':'학습/평가 스크립트 + 결과','상사(팀장)':'배정표 + 진행 보고'};
  return map[role]||'코드/문서 산출물 + 검증 결과';
}
function criteriaFor(role){
  const map={'백엔드 엔지니어':'요청/응답 스키마대로 동작하고 에러 케이스가 처리됨','프론트엔드 엔지니어':'주요 화면이 데이터와 함께 렌더되고 로딩/에러 상태가 보임','QA 엔지니어':'핵심 시나리오 통과/실패가 표로 정리됨','DevOps':'배포 후 헬스체크 통과','데이터 분석가':'지표 수치가 원본과 일치','PM':'모든 작업에 담당·기한이 있음','디자이너':'시안과 토큰이 개발에 그대로 적용 가능','모바일 개발자':'실기기에서 크래시 없이 동작','보안 엔지니어':'치명 취약점 0건 또는 완화 완료','테크니컬 라이터':'따라 하면 재현되는 문서','마케터':'채널별 카피 확정','ML 엔지니어':'검증 지표 개선 확인','상사(팀장)':'배정 결과와 진행 상황 보고 완료'};
  return map[role]||'동작 확인과 결과 보고 완료';
}
/* 아주 상세한 배정 지시서 생성 */
function detailSpec(goal, role, name, title){
  const steps=(ROLE_SPEC[role]||['요구사항 정리','설계','구현','검증','보고']);
  const lines=[
    `[업무 지시서 #${WORLD.taskNo||0}] ${title}`,
    `• 목표: ${goal}`,
    `• 담당: ${name} (${role})`,
    `• 세부 작업:`,
    ...steps.map((x,i)=>`   ${i+1}) ${x}`),
    `• 산출물: ${deliverableFor(role)}`,
    `• 완료 기준: ${criteriaFor(role)}`,
    `• 보고: 끝나면 결과 요약·변경 파일·실행 명령을 complete_task로 보고`
  ];
  return lines.join('\n');
}

function isBossRole(a) { return /상사|팀장|리드|매니저|PM|기획|총괄/.test((a && a.role) || ''); }
function openCount(tgt) { return agentOpenTasks(tgt).length; }
function totalOpen() { return (WORLD.tasks || []).filter(t => t && !t.done).length; }
function normTitle(t) { return String(t || '').replace(/[^\w가-힣]/g, '').slice(0, 24); }
function cleanTitle(raw, fallback) {
  let t = String(raw || '').replace(/\s+/g, ' ').trim();
  t = t.replace(/^다음 지시서[^.]*[.。]?\s*/g, '').replace(/지금 실제로 수행해[^.]*[.。]?\s*/gi, '');
  t = t.replace(/반드시 도구[^.]*[.。]?\s*/gi, '').replace(/끝나면 complete_task[^.]*[.。]?\s*/gi, '');
  t = t.split(/[.。\n]/)[0].trim();
  if (!t) t = String(fallback || '업무');
  return t.slice(0, 40);
}

const MAX_OPEN_TOTAL = 24;      /* 사무실 전체 동시 진행 상한 */
const MAX_OPEN_PER_AGENT = 4;   /* 직원 1명당 동시 진행 상한 */
const MAX_DEPTH = 1;            /* 상사(0) → 직원(1)까지만 배정 허용 */

RUN.dispatch_orders = (a, x) => {
  if (!isBossRole(a)) {
    const c = { tool: 'dispatch_orders', ok: false, msg: '배정은 상사만 할 수 있어요. 지시서는 직접 처리합니다.', at: nowHM(), agent: a.name, args: x };
    WORLD.log.push(c);
    return c;
  }
  const depth = Number(x.depth || 0);
  if (depth > MAX_DEPTH) {
    const c = { tool: 'dispatch_orders', ok: false, msg: '배정 단계가 너무 깊어요(상사 → 직원까지만).', at: nowHM(), agent: a.name, args: x };
    WORLD.log.push(c);
    return c;
  }
  let orders = Array.isArray(x.orders) ? x.orders.filter(o => o && (o.to || o.name)) : [];
  if (!orders.length) orders = splitGoal(a, x.goal || x.task || '');
  if (!orders.length) return { ok: false, msg: '지시할 직원을 찾지 못했어요.' };
  const done = [];
  const skipped = [];
  for (const o of orders.slice(0, 6)) {
    if (totalOpen() >= MAX_OPEN_TOTAL) { skipped.push('전체 진행 상한'); break; }
    const tgt = findAgent(o.to || o.name, null);
    if (!tgt || tgt === a) continue;
    if (openCount(tgt) >= MAX_OPEN_PER_AGENT) { skipped.push(`${tgt.name} 상한`); continue; }
    const title = cleanTitle(o.title || o.task, x.goal || '업무');
    const dupKey = normTitle(title);
    if ((tgt.tasks || []).some(t => t && !t.done && normTitle(t.title) === dupKey)) { skipped.push(`${tgt.name} 중복`); continue; }
    const goal = String(o.desc || x.goal || title);
    const spec = detailSpec(goal, tgt.role, tgt.name, title);
    const item = { id: WORLD.taskNo++, title, priority: o.priority || '높음', owner: tgt.name, done: false, by: a.name, kind: '지시', desc: spec, depth: depth + 1 };
    WORLD.tasks.push(item);
    tgt.tasks = tgt.tasks || [];
    tgt.tasks.push(item);
    try { tgt.history.push({ role: 'user', content: spec, at: Date.now() }); } catch (e) {}
    tgt.state = 'work'; tgt.pose = 'sit'; tgt.timer = 9; tgt.paused = false;
    tgt.say(`상사 지시: ${title}`, 7);
    done.push(`${tgt.name}(${tgt.role}) ← #${item.id} ${title}`);
  }
  if (!done.length) {
    const c = { tool: 'dispatch_orders', ok: false, msg: '새로 배정하지 않았어요' + (skipped.length ? ` (${skipped.join(', ')})` : ''), at: nowHM(), agent: a.name, args: x };
    WORLD.log.push(c);
    return c;
  }
  a.say(`지시 완료! ${done.length}명에게 맡겼어요.`, 7);
  WORLD.notice = `${a.name} 지시 → ${done.length}명`; WORLD.noticeT = 5;
  return { ok: true, msg: '상사 지시: ' + done.join(' / ') };
};

function planTools(text, limit = 3) {
  const src = String(text || '');
  if (!src) return [];
  const scored = [];
  for (const t of TOOL_META) {
    let best = null;
    for (const pat of t.tr) {
      let re; try { re = new RegExp(pat, 'i'); } catch (e) { continue; }
      const m = src.match(re);
      if (m) { best = m; break; }
    }
    if (best) {
      let score = best[0].length * 2 + t.tr.length;
      if (t.n === 'say' && /['"“”‘’]/.test(src)) score += 40;
      scored.push({ score, t, m: best });
    }
  }
  if (!scored.length) return [];
  scored.sort((x, y) => y.score - x.score);
  if (scored[0].t.n === 'say' && /['"“”‘’]/.test(src)) {
    const t = scored[0].t, args = {};
    for (const p of TPAR(t)) { const v = argFor(t, p, src, scored[0].m); if (v != null) args[p[0]] = v; }
    return [[t.n, args]];
  }
  const out = [], used = new Set();
  for (const s of scored) {
    if (used.has(s.t.n)) continue;
    if (out.length && s.t.c === '대화' && out.some(o => (TOOL_META.find(x => x.n === o[0]) || {}).c === '대화')) continue;
    used.add(s.t.n);
    const args = {};
    for (const p of s.t.p) { const v = argFor(s.t, p, src, s.m); if (v != null) args[p[0]] = v; }
    out.push([s.t.n, args]);
    if (out.length >= limit) break;
  }
  return out;
}

/* ------------------------------ 실행 엔진 ------------------------------ */
function execTool(a, name, args) {
  const meta = TOOL_META.find(t => t.n === name);
  const at = nowHM();
  if (!meta || !RUN[name]) {
    const c = { tool: name, ok: false, msg: '그런 도구는 없어요: ' + name, at, agent: a.name };
    WORLD.log.push(c); return c;
  }
  const clean = {};
  const params = Array.isArray(meta.p) ? meta.p : [];
  if (!params.length) { for (const k in (args || {})) clean[k] = args[k]; }
  for (const p of params) {
    let v = args ? args[p[0]] : null;
    if (v == null || (typeof v === 'string' && !v.trim())) { if (p[4] != null) clean[p[0]] = p[4]; continue; }
    if (p[1] === 'int') { const n = parseInt(v, 10); clean[p[0]] = isNaN(n) ? (p[4] ?? 0) : n; }
    else if (p[1] === 'float') { const n = parseFloat(v); clean[p[0]] = isNaN(n) ? (p[4] ?? 0) : n; }
    else if (p[1] === 'bool') clean[p[0]] = ['1', 'true', 'yes', 'y', '네'].includes(String(v).toLowerCase());
    else if (p[1] === 'enum' && p[5].length && !p[5].includes(v)) clean[p[0]] = p[4] ?? p[5][0];
    else {
      const sv = String(v).trim();
      /* '값' 같은 안내문이 실제 인자로 들어오는 것을 막는다 */
      clean[p[0]] = /^(값|예|선택|예:|예시)$/.test(sv) ? '' : sv;
    }
  }
  let res;
  try { res = RUN[name](a, clean); } catch (e) { res = { ok: false, msg: '도구 실행 중 문제가 생겼어요.' }; }
  if (res && typeof res.then === 'function') {
    return res.then(r => {
      const c = { tool: name, ok: !!(r && r.ok), msg: (r && r.msg) || '완료했어요.', at, agent: a.name, args: clean };
      WORLD.log.push(c); if (WORLD.log.length > 200) WORLD.log.splice(0, 100);
      a.act = { at: Date.now(), tool: name, busy: false, src: (typeof loadAI==='function'?(loadAI().provider||'embedded'):'') };
      WORLD.notice = (c.ok ? '✅ ' : '⚠️ ') + c.msg; WORLD.noticeT = 4;
      return c;
    });
  }
  res = res || { ok: true, msg: '완료했어요.' };
  const c = { tool: name, ok: !!res.ok, msg: res.msg || '완료했어요.', at, agent: a.name, args: clean };
  WORLD.log.push(c); if (WORLD.log.length > 200) WORLD.log.splice(0, 100);
  a.act = { at: Date.now(), tool: name, busy: false, src: (typeof loadAI==='function'?(loadAI().provider||'embedded'):'') };
  WORLD.notice = (c.ok ? '✅ ' : '⚠️ ') + c.msg; WORLD.noticeT = 4;
  return c;
}

const FALLBACK_TEXT = { text: '잠깐 다들 수고했어요!', question: '지금 뭐 하고 있어요?', title: '새 업무',
  topic: '정기 회의', what: '일반 작업', query: '배포', expr: '12*8', content: '메모', note: '메모',
  message: '안녕하세요', task: 1, meeting: 1, ticket: 1, pr: 1 };
function defaultArgs(t, a) {
  const out = {};
  for (const p of TPAR(t)) {
    if (p[4] != null) { out[p[0]] = p[4]; continue; }
    const n = p[0];
    if (n === 'agent' || n === 'who') { const o = agents.find(x => x !== a); out[n] = o ? o.name : a.name; }
    else if (n === 'x') out[n] = 12;
    else if (n === 'y') out[n] = 8;
    else if (['minutes', 'n', 'count', 'level'].includes(n)) out[n] = 10;
    else if (n === 'mood') out[n] = '신남';
    else if (n === 'priority') out[n] = '높음';
    else if (n === 'env') out[n] = 'stage';
    else if (n === 'only_open') out[n] = true;
    else if (n === 'at') out[n] = '15:00';
    else out[n] = FALLBACK_TEXT[n] != null ? FALLBACK_TEXT[n] : '';
  }
  return out;
}

const TOOL_RULES = `너는 픽셀 오피스에서 실제로 일하는 AI 직원이다. 아래 도구는 진짜로 실행된다.
[필수] 어떤 답변을 하든 반드시 1개 이상의 도구를 호출한다. 도구 없이 말로만 끝내지 않는다.
[배정] 업무를 맡길 때는 담당자마다 목표·세부 단계·산출물·완료 기준을 구체적으로 써서 지시한다.

[절대 규칙]
1) 실행·조회·배정·생성은 반드시 도구로 한다. 말로만 "했습니다"라고 하지 않는다.
2) 도구는 한 번에 하나씩, JSON 한 줄로만 출력한다: {"tool":"도구이름","args":{...}}
   예) {"tool":"create_task","args":{"title":"로그인 500 수정","priority":"높음"}}
3) 도구 결과가 오면 다음 도구를 이어서 쓸 수 있다. 필요한 만큼 **연속으로** 사용한다(최대 5회).
4) 일(업무)은 반드시 도구로 시킨다:
   - 남에게 맡길 때 → delegate_work (직업별 자동 배정)
   - 상사가 팀에 지시할 때 → dispatch_orders
   - 내가 직접 처리할 일 → create_task 로 등록 후 start_focus
5) 동료와 대화할 때 → talk_to_agent (질문·전달·회의 요청 모두)
6) 도구가 전혀 필요 없을 때만 {"reply":"한국어 존댓말 1~3문장"} 을 출력한다.
7) 없는 도구를 지어내지 않는다. 실패하면 다른 도구로 다시 시도한다.`;

function toolSchema() {
  return TOOL_META.filter(t => RUN[t.n]).map(t => ({
    type: 'function',
    function: {
      name: t.n, description: t.d,
      parameters: {
        type: 'object',
        properties: Object.fromEntries(TPAR(t).map(p => [p[0], {
          type: p[1] === 'int' ? 'integer' : p[1] === 'float' ? 'number' : p[1] === 'bool' ? 'boolean' : 'string',
          description: p[2], ...(p[5] ? { enum: p[5] } : {})
        }])),
        required: TPAR(t).filter(p => p[3]).map(p => p[0])
      }
    }
  }));
}

function toolCatalog() {
  return TOOL_CATS.map(c => '[' + c + ']\n' + TOOL_META.filter(t => t.c === c).map(t => `- ${t.n}: ${t.d}`).join('\n')).join('\n');
}
function buildToolMessages(a, text, obs, att) {
  const sys = `${TOOL_RULES}\n\n[사용 가능한 도구 ${TOOL_META.length}개]\n${toolCatalog()}\n\n너의 이름은 ${a.name}, 직책은 ${a.role}. 성격: ${a.persona}. 지금 상태: ${a.stateLabel()}.`;
  const msgs = [{ role: 'system', content: sys }];
  a.history.filter(m => m.role === 'user' || m.role === 'assistant').slice(-8).forEach(m => msgs.push({ role: m.role, content: m.content }));
  msgs.push({ role: 'user', content: text });
  try{ if(typeof withAttachments==='function') withAttachments(msgs, att, (loadAI().provider||'embedded')); }catch(e){}
  if (obs) msgs.push({ role: 'user', content: `[방금 실행한 도구 결과]\n${obs}\n이 결과를 자연스럽게 1~3문장으로 전달해. 필요하면 도구를 더 써도 된다.` });
  return msgs;
}
function parseJSONLoose(raw) {
  if (!raw) return null;
  const t = String(raw).replace(/^```(?:json)?\s*/i, '').replace(/```$/, '');
  let start = t.indexOf('{');
  while (start !== -1) {
    let depth = 0, inStr = false, esc = false;
    for (let i = start; i < t.length; i++) {
      const ch = t[i];
      if (inStr) {
        if (esc) esc = false;
        else if (ch === '\\') esc = true;
        else if (ch === '"') inStr = false;
        continue;
      }
      if (ch === '"') inStr = true;
      else if (ch === '{') depth++;
      else if (ch === '}') {
        depth--;
        if (depth === 0) {
          try { return JSON.parse(t.slice(start, i + 1)); } catch (e) { break; }
        }
      }
    }
    start = t.indexOf('{', start + 1);
  }
  return null;
}
function toolNameSet(){ return new Set(TOOL_META.map(t=>t.n)); }

/* 모델이 <도구이름>...</도구이름> 형태로 보낸 호출을 인식 */
function xmlToolCalls(raw){
  const names=toolNameSet(), out=[];
  const re=/<\s*([a-zA-Z_][\w]*)\s*>([\s\S]*?)<\s*\/\s*\1\s*>/g;
  let m;
  while((m=re.exec(raw))){
    const n=m[1].toLowerCase();
    if(!names.has(n)) continue;
    const inner=m[2].trim();
    let args=parseJSONLoose(inner);
    if(!args || typeof args!=='object' || Array.isArray(args)) args=null;
    if(!args){
      const meta=TOOL_META.find(t=>t.n===n);
      const first=(meta&&meta.p&&meta.p[0]&&meta.p[0][0])||'text';
      args={}; args[first]=inner.replace(/<[^>]+>/g,'').trim().slice(0,600);
    }
    out.push([n,args]);
  }
  const re2=/<\s*([a-zA-Z_][\w]*)\s*\/>/g;
  while((m=re2.exec(raw))){ const n=m[1].toLowerCase(); if(names.has(n)) out.push([n,{}]); }
  return out;
}

/* 채팅에 보이는 글에서 도구 호출 흔적을 제거 */
function stripToolMarkup(text){
  const names=toolNameSet();
  let t=String(text||'');
  t=t.replace(/<\s*([a-zA-Z_][\w]*)\s*>([\s\S]*?)<\s*\/\s*\1\s*>/g,(mm,n)=>names.has(n.toLowerCase())?'':mm);
  t=t.replace(/<\s*\/?(?:tool|tools|function|tool_call|invoke|parameter)[^>]*>/gi,'');
  t=t.replace(/^\s*[<{].*$/gm,(line)=>(/[가-힣]/.test(line)&&!/^\s*[<{]\s*"?tool/i.test(line))?line.replace(/[<>{}\[\]]/g,'').trim():'');
  t=t.replace(/\{\s*"(?:tool|name)"\s*:[\s\S]*$/,'');
  return t.replace(/\n{3,}/g,'\n\n').trim();
}

function parseTurn(raw) {
  const obj = parseJSONLoose(raw);
  if (obj) {
    for (const k of ['reply', 'answer', 'message', 'say', 'text']) if (typeof obj[k] === 'string' && obj[k].trim()) return { kind: 'reply', value: obj[k].trim() };
    if (Array.isArray(obj.tools)) {
      const calls = obj.tools.filter(o => o && (o.tool || o.name)).map(o => [o.tool || o.name, o.args || o.arguments || {}]);
      if (calls.length) return { kind: 'calls', value: calls };
    }
    if (obj.tool || obj.name) return { kind: 'calls', value: [[obj.tool || obj.name, obj.args || obj.arguments || {}]] };
  }
  const xc = xmlToolCalls(raw);
  if (xc.length) return { kind: 'calls', value: xc };
  let clean = String(raw || '').trim().replace(/^```(?:json|text)?\s*|\s*```$/g, '');
  clean = clean.replace(/^(관찰|observation|assistant)\s*[:：]\s*/i, '').replace(/\{\s*"?(tool|tools)"?.*$/s, '').replace(/\*\*/g, '').trim();
  clean = stripToolMarkup(clean);
  if (!clean) clean = '확인했습니다.';
  return { kind: 'reply', value: clean.slice(0, 400) };
}
const obsText = calls => calls.map(c => `- ${c.tool} → ${c.ok ? '성공' : '실패'}: ${c.msg}`).join('\n');
async function runNativeToolLoop(a, text, att) {
  const cfg = loadAI();
  const prov = cfg.provider || 'embedded';
  const supports = ['openrouter', 'groq', 'lmstudio', 'llamacpp'].includes(prov) && (cfg.key || prov === 'lmstudio' || prov === 'llamacpp');
  if (!supports || typeof nativeChat !== 'function') return null;
  const calls = [];
  let msgs = buildToolMessages(a, text, '', att);
  for (let step = 0; step < 5; step++) {
    const out = await nativeChat(msgs, toolSchema());
    if (!out) return null;
    if (out.calls && out.calls.length) {
      const msg = { role: 'assistant', content: out.text || '', tool_calls: out.rawCalls };
      msgs.push(msg);
      for (const c of out.calls) {
        const res = await execTool(a, c.name, c.args || {});
        calls.push(res);
        msgs.push({ role: 'tool', tool_call_id: c.id, content: String(res.msg || '') });
      }
      continue;                       /* 도구 결과를 넣고 다시 모델에게 → 연속 사용 */
    }
    const reply = (out.text || '').trim();
    if (reply) {
      const safe = stripToolMarkup(reply);
      return { reply: ((calls.length ? composeReply(calls) + ' ' : '') + safe.slice(0, 300)).trim(), calls, src: prov };
    }
    break;
  }
  if (calls.length) return { reply: composeReply(calls), calls, src: prov };
  return null;
}

function composeReply(calls) {
  if (!calls.length) return '네, 알겠습니다!';
  const oks = calls.filter(c => c.ok), fails = calls.filter(c => !c.ok);
  if (!oks.length) return fails[0].msg;
  const parts = oks.map(c => c.msg);
  if (fails.length) parts.push(`(참고: ${fails[0].msg})`);
  return parts.join(' ').slice(0, 260);
}

async function runToolsTurn(a, text, att) {
  /* 1) 네이티브 도구 호출(모델 요청에 도구 목록 전달) — 여러 스텝 반복 */
  try {
    const native = await runNativeToolLoop(a, text, att);
    if (native) return native;
  } catch (e) { /* 폴백으로 */ }
  const plan = planTools(text);
  try {
    if (typeof isBoss === 'function' && isBoss(a) && !plan.some(p => p[0] === 'dispatch_orders')) {
      /* 상사에게 말하면 항상 팀원 지시로 이어진다 */
      plan.unshift(['dispatch_orders', { goal: text }]);
    } else {
      const auto = autoDelegateArgs(a, text);     /* 코드 작업은 거의 항상 팀원에게 */
      if (auto) plan.unshift(['delegate_work', auto]);
    }
  } catch (e) {}
  let calls = [];
  const seen = new Set();
  for (const [name, args] of plan) {
    const key = name + JSON.stringify(args || {});
    if (seen.has(key)) continue;
    seen.add(key);
    calls.push(await execTool(a, name, args));
  }
  let reply = '', src = '';
  try {
    let msgs = buildToolMessages(a, text, obsText(calls), att);
    for (let step = 0; step < 2; step++) {
      const r = await askAI(msgs, text);
      src = r.src || src;
      if (!r.text) break;
      const p = parseTurn(r.text);
      if (p.kind === 'calls') {
        const extra = [];
        for (const [name, args] of p.value.slice(0, 3)) {
          if (!RUN[name] || seen.has(name + JSON.stringify(args || {}))) continue;
          seen.add(name + JSON.stringify(args || {}));
          const c = await execTool(a, name, args);
          calls.push(c); extra.push(c);
        }
        if (extra.length) {
          msgs = buildToolMessages(a, text, obsText(calls), att);
          continue;
        }
        reply = composeReply(calls); break;
      }
      reply = p.value || ''; break;
    }
  } catch (e) { /* 오프라인 */ }
  if (calls.length && reply) {
    const leak = calls.some(c => reply.includes(c.tool)) || /^[-*]/.test(reply.trim());
    const want = (calls.filter(c => c.ok).map(c => c.msg).join(' ').match(/\d+/g) || []);
    const got = new Set(reply.match(/\d+/g) || []);
    const onlyInfo = calls.every(c => (TOOL_META.find(t => t.n === c.tool) || {}).c === '정보');
    if (leak || onlyInfo || want.some(n => !got.has(n))) reply = composeReply(calls);
  }
  if (calls.length && (!src || src === 'offline')) reply = composeReply(calls);
  if (!reply) reply = composeReply(calls);
  if (!src && calls.length) src = '도구 실행';
  return { reply, calls, src: src || 'offline' };
}

/* --------------------------- 세계 초기화/틱 --------------------------- */
function initWorld() {
  if (WORLD.seeded) return;
  WORLD.seeded = true;
  const saved = (typeof window !== 'undefined') ? window.SAVED_STATE : null;
  if (saved && Array.isArray(saved.tasks) && saved.tasks.length) {
    WORLD.tasks = saved.tasks;
    WORLD.taskNo = Math.max(0, ...saved.tasks.map(t => t.id || 0)) + 1;
    if (Array.isArray(saved.notes)) WORLD.notes = saved.notes;
    if (Array.isArray(saved.meetings)) WORLD.meetings = saved.meetings;
    if (typeof saved.coffee === 'number') WORLD.coffee = saved.coffee;
  }
  WORLD.builds.push({ no: WORLD.buildNo, ok: true, tests: 42, fail: 0, at: nowHM(), by: 'CI' });
}
function tickWorld(dt) {
  WORLD.t += dt;
  if (WORLD.noticeT > 0) WORLD.noticeT -= dt;
  const base = WORLD.server.up ? 18 + 14 * Math.sin(WORLD.t * 0.11) + rnd(-2, 2) : 0;
  WORLD.server.load = Math.max(1, Math.min(99, Math.round(base)));
  for (const k of Object.keys(WORLD.focus)) {
    const f = WORLD.focus[k];
    if (Date.now() >= f.until) {
      const ag = agents.find(x => String(x.i) === String(k));
      if (ag) ag.say(`집중 ${f.minutes}분 끝! 🎉`);
      delete WORLD.focus[k];
    }
  }
}
function worldBoard() {
  const last = WORLD.builds[WORLD.builds.length - 1];
  return [
    ['빌드', last ? `#${last.no} ${last.ok ? '통과' : '실패'}` : '없음', !!(last && last.ok)],
    ['서버', WORLD.server.up ? WORLD.server.load + '%' : '다운', WORLD.server.up],
    ['커피', WORLD.coffee + '%', WORLD.coffee > 20],
    ['할 일', WORLD.tasks.filter(t => !t.done).length + '개', WORLD.tasks.filter(t => !t.done).length < 6],
    ['회의', WORLD.meetings.length + '건', true],
    ['집중', Object.keys(WORLD.focus).length + '명', true]
  ];
}

/* ------------------------------ 사무실 보드 ------------------------------ */
let _boardAt = 0;
function updateBoard() {
  const now = Date.now();
  if (now - _boardAt < 450) return;
  _boardAt = now;
  const box = document.getElementById('boardRows');
  if (!box) return;
  const rows = worldBoard();
  box.innerHTML = rows.map(([k, v, ok]) =>
    `<div class="brow"><span class="dot${ok ? '' : ' warn'}"></span>${k}<b>${v}</b></div>`).join('');
}

/* ------------------------------ 도구 패널 UI ------------------------------ */
const TP = { cat: '전체', sel: 0, scroll: 0, q: '' };
function tpItems() {
  const q = TP.q.trim().toLowerCase();
  return TOOL_META.filter(t => (TP.cat === '전체' || t.c === TP.cat) &&
    (!q || t.n.toLowerCase().includes(q) || t.d.toLowerCase().includes(q) || t.c.toLowerCase().includes(q)));
}
function openTools() {
  initWorld();
  $('mTools').classList.add('show');
  renderTools();
}
function closeTools() { $('mTools').classList.remove('show'); }
function renderTools() {
  const a = agents[selected];
  const items = tpItems();
  TP.sel = Math.max(0, Math.min(TP.sel, items.length - 1));

  // 분류 칩
  const chips = $('tChips'); chips.innerHTML = '';
  ['전체', ...TOOL_CATS].forEach(c => {
    const n = c === '전체' ? TOOL_META.length : TOOL_META.filter(t => t.c === c).length;
    const b = document.createElement('button');
    b.textContent = `${c} ${n}`;
    if (c === TP.cat) b.className = 'on';
    b.onclick = () => { TP.cat = c; TP.sel = 0; TP.scroll = 0; renderTools(); };
    chips.appendChild(b);
  });

  // 목록
  const list = $('tList'); list.innerHTML = '';
  items.forEach((t, i) => {
    const d = document.createElement('div');
    d.className = 'trow' + (i === TP.sel ? ' on' : '');
    d.innerHTML = `<b>${t.n}</b><span>${t.d}</span>`;
    d.onclick = () => { TP.sel = i; renderTools(); };
    d.ondblclick = () => { runToolFromUI(t.n); };
    list.appendChild(d);
  });
  const cur = items[TP.sel];
  if (cur) { const el = list.children[TP.sel]; if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' }); }

  // 상세
  const det = $('tDetail');
  if (!cur) det.innerHTML = '<div class="note">해당하는 도구가 없어요.</div>';
  else {
    det.innerHTML = `<h3>${cur.n} <em>[${cur.c}]</em></h3>
      <div class="note" style="margin:-2px 0 6px">${CAT_DESC[cur.c] || ''}</div>
      <p>${cur.d}</p>
      <div class="tparams">${TPAR(cur).length ? TPAR(cur).map(p => `<div><code>${p[0]}</code> <span>${p[1]}${p[5] && p[5].length ? ' · ' + p[5].join('/') : ''}</span> <i>${p[3] ? '필수' : '선택'}</i><br><small>${p[2] || ''}</small></div>`).join('') : '<div class="note">인자 없음</div>'}</div>
      ${cur.u ? `<div class="note">예: “${cur.u}”</div>` : ''}`;
  }

  // 로그
  const log = $('tLog');
  log.innerHTML = WORLD.log.slice(-6).reverse().map(c =>
    `<div class="${c.ok ? 'ok' : 'bad'}">${c.at} ${c.ok ? 'OK' : '!!'} ${c.agent}→${c.tool} · ${c.msg}</div>`).join('')
    || '<div class="note">아직 호출 기록이 없어요</div>';
  $('tWho').textContent = a ? `${a.name} · ${a.role}` : '';
}
async function runToolFromUI(name) {
  const a = agents[selected];
  const meta = TOOL_META.find(t => t.n === name);
  if (!a || !meta) return;
  const args = defaultArgs(meta, a);
  $('tRun').disabled = true;
  const c = await execTool(a, name, args);
  $('tRun').disabled = false;
  renderTools();
  if (chatOpen && agents[selected] === a) { a.history.push({ role: 'tool', content: `${c.tool} → ${c.ok ? '성공' : '실패'}: ${c.msg}` }); renderLog(); }
  toast(`${c.ok ? '✅' : '⚠️'} ${c.tool}: ${c.msg}`);
}

document.addEventListener('keydown', e => {
  if (e.key === 't' || e.key === 'T') {
    if (document.activeElement && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
    if ($('mTools').classList.contains('show')) closeTools(); else openTools();
  }
  if (!$('mTools').classList.contains('show')) return;
  if (e.key === 'Escape') { closeTools(); e.preventDefault(); return; }
  const items = tpItems();
  if (e.key === 'ArrowDown') { TP.sel = Math.min(items.length - 1, TP.sel + 1); renderTools(); e.preventDefault(); }
  if (e.key === 'ArrowUp') { TP.sel = Math.max(0, TP.sel - 1); renderTools(); e.preventDefault(); }
  if (e.key === 'Enter') { if (items[TP.sel]) runToolFromUI(items[TP.sel].n); e.preventDefault(); }
});


/* ------------------------------ 초기 연결 ------------------------------ */
try {
  const on = (id, fn) => { const el = document.getElementById(id); if (el) el.onclick = fn; };
  on('btnTools', openTools);
  on('tClose', closeTools);
  on('tDone', closeTools);
  on('tRun', () => { const it = tpItems(); if (it[TP.sel]) runToolFromUI(it[TP.sel].n); });
  const sIn = document.getElementById('tSearch');
  if (sIn) sIn.oninput = e => { TP.q = e.target.value; TP.sel = 0; renderTools(); };
  initWorld();
  updateBoard();
} catch (e) { /* 헤드리스 환경 */ }

/* ---------- 저장된 예전 데모 업무 제거 (복원 이후 실행) ---------- */
function purgeDemoTasks() {
  try {
    const LEGACY_DEMO_TASKS = ['로그인 리팩터링', '모바일 레이아웃 QA', '결제 웹훅 재시도'];
    const isDemo = t => t && LEGACY_DEMO_TASKS.includes(t.title) && !t.by && !t.kind && !t.result;
    const before = (WORLD.tasks || []).length;
    WORLD.tasks = (WORLD.tasks || []).filter(t => !isDemo(t));
    if (typeof agents !== 'undefined') agents.forEach(a => { if (Array.isArray(a.tasks)) a.tasks = a.tasks.filter(t => !isDemo(t)); });
    if (WORLD.tasks.length !== before) { try { saveOfficeState(); } catch (e) {} try { buildRoster(); } catch (e) {} }
    if (typeof agents !== 'undefined') agents.forEach(a => {
      if (!a.act || !a.act.at) {
        const last = (a.history || []).slice().reverse().find(m => m && m.at);
        a.act = { at: last ? last.at : 0, tool: '', busy: false, src: (loadAI().provider || '') };
      }
    });
  } catch (e) {}
}
window.addEventListener('load', () => { setTimeout(purgeDemoTasks, 300); setTimeout(purgeDemoTasks, 1500); });

/* ---------- 저장된 예전 데모 업무 제거 + 실제 활동 시각 복원 ---------- */
try {
  const LEGACY_DEMO_TASKS = ['로그인 리팩터링', '모바일 레이아웃 QA', '결제 웹훅 재시도'];
  const isDemo = t => t && LEGACY_DEMO_TASKS.includes(t.title) && !t.by && !t.kind && !t.result;
  const before = (WORLD.tasks || []).length;
  WORLD.tasks = (WORLD.tasks || []).filter(t => !isDemo(t));
  if (typeof agents !== 'undefined') agents.forEach(a => { if (Array.isArray(a.tasks)) a.tasks = a.tasks.filter(t => !isDemo(t)); });
  if (WORLD.tasks.length !== before) { try { saveOfficeState(); } catch (e) {} try { buildRoster(); } catch (e) {} }
  if (typeof agents !== 'undefined') agents.forEach(a => {
    if (!a.act || !a.act.at) {
      const last = (a.history || []).slice().reverse().find(m => m && m.at);
      a.act = { at: last ? last.at : 0, tool: '', busy: false, src: (loadAI().provider || '') };
    }
  });
} catch (e) {}

/* ---------- 직원별 도구 사용 기록 아코디언 (입력·출력 포함) ---------- */
function escH(v) {
  return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
let ACC_OPEN = {};
try { ACC_OPEN = JSON.parse(storeGet('accopen') || '{}') || {}; } catch (e) { ACC_OPEN = {}; }
function accSave(name, open) {
  ACC_OPEN[name] = !!open;
  try { storeSet('accopen', JSON.stringify(ACC_OPEN)); } catch (e) {}
}
function toolAccordions() {
  const logs = (typeof WORLD !== 'undefined' && WORLD.log) || [];
  const names = (typeof agents !== 'undefined') ? agents.map(a => a.name) : [];
  return names.map(name => {
    const mine = logs.filter(l => l.agent === name).slice(-60).reverse();
    const rows = mine.map(l => {
      const ok = l.ok ? '✅' : '⚠️';
      const args = l.args && Object.keys(l.args).length ? JSON.stringify(l.args) : '{}';
      return `<div style="border-top:1px solid #263043;padding:4px 0">
        <div style="color:#9fd0ff;font-weight:700">${ok} ${escH(l.tool)} <span style="color:#7d8ba1;font-weight:400">${escH(l.at || '')}</span></div>
        <div style="color:#8fb3d9">입력: ${escH(args).slice(0, 400)}</div>
        <div style="color:#cfe4f5">출력: ${escH(String(l.msg || '').slice(0, 400))}</div></div>`;
    }).join('') || '<div style="color:#7d8ba1;padding:4px 0">아직 도구 사용 기록이 없어요</div>';
    return `<details data-acc="${escH(name)}" ${ACC_OPEN[name] ? 'open' : ''} style="margin-top:6px;background:#141a26;border:1px solid #263043;border-radius:8px;padding:6px 8px">
      <summary style="cursor:pointer;font-size:11px;color:#dbe9f7;font-weight:700">${escH(name)} · 도구 <span data-count>${mine.length}</span>건</summary>
      <div data-scroll data-body style="max-height:200px;overflow:auto;font-size:10px;line-height:1.5;margin-top:4px">${rows}</div></details>`;
  }).join('');
}
function taskPanelRows() {
  let rows = [];
  try {
    (typeof agents !== 'undefined' ? agents : []).forEach(a => {
      agentOpenTasks(a).forEach(t => {
        const why = t.error ? escH(t.error).slice(0, 90)
          : (t.retryAfter && t.retryAfter > Date.now() ? '대기: ' + new Date(t.retryAfter).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }) + ' 이후 재시도'
          : (PAR_ACTIVE[t.id] ? '실행 중' : '대기열'));
        rows.push(`<div style="display:flex;gap:6px;align-items:flex-start;border-top:1px solid #263043;padding:3px 0">
          <span style="color:#9fd0ff;font-weight:700;flex:none">${escH(a.name)}</span>
          <span style="flex:1;color:#cfe4f5">#${t.id} ${escH(String(t.title || '').slice(0, 34))}<br><span style="color:#ffcf8a;font-size:9.5px">${why}</span></span>
          <button data-retry="${t.id}" style="flex:none;font-size:9.5px;background:#2b3b55;color:#dbe9f7;border:1px solid #3d5474;border-radius:6px;padding:2px 6px">재시도</button>
        </div>`);
      });
    });
  } catch (e) {}
  return rows;
}
function openTaskPanel() {
  const rows = taskPanelRows();
  const body = rows.length ? rows.join('') : '<div style="color:#7d8ba1;padding:4px 0">진행 중인 업무가 없어요</div>';
  return `<details data-acc="__tasks" ${ACC_OPEN['__tasks'] ? 'open' : ''} style="margin-top:6px;background:#141a26;border:1px solid #263043;border-radius:8px;padding:6px 8px">
    <summary style="cursor:pointer;font-size:11px;color:#dbe9f7;font-weight:700">⏳ 진행 중 업무 <span data-count>${rows.length}</span>건 · 사유·재시도</summary>
    <div data-body style="max-height:200px;overflow:auto;font-size:10px;line-height:1.5;margin-top:4px">${body}</div></details>`;
}

function appendToolAccordions() {
  const grid = document.getElementById('dashGrid');
  if (!grid) return;
  let box = document.getElementById('toolAccBox');
  if (!box) {
    box = document.createElement('div');
    box.id = 'toolAccBox';
    box.style.cssText = 'grid-column:1/-1;margin-top:8px';
    box.innerHTML = '<div style="font-size:11px;color:#9fd0ff;font-weight:700;margin-bottom:2px">🛠 직원별 도구 사용 기록 (입력·출력)</div><div id="pendBox" style="font-size:10px;color:#ffd479;margin:2px 0 4px"></div><div id="toolAccList"></div>';
    grid.appendChild(box);
  }
  const pb = document.getElementById('pendBox');
  if (pb) {
    const par = (typeof parCount === 'function') ? parCount() : 0;
    const pmax = (typeof parMax === 'function') ? parMax() : 0;
    let openTasks = 0;
    try { openTasks = (WORLD.tasks || []).filter(t => t && !t.done).length; } catch (e) {}
    const n = RETRY.length;
    const last = (typeof WORK_LAST !== 'undefined' && WORK_LAST.start) ? new Date(WORK_LAST.start) : null;
    const hh = last ? String(last.getHours()).padStart(2, '0') + ':' + String(last.getMinutes()).padStart(2, '0') + ':' + String(last.getSeconds()).padStart(2, '0') : '-';
    const parts = [];
    if (par) parts.push(`⚙️ 실행 중 ${par}/${pmax}`);
    parts.push(`대기 ${openTasks}건`);
    parts.push(`마지막 시도 ${hh}`);
    if (n) parts.push(`⏳ 재연결 대기 ${n}건`);
    if (!navigator.onLine) parts.push('⚠️ 오프라인 · 재연결 시 자동 재개');
    if (typeof WORK_LAST !== 'undefined' && WORK_LAST.err) parts.push(`❗ ${escH(WORK_LAST.err).slice(0, 60)}`);
    try {
      const ae = (typeof AI_LAST_ERR !== 'undefined') ? AI_LAST_ERR : '';
      if (ae) parts.push(`🤖 AI오류: ${escH(String(ae)).slice(0, 90)}`);
    } catch (e) {}
    pb.innerHTML = `<span style="color:#9fd0ff">${parts.join(' · ')}</span>`
      + ` <button id="pendNow" style="margin-left:6px;font-size:10px;background:#2b3b55;color:#dbe9f7;border:1px solid #3d5474;border-radius:6px;padding:2px 8px">▶ 지금 실행</button>`
      + ` <button id="pendClean" style="margin-left:4px;font-size:10px;background:#3a2b2b;color:#f0d3d3;border:1px solid #5d3d3d;border-radius:6px;padding:2px 8px">🧹 업무 정리</button>`;
    const cb = document.getElementById('pendClean');
    if (cb) cb.onclick = () => { try { const n = dedupeTasks(true); dashRender(); return n; } catch (e) {} };
    const btn = document.getElementById('pendNow');
    if (btn) btn.onclick = () => {
      try {
        if (typeof clearAllRunning === 'function') clearAllRunning();
        if (typeof clearStuckWorkers === 'function') clearStuckWorkers();
        if (typeof RETRY !== 'undefined' && RETRY.length && navigator.onLine) flushRetries();
        workTick();
        if (typeof toast === 'function') toast('작업 실행을 시작했어요');
        dashRender();
      } catch (e) { if (typeof toast === 'function') toast('실행 실패: ' + e.message); }
    };
  }
  const envRow = document.getElementById('termPrep');
  if (!envRow) {
    const d = document.createElement('div');
    d.id = 'termPrep';
    d.style.cssText = 'font-size:10px;color:#8fb3d9;margin:0 0 4px';
    if (box) box.insertBefore(d, box.children[2] || null);
  }
  const tp = document.getElementById('termPrep');
  if (tp) {
    const env = (typeof execEnvInfo === 'function') ? execEnvInfo() : { kind: 'none', text: '셸 없음' };
    const need = env.kind === 'none' || env.kind === 'browser';
    tp.innerHTML = `터미널: <b>${escH(env.text)}</b>` + (need
      ? ` · <button id="termPrepBtn" style="font-size:9.5px;background:#2b3b55;color:#dbe9f7;border:1px solid #3d5474;border-radius:6px;padding:2px 6px">터미널 준비</button>`
      : ' · <span style="color:#5ee08a">명령 실행 가능</span>');
    const b = document.getElementById('termPrepBtn');
    if (b) b.onclick = () => {
      try {
        const P = window.PAO || null;
        if (P && P.openTermuxInstall) { P.openTermuxInstall(); if (typeof toast === 'function') toast('Termux 설치 화면을 열었어요. 설치 후 한 번만 설정하면 됩니다.'); return; }
        if (typeof toast === 'function') toast('브라우저에서는 명령 실행이 불가능합니다. 앱(APK)에서 사용하세요.');
      } catch (e) {}
    };
  }
  const list = document.getElementById('toolAccList');
  if (list) {
    const wantKeys = ['__tasks', '__reports'].concat((typeof agents !== 'undefined') ? agents.map(a => a.name) : []);
    const have = Array.from(list.querySelectorAll('details[data-acc]')).map(d => d.getAttribute('data-acc'));
    const sameShape = have.length === wantKeys.length && wantKeys.every(k => have.indexOf(k) >= 0);

    const bindReports = () => list.querySelectorAll('button[data-report]').forEach(b => {
      b.onclick = () => {
        const rec = (REPORTS || []).find(r => String(r.id) === String(b.getAttribute('data-report')));
        if (rec) showReport(rec);
      };
    });
    const bindRetry = () => list.querySelectorAll('button[data-retry]').forEach(b => {
      b.onclick = () => {
        const id = b.getAttribute('data-retry');
        const t = (WORLD.tasks || []).find(x => String(x.id) === String(id));
        if (t) { t.error = ''; t.retryAfter = 0; t.failCount = 0; t.done = false; t.running = false; }
        try { delete PAR_ACTIVE[id]; } catch (e) {}
        try { saveOfficeState(); } catch (e) {}
        try { workTick(); } catch (e) {}
        try { dashRender(); } catch (e) {}
      };
    });

    if (sameShape) {
      /* 열린 상태를 건드리지 않고 내용만 갱신 */
      const tRows = taskPanelRows();
      const tBody = list.querySelector('details[data-acc="__tasks"] [data-body]');
      const tCnt = list.querySelector('details[data-acc="__tasks"] [data-count]');
      if (tBody) tBody.innerHTML = tRows.length ? tRows.join('') : '<div style="color:#7d8ba1;padding:4px 0">진행 중인 업무가 없어요</div>';
      if (tCnt) tCnt.textContent = String(tRows.length);
      (typeof agents !== 'undefined' ? agents : []).forEach(a => {
        const d = list.querySelector(`details[data-acc="${a.name}"]`);
        if (!d) return;
        const mine = ((typeof WORLD !== 'undefined' && WORLD.log) || []).filter(l => l.agent === a.name).slice(-60).reverse();
        const body = d.querySelector('[data-body]');
        const cnt = d.querySelector('[data-count]');
        if (cnt) cnt.textContent = String(mine.length);
        if (body) body.innerHTML = mine.map(l => {
          const ok = l.ok ? '✅' : '⚠️';
          const args = l.args && Object.keys(l.args).length ? JSON.stringify(l.args) : '{}';
          return `<div style="border-top:1px solid #263043;padding:4px 0">
            <div style="color:#9fd0ff;font-weight:700">${ok} ${escH(l.tool)} <span style="color:#7d8ba1;font-weight:400">${escH(l.at || '')}</span></div>
            <div style="color:#8fb3d9">입력: ${escH(args).slice(0, 400)}</div>
            <div style="color:#cfe4f5">출력: ${escH(String(l.msg || '').slice(0, 400))}</div></div>`;
        }).join('') || '<div style="color:#7d8ba1;padding:4px 0">아직 도구 사용 기록이 없어요</div>';
      });
      bindRetry(); bindReports();
    } else {
      const sc = list.querySelector('div[data-scroll]');
      const keepTop = sc ? sc.scrollTop : 0;
      let _rp = ''; try { _rp = (typeof reportsPanel === 'function') ? reportsPanel() : ''; } catch (e) {}
      list.innerHTML = openTaskPanel() + _rp + toolAccordions();
      list.querySelectorAll('details[data-acc]').forEach(d => {
        d.addEventListener('toggle', () => accSave(d.getAttribute('data-acc'), d.open));
      });
      bindRetry(); bindReports();
      const sc2 = list.querySelector('div[data-scroll]');
      if (sc2) sc2.scrollTop = keepTop;
    }
  }
}
try {
  if (typeof dashRender === 'function') {
    const _dashRender = dashRender;
    dashRender = function () {
      const r = _dashRender.apply(this, arguments);
      try { purgeDemoTasks(); appendToolAccordions(); } catch (e) {}
      return r;
    };
  }
} catch (e) {}

/* ---------- 말로만 배분하고 끝낸 경우 실제 배정 도구를 강제 실행 ---------- */
try {
  if (typeof runToolsTurn === 'function') {
    const _rtt = runToolsTurn;
    runToolsTurn = async function (a, text, att) {
      const out = await _rtt(a, text, att);
      try {
        const said = (out && out.reply) || '';
        const claimed = /맡겼|맡기|배분|배정|지시했|지시를|할당|분담|나눠\s*줬|전달했/.test(said);
        const noCalls = !(out && out.calls && out.calls.length);
        if (claimed && noCalls && isBossRole(a)) {
          const r = await execTool(a, 'dispatch_orders', { goal: text, depth: 0 });
          if (r && r.ok) {
            out.calls = [r];
            out.reply = composeReply([r]) + ' ' + said;
          }
        }
      } catch (e) {}
      return out;
    };
  }
} catch (e) {}

/* ---------- 어떤 답변이든 최소 1개 도구를 실제로 실행하도록 보장 ---------- */
const AI_FAIL_RE = /일일 한도|무료 모델 일일|API 키|크레딧|HTTP 4\d\d|HTTP 5\d\d|요청 시간 초과|Failed to fetch|오프라인|한도 초과/i;
async function ensureToolUse(a, text, reply, calls) {
  const said = String(reply || '');
  /* AI 호출 자체가 실패한 답변이면 도구를 억지로 실행하지 않는다(가짜 진행 방지) */
  if (AI_FAIL_RE.test(said) && !(calls && calls.length)) return { reply: said, calls: [] };
  const logBefore = (WORLD.log || []).length;
  const out = { reply: said, calls: (calls || []).slice() };
  const claimed = /맡겼|맡기|배분|배정|지시|할당|분담|나눠\s*줬|전달했|전달하/.test(said);
  const isBoss = /상사|팀장|리드|매니저|PM|기획/.test(a.role || '');
  const wantsWork = /만들|구현|개발|수정|고쳐|추가|작성|리팩터|테스트|배포|분석|정리|기획|사이트|앱|기능|버그/.test(String(text || ''));
  const ran = (out.calls.length > 0) || ((WORLD.log || []).length > logBefore);

  if (!ran && isBoss && (claimed || wantsWork)) {
    const r = await Promise.resolve(execTool(a, 'dispatch_orders', { goal: String(text || ''), depth: 0 }));
    out.calls.push(r);
    if (r && r.ok) {
      out.reply = (composeReply([r]) + ' ' + said).trim();
      if (typeof toast === 'function') toast('직원들에게 실제 업무를 배정했어요');
    } else {
      out.reply = (said + `\n(배정: ${(r && r.msg) || '대상 없음'})`).trim();
    }
  }
  const ran2 = (out.calls.length > 0) || ((WORLD.log || []).length > logBefore);
  if (!ran2) {
    /* 직원이 도구를 하나도 안 썼다면: 새 업무를 만들지 않고 실제 작업 기록을 남긴다 */
    const r2 = isBoss
      ? await Promise.resolve(execTool(a, 'log_work', { minutes: 5, what: cleanTitle(text, '업무 확인') }))
      : await Promise.resolve(execTool(a, 'log_work', { minutes: 5, what: cleanTitle(text, '지시서 확인') }));
    out.calls.push(r2);
    if (r2 && r2.ok) out.reply = (composeReply([r2]) + ' ' + out.reply).trim();
  }
  return out;
}
window.__ensureToolUse = ensureToolUse;

/* 상사/직원이 '맡겼다'고만 말하면 대화 기록에 실제 배정이 남도록 runToolsTurn도 보강 */
try {
  if (typeof runToolsTurn === 'function' && !runToolsTurn.__wrapped) {
    const _rtt2 = runToolsTurn;
    runToolsTurn = async function (a, text, att) {
      const out = await _rtt2(a, text, att);
      try { const fx = await ensureToolUse(a, text, out && out.reply, out && out.calls); out.reply = fx.reply; out.calls = fx.calls; } catch (e) {}
      return out;
    };
    runToolsTurn.__wrapped = true;
  }
} catch (e) {}

/* ================= 재연결 자동 이어서 작업 ================= */
const RETRY_KEY = 'airetry';
let RETRY = [];
try { RETRY = JSON.parse(storeGet(RETRY_KEY) || '[]') || []; } catch (e) { RETRY = []; }
function retrySave() {
  try { storeSet(RETRY_KEY, JSON.stringify(RETRY.slice(-40))); } catch (e) {}
  try { if (typeof WORLD !== 'undefined') WORLD.pendingRetry = RETRY.length; } catch (e) {}
  try { if (typeof dashRender === 'function' && document.getElementById('mDash') && document.getElementById('mDash').classList.contains('show')) dashRender(); } catch (e) {}
}
function queueRetry(name, text, att) {
  RETRY.push({ name, text, att: att || [], at: Date.now() });
  retrySave();
  try { if (typeof toast === 'function') toast('연결이 끊겨 대기열에 넣었어요. 다시 연결되면 이어서 작업합니다.'); } catch (e) {}
}
function isNetworkError(txt) {
  return /Failed to fetch|NetworkError|net::|ERR_|timeout|timed out|오프라인|offline|연결이|network/i.test(String(txt || ''));
}
/* 대기 중인 질문을 다시 보낸다 */
async function flushRetries() {
  if (!navigator.onLine || !RETRY.length) return 0;
  const q = RETRY.slice();
  RETRY = [];
  retrySave();
  let done = 0;
  for (const it of q) {
    const a = (typeof agents !== 'undefined') && (agents.find(x => x.name === it.name) || agents[0]);
    if (!a) continue;
    try {
      const turn = await runToolsTurn(a, it.text, it.att || []);
      let reply = turn.reply || '';
      try { if (window.__ensureToolUse) { const fx = await window.__ensureToolUse(a, it.text, reply, turn.calls || []); reply = fx.reply || reply; } } catch (e) {}
      a.history.push({ role: 'assistant', content: reply, at: Date.now() });
      a.act = { at: Date.now(), tool: a.act.tool, busy: false, src: turn.src };
      try { saveChats(); saveOfficeState(); } catch (e) {}
      if (typeof chatOpen !== 'undefined' && chatOpen && agents[selected] === a && typeof renderLog === 'function') renderLog();
      done++;
    } catch (e) {
      RETRY.push(it);
    }
  }
  retrySave();
  if (done) { try { if (typeof toast === 'function') toast(`재연결: 대기 중이던 ${done}건을 이어서 처리했어요`); } catch (e) {} }
  return done;
}
/* 아직 안 끝난 업무를 직원이 이어서 진행한다 */
let RESUMING = false;
async function resumeOpenTasks() {
  if (!navigator.onLine || RESUMING) return 0;
  RESUMING = true;
  let done = 0;
  try {
    const list = (typeof agents !== 'undefined') ? agents.filter(a => agentOpenTasks(a).length > 0) : [];
    for (const a of list) {
      const t = agentOpenTasks(a)[0];
      if (!t) continue;
      try {
        a.history.push({ role: 'user', content: `(재연결 자동 재개) ${t.title}`, at: Date.now() });
        const brief = t.desc || t.title;
        const turn = await runToolsTurn(a, `지시서를 이어서 수행해. 끝나면 complete_task로 보고해.\n\n${brief}`, []);
        let reply = turn.reply || '';
        try { if (window.__ensureToolUse) { const fx = await window.__ensureToolUse(a, brief, reply, turn.calls || []); reply = fx.reply || reply; } } catch (e) {}
        a.history.push({ role: 'assistant', content: reply, at: Date.now() });
        a.act = { at: Date.now(), tool: a.act.tool, busy: false, src: turn.src };
        try { saveChats(); saveOfficeState(); } catch (e) {}
        done++;
      } catch (e) {}
      await new Promise(r => setTimeout(r, 1200));
    }
  } finally { RESUMING = false; }
  if (done) { try { if (typeof toast === 'function') toast(`재연결: 직원 ${done}명이 업무를 이어서 진행했어요`); } catch (e) {} }
  return done;
}
async function resumeAfterReconnect() {
  const a = await flushRetries();
  const b = await resumeOpenTasks();
  return a + b;
}
window.__resumeAfterReconnect = resumeAfterReconnect;
window.addEventListener('online', () => { setTimeout(() => { resumeAfterReconnect(); }, 1500); });
window.addEventListener('offline', () => { try { if (typeof toast === 'function') toast('인터넷이 끊겼어요. 다시 연결되면 자동으로 이어서 작업합니다.'); } catch (e) {} });
setInterval(() => { if (navigator.onLine && RETRY.length) flushRetries(); }, 60000);

/* 앱을 다시 켰을 때도 대기열·미완료 업무를 이어서 처리 */
function autoResumeOnLoad() {
  try {
    if (!navigator.onLine) return;
    if (RETRY.length) setTimeout(() => flushRetries(), 5000);
    const pending = (typeof agents !== 'undefined') ? agents.filter(a => (a.tasks || []).some(t => !t.done)) : [];
    if (pending.length) setTimeout(() => resumeOpenTasks(), 9000);
  } catch (e) {}
}
window.addEventListener('load', autoResumeOnLoad);

/* ================= 백그라운드 병렬 작업 실행기 ================= */
const PAR_ACTIVE = {};           /* taskId -> 시작시각 */
const PAR_LIMIT_REMOTE = 3;      /* 클라우드 모델: 3개 동시 */
const PAR_LIMIT_LOCAL = 1;       /* 내장 모델: 램 보호 1개 */
const PAR_TURN_LIMIT = 6;        /* 한 업무당 최대 작업 턴 */
const WORK_LAST = { tick: 0, start: 0, err: '', task: '' };

function parMax() {
  try { const p = (loadAI().provider || 'embedded'); return p === 'embedded' ? PAR_LIMIT_LOCAL : PAR_LIMIT_REMOTE; } catch (e) { return PAR_LIMIT_REMOTE; }
}
function parCount() { return Object.keys(PAR_ACTIVE).length; }

function resetStaleRunning() {
  try {
    const now = Date.now();
    const fix = t => { if (t && t.running && now - (t.lastAt || t.startedAt || 0) > 120000) t.running = false; };
    (WORLD.tasks || []).forEach(fix);
    if (typeof agents !== 'undefined') agents.forEach(a => (a.tasks || []).forEach(fix));
  } catch (e) {}
}

function clearStuckWorkers() {
  try {
    if (typeof agents === 'undefined') return;
    const now = Date.now();
    agents.forEach(a => {
      const since = a.thinkingAt || (a.act && a.act.at) || 0;
      if (a.thinking && now - since > 90000) { a.thinking = false; a.thinkingAt = 0; }
    });
  } catch (e) {}
}

function pickJob() {
  if (typeof agents === 'undefined') return null;
  const now0 = Date.now();
  for (const a of agents) {
    if (a.thinking && now0 - (a.thinkingAt || (a.act && a.act.at) || 0) < 90000) continue;
    const list = agentOpenTasks(a);
    for (const t of list) {
      if (!t || t.done) continue;
      if (PAR_ACTIVE[t.id]) continue;
      if (t.retryAfter && Date.now() < t.retryAfter) continue;
      return { a, t };
    }
  }
  return null;
}

async function runJob(a, t) {
  PAR_ACTIVE[t.id] = Date.now();
  t.running = true; t.startedAt = t.startedAt || Date.now(); t.lastAt = Date.now();
  t.turns = t.turns || 0;
  try { a.state = 'work'; a.pose = 'sit'; a.timer = 9; a.paused = false; } catch (e) {}
  WORK_LAST.start = Date.now(); WORK_LAST.task = t.title; WORK_LAST.err = '';
  try { a.say(String('작업 중: ' + t.title).slice(0, 28), 6); } catch (e) {}
  try { WORLD.log.push({ tool: 'auto_work', ok: true, at: nowHM(), agent: a.name, args: { task: t.title }, msg: '백그라운드 실행 시작 (턴 ' + (t.turns + 1) + ')' }); } catch (e) {}
  try {
    const brief = t.desc || t.title;
    const prompt = '다음 지시서를 지금 실제로 수행해. 반드시 도구를 사용하고, 끝나면 complete_task로 결과를 보고해.\n\n' + brief;
    const turn = await runToolsTurn(a, prompt, []);
    let reply = (turn && turn.reply) || '';
    try {
      if (window.__ensureToolUse) {
        const fx = await window.__ensureToolUse(a, brief, reply, (turn && turn.calls) || []);
        reply = fx.reply || reply;
      }
    } catch (e) {}
    t.turns += 1;
    t.lastAt = Date.now();
    t.progress = Math.min(100, Math.round((t.turns / 3) * 100));
    a.history.push({ role: 'user', content: '(자동 작업) ' + t.title, at: Date.now() });
    a.history.push({ role: 'assistant', content: reply, at: Date.now() });
    a.act = { at: Date.now(), tool: ((turn && turn.calls && turn.calls[0] && turn.calls[0].tool) || ''), busy: false, src: (turn && turn.src) || '' };
    const callsAll = ((turn && turn.calls) || []);
    const noCalls = callsAll.filter(c => c && c.ok).length === 0;
    const offlineish = (turn && (turn.src === 'offline' || turn.src === 'error')) || /오프라인|API 키|키를 넣|모델을 (받|내려)|Failed to fetch|일일 한도/i.test(reply);
    if (noCalls && offlineish) {
      noteFailure(t, String(reply).slice(0, 300));
      t.retryAfter = t.retryAfter || (Date.now() + 20000);
      try { WORLD.log.push({ tool: 'auto_work', ok: false, at: nowHM(), agent: a.name, args: { task: t.title }, msg: t.error }); } catch (e2) {}
      try { saveOfficeState(); } catch (e2) {}
      return;
    }
    const doneCall = ((turn && turn.calls) || []).some(c => c && /complete_task|finish_task/.test(c.tool || ''));
    const doneText = /완료|끝냈|마쳤|다 했|완성했/i.test(reply);
    const dispatched = ((turn && turn.calls) || []).some(c => c && c.tool === 'dispatch_orders' && c.ok);
    if (doneCall || dispatched || doneText || t.turns >= PAR_TURN_LIMIT) {
      t.done = true; t.doneAt = Date.now(); t.result = String(reply).slice(0, 400); t.progress = 100;
      try { a.state = 'idle'; } catch (e) {}
      /* 실제 산출물 저장 + 상사 보고 */
      try {
        const rec = await saveDeliverables(a, t, reply, callsAll);
        if (rec) bossReport(rec);
        if (typeof toast === 'function') toast(`#${t.id} 완료 · 결과물 ${(rec.files || []).length}개 저장`);
      } catch (e) {}
      try { if (typeof notifyWork === 'function') notifyWork(t); } catch (e) {}
    }
    try { saveChats(); saveOfficeState(); saveAgents(); } catch (e) {}
    try { if (typeof dashRender === 'function' && document.getElementById('mDash') && document.getElementById('mDash').classList.contains('show')) dashRender(); } catch (e) {}
  } catch (e) {
    noteFailure(t, (e && e.message) || e);
    try { WORLD.log.push({ tool: 'auto_work', ok: false, at: nowHM(), agent: a.name, args: { task: t.title }, msg: '실패: ' + t.error }); } catch (e2) {}
  } finally {
    t.running = false;
    delete PAR_ACTIVE[t.id];
  }
}

const PAR_MAX_RUNTIME = 200000;   /* 3분 넘게 붙잡힌 작업은 강제 회수 */
const PAR_MAX_FAILS = 3;          /* 같은 업무 3회 실패하면 자동 중단 */

function releaseHungJobs() {
  const now = Date.now();
  Object.keys(PAR_ACTIVE).forEach(id => {
    if (now - PAR_ACTIVE[id] < PAR_MAX_RUNTIME) return;
    delete PAR_ACTIVE[id];
    WORK_LAST.err = '응답 시간 초과로 작업을 회수했어요';
    try {
      const t = (WORLD.tasks || []).find(x => String(x.id) === String(id));
      if (t) {
        t.running = false;
        t.failCount = (t.failCount || 0) + 1;
        t.error = '응답 시간 초과(' + Math.round(PAR_MAX_RUNTIME / 1000) + '초)';
        if (t.failCount >= PAR_MAX_FAILS) {
          t.done = true; t.doneAt = Date.now();
          t.result = '자동 중단(반복 실패): ' + t.error;
        }
      }
      WORLD.log.push({ tool: 'auto_work', ok: false, at: nowHM(), args: { task: id }, msg: '응답 시간 초과 → 작업 회수' });
    } catch (e) {}
  });
}

function noteFailure(t, msg) {
  const m = String(msg || '');
  t.error = m.slice(0, 200);
  t.lastAt = Date.now();
  if (/free-models-per-day|FREE_LIMIT|무료 모델 일일|일일 한도/i.test(m)) {
    const until = (typeof window.__nextUtcMidnight === 'function') ? window.__nextUtcMidnight() : (Date.now() + 3600000);
    t.error = 'OpenRouter 무료 모델 일일 한도 소진 · ' + new Date(until + 9 * 3600000).toLocaleString('ko-KR', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) + '(KST) 이후 자동 재개';
    t.retryAfter = until;
  } else if (/429|한도|rate.?limit|너무 많/i.test(m)) {
    t.error = '요청 한도 초과 · 잠시 후 자동 재시도';
    t.retryAfter = Date.now() + 45000;
  } else if (/402|크레딧|credit|insufficient|결제/i.test(m)) {
    t.error = 'OpenRouter 크레딧 부족 · 충전이 필요해요';
  } else if (/401|403|unauthorized|invalid.*key|키/i.test(m)) {
    t.error = 'API 키 오류 · 설정에서 키를 확인하세요';
  } else {
    t.failCount = (t.failCount || 0) + 1;
  }
  if ((t.failCount || 0) >= PAR_MAX_FAILS) {
    t.done = true; t.doneAt = Date.now();
    t.result = '자동 중단(' + t.failCount + '회 실패): ' + t.error;
  }
  WORK_LAST.err = t.error;
  return t.error;
}

function workTick() {
  try {
    if (!navigator.onLine) return;
    releaseHungJobs();
    clearStuckWorkers();
    WORK_LAST.tick = Date.now();
    const max = parMax();
    let guard = 0;
    while (parCount() < max && guard++ < 10) {
      const job = pickJob();
      if (!job) break;
      runJob(job.a, job.t);   /* await 하지 않음 → 병렬 실행 */
    }
  } catch (e) {}
}
window.__workTick = workTick;
window.__parCount = parCount;
setInterval(workTick, 3000);
function clearAllRunning() {
  try {
    const fix = t => { if (t) { t.running = false; } };
    (WORLD.tasks || []).forEach(fix);
    if (typeof agents !== 'undefined') agents.forEach(a => (a.tasks || []).forEach(fix));
  } catch (e) {}
}
window.addEventListener('load', () => {
  clearAllRunning(); clearStuckWorkers();
  setTimeout(() => { try { clearAllRunning(); clearStuckWorkers(); workTick(); } catch (e) {} }, 1200);
  setTimeout(() => { try { workTick(); } catch (e) {} }, 4000);
});
if (document.readyState === 'complete') { setTimeout(() => { try { clearAllRunning(); workTick(); } catch (e) {} }, 800); }

/* 기존 순차 재개는 병렬 실행기로 위임 */
resumeOpenTasks = async function () { workTick(); return 0; };


/* ================= 결과물(산출물) 저장 · 완료 보고 · 미리보기 ================= */
const REPORTS_KEY = 'reports';
let REPORTS = [];
try { REPORTS = JSON.parse(storeGet(REPORTS_KEY) || '[]') || []; } catch (e) { REPORTS = []; }

function slugify(t) {
  return String(t || 'work').replace(/[^\w가-힣]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 30) || 'work';
}

function extractCodeFiles(reply, task) {
  const out = [];
  const src = String(reply || '');
  const re = /```([a-zA-Z0-9_+-]*)[ \t]*([^\n]*)\n([\s\S]*?)```/g;
  let m;
  const extMap = { javascript: 'js', js: 'js', python: 'py', py: 'py', html: 'html', css: 'css', json: 'json', typescript: 'ts', ts: 'ts', bash: 'sh', sh: 'sh', sql: 'sql', md: 'md' };
  while ((m = re.exec(src))) {
    const lang = (m[1] || 'txt').toLowerCase();
    let name = String(m[2] || '').trim().split(/\s+/)[0] || '';
    if (!name || !/^[\w.\-가-힣]+$/.test(name) || !/\.[a-z0-9]+$/i.test(name)) {
      name = 'part' + (out.length + 1) + '.' + (extMap[lang] || 'txt');
    }
    out.push({ name, content: m[3] });
    if (out.length >= 10) break;
  }
  return out;
}

async function writeProjectFile(relPath, content) {
  const full = paoWsPath(relPath);
  try {
    if (PAO_OK && window.PAO && window.PAO.fileWrite) {
      try { if (window.PAO.fileMkdir) window.PAO.fileMkdir(paoWsPath('project')); } catch (e) {}
      if (window.PAO.fileWrite(full, content)) return full;
    }
  } catch (e) {}
  /* 앱 파일 API가 없으면 셸로 저장 시도 (Termux/앱 셸/데스크톱 서버) */
  try {
    const dir = full.substring(0, full.lastIndexOf('/')) || '.';
    const safe = String(content).replace(/PAOEOF/g, 'PAO_EOF');
    await paoExec('mkdir -p ' + JSON.stringify(dir) + ' && cat > ' + JSON.stringify(full) + " <<'PAOEOF'\n" + safe + '\nPAOEOF', '', 60);
  } catch (e) {}
  try { storeSet('deliv:' + relPath, String(content).slice(0, 400000)); } catch (e) {}
  return full;
}

function readProjectFile(relPath) {
  try {
    if (PAO_OK && window.PAO && window.PAO.fileRead) {
      const t = window.PAO.fileRead(paoWsPath(relPath), 400000);
      if (t) return t;
    }
  } catch (e) {}
  try { return storeGet('deliv:' + relPath) || ''; } catch (e) { return ''; }
}

async function saveDeliverables(a, t, reply, calls) {
  const stamp = new Date().toLocaleString('ko-KR');
  const id = t.id;
  const base = 'project/' + id + '-' + slugify(t.title);
  const files = [];
  /* 1) 응답 안의 코드 블록을 실제 파일로 저장 */
  const codes = extractCodeFiles(reply, t);
  for (const c of codes) {
    const rel = base + '/' + c.name;
    await writeProjectFile(rel, c.content);
    files.push({ path: rel, kind: 'code', name: c.name, bytes: c.content.length });
  }
  /* 2) 작업 보고서 */
  const steps = (calls || []).map((c, i) => `  ${i + 1}) ${c.tool} ${c.ok ? '✅' : '⚠️'} — ${String(c.msg || '').replace(/\n/g, ' ').slice(0, 200)}`).join('\n');
  const report = [
    `# #${id} ${t.title}`,
    '',
    `- 담당: ${t.owner}`,
    `- 지시: ${t.by || '상사'}`,
    `- 완료: ${stamp}`,
    `- 턴 수: ${t.turns || 1}`,
    '',
    '## 지시서',
    String(t.desc || t.title).slice(0, 1200),
    '',
    '## 실행한 도구',
    steps || '  (도구 기록 없음)',
    '',
    '## 결과 요약',
    String(reply || '').slice(0, 2000),
    '',
    '## 산출물 파일',
    files.length ? files.map(f => `- ${f.path} (${f.bytes} bytes)`).join('\n') : '- (코드 블록 없음 · 텍스트 보고만)'
  ].join('\n');
  const relReport = base + '/REPORT.md';
  await writeProjectFile(relReport, report);
  files.push({ path: relReport, kind: 'report', name: 'REPORT.md', bytes: report.length });

  t.files = files;
  t.reportPath = relReport;
  const rec = {
    id, at: stamp, ts: Date.now(), owner: t.owner, by: t.by || '', title: t.title,
    summary: String(reply || '').slice(0, 300), files, reportPath: relReport, projectPath: base
  };
  REPORTS.push(rec);
  if (REPORTS.length > 60) REPORTS = REPORTS.slice(-60);
  try { storeSet(REPORTS_KEY, REPORTS); } catch (e) {}
  return rec;
}

/* 상사 보고: 완료된 작업을 상사 대화에 남긴다 */
function bossReport(rec) {
  if (!rec) return;
  try {
    const boss = (typeof agents !== 'undefined') ? (agents.find(x => /상사|팀장|PM/.test(x.role || '')) || null) : null;
    const fileList = (rec.files || []).filter(f => f.kind === 'code').map(f => f.name).join(', ');
    const msg = `[완료 보고] #${rec.id} ${rec.title}\n· 담당: ${rec.owner}\n· 결과물: ${fileList || '보고서만'}\n· 저장 위치: ${rec.projectPath}/\n· 요약: ${String(rec.summary || '').slice(0, 160)}`;
    if (boss) {
      boss.history.push({ role: 'assistant', content: msg, at: Date.now() });
      try { boss.say(`보고: #${rec.id} 완료`, 7); } catch (e) {}
    }
    WORLD.notice = `완료 보고: #${rec.id} ${String(rec.title).slice(0, 18)}`; WORLD.noticeT = 6;
    try { saveChats(); } catch (e) {}
  } catch (e) {}
}

/* 미리보기 모달 */
function showReport(rec) {
  if (!rec) return;
  try {
    const old = document.getElementById('paoPreview'); if (old) old.remove();
    const d = document.createElement('div');
    d.id = 'paoPreview';
    d.style.cssText = 'position:fixed;inset:0;z-index:9999;background:rgba(6,10,18,.92);padding:14px;overflow:auto;color:#dbe9f7;font-size:12px';
    const body = readProjectFile(rec.reportPath) || (String(rec.summary || '') + '\n\n(보고서 파일을 읽지 못했어요)');
    const files = (rec.files || []).map(f => `<div style="border-top:1px solid #26314a;padding:4px 0">
      <b>${escH(f.name)}</b> <span style="color:#8fa2ba">${escH(f.path)} · ${f.bytes} bytes</span>
      <button data-view="${escH(f.path)}" style="margin-left:6px;font-size:10px;background:#2b3b55;color:#dbe9f7;border:1px solid #3d5474;border-radius:6px;padding:2px 6px">열기</button></div>`).join('');
    d.innerHTML = `<div style="max-width:900px;margin:0 auto">
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
        <b style="font-size:14px">📦 #${rec.id} ${escH(rec.title)}</b>
        <span style="color:#8fa2ba">${escH(rec.owner)} · ${escH(rec.at)}</span>
        <button id="pvClose" style="margin-left:auto;background:#2a3242;color:#dbe9f7;border:1px solid #3d4a63;border-radius:7px;padding:4px 10px">닫기</button>
      </div>
      <div style="margin-bottom:8px">${files || '<span style="color:#8fa2ba">파일 없음</span>'}</div>
      <pre id="pvBody" style="white-space:pre-wrap;background:#0f1520;border:1px solid #26314a;border-radius:8px;padding:10px;line-height:1.5">${escH(body)}</pre>
    </div>`;
    document.body.appendChild(d);
    document.getElementById('pvClose').onclick = () => d.remove();
    d.querySelectorAll('button[data-view]').forEach(b => {
      b.onclick = () => {
        const txt = readProjectFile(b.getAttribute('data-view'));
        const pre = document.getElementById('pvBody');
        if (pre) pre.textContent = txt || '(파일 내용을 읽지 못했어요)';
      };
    });
  } catch (e) { if (typeof toast === 'function') toast('미리보기 실패: ' + e.message); }
}
window.__showReport = showReport;

function reportsPanel() {
  try { return reportsPanelInner(); } catch (e) { return ''; }
}
function reportsPanelInner() {
  const list = (REPORTS || []).slice(-12).reverse();
  if (!list.length) return '';
  const rows = list.map(r => `<div style="display:flex;gap:6px;align-items:center;border-top:1px solid #263043;padding:3px 0">
    <span style="color:#9fd0ff;font-weight:700;flex:none">#${r.id}</span>
    <span style="flex:1;color:#cfe4f5">${escH(String(r.title).slice(0, 26))} <span style="color:#7d8ba1">· ${escH(r.owner)} · 파일 ${(r.files || []).length}</span></span>
    <button data-report="${r.id}" style="flex:none;font-size:9.5px;background:#2b3b55;color:#dbe9f7;border:1px solid #3d5474;border-radius:6px;padding:2px 6px">미리보기</button>
  </div>`).join('');
  return `<details data-acc="__reports" ${ACC_OPEN['__reports'] ? 'open' : ''} style="margin-top:6px;background:#141a26;border:1px solid #263043;border-radius:8px;padding:6px 8px">
    <summary style="cursor:pointer;font-size:11px;color:#dbe9f7;font-weight:700">📦 완료 보고 <span data-count>${list.length}</span>건 · 결과물 미리보기</summary>
    <div data-body style="max-height:200px;overflow:auto;font-size:10px;line-height:1.5;margin-top:4px">${rows}</div></details>`;
}
window.__reportsPanel = reportsPanel;

/* ================= 업무 폭주 정리 ================= */
function isJunkTitle(t) {
  const s = String(t || '');
  return /^\s*다음 지시서/.test(s) || /지금 실제로 수행해/.test(s) || /반드시 도구 사용/.test(s);
}
function dedupeTasks(verbose) {
  let removed = 0;
  const seen = new Set();
  const keepPerAgent = {};
  const keep = [];
  const pool = (WORLD.tasks || []).slice().sort((x, y) => (y.id || 0) - (x.id || 0)); /* 최신 우선 */
  for (const t of pool) {
    if (!t) continue;
    if (!t.done && isJunkTitle(t.title)) { removed++; continue; }
    if (!t.done) {
      const key = (t.owner || '') + '|' + normTitle(t.title);
      if (seen.has(key)) { removed++; continue; }
      seen.add(key);
      const n = keepPerAgent[t.owner] = (keepPerAgent[t.owner] || 0) + 1;
      if (n > MAX_OPEN_PER_AGENT) { removed++; continue; }
    }
    keep.push(t);
  }
  if (removed) {
    const keepIds = new Set(keep.map(t => t.id));
    WORLD.tasks = keep;
    if (typeof agents !== 'undefined') agents.forEach(a => {
      a.tasks = (a.tasks || []).filter(t => !t || keepIds.has(t.id) || t.done);
    });
    try { saveOfficeState(); } catch (e) {}
  }
  if (verbose && typeof toast === 'function') toast(removed ? `중복·폭주 업무 ${removed}건을 정리했어요` : '정리할 업무가 없어요');
  return removed;
}
window.__dedupeTasks = dedupeTasks;
window.addEventListener('load', () => { setTimeout(() => { try { dedupeTasks(false); } catch (e) {} }, 1500); });
/* ---------- 추가 실제 개발 도구 (모두 진짜 명령 실행) ---------- */
function execMsg(label, st) {
  const out = String((st && (st.stdout || '')) || '').trim();
  const err = String((st && st.stderr) || '').trim();
  const ok = !!(st && st.exitCode === 0);
  const body = (out + (err ? '\n[stderr] ' + err : '')).trim().slice(0, 800);
  return { ok, msg: `${label} (exit ${st && st.exitCode})${body ? '\n' + body : ''}` };
}
RUN.git_add_commit = async (a, x) => {
  const msg = String(x.message || '').trim() || 'update';
  try { return execMsg('git commit', await paoExec('git add -A && git commit -m ' + JSON.stringify(msg) + ' 2>&1', safeCwd(x.cwd), 120)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.git_log = async (a, x) => {
  try { return execMsg('git log', await paoExec('git log --oneline -n ' + (Number(x.n) || 10), safeCwd(x.cwd), 60)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.git_branch = async (a, x) => {
  const name = String(x.name || '').trim();
  const cmd = name ? 'git checkout -b ' + JSON.stringify(name) + ' 2>&1' : 'git branch -a';
  try { return execMsg(name ? 'git checkout -b' : 'git branch', await paoExec(cmd, safeCwd(x.cwd), 60)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.git_push = async (a, x) => {
  const remote = String(x.remote || 'origin').trim();
  const br = String(x.branch || '').trim();
  const cmd = br ? `git push ${remote} ${br} 2>&1` : `git push ${remote} HEAD 2>&1`;
  try { return execMsg('git push', await paoExec(cmd, '', 180)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.npm_install = async (a, x) => {
  const pkg = String(x.pkg || '').trim();
  try { return execMsg('npm install', await paoExec('npm install ' + pkg + ' 2>&1', safeCwd(x.cwd), 300)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.node_run = async (a, x) => {
  const pth = String(x.path || '').trim();
  if (!pth) return { ok: false, msg: '실행할 파일 경로가 필요해요.' };
  try { return execMsg('node ' + pth, await paoExec('node ' + JSON.stringify(pth) + ' 2>&1', safeCwd(x.cwd), 120)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.find_grep = async (a, x) => {
  const pat = String(x.pattern || '').trim();
  if (!pat) return { ok: false, msg: '검색어가 필요해요.' };
  try { return execMsg('grep ' + pat, await paoExec('grep -rn --exclude-dir=.git ' + JSON.stringify(pat) + ' ' + JSON.stringify(String(x.path || '.')) + ' 2>&1 | head -40', '', 60)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.disk_usage = async (a, x) => {
  try { return execMsg('df -h', await paoExec('df -h ' + JSON.stringify(String(x.path || '/')) + ' 2>&1', '', 30)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.process_list = async (a, x) => {
  const f = String(x.filter || '').trim();
  const cmd = f ? 'ps -A 2>/dev/null | grep ' + JSON.stringify(f) + ' | head -30 || ps | grep ' + JSON.stringify(f) : 'ps -A 2>/dev/null | head -40 || ps | head -40';
  try { return execMsg('ps', await paoExec(cmd, '', 30)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};
RUN.http_get = async (a, x) => {
  const url = String(x.url || '').trim();
  if (!url) return { ok: false, msg: 'URL이 필요해요.' };
  try { return execMsg('GET ' + url, await paoExec('curl -s -m 12 -w "\n[HTTP %{http_code}]" ' + JSON.stringify(url), '', 20)); }
  catch (e) { return { ok: false, msg: String(e.message || e) }; }
};

/* =========================================================================
   원본 pixel-agents core/furniture 이식 — 가구 매니페스트 + 상호작용 규칙
   · interactive 블록: agentUse(workstation) · label(이름/조건부 줄) · panel · states
   · 원본과 같은 단일 검증기(validateFurniture)를 모든 가구가 통과한다
   ========================================================================= */
const FURNITURE_CONDITIONS = ['always', 'agent-working', 'agent-resting', 'agent-absent', 'has-task'];
const FURNITURE = [
  { id: 'desk', name: '책상', w: 2, h: 1, interactive: { agentUse: 'workstation', label: { name: '작업 책상', lines: [{ text: '코딩 중', when: 'agent-working' }, { text: '비어 있음', when: 'always' }] }, panel: 'terminal' } },
  { id: 'chair', name: '의자', w: 1, h: 1, interactive: { agentUse: 'workstation' } },
  { id: 'monitor', name: '모니터', w: 1, h: 1, interactive: { label: { name: '모니터', lines: [{ text: '빌드 로그', when: 'agent-working' }] }, panel: 'terminal' } },
  { id: 'coffee', name: '커피 머신', w: 1, h: 1, interactive: { label: { name: '커피', lines: [{ text: '추출 중', when: 'agent-resting' }] }, states: [{ state: 'steam', when: 'agent-resting' }] } },
  { id: 'sofa', name: '소파', w: 2, h: 1, interactive: { agentUse: 'rest', label: { name: '휴식', lines: [{ text: '쉬는 중', when: 'agent-resting' }] } } },
  { id: 'whiteboard', name: '화이트보드', w: 2, h: 1, interactive: { label: { name: '화이트보드', lines: [{ text: '할 일', when: 'has-task' }] } } },
  { id: 'printer', name: '프린터', w: 1, h: 1, interactive: { label: { name: '프린터', lines: [{ text: '인쇄 중', when: 'always' }] } } },
  { id: 'cooler', name: '정수기', w: 1, h: 1, interactive: { label: { name: '정수기', lines: [{ text: '물 보충', when: 'always' }] } } },
  { id: 'plant', name: '화분', w: 1, h: 1, interactive: {} },
  { id: 'bookshelf', name: '책장', w: 2, h: 1, interactive: { label: { name: '책장', lines: [{ text: '문서', when: 'always' }] } } }
];

function validateFurniture(man) {
  const out = { id: String(man && man.id || ''), name: String(man && man.name || ''), w: Math.max(1, Number(man && man.w) || 1), h: Math.max(1, Number(man && man.h) || 1), interactive: null };
  const it = man && man.interactive;
  if (!it || typeof it !== 'object') return out;
  const norm = {};
  if (it.agentUse === 'workstation' || it.agentUse === 'rest') norm.agentUse = it.agentUse;
  if (it.panel === 'terminal') norm.panel = 'terminal';
  if (it.label && typeof it.label === 'object') {
    const lines = Array.isArray(it.label.lines) ? it.label.lines.filter(l => l && typeof l.text === 'string') : [];
    const ok = lines.filter(l => FURNITURE_CONDITIONS.includes(l.when || 'always')).map(l => ({ text: String(l.text).slice(0, 40), when: l.when || 'always' }));
    if (String(it.label.name || '').trim()) norm.label = { name: String(it.label.name).slice(0, 30), lines: ok };
  }
  if (Array.isArray(it.states)) {
    const st = it.states.filter(x => x && x.state && FURNITURE_CONDITIONS.includes(x.when || 'always')).map(x => ({ state: String(x.state).slice(0, 20), when: x.when || 'always' }));
    if (st.length) norm.states = st;
  }
  out.interactive = Object.keys(norm).length ? norm : null;
  return out;
}
const FURNITURE_CATALOG = FURNITURE.map(validateFurniture);
function furnitureById(id) { return FURNITURE_CATALOG.find(f => f.id === id) || null; }
function furnitureLabelFor(id, facts) {
  const f = furnitureById(id);
  if (!f || !f.interactive || !f.interactive.label) return '';
  const line = (f.interactive.label.lines || []).find(l => l.when === 'always' || (facts || {})[l.when]);
  return f.interactive.label.name + (line ? ' · ' + line.text : '');
}
window.__furniture = { catalog: FURNITURE_CATALOG, validate: validateFurniture, labelFor: furnitureLabelFor };

/* 가구를 실제로 쓰는 도구 — 이동/상태가 진짜로 바뀐다 */
RUN.use_furniture = (a, x) => {
  const id = String(x.furniture || x.id || '').trim();
  const f = furnitureById(id);
  if (!f) return { ok: false, msg: '그런 가구가 없어요: ' + id + ' (가능: ' + FURNITURE_CATALOG.map(v => v.id).join(', ') + ')' };
  if (id === 'coffee') return RUN.move_to_coffee(a, x);
  if (id === 'desk' || id === 'chair' || id === 'monitor') return RUN.move_to_desk(a, x);
  if (id === 'sofa') { a.path = []; a.state = 'rest'; a.timer = 30; a.say('소파에서 쉽니다 🛋'); return { ok: true, msg: a.name + '이(가) 소파에서 휴식합니다.' }; }
  walkTo(a, meetingPoint(), 'meeting');
  a.say(f.name + ' 사용 중');
  return { ok: true, msg: a.name + '이(가) ' + f.name + ' 쪽으로 이동했어요.' };
};
RUN.list_furniture = () => ({ ok: true, msg: FURNITURE_CATALOG.map(f => f.id + '(' + f.name + (f.interactive && f.interactive.agentUse ? '·' + f.interactive.agentUse : '') + ')').join(', ') });
