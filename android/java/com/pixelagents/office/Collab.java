package com.pixelagents.office;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 협업 도구 — 상사가 작업자에게 실제로 일을 맡기고, 동료끼리 대화한다.
 *
 * dispatch_orders / delegate_work / create_task 는 tasks.txt 에 실제 업무를 만들고
 * 담당 직원의 대화에 상세 지시서를 넣은 뒤, 백그라운드 실행기가 그 업무를 실제로 수행한다.
 * talk_to_agent 는 동료 모델에게 물어 답을 양쪽 대화에 남긴다.
 */
final class Collab {

    /** 업무를 실제로 수행하는 백그라운드 실행기(동시 2건). */
    private static final ExecutorService POOL = Executors.newFixedThreadPool(2);
    private static final Object LOCK = new Object();

    // ── 도구 정의(모델에게 보여 줄 스키마) ─────────────────────
    static final String[][] TOOLS = {
        {"dispatch_orders", "상사가 목표를 직원들에게 실제 업무로 나눠 맡긴다. 지시서가 담당자 대화에 들어가고 곧바로 실행된다. 사용자가 사이트·앱·챗봇 등을 만들어 달라거나 개발·수정을 요청하면 셸 명령으로 직접 조사하지 말고 가장 먼저 이 도구를 호출한다.",
            "goal"}, 
        {"delegate_work", "한 명의 동료에게 업무를 맡긴다. 업무가 만들어지고 그 직원이 실제로 수행한다.",
            "agent", "task"},
        {"create_task", "업무를 하나 만든다(담당·제목·설명). 실행은 담당 직원이 맡는다.",
            "title", "agent", "desc"},
        {"talk_to_agent", "동료에게 말을 걸어 답을 받는다. 업무 요청이면 그 동료에게 업무가 만들어진다.",
            "agent", "message"},
        {"list_workers", "지금 일할 수 있는 직원 목록과 각자의 진행 중 업무 수를 본다.", ""},
        {"list_tasks", "업무 목록과 상태(대기/진행/완료)를 본다.", ""},
        {"log_work", "내가 방금 한 일을 기록한다(업무 일지).", "note"},
        {"complete_task", "맡은 업무를 완료로 표시하고 결과를 남긴다.", "id", "result"}
    };

    static boolean handles(String name) {
        for (String[] t : TOOLS) if (t[0].equals(name)) return true;
        return false;
    }

    /** 도구 카탈로그 JSON 조각(화면 목록용 — 스키마와 모양이 다르다). */
    static String catalogJson() {
        StringBuilder b = new StringBuilder();
        for (String[] t : TOOLS) {
            b.append(",{\"name\":").append(Api.jstr(t[0]))
             .append(",\"desc\":").append(Api.jstr(t[1]))
             .append(",\"cmd\":\"(협업 도구 — 실제 업무 실행)\",\"args\":[]}");
        }
        return b.toString();
    }

    /** 도구 스키마 JSON 조각(OpenAI tools 형식). */
    static String schemaJson() {
        StringBuilder b = new StringBuilder();
        for (String[] t : TOOLS) {
            b.append(",{\"type\":\"function\",\"function\":{\"name\":").append(Api.jstr(t[0]))
             .append(",\"description\":").append(Api.jstr(t[1]))
             .append(",\"parameters\":{\"type\":\"object\",\"properties\":{");
            String[] names = argsOf(t);
            for (int i = 0; i < names.length; i++) {
                if (i > 0) b.append(',');
                b.append(Api.jstr(names[i])).append(":{\"type\":\"string\",\"description\":")
                 .append(Api.jstr(names[i])).append('}');
            }
            b.append("},\"required\":[");
            for (int i = 0; i < names.length; i++) {
                if (i > 0) b.append(',');
                b.append(Api.jstr(names[i]));
            }
            b.append("]}}}");
        }
        return b.toString();
    }

    static String[] argsOf(String[] tool) {
        if (tool.length <= 2 || tool[2] == null || tool[2].length() == 0) return new String[0];
        return tool[2].split(",");
    }

    // ── 업무 저장소 ─────────────────────────────────────────
    static class Task {
        int id; int agentId; String title = ""; String desc = ""; String status = "pending"; String result = "";
        String line() {
            return id + "|" + agentId + "|" + one(title) + "|" + one(desc) + "|" + status + "|" + one(result);
        }
        static String one(String s) { return s == null ? "" : s.replace("\n", " ").replace("|", "/"); }
    }

    static List<Task> tasks(Store st) {
        List<Task> out = new ArrayList<Task>();
        String txt = st.readText("tasks.txt");
        if (txt == null) return out;
        for (String line : txt.split("\n")) {
            if (line.trim().length() == 0) continue;
            String[] p = line.split("\\|", -1);
            if (p.length < 5) continue;
            Task t = new Task();
            try { t.id = Integer.parseInt(p[0].trim()); } catch (Exception e) { continue; }
            try { t.agentId = Integer.parseInt(p[1].trim()); } catch (Exception e) { continue; }
            t.title = p[2]; t.desc = p[3]; t.status = p[4];
            t.result = p.length > 5 ? p[5] : "";
            out.add(t);
        }
        return out;
    }

    static void save(Store st, List<Task> list) {
        StringBuilder b = new StringBuilder();
        for (Task t : list) b.append(t.line()).append('\n');
        st.writeText("tasks.txt", b.toString());
    }

    static Task byId(Store st, int id) {
        for (Task t : tasks(st)) if (t.id == id) return t;
        return null;
    }

    static void setStatus(Store st, int id, String status, String result) {
        synchronized (LOCK) {
            List<Task> all = tasks(st);
            for (Task t : all) {
                if (t.id != id) continue;
                t.status = status;
                if (result != null) t.result = result;
            }
            save(st, all);
        }
    }

    // ── 직원 ────────────────────────────────────────────────
    static boolean isBoss(String role) {
        if (role == null) return false;
        return role.contains("상사") || role.contains("팀장") || role.contains("PM")
            || role.contains("기획") || role.contains("총괄") || role.contains("리드");
    }

    static int findAgent(Store st, String who) {
        List<String[]> agents = st.loadAgents();
        if (who == null || who.trim().length() == 0) return 0;
        String q = who.trim();
        for (int i = 0; i < agents.size(); i++) {
            String[] a = agents.get(i);
            if (a[0].equals(q) || (a.length > 1 && a[1].equals(q))) return i + 1;
        }
        for (int i = 0; i < agents.size(); i++) {
            String[] a = agents.get(i);
            if (a[0].contains(q) || (a.length > 1 && a[1].contains(q))) return i + 1;
        }
        return 0;
    }

    /** 직군에 맞는 담당자를 고른다(없으면 한가한 사람). */
    static int pickWorker(Store st, String goal, int selfId) {
        List<String[]> agents = st.loadAgents();
        String[][] routes = {
            {"개발", "백엔드", "프론트", "코드", "구현", "API", "서버", "앱"},
            {"디자인", "UI", "화면", "로고", "색"},
            {"테스트", "QA", "검증", "버그"},
            {"문서", "작성", "보고서", "가이드"},
            {"데이터", "분석", "통계", "지표"}
        };
        String[][] roles = {
            {"백엔드", "프론트", "개발", "엔지니어"},
            {"디자인", "디자이너"},
            {"QA", "테스트"},
            {"문서", "작가", "라이터"},
            {"데이터", "분석"}
        };
        int group = -1;
        for (int g = 0; g < routes.length; g++) {
            for (String k : routes[g]) if (goal != null && goal.contains(k)) { group = g; break; }
            if (group >= 0) break;
        }
        List<Integer> order = new ArrayList<Integer>();
        for (int i = 0; i < agents.size(); i++) {
            int id = i + 1;
            if (id == selfId) continue;
            String role = agents.get(i).length > 1 ? agents.get(i)[1] : "";
            if (isBoss(role)) continue;
            if (group >= 0) {
                boolean hit = false;
                for (String k : roles[group]) if (role.contains(k)) { hit = true; break; }
                if (!hit) continue;
            }
            order.add(id);
        }
        if (order.isEmpty()) {
            for (int i = 0; i < agents.size(); i++) {
                int id = i + 1;
                if (id == selfId) continue;
                if (isBoss(agents.get(i).length > 1 ? agents.get(i)[1] : "")) continue;
                order.add(id);
            }
        }
        if (order.isEmpty()) return 0;
        // 진행 중 업무가 가장 적은 사람
        int best = order.get(0), bestLoad = Integer.MAX_VALUE;
        for (int id : order) {
            int load = 0;
            for (Task t : tasks(st)) if (t.agentId == id && !"done".equals(t.status)) load++;
            if (load < bestLoad) { bestLoad = load; best = id; }
        }
        return best;
    }

    // ── 지시서 ──────────────────────────────────────────────
    static String instruction(String goal, String role, String title) {
        StringBuilder b = new StringBuilder();
        b.append("[지시서] ").append(title).append('\n');
        b.append("목표: ").append(goal).append('\n');
        b.append("담당: ").append(role).append('\n');
        b.append("1) 먼저 필요한 정보를 확인하세요. 파일·명령이 필요하면 도구를 실제로 실행해 결과를 근거로 쓰세요.\n");
        b.append("2) 코드·문서는 답변 글에 붙이지 말고 반드시 write_file 도구로 파일에 저장하세요. ");
        b.append("경로는 상대 경로(예: 프로젝트이름/index.html)로 쓰면 project 폴더 안에 만들어지고 [📁 결과물]에서 열립니다. ");
        b.append("여러 파일이면 write_file 을 파일마다 호출하세요. HTML 은 index.html, 스타일은 style.css, 스크립트는 app.js 로 나눕니다.\n");
        b.append("3) 파이썬이 필요하면 py_run 또는 py_file, 패키지는 pip_install, 버전 관리는 git_init·git_save 를 쓰세요. ");
        b.append("저장한 뒤에는 read_file 또는 list_dir 로 실제로 만들어졌는지 확인하세요.\n");
        b.append("4) 확인한 사실과 실행한 도구, 저장한 파일 경로를 정리해 보고하세요. 추측은 '추측'이라고 밝힙니다.\n");
        b.append("5) 끝나면 complete_task 로 결과를 남기고, 상사에게 한 문단으로 보고하세요. 저장하지 못한 파일이 있으면 이유를 그대로 알리세요.\n");
        b.append("도구를 최소 1개 이상 실제로 실행하고, 그 결과를 근거로 답하세요.");
        return b.toString();
    }

    // ── 실행 ────────────────────────────────────────────────
    static String execute(Store st, String name, Map<String, Object> args, int selfId) {
        Map<String, Object> a = args == null ? new LinkedHashMap<String, Object>() : args;
        try {
            if ("list_workers".equals(name)) return listWorkers(st);
            if ("list_tasks".equals(name)) return listTasks(st);
            if ("log_work".equals(name)) {
                String note = str(a.get("note"));
                if (note.length() == 0) note = "업무 일지";
                st.appendChat(selfId > 0 ? selfId : 1, "assistant", "[일지] " + note);
                return "기록했습니다: " + note;
            }
            if ("complete_task".equals(name)) {
                int id = parseInt(str(a.get("id")), 0);
                Task t = byId(st, id);
                if (t == null) return "그 번호의 업무가 없습니다: " + id;
                setStatus(st, id, "done", str(a.get("result")));
                return "업무 #" + id + " 를 완료로 표시했습니다.";
            }
            if ("talk_to_agent".equals(name)) return talk(st, str(a.get("agent")), str(a.get("message")), selfId);
            if ("dispatch_orders".equals(name)) return dispatch(st, str(a.get("goal")), selfId);
            if ("delegate_work".equals(name)) {
                int who = findAgent(st, str(a.get("agent")));
                if (who == 0) return "그런 직원이 없습니다. list_workers 로 확인하세요.";
                String task = str(a.get("task"));
                Task t = addTask(st, who, shortTitle(task), task, selfId);
                return "업무 #" + t.id + " 를 " + nameOf(st, who) + " 에게 맡겼습니다. 지시서를 전달하고 실행을 시작했습니다.";
            }
            if ("create_task".equals(name)) {
                int who = findAgent(st, str(a.get("agent")));
                if (who == 0) who = pickWorker(st, str(a.get("title")), selfId);
                if (who == 0) return "맡을 직원이 없습니다. 먼저 직원을 추가하세요.";
                Task t = addTask(st, who, shortTitle(str(a.get("title"))), str(a.get("desc")), selfId);
                return "업무 #" + t.id + " (" + t.title + ") 를 " + nameOf(st, who) + " 에게 만들었습니다.";
            }
        } catch (Exception e) {
            return "도구 실행 오류: " + e.getClass().getSimpleName() + ": " + e.getMessage();
        }
        return "알 수 없는 협업 도구입니다: " + name;
    }

    static String str(Object o) { return o == null ? "" : String.valueOf(o).trim(); }

    static int parseInt(String s, int def) {
        try { return Integer.parseInt(s.replaceAll("[^0-9-]", "")); } catch (Exception e) { return def; }
    }

    static String nameOf(Store st, int id) {
        List<String[]> agents = st.loadAgents();
        if (id >= 1 && id <= agents.size()) return agents.get(id - 1)[0];
        return "직원" + id;
    }

    static String roleOf(Store st, int id) {
        List<String[]> agents = st.loadAgents();
        if (id >= 1 && id <= agents.size() && agents.get(id - 1).length > 1) return agents.get(id - 1)[1];
        return "직원";
    }

    static String shortTitle(String s) {
        String t = s == null ? "" : s.trim().replaceAll("\\s+", " ");
        if (t.length() == 0) t = "맡은 일";
        return t.length() > 40 ? t.substring(0, 40) : t;
    }

    static Task addTask(Store st, int agentId, String title, String desc, int selfId) {
        Task t = new Task();
        synchronized (LOCK) {
            List<Task> all = tasks(st);
            int max = 0;
            for (Task x : all) if (x.id > max) max = x.id;
            t.id = max + 1;
            t.agentId = agentId;
            t.title = shortTitle(title);
            String goal = desc == null || desc.trim().length() == 0 ? t.title : desc;
            t.desc = instruction(goal, roleOf(st, agentId), t.title);
            t.status = "pending";
            all.add(t);
            save(st, all);
            System.out.println("[업무] #" + t.id + " → 직원 " + agentId + " (" + t.title + ")");
        }
        // 지시서를 담당자 대화에 실제로 넣는다
        st.appendChat(agentId, "user", t.desc);
        run(st, t.id);
        return t;
    }

    static String dispatch(Store st, String goal, int selfId) {
        String g = goal == null ? "" : goal.trim();
        if (g.length() == 0) return "무엇을 맡길지(목표)가 비어 있습니다.";
        List<Integer> who = new ArrayList<Integer>();
        int first = pickWorker(st, g, selfId);
        if (first == 0) {
            List<String[]> all = st.loadAgents();
            for (int i = 0; i < all.size(); i++) if (i + 1 != selfId) { first = i + 1; break; }
        }
        if (first == 0) {
            // 다른 직원이 없으면 상사가 직접 진행한다(배정이 '없음'으로 끝나지 않게)
            if (selfId <= 0) return "맡을 직원이 없습니다. 직원을 먼저 추가하세요.";
            Task t = addTask(st, selfId, shortTitle(g), g, selfId);
            return "배정 완료 — 다른 직원이 없어 " + nameOf(st, selfId) + "(#" + t.id
                + ")가 직접 진행합니다. 지시서를 전달하고 실행을 시작했습니다.";
        }
        who.add(first);
        // 남는 직원 중 한 명 더(서로 다른 직군이면 함께)
        List<String[]> agents = st.loadAgents();
        for (int i = 0; i < agents.size() && who.size() < 2; i++) {
            int id = i + 1;
            if (id == selfId || who.contains(id)) continue;
            if (isBoss(agents.get(i).length > 1 ? agents.get(i)[1] : "")) continue;
            who.add(id);
        }
        StringBuilder b = new StringBuilder("배정 완료 — ");
        for (int id : who) {
            Task t = addTask(st, id, shortTitle(g), g, selfId);
            b.append(nameOf(st, id)).append("(#").append(t.id).append(") ");
        }
        b.append("에게 지시서를 전달하고 실행을 시작했습니다.");
        return b.toString();
    }

    static String listWorkers(Store st) {
        List<String[]> agents = st.loadAgents();
        List<Task> all = tasks(st);
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < agents.size(); i++) {
            int id = i + 1;
            String role = agents.get(i).length > 1 ? agents.get(i)[1] : "";
            int open = 0;
            for (Task t : all) if (t.agentId == id && !"done".equals(t.status)) open++;
            if (b.length() > 0) b.append('\n');
            b.append("#").append(id).append(' ').append(agents.get(i)[0]).append(" (").append(role).append(") · 진행 ").append(open).append("건");
        }
        return b.length() == 0 ? "직원이 없습니다." : b.toString();
    }

    static String listTasks(Store st) {
        List<Task> all = tasks(st);
        if (all.isEmpty()) return "업무가 없습니다.";
        StringBuilder b = new StringBuilder();
        int shown = 0;
        for (int i = all.size() - 1; i >= 0 && shown < 15; i--, shown++) {
            Task t = all.get(i);
            b.append("#").append(t.id).append(' ').append(t.title).append(" — ").append(nameOf(st, t.agentId))
             .append(" · ").append("done".equals(t.status) ? "완료" : "running".equals(t.status) ? "진행 중" : "대기");
            if (t.result != null && t.result.length() > 0) b.append(" · ").append(clip(t.result, 60));
            b.append('\n');
        }
        return b.toString().trim();
    }

    static String clip(String s, int n) {
        if (s == null) return "";
        String t = s.replace("\n", " ").trim();
        return t.length() > n ? t.substring(0, n) + "…" : t;
    }

    // ── 동료 대화 ───────────────────────────────────────────
    static String talk(Store st, String who, String message, int selfId) {
        int id = findAgent(st, who);
        if (id == 0) return "그런 직원이 없습니다. list_workers 로 확인하세요.";
        if (message.length() == 0) return "전할 말이 비어 있습니다.";
        st.appendChat(id, "user", "[" + nameOf(st, selfId > 0 ? selfId : 1) + "] " + message);
        Map<String, String> cfg = st.loadSettings();
        String system = Prompts.build(st, nameOf(st, id), roleOf(st, id), id);
        AiChat.Result r = AgentGraph.run(st, cfg, system, message, st.readChat(id), AgentGraph.MAX_TOOL_CALLS, id);
        String reply = r.ok() ? Api.cleanReply(r.reply) : ("응답 실패: " + (r.error == null ? "알 수 없는 오류" : r.error));
        if (reply.length() == 0) reply = "확인했습니다.";
        st.appendChat(id, "assistant", reply);
        st.appendChat(selfId > 0 ? selfId : 1, "assistant", "[" + nameOf(st, id) + "] " + reply);
        return nameOf(st, id) + ": " + reply;
    }

    // ── 백그라운드 실행기 ────────────────────────────────────
    static void run(final Store st, final int taskId) {
        POOL.submit(new Runnable() {
            public void run() {
                try { runTask(st, taskId); } catch (Exception e) { /* 기록만 */ }
            }
        });
    }

    /** 앱을 다시 켰을 때 pending/running 으로 남은 업무를 이어서 실행한다. */
    static void resume(Store st) {
        try {
            List<Task> all = tasks(st);
            int n = 0;
            for (Task t : all) {
                if ("done".equals(t.status)) continue;
                setStatus(st, t.id, "pending", null);
                run(st, t.id);
                n++;
            }
            if (n > 0) System.out.println("[업무] 재시작 후 " + n + "건 이어서 실행");
        } catch (Exception e) { /* 무시 */ }
    }

    static void runTask(Store st, int taskId) {
        Task t = byId(st, taskId);
        if (t == null || "done".equals(t.status)) return;
        setStatus(st, taskId, "running", null);
        Map<String, String> cfg = st.loadSettings();
        String system = Prompts.build(st, nameOf(st, t.agentId), roleOf(st, t.agentId), t.agentId);
        AiChat.Result r = AgentGraph.run(st, cfg, system, t.desc, st.readChat(t.agentId), AgentGraph.MAX_TOOL_CALLS, t.agentId);
        String reply = r.ok() ? Api.cleanReply(r.reply) : "";
        if (reply.length() == 0) {
            reply = r.ok() ? "업무를 진행했지만 정리된 답을 받지 못했습니다."
                           : "업무 수행 실패: " + (r.error == null ? "알 수 없는 오류" : r.error);
        }
        st.appendChat(t.agentId, "assistant", reply);
        // 결과물을 project/<id>-<제목>/ 에 실제 파일로 남긴다
        List<String> files = saveDeliverables(st, t, reply, r);
        String fileNote = files.isEmpty()
            ? "저장된 코드 산출물 없음(REPORT.md만)"
            : "결과물 " + files.size() + "개 → project/" + t.id + "-" + slug(t.title) + "/ (" + joinShort(files) + ")";
        st.appendChat(t.agentId, "assistant", "[결과물] " + fileNote);
        setStatus(st, taskId, "done", clip(stripCode(reply), 200) + " · " + fileNote);
        // 상사에게 완료 보고
        List<String[]> agents = st.loadAgents();
        int boss = 0;
        for (int i = 0; i < agents.size(); i++) {
            if (isBoss(agents.get(i).length > 1 ? agents.get(i)[1] : "")) { boss = i + 1; break; }
        }
        if (boss > 0 && boss != t.agentId) {
            st.appendChat(boss, "assistant", "[완료 보고] " + nameOf(st, t.agentId) + " · #" + t.id + " " + t.title
                + " → " + clip(stripCode(reply), 160) + "\n" + fileNote);
        } else {
            // 상사가 직접 한 경우에도 사용자에게 완료 보고가 보이게 한다
            st.appendChat(t.agentId, "assistant", "[완료 보고] #" + t.id + " " + t.title
                + " → " + clip(stripCode(reply), 200) + "\n" + fileNote
                + "\n하단 📁 결과물에서 파일을 열어 볼 수 있습니다.");
        }
    }

    /** 보고용 요약: 코드블록을 빼고 사람이 읽을 문장만 남긴다. */
    static String stripCode(String s) {
        if (s == null) return "";
        StringBuilder b = new StringBuilder();
        boolean in = false;
        String[] lines = s.split("\n");
        for (int i = 0; i < lines.length; i++) {
            String t = lines[i].trim();
            if (t.startsWith("```")) { in = !in; continue; }
            if (in) continue;
            if (t.length() > 0) b.append(t).append(' ');
        }
        return b.toString().trim();
    }

    // ── 결과물 저장(project/<id>-<제목>/) ─────────────────────
    static final String[][] EXT = {
        {"html", "html"}, {"css", "css"}, {"javascript", "js"}, {"js", "js"}, {"jsx", "jsx"},
        {"typescript", "ts"}, {"ts", "ts"}, {"tsx", "tsx"}, {"python", "py"}, {"py", "py"},
        {"java", "java"}, {"kotlin", "kt"}, {"json", "json"}, {"yaml", "yml"}, {"yml", "yml"},
        {"markdown", "md"}, {"md", "md"}, {"bash", "sh"}, {"sh", "sh"}, {"shell", "sh"},
        {"sql", "sql"}, {"xml", "xml"}, {"txt", "txt"}, {"text", "txt"}
    };

    static String extFor(String lang) {
        String l = lang == null ? "" : lang.trim().toLowerCase();
        for (int i = 0; i < EXT.length; i++) if (EXT[i][0].equals(l)) return EXT[i][1];
        return (l.length() > 0 && l.length() <= 5) ? l : "txt";
    }

    static String slug(String src) {
        String t = src == null ? "" : src.trim().toLowerCase();
        t = t.replaceAll("[^0-9a-z가-힣]+", "-");
        t = t.replaceAll("^-+", "").replaceAll("-+$", "");
        if (t.length() > 30) t = t.substring(0, 30);
        return t.length() == 0 ? "task" : t;
    }

    /** 파일 쓰기. 실패하면 false(권한 문제 등) — 호출부가 사용자에게 알린다. */
    static boolean writeText(File f, String text) {
        try {
            File parent = f.getParentFile();
            if (parent != null) parent.mkdirs();
            FileOutputStream out = new FileOutputStream(f);
            OutputStreamWriter w = new OutputStreamWriter(out, "UTF-8");
            w.write(text == null ? "" : text);
            w.close();
            out.close();
            return f.isFile() && f.length() > 0;
        } catch (Exception e) {
            return false;
        }
    }

    static String nowStamp() {
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss");
        return f.format(new java.util.Date());
    }

    /** 응답의 코드블록을 파일로 저장하고 REPORT.md 를 만든다. 저장한 파일 이름 목록을 돌려준다. */
    /** 채팅 답변에 코드가 들어 있으면 업무 없이도 결과물로 저장한다(대화에서 만든 산출물). */
    static List<String> saveChatDeliverables(Store st, String title, String reply) {
        Task t = new Task();
        int max = 0;
        for (Task x : tasks(st)) if (x.id > max) max = x.id;
        t.id = Math.max(1, max + 1);
        t.title = shortTitle(title == null || title.trim().length() == 0 ? "대화 결과물" : title);
        t.agentId = 1;
        t.desc = title == null ? "" : title;
        AiChat.Result r = new AiChat.Result();
        return saveDeliverables(st, t, reply, r);
    }

    static List<String> saveDeliverables(Store st, Task t, String reply, AiChat.Result r) {
        List<String> saved = new ArrayList<String>();
        String dirName = t.id + "-" + slug(t.title);
        File base = new File(st.projectDir(), dirName);
        base.mkdirs();
        Pattern block = Pattern.compile("(?s)```([A-Za-z0-9_+#.-]*)[ \t]*\r?\n(.*?)```");
        Matcher m = block.matcher(reply == null ? "" : reply);
        java.util.Map<String, Integer> used = new java.util.LinkedHashMap<String, Integer>();
        int failed = 0;
        Pattern nameIn = Pattern.compile("^\\s*(?:<!--|//|#|/\\*)?\\s*([A-Za-z0-9_.-]{1,40}\\.(?:html|css|js|jsx|ts|tsx|py|java|kt|json|yml|yaml|md|sh|sql|xml|txt))");
        while (m.find()) {
            String lang = m.group(1);
            String body = m.group(2);
            if (body == null) continue;
            String ext = extFor(lang);
            String fname = null;
            Matcher nm = nameIn.matcher(body);
            if (nm.find()) fname = nm.group(1);
            if (fname == null) {
                int n = used.containsKey(ext) ? used.get(ext) + 1 : 1;
                used.put(ext, n);
                // 언어별 기본 파일명(모델이 이름을 안 적었을 때) — HTML 이 참조하는 이름과 맞춘다
                String base0 = defaultName(ext);
                fname = (n == 1) ? base0 : ("part" + n + "." + ext);
            }
            if (new File(base, fname).exists()) {
                int k = 2;
                while (new File(base, "v" + k + "-" + fname).exists()) k++;
                fname = "v" + k + "-" + fname;
            }
            if (writeText(new File(base, fname), body)) saved.add(fname);
            else failed++;
        }
        StringBuilder rep = new StringBuilder();
        rep.append("# 업무 #").append(t.id).append(" · ").append(t.title).append("\n\n");
        rep.append("- 담당: ").append(nameOf(st, t.agentId)).append(" (").append(roleOf(st, t.agentId)).append(")\n");
        rep.append("- 저장 위치: project/").append(dirName).append("/\n");
        rep.append("- 완료 시각: ").append(nowStamp()).append("\n");
        if (r != null && r.steps != null) rep.append("- 도구 단계: ").append(r.steps.size()).append("회\n");
        rep.append("\n## 지시서\n\n").append(t.desc == null ? "" : t.desc).append("\n");
        rep.append("\n## 결과\n\n").append(reply == null ? "" : reply).append("\n");
        rep.append("\n## 파일\n\n");
        if (saved.isEmpty()) rep.append("- (코드 산출물 없음 — 결과 본문만 저장)\n");
        else for (int i = 0; i < saved.size(); i++) rep.append("- ").append(saved.get(i)).append("\n");
        writeText(new File(base, "REPORT.md"), rep.toString());
        if (failed > 0 && saved.isEmpty()) {
            st.appendChat(t.agentId, "assistant",
                "[권한 필요] 결과물 파일을 저장하지 못했습니다. 폰 설정에서 이 앱의 '모든 파일 접근' 권한을 켜 주세요. "
                + "하단의 [권한 설정] 버튼을 누르면 설정 화면이 열립니다.");
        }
        // 앱 데이터 폴더 밖(사용자가 찾기 쉬운 곳)에도 같은 내용을 둔다
        if (Store.EXTERNAL != null) {
            try {
                File ext = new File(Store.EXTERNAL != null ? new File(Store.EXTERNAL, "project") : null, dirName);
                ext.mkdirs();
                for (int i = 0; i < saved.size(); i++) {
                    writeText(new File(ext, saved.get(i)), readFileText(new File(base, saved.get(i))));
                }
                writeText(new File(ext, "REPORT.md"), rep.toString());
            } catch (Exception e) { /* 무시 */ }
        }
        return saved;
    }

    static String defaultName(String ext) {
        if ("html".equals(ext)) return "index.html";
        if ("css".equals(ext)) return "style.css";
        if ("js".equals(ext)) return "app.js";
        if ("jsx".equals(ext)) return "App.jsx";
        if ("ts".equals(ext) || "tsx".equals(ext)) return "main." + ext;
        if ("py".equals(ext)) return "main.py";
        if ("json".equals(ext)) return "data.json";
        if ("md".equals(ext)) return "README.md";
        if ("sh".equals(ext)) return "run.sh";
        if ("sql".equals(ext)) return "schema.sql";
        if ("yml".equals(ext)) return "config.yml";
        if ("java".equals(ext)) return "Main.java";
        return "index." + ext;
    }

    static String joinShort(List<String> xs) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < xs.size() && i < 8; i++) {
            if (i > 0) b.append(", ");
            b.append(xs.get(i));
        }
        if (xs.size() > 8) b.append(" …");
        return b.toString();
    }

    static String readFileText(File f) {
        try {
            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(new java.io.FileInputStream(f), "UTF-8"));
            StringBuilder b = new StringBuilder();
            char[] buf = new char[4096];
            int n;
            while ((n = r.read(buf)) > 0) b.append(buf, 0, n);
            r.close();
            return b.toString();
        } catch (Exception e) { return ""; }
    }

    /** 모델이 도구를 하나도 쓰지 않았을 때 실제로 실행할 도구(말만 하고 끝내지 않게). */
    static String forcedTool(Store st, int agentId, String userText) {
        String role = roleOf(st, agentId);
        String text = userText == null ? "" : userText;
        boolean work = text.matches("(?s).*(만들|구현|개발|수정|고쳐|추가|작성|리팩|테스트|배포|분석|조사|정리|기획|디자인|사이트|앱|챗봇).*");
        // 첫 직원은 상사로 본다(이름·역할이 무엇이든 배정은 상사가 한다)
        boolean boss = isBoss(role) || agentId == 1 || role.length() == 0;
        if (boss && work) {
            Map<String, Object> a = new LinkedHashMap<String, Object>();
            a.put("goal", text);
            return execute(st, "dispatch_orders", a, agentId);
        }
        if (work) {
            Map<String, Object> a = new LinkedHashMap<String, Object>();
            a.put("note", shortTitle(text));
            return execute(st, "log_work", a, agentId);
        }
        Map<String, Object> a = new LinkedHashMap<String, Object>();
        a.put("note", "확인: " + shortTitle(text));
        return execute(st, "log_work", a, agentId);
    }
}
