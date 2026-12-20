"""APK 에 심을 프로토콜 스냅샷 생성 — 파이썬 백엔드와 똑같은 메시지를 만든다.

사용: python3 tools/gen_snapshot.py <출력폴더>
결과: <출력폴더>/snapshot.jsonl (한 줄에 메시지 하나)
"""
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server as S  # noqa: E402


def main() -> None:
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "android/assets/protocol")
    out_dir.mkdir(parents=True, exist_ok=True)
    msgs = S.asset_messages(S.OFFICE) + S.snapshot_original(S.OFFICE)
    path = out_dir / "snapshot.jsonl"
    with io.open(path, "w", encoding="utf-8") as f:
        for m in msgs:
            f.write(json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n")
    print("snapshot: %d messages, %.2f MB → %s" % (len(msgs), path.stat().st_size / 1048576, path))


if __name__ == "__main__":
    main()
