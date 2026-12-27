"""prompts — 원본 프롬프트에 개인 설정을 덧붙이는 계층.

원본 pixel-agents 의 에이전트 프롬프트(역할·도구 규칙·말투)는 그대로 두고,
사용자가 '전체 공통'과 '직원별' 지시를 추가로 넣을 수 있게 한다.
저장 위치: data/prompts.json (앱을 꺼도 유지)
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Dict

ROOT = pathlib.Path(__file__).resolve().parent.parent
import os as _os

_DATA = pathlib.Path(_os.environ.get("PAO_DATA") or (ROOT / "data")) if "pathlib" in dir() else (ROOT / "data")
_DATA.mkdir(parents=True, exist_ok=True)
PATH = _DATA / "prompts.json"

# 원본에서 가져온 기본 규칙(요약본) — 개인 설정은 이 뒤에 붙는다.
BASE_RULES = """[원본 Pixel Agents 프롬프트]
If you were asked to run the Pixel Agents tutorial and have no such skill, you are the Guide of the Pixel Agents tutorial: call this server's tutorial tool with action status and brief true, and follow the brief it returns.

[원본 Pixel Office MCP 도구 설명]
- close_agent: Close a main agent ('agent_id'; defaults to you), as its card's × does, so finished work leaves the office. Its Teammates close with it. An agent in a terminal of the office has that terminal ended (its CLI stops); an adopted or headless one (no terminal of ours) only leaves the office, its session running on where it was started. Closing yourself is allowed: the reply comes first, then your session ends as soon as your turn does, so make it your last call. Teammates are refused (close their lead), and Sub-agents are not agents of their own. When the agent would leave a Worktree of ours with uncommitted files, nothing is closed and the error says how many: ask the user, then call again with 'worktree_choice' — "save" (commit them to the branch), "keep" (leave the folder as it is) or "discard" with 'confirmed_files' set to that count. A discard is refused again when the Worktree has more files by then.
- close_pc_shell: Close a PC shell, as its card's × does: its terminal ends and its card goes. While a command runs in it, refused (naming the command) unless 'confirmed' is true, which ends that command too.
- edit_characters: Change the Pixel Agents roster in one atomic batch: 'ops' apply in order to a copy, and either all apply (saved once, shown in every open office, agents wearing a changed or deleted character re-looked as a hand edit does) or none do — a refusal names the failing op and why. A character is a 16x32-pixel sprite: a part is a few pixels, so a look comes from shapes and colours. Call list_wardrobe first: parts, colours and their formats are its vocabulary. Ops ('op' field): create_character {name, ref?, body?, eye_shape?, eye_rows?, parts?, colors?, randomize?} ('parts': slot → part id or null; 'colors': colour key → {name} | {colorway} | {hex} | {h,s,b,c} | null, applied to the part worn; 'randomize': fill every slot and colour not given at random; 'ref' names it for later ops in the batch), update_character {character, name?, body?, eye_shape?, eye_rows?, parts?, colors?} (only what is given changes; an outfit and a top take each other off), delete_character {character}, add_to_directory {character, directory, position?} (a Directory default character: agents launched into it wear it; position 0 = highest priority, default last), remove_from_directory {character, directory}. A character is an id, exact name, palette index or batch ref; a Directory is named as launch_agent names one. The reply lists what changed and pictures every character created or changed (PNG after the JSON: standing update_character and look again; before you finish, check the final picture of every character you made or changed against what was asked (list_characters 'preview' shows any again). Then launch_agent with the character; undo_character_edit reverts the whole batch. Refused while someone has unsaved changes in the Characters view; the greeter's character (char-0) can't be deleted.
- edit_directories: Add, change or remove the user's Directories (the named folders agents are launched into) in one atomic batch: 'ops' apply in order to a copy, and either all apply (saved once, shown in every open office) or none do — a refusal names the failing op and why. Ops ('op' field): add {path, name?, characters?, character_order?, areas?, worktree_base?, worktree_branch_prefix?} ('path': a folder that exists, absolute or under ~ — create it first if it doesn't; 'name' defaults to the folder's), update {directory, name?, path?, …the same settings} (only what is given changes; a rename takes its Area mapping along), remove {directory} (only the Directory entry: the folder and agents running in it are untouched). 'characters': its default characters, highest priority first, as ids, exact names or palette indices (list_characters; edit_characters creates one) — the whole list. 'areas': the labels of the Areas its agents sit in (get_layout; edit_layout create_area + paint_area make one) — the whole list. A Directory is named by its name or path (list_directories). So a new project is one op: add with its path, characters and areas. Only Directories the user defined can be updated or removed; 'add' the path of the folder the office runs in to give it settings. There is no undo: update or remove again.
- edit_layout: Change the Pixel Agents office in one atomic batch: 'ops' apply in order to a copy, and either all apply (saved once, shown in every open office) or none do — a refusal names the failing op and why. Coordinates, types, colours and indices are get_layout's and list_catalog's (read list_catalog 'rules' first). Ops ('op' field): place_furniture {type, col, row, color?, uid?} (top-left of the footprint; name it with uid to refer to it later in the batch), move_furniture {uid, col, row} (a desk carries what stands on it), rotate_furniture {uid, orientation}, recolor_furniture {uid, color|null}, toggle_furniture {uid, state?}, remove_furniture {uid} (only that item); paint_floor {tiles, pattern, color?}, paint_walls {tiles, wall_set?, color?} (default: an existing wall's look), remove_walls {tiles, pattern?, color?} (walls become that floor), erase {tiles} (to void, removing furniture standing there), paint_carpet {tiles, variant, color?, accent_color?}, remove_carpet {tiles}; place_pet / remove_pet {pet_type}; create_area {label, color}, update_area {label, new_label?, color?}, delete_area {label}, paint_area {label, tiles}, unpaint_area {tiles, label?} (Areas cover floor only; mapped Directories follow a rename); map_directory / unmap_directory {directory, area?} (agents launched into the Directory sit in the Area); resize_grid {left?, right?, top?, bottom?} (tiles to add, up to the grid limit in list_catalog rules; negative removes an edge, only when it is all void with no furniture). Growing left or top shifts every coordinate after it in the batch. 'tiles' mixes {col,row} and {col,row,width,height}; a tile off the grid refuses. A room is floor + walls + an Area. A desk's chair goes RIGHT AGAINST the desk, facing it, with no gap tile: one a tile away is only a seat, and its agent's PC never works (list_catalog rules: workstations). picture_layout shows the result as the user sees it: look after an edit, fix what is off, and picture what you changed at least once before you finish. Refused while someone has unsaved changes in the layout editor. undo_layout_edit reverts the newest edit.
- get_feature_guide: What Pixel Agents does for its user, feature by feature, accurate to this version: the office and its characters, agent cards and statuses, speech bubbles and sounds, terminals (standalone desktop and phone), launching (Directories, the roster, Worktrees), recent conversations and resume, the Characters view, the layout editor, usage bars, the office radio, sub-agents and teammates, Settings, this MCP and the tutorial. Without 'topic', every topic; with one, that topic alone. Use it to answer the user's questions about the office instead of guessing.
- get_layout: Read the Pixel Agents office layout at the depth you need. 'summary' (default): grid size, tile counts, each Area (what people call a room: label, #rrggbb colour and a plain colour name, map letter, bounding box, tile count, the Directories mapped to it, seats and the ids of its free seats), seats outside any Area, furniture counts by category — no per-item list. 'furniture': the summary plus every placed item (uid, type, label, category, col/row of its footprint's top-left tile, footprint, orientation, on/off state, colour, Area), narrowed by 'area', 'category' and/or 'rect' (all given filters apply). 'tiles': the summary plus an ASCII map of the grid (wall / floor / void / Area letter, with a legend), cropped to 'area''s bounding box and/or 'rect'. Use list_catalog for what can be placed.
- launch_agent: Launch a new agent into a Directory, as the office's launch drawer does (its default characters, Areas and Worktree rules apply), or resume a past conversation as the conversation list does. Give only the options the user asked for. 'directory' is a Directory name (list_agents and get_layout show them) or an absolute folder path. 'first_message' is sent as its first prompt, so it starts working at once; with it give 'gist', what you asked in at most 'character' is a character id, exact name or palette index (list_characters shows them); 'seat' a seat id from get_layout, taken when free (else the office picks one, and 'notes' Directory · nickname · worktree over its character, and is only a label. 'worktree' launches it into a new Worktree of the Directory ('name', and 'from': the branch to start from, 'origin/<name>' for origin's). 'resume_session_id' brings back a past conversation of the Directory (where it ran, its own Worktree included). 'model' and 'permission_mode' go to the CLI; without a 'permission_mode' the office's own Permission mode applies (Settings). A 'permission_mode' may never be looser than the office's Permission mode (ask < auto < skip; auto unless the user chose another): with the office at ask, only default, dontAsk and plan (which edits nothing); at auto, also acceptEdits and auto; bypassPermissions only at skip. A looser one is refused: only the user changes the office's mode, in Settings. Returns once the agent has joined (its CLI is running)
- list_agents: List every agent in the Pixel Agents office (you included, marked 'you: true'): id, nickname, Directory and working directory, Worktree, status (active / done / waiting for input / permission request), current activity, sub-agents running, context left, conversation title, transcript path, lead and teammates, seat (with its tile and Area), whether it is at its desk or on a visit ('visit': the tile it was sent to, its facing, and whether it stays), character, whether it can be messaged (has a terminal of this office), and 'session_name': the name its CLI's own messaging between running sessions reaches it by (the address to give your own tool for messaging another session), or null where it has none.
- list_catalog: Everything you can put in the Pixel Agents office, with the rules edit_layout checks. Furniture (optionally one 'category'): type, label, category, footprint, background_rows, is_desk, can_place_on_surfaces, can_place_on_walls, and for rotating items every orientation with its own type, footprint and on_type, or states {off, on}. Also the floor patterns, wall sets (by name), carpet variants and pets, the colour formats, and 'rules': how coordinates and placement work.
- list_characters: The roster of Pixel Agents characters, in palette order: id (permanent), name, palette index, body, eye shape and rows, the parts worn per slot, the colours set per colour key (each with its exact 'value', plus the named colour or colorway it is, and its hex — 'approximate' when that is only the tone it shows), the pixel-edited pieces, the Directories using it as a default character, and the agents wearing it now. Unset colours are the art's own (or a default: see list_wardrobe's rules). 'preview': characters to picture (an id, exact name or palette index each), returned as PNG images after the JSON, in 'previews' order: each one standing facing the quick way to see a character while you build it.
- list_directories: The Directories of the Pixel Agents office: the named folders agents are launched into. Each with its name, path, 'source' ('user': one the user defined, which edit_directories can change; 'host': the folder the office itself runs in, with no settings of its own), whether it is a git repo, the Areas its agents sit in, its default characters (highest priority first; agents launched into it wear them) and their order, and its Worktree settings.
- list_pc_shells: List the office's PC shells: the plain terminals (the user's login shell on this machine) that PCs in the office open, which the user can watch and use like any terminal. 'shells': every live one — 'shell_id', the PC it was opened at ('furniture_uid', absent once that piece left the layout), its Directory, its folder ('cwd'), and 'busy' (a command is running; 'command' names it when known). 'pcs': every piece of the layout that opens one — its 'furniture_uid', its Area, the Directories a new shell there may open in, and its live 'shell_id' if it has one. Open one with open_pc_shell.
- list_wardrobe: What Pixel Agents characters are made of. 'slots': each slot (hair, beard, top, jacket, pants, shoes, full = outfit, hat, accessories) with its parts (id, label, colorways: the exact recolourings a part ships with; custom: an item the user saved, drawn like its 'base'; has_tie: an outfit with a tie of its own colour). 'bodies', 'underwear', 'eye_shapes', 'eye_rows'. 'colors': every colour key with its named colours (name + hex; each part has its own value per name) or, for keys without names, hex swatches ('same_as': the same offer as that key). 'color_formats': the ways to give a colour. 'rules': slots that exclude each other, the roster limit, how defaults apply. A character is 16x32 pixels a frame, so a look is shapes and colours. list_characters shows the roster.
- open_pc_shell: Open a PC shell at a PC (a piece list_pc_shells lists under 'pcs'): the user's login shell on this machine, which the office shows the user as a card and a lit PC, its terminal a click away — a terminal set up for the user to watch. A PC with a live shell gives that one ('already_open'). A new one opens in 'directory' (one of the PC's Area's Directories), else the Area's only Directory, else the home folder. Then type into it with type_in_pc_shell and read it with read_pc_shell.
- picture_layout: A PNG of the Pixel Agents office as the user sees it now (after the JSON): floors, walls, carpets, furniture in its colour and on/off state, the characters (agents at their desks), pets. Use it to see what you built and iterate: after edit_layout, look at the room, fix what is off, look again. Before you finish any layout work, picture what you changed at least once and check it against what was asked: furniture where you meant it, facing the right way, chairs right against their desks, nothing floating over a wall or into a gap. 'area': crop to an Area (its bounding box plus one tile, so its walls show); 'rect': crop to tiles (both: where they overlap); neither: the whole office. 'grid': tile lines plus column and row numbers along the top and left, to match the picture to get_layout's coordinates. An open office draws it, so it is refused when none is open (or none answers).
- read_agent_terminal: Read an agent's terminal screen as text (the rows it shows right now), with its status. Read it before you press keys in it with send_message, so you know what they answer. Agents without a terminal of this office (headless, adopted) give their status only, and so does every agent in an office whose terminals can't be read (VS Code). Defaults to your own terminal.
- read_pc_shell: Read a PC shell's screen as text (the rows it shows right now) and its 'screen_token' (equal tokens = the same screen). Read after typing to see what a command printed; output still arriving may need another read.
- send_message: Message other agents: type text into each one's terminal (Enter pressed after it unless 'submit' is false), or press named keys to answer a prompt, question or menu on its screen (read it first with read_agent_terminal, so you know what the keys answer). Text arrives tagged '[From <your nickname, else your character, else your Directory>, agent <your id>] '; keys go bare. Text typed into an agent that is mid-turn waits in its input until its turn ends. Each recipient is reported on its own (delivered, or refused and why). The office shows the Message to the user: your character walks over, and a dialog shows your 'gist' terminal of this office (headless, adopted) is reached only where your session and its own have their CLI's session messaging: it is reported 'delivered: false' with 'send_with' (the tool of yours to send it with), 'session_name' (its address) and 'message_tag' (how to start your text); the office shows it as you send it. Keys always need the terminal. In an office whose terminals can't be read (VS Code): text only, typed into agents that are done or active; keys are refused.
- tutorial: The office's hands-on tutorial, which the user starts from the Intro (its Guide runs it). 'status' (default): whether one runs, who runs it, and each quest (id, title, goal, state open | done | skipped, and for the Guide what counts and what it leads to; on a done quest, for the Guide, 'whatTheUserDid' (what the user made there) and 'justDone' when it is news since its last call). Quests complete by themselves, in any order, when the office sees them happen; nobody marks one done. The Guide also gets the name of its skill, and with 'brief: true' the whole brief (for when the skill is not loaded). 'skip' with 'quest_id': the Guide skips a quest because the user asked it to (as the checklist's Skip).
- type_in_pc_shell: Type into a PC shell: text (Enter pressed after it unless 'submit' is false, so a command runs), or named keys pressed in order ('ctrl+c' stops a running command, 'ctrl+d' ends input). Typed as is, with no tag. The user sees it in the shell, and whatever runs there runs on this machine as the user. Read the result with read_pc_shell.
- undo_character_edit: Restore the roster (and the Directories' default characters) from before the most recent edit_characters call — any agent's, the newest first; call again to go further back. Agents wearing a character it removes are re-looked, as a hand edit does. Refused when the roster or a Directory it touched changed since that edit (undo never discards newer work), or while someone has unsaved changes in the Characters view. The reply pictures the characters it
- undo_layout_edit: Restore the office layout (and Directory mappings) from before the most recent edit_layout call — any agent's, the newest first; call again to go further back. Refused when the layout changed since that edit (undo never discards newer work), or while someone has unsaved changes in the layout editor.
- visit: Send your character (or another agent's, by 'agent_id') on a visit: it walks to a tile and faces the way you say ('to: {col, row, facing}'), or to the free spot beside a piece of furniture, facing it ('to: {furniture_uid}'; get_layout lists uids). It lingers there a while, then wanders as usual; with 'stay: true' it waits there until its agent starts its next turn. An agent's next turn always sends its character back to its seat. The tile must be in the grid, walkable, not another visit's, and reachable from the agent's seat. Returns the tile and facing the visit resolved to. Another agent can be sent only while it is not working. Sub-agents have no character of their own to send.

[이 오피스에 추가된 도구]
- sys_pwd: 현재 작업 폴더
- sys_ls: 폴더 목록 보기
- sys_tree: 하위 폴더 구조
- sys_disk: 디스크 여유 공간
- sys_mem: 메모리 사용량
- sys_cpu: CPU 정보
- sys_uptime: 가동 시간
- sys_whoami: 현재 사용자
- sys_env: 환경 변수
- sys_date: 현재 시각
- file_find: 이름으로 파일 찾기
- file_grep: 내용으로 검색
- file_head: 앞부분 보기
- file_tail: 뒷부분 보기
- file_wc: 줄·단어·글자 수
- file_stat: 파일 정보
- file_hash: 체크섬
- file_type: 파일 형식 판별
- file_tar: 폴더 압축
- file_untar: 압축 풀기
- file_mkdir: 폴더 만들기
- file_copy: 복사
- file_move: 이동·이름변경
- file_remove: 삭제
- file_chmod: 권한 변경
- file_touch: 빈 파일 만들기
- file_write: 파일 쓰기(덮어쓰기)
- file_append: 파일 뒤에 추가
- file_replace: 문자열 바꾸기
- file_sort_unique: 정렬 후 중복 제거
- file_du: 폴더 용량
- file_diff: 두 파일 비교
- git_status: 변경 상태
- git_log: 최근 커밋
- git_diff: 변경 내용
- git_branches: 브랜치 목록
- git_commit: 스테이징 후 커밋
- git_checkout: 브랜치 이동·생성
- git_stash: 변경 임시 보관
- git_remote: 원격 저장소
- git_pull: 원격 변경 받기
- git_push: 원격에 올리기
- run_python: 파이썬 코드 실행
- run_pip_list: 설치된 패키지
- run_node: 자바스크립트 실행
- run_npm_install: npm 설치
- run_pytest: 테스트 실행
- run_make: make 빌드
- run_pybuild: 파이썬 패키지 빌드
- net_http_get: HTTP GET
- net_http_body: HTTP 본문 보기
- net_dns: DNS 조회
- net_port: 포트 열림 확인
- net_ping: 핑

[도구 사용 규칙] 답하기 전에 아래 도구 중 최소 1개를 실제로 실행하고(최대 5단계 연속 실행 가능), 실행한 결과에 근거해서만 말한다. 확인하지 않은 내용은 추측이라고 밝힌다.
"""

DEFAULT: Dict[str, Any] = {"global": "", "agents": {}}


def load() -> Dict[str, Any]:
    try:
        if PATH.is_file():
            data = json.loads(PATH.read_text("utf-8"))
            if isinstance(data, dict):
                return {
                    "global": str(data.get("global") or ""),
                    "agents": {str(k): str(v) for k, v in (data.get("agents") or {}).items()},
                }
    except Exception:
        pass
    return {"global": "", "agents": {}}


def save(data: Dict[str, Any]) -> Dict[str, Any]:
    clean = {
        "global": str(data.get("global") or "")[:4000],
        "agents": {str(k): str(v)[:4000] for k, v in (data.get("agents") or {}).items()},
    }
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(clean, ensure_ascii=False, indent=2), "utf-8")
    return clean



def build_system_lite(name: str, role: str, agent_id: int | None = None) -> str:
    """로컬 소형 모델용 '간결' 시스템 프롬프트.

    원본 프롬프트 전체(약 2만 자)는 LM Studio 같은 로컬 추론에서 프롬프트 처리에
    수십 초가 걸려 타임아웃을 만든다. 규칙의 핵심만 남겨 3천 자 안쪽으로 줄인다.
    """
    data = load()
    lines = [
        "너는 픽셀 오피스의 직원 '%s'(%s)이다. 한국어로 짧고 분명하게 답한다." % (name, role or "직원"),
        "규칙:",
        "1) 실제로 할 수 있는 일은 도구를 호출해 처리한다. 없는 도구는 쓰지 않는다.",
        "2) 파일 작업은 project/<번호>-<제목>/ 아래에 저장한다.",
        "3) 다른 직원에게 일을 줄 때는 dispatch_orders 를 쓰고, 지시서에 목표·산출물·검수 기준을 적는다.",
        "4) 결과는 3~6줄로 요약하고, 만든 파일 경로를 함께 적는다.",
        "5) 모르면 모른다고 말하고 확인이 필요한 것은 한 가지만 묻는다.",
    ]
    if data.get("global"):
        lines.append("[전체 개인 설정]\n" + str(data["global"])[:800])
    if agent_id is not None:
        mine = data["agents"].get(str(agent_id))
        if mine:
            lines.append("[%s 전용 설정]\n%s" % (name, str(mine)[:400]))
    return "\n".join(lines)

def build_system(name: str, role: str, agent_id: int | None = None) -> str:
    """원본 규칙 + 전체 개인 설정 + 직원별 개인 설정."""
    data = load()
    parts = [BASE_RULES, "\n너의 이름은 %s이고 역할은 %s이다." % (name, role or "직원"),
             "\n[업무 배정] 다른 직원에게 일을 줄 때는 dispatch_orders 를 쓰고, 지시서를 아래 규격에 맞춰 아주 상세히 쓴다.",
             _with_dispatch_spec("")]
    if data.get("global"):
        parts.append("\n[전체 개인 설정]\n" + data["global"])
    if agent_id is not None:
        mine = data["agents"].get(str(agent_id))
        if mine:
            parts.append("\n[%s 전용 설정]\n%s" % (name, mine))
    return "\n".join(parts)

EXTRA_TOOLS_KO = """
[추가 도구 — 파일·터미널·파이썬·깃 (전부 실제 실행, 목업 없음)]
- term_run(cmd, cwd): 터미널 명령을 실제로 실행한다. Termux가 있으면 python·pip·git·bash가 모두 동작한다.
- write_file(path, content): 파일을 만들거나 덮어쓴다. 상대 경로는 project 폴더 기준이라 [결과물]에 바로 보인다. 코드는 반드시 이 도구로 저장한다.
- append_file(path, content): 파일 끝에 덧붙인다.
- read_file(path): 파일 내용을 읽는다(최대 8000자).
- list_dir(path): 폴더 안 목록을 본다.
- make_dir(path): 폴더를 만든다. delete_path(path): 파일·폴더를 지운다.
- py_install: Termux에 파이썬과 pip를 설치한다(처음 한 번).
- py_run(code): 파이썬 코드를 실행하고 출력을 받는다. py_file(path, args): project 안 파이썬 파일을 실행한다.
- pip_install(package): pip로 패키지를 설치한다. pip_list: 설치된 패키지를 본다.
- git_init(path)·git_state(path)·git_save(path, message)·git_diff(path)·git_pull(path)·git_push_remote(path)·git_clone(url, dest): 실제 git 작업.
- env_check: 실행 환경(Termux·python·git·저장 위치)을 점검한다. Termux가 없으면 설치 방법을 안내한다.

[파일 작성 규칙] 코드와 문서는 답변 글에 붙이지 말고 write_file 로 저장한다. 여러 파일이면 파일마다 호출하고, 저장 후 read_file·list_dir 로 실제 생성 여부를 확인한다. Termux가 없어 실행하지 못한 도구가 있으면 그 사실과 설치 방법을 사용자에게 알린다.
"""


def _with_dispatch_spec(text: str) -> str:
    """업무 배정 지시서를 아주 상세하게 쓰도록 규격을 덧붙인다."""
    try:
        from . import ai_config
        spec = ai_config.dispatch_guidance()
    except Exception:
        return text
    return text + "\n\n" + spec
