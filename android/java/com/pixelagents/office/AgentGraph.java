package com.pixelagents.office;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;

import org.jgrapht.Graph;
import org.jgrapht.graph.DefaultEdge;
import org.jgrapht.graph.DirectedPseudograph;

/**
 * AgentGraph — 실제 외부 라이브러리 JGraphT(org.jgrapht)로 만든 에이전트 한 턴 그래프.
 *
 * START → model → verify ─┬→ retry → model   (근거 없는 주장이면 다시 시킨다)
 *                          └→ END
 *
 * · 그래프 구조(정점·간선)와 순회는 JGraphT(org.jgrapht) 가 담당한다.
 * · 도구 호출 상한 80회(설정값으로 조절).
 * · verify 노드: "파일을 만들었다"고 말했는데 쓰기 도구 기록이 없으면 재실행을 요구하고,
 *   그래도 우기면 정직한 문장으로 바꾼다(환각 차단).
 * · 라이브러리를 못 쓰는 환경(구형 ART 등)에서는 같은 규칙의 순수 자바 루프로 대신한다.
 */
final class AgentGraph {

    static final int MAX_TOOL_CALLS = 80;
    static final int MAX_VERIFY_RETRIES = 2;
    /** 그래프 전체 시간 상한(이 시간을 넘으면 지금까지의 답으로 끝낸다 → 화면 멈춤 방지). */
    static final long MAX_GRAPH_MS = 8L * 60L * 1000L;

    private static final Set<String> WRITE_TOOLS = new LinkedHashSet<String>();
    private static final Set<String> EXEC_TOOLS = new LinkedHashSet<String>();
    static {
        Collections.addAll(WRITE_TOOLS, "write_file", "edit_file", "file_write", "save_file",
                "create_file", "append_file", "make_dir", "mkdir", "deliverables_save");
        Collections.addAll(EXEC_TOOLS, "run_command", "run_python", "pip_install", "npm_install",
                "node_run", "term_run");
    }

    private static final Pattern CLAIM = Pattern.compile(
        "(만들었|만들어\\s*놨|저장했|저장해\\s*놨|작성했|작성해\\s*놨|생성했|생성해\\s*놨|추가했|추가해\\s*놨|수정했|수정해\\s*놨|고쳤|완성했|배포했|실행했|커밋했|설치했)");
    private static final Pattern FILE_HINT = Pattern.compile(
        "(파일|폴더|디렉터리|project/|\\.html|\\.css|\\.js|\\.py|\\.md|\\.json|README)", Pattern.CASE_INSENSITIVE);
    private static final Pattern EXEC_CLAIM = Pattern.compile("(실행했|돌렸|커밋했|설치했|배포했)");
    private static final Pattern NEGATIVE = Pattern.compile(
        "(못\\s*했|못했|실패|안\\s*됐|안됐|아직|없습니다|없어요|안\\s*했|안했|불가)");

    private AgentGraph() {}

    /** 그래프 실행 중 주고받는 상태(노드 사이를 흐르는 값). */
    static final class State {
        String userText;
        String reply = "";
        String error;
        String model = "";
        int contextTokens;
        int attempt;
        final List<Map<String, Object>> steps = new ArrayList<Map<String, Object>>();
        List<String> missing = new ArrayList<String>();
    }

    /* ── 검증 규칙 ─────────────────────────────────────────── */

    static List<String> unverifiedClaims(String reply, List<Map<String, Object>> steps) {
        List<String> missing = new ArrayList<String>();
        if (reply == null || reply.trim().isEmpty()) return missing;
        if (NEGATIVE.matcher(reply).find()) return missing;
        if (!CLAIM.matcher(reply).find()) return missing;

        Set<String> done = new LinkedHashSet<String>();
        if (steps != null) {
            for (Map<String, Object> s : steps) {
                Object t = s.get("tool");
                if (t == null) t = s.get("name");
                if (t != null) done.add(String.valueOf(t));
            }
        }
        boolean wrote = false, execd = false;
        for (String d : done) {
            if (WRITE_TOOLS.contains(d)) wrote = true;
            if (EXEC_TOOLS.contains(d)) execd = true;
        }
        if (FILE_HINT.matcher(reply).find() && !wrote) missing.add("파일 쓰기");
        if (EXEC_CLAIM.matcher(reply).find() && !execd) missing.add("명령 실행");
        if (done.isEmpty() && missing.isEmpty()) missing.add("도구 실행");
        return missing;
    }

    static String honestReply(String reply, List<String> missing) {
        StringBuilder what = new StringBuilder();
        for (int i = 0; i < missing.size(); i++) {
            if (i > 0) what.append(", ");
            what.append(missing.get(i));
        }
        String body = reply == null ? "" : CLAIM.matcher(reply.trim()).replaceAll("하려고 했");
        return body + "\n\n다만 " + what + " 기록이 실제로는 남지 않았습니다. 아직 처리되지 않았으니 이어서 진행할게요.";
    }

    /* ── 실행 ─────────────────────────────────────────────── */

    static AiChat.Result run(Store store, Map<String, String> cfg, String system, String userText,
                             List<String[]> history, int maxSteps, int agentId) {
        int limit = Math.max(1, Math.min(maxSteps <= 0 ? MAX_TOOL_CALLS : maxSteps, MAX_TOOL_CALLS));
        try {
            return viaGraph(store, cfg, system, userText, history, limit, agentId);
        } catch (Throwable t) {
            // 라이브러리를 못 쓰는 환경: 같은 규칙의 순수 자바 루프
            return loop(store, cfg, system, userText, history, limit, agentId);
        }
    }

    /**
     * JGraphT 로 그래프를 만들고 노드를 따라 실행한다.
     *   START → model → verify ─┬→ retry → model
     *                            └→ END
     */
    private static AiChat.Result viaGraph(final Store store, final Map<String, String> cfg,
                                          final String system, final String userText,
                                          final List<String[]> history, final int limit,
                                          final int agentId) throws Exception {
        final List<String[]> convo = new ArrayList<String[]>(
                history == null ? new ArrayList<String[]>() : history);

        Graph<String, DefaultEdge> g = new DirectedPseudograph<String, DefaultEdge>(DefaultEdge.class);
        g.addVertex("START");
        g.addVertex("model");
        g.addVertex("verify");
        g.addVertex("retry");
        g.addVertex("END");
        g.addEdge("START", "model");
        g.addEdge("model", "verify");
        g.addEdge("verify", "retry");
        g.addEdge("verify", "END");
        g.addEdge("retry", "model");

        State st = new State();
        st.userText = userText;

        String node = "START";
        int guard = 0;
        final long started = System.currentTimeMillis();
        while (!"END".equals(node) && guard++ < 40) {
            if (System.currentTimeMillis() - started > MAX_GRAPH_MS) break;
            if ("model".equals(node)) {
                AiChat.Result r = AiChat.send(store, cfg, system, st.userText, convo, limit, agentId);
                if (r == null) {
                    AiChat.Result err = new AiChat.Result();
                    err.error = "모델 응답이 없습니다";
                    return err;
                }
                st.reply = r.reply;
                st.error = r.error;
                st.model = r.model;
                st.contextTokens = r.contextTokens;
                st.steps.addAll(r.steps);
                if (!r.ok()) {
                    AiChat.Result out = new AiChat.Result();
                    out.error = r.error;
                    out.steps = new ArrayList<Map<String, Object>>(st.steps);
                    return out;
                }
            } else if ("verify".equals(node)) {
                st.missing = unverifiedClaims(st.reply, st.steps);
            } else if ("retry".equals(node)) {
                StringBuilder ask = new StringBuilder(st.userText);
                ask.append("\n\n[검증] 방금 답변에 실제로 하지 않은 일이 섞여 있습니다(");
                for (int i = 0; i < st.missing.size(); i++) {
                    if (i > 0) ask.append(", ");
                    ask.append(st.missing.get(i));
                }
                ask.append(" 기록 없음). 지금 도구를 실제로 호출해 처리하고, 처리한 것만 말해 주세요. ")
                   .append("도구로 할 수 없는 일이면 솔직히 못 한다고 적어 주세요.");
                st.userText = ask.toString();
                st.attempt++;
            }
            node = nextNode(g, node, st);
        }

        AiChat.Result res = new AiChat.Result();
        res.reply = st.reply;
        res.error = st.error;
        res.model = st.model;
        res.contextTokens = st.contextTokens;
        res.steps = new ArrayList<Map<String, Object>>(st.steps);
        if (!st.missing.isEmpty()) res.reply = honestReply(res.reply, st.missing);
        return res;
    }

    /** 그래프의 간선을 따라 다음 노드를 고른다(조건부 엣지). */
    private static String nextNode(Graph<String, DefaultEdge> g, String node, State st) {
        Set<String> out = new LinkedHashSet<String>();
        for (DefaultEdge e : g.outgoingEdgesOf(node)) out.add(g.getEdgeTarget(e));
        if ("START".equals(node)) return "model";
        if ("model".equals(node)) return "verify";
        if ("verify".equals(node)) {
            boolean retry = !st.missing.isEmpty() && st.attempt < MAX_VERIFY_RETRIES;
            String want = retry ? "retry" : "END";
            return out.contains(want) ? want : "END";
        }
        if ("retry".equals(node)) return "model";
        return "END";
    }

    /** 라이브러리를 못 쓸 때의 동일 규칙 루프. */
    private static AiChat.Result loop(Store store, Map<String, String> cfg, String system, String userText,
                                      List<String[]> history, int limit, int agentId) {
        List<String[]> convo = new ArrayList<String[]>(
                history == null ? new ArrayList<String[]>() : history);
        List<Map<String, Object>> all = new ArrayList<Map<String, Object>>();
        AiChat.Result last = null;
        String text = userText;
        for (int attempt = 0; attempt <= MAX_VERIFY_RETRIES; attempt++) {
            last = AiChat.send(store, cfg, system, text, convo, limit, agentId);
            if (last == null) return null;
            if (!last.ok()) return last;
            all.addAll(last.steps);
            last.steps = new ArrayList<Map<String, Object>>(all);
            List<String> missing = unverifiedClaims(last.reply, all);
            if (missing.isEmpty()) return last;
            if (attempt == MAX_VERIFY_RETRIES) {
                last.reply = honestReply(last.reply, missing);
                return last;
            }
            StringBuilder ask = new StringBuilder(text);
            ask.append("\n\n[검증] 방금 답변에 실제로 하지 않은 일이 섞여 있습니다(");
            for (int i = 0; i < missing.size(); i++) {
                if (i > 0) ask.append(", ");
                ask.append(missing.get(i));
            }
            ask.append(" 기록 없음). 지금 도구를 실제로 호출해 처리하고, 처리한 것만 말해 주세요.");
            text = ask.toString();
        }
        return last;
    }
}
