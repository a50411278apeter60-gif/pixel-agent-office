import io
p='local_llm.py'; s=io.open(p,encoding='utf-8').read()

# 1) 코어를 더 적극적으로 사용 (절반 → 코어-1, 최대 8)
s=s.replace('''def _threads() -> int:
    n = os.cpu_count() or 4
    return max(2, min(8, n // 2))''','''def _threads() -> int:
    """속도 우선: 코어-1 (최소 2, 최대 8)."""
    n = os.cpu_count() or 4
    return max(2, min(8, n - 1 if n > 2 else 2))''')

# 2) 컨텍스트 축소 + 배치 지정 (메모리/지연 감소)
s=s.replace('_llm = Llama(model_path=path, n_ctx=2048, n_threads=_threads(), verbose=False)',
            '_llm = Llama(model_path=path, n_ctx=1536, n_batch=256, n_threads=_threads(), verbose=False)')
s=s.replace('cmd = [binary, "-m", path, "-c", "2048", "-t", str(_threads()),',
            'cmd = [binary, "-m", path, "-c", "1536", "-b", "256", "-t", str(_threads()),')

# 3) 준비 직후 워밍업 (첫 답변이 느린 문제 해결)
s=s.replace('''            _set(state="ready", progress=1.0, engine="llama-cpp-python",
                 message=f"내장 모델 준비 완료 · {MODELS[mid][0]}")
            _ready.set()
            return''','''            _warmup()
            _set(state="ready", progress=1.0, engine="llama-cpp-python",
                 message=f"내장 모델 준비 완료 · {MODELS[mid][0]}")
            _ready.set()
            return''')
s=s.replace('''            if _health(port):
                _set(state="ready", progress=1.0, engine="llama-server",''','''            if _health(port):
                _warmup()
                _set(state="ready", progress=1.0, engine="llama-server",''')

# 4) _warmup 함수
s=s.replace('''def _boot(model_id: str | None = None):''','''def _warmup() -> None:
    """모델 그래프를 미리 한 번 돌려 첫 응답 지연을 줄인다."""
    try:
        if _llm is not None:
            _llm.create_chat_completion(messages=[{"role": "user", "content": "hi"}],
                                        max_tokens=1, temperature=0.0)
            return
        if _port:
            payload = {"model": "local", "messages": [{"role": "user", "content": "hi"}],
                       "max_tokens": 1, "temperature": 0.0, "stream": False}
            req = urllib.request.Request(f"http://127.0.0.1:{_port}/v1/chat/completions",
                                         data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=60).read()
    except Exception:
        pass


def _boot(model_id: str | None = None):''')

# 5) 대화 토큰 수를 줄여 더 빨리 (chat 기본값)
s=s.replace('def chat(messages: list[dict], max_tokens: int = 200, temperature: float = 0.85,',
            'def chat(messages: list[dict], max_tokens: int = 120, temperature: float = 0.8,')
io.open(p,'w',encoding='utf-8').write(s)
print('local_llm speed patched')

# 6) 시스템 프롬프트: 코드 품질/실수 방지 강화
p='ai_client.py'; s=io.open(p,encoding='utf-8').read()
s=s.replace('''- 모르는 것은 아는 척하지 않고 확인하겠다고 말한다."""''','''- 모르는 것은 아는 척하지 않고 확인하겠다고 말한다.
- 코드를 말할 때는 (1) 무슨 문제인지 (2) 어디를 고칠지 (3) 확인 방법을 순서대로 말한다.
- 존재하지 않는 함수/패키지/옵션을 지어내지 않는다. 확실하지 않으면 "확인이 필요해요"라고 말한다.
- 한 번에 하나씩, 실행 가능한 단계로 제안한다."""''')
io.open(p,'w',encoding='utf-8').write(s)
print('ai_client prompt hardened')
