package com.pixelagents.office;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * AgentGraph — LangGraph 와 같은 '노드 + 조건부 엣지' 구조를 자바로 구현한 에이전트 한 턴.
 *
 * START → route → model ⇄ tools → verify ─┬→ model   (근거 없는 주장이면 다시 시킨다)
 *                                          └→ final
 *
 * · 도구 호출 상한 80회(설정값 maxSteps 로 조절)
 * · verify 노드: "파일을 만들었다"고 말했는데 실제 쓰기 도구 기록이 없으면
 *   그 주장을 인정하지 않고 다시 실행을 요구한다(환각 차단).
 * · 안드로이드에서 파이썬 없이 돌아가도록 외부 라이브러리 없이 순수 자바로 작성.
 */
final class AgentGraph {

    static final int MAX_TOOL_CALLS = 80;
    static final int MAX_VERIFY_RETRIES = 2;

    private static final Set<String> WRITE_TOOLS = new LinkedHashSet<String>();
    private static final Set<String> EXEC_TOOLS = new LinkedHashSet<String>();
    static {
        String[] w = {"write_file", "edit_file", "file_write", "save_file", "create_file",
                      "append_file", "make_dir", "mkdir", "deliverables_save"};
        for (String s : w) WRITE_TOOLS.add(s);
        String[] e = {"run_command", "run_python", "pip_install", "npm_install", "node_run", "term_run"};
        for (String s : e) EXEC_TOOLS.add(s);
    }

    private static final Pattern CLAIM = Pattern.compile(
        "(만들었|만들어\\s*놨|저장했|저장해\\s*놨|작성했|작성해\\s*놨|생성했|생성해\\s*놨|추가했|추가해\\s*놨|수정했|수정해\\s*놨|고쳤|완성했|배포했|실행했|커밋했|설치했)");
    private static final Pattern FILE_HINT = Pattern.compile(
        "(파일|폴더|디렉터리|project/|\\.html|\\.css|\\.js|\\.py|\\.md|\\.json|README)", Pattern.CASE_INSENSITIVE);
    private static final Pattern EXEC_CLAIM = Pattern.compile("(실행했|돌렸|커밋했|설치했|배포했)");
    private static final Pattern NEGATIVE = Pattern.compile(
        "(못\\s*했|못했|실패|안\\s*됐|안됐|아직|없습니다|없어요|안\\s*했|안했|불가)");

    private AgentGraph() {}

    /** 답변이 '했다'고 주장하지만 실제 도구 기록이 없는 항목. */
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

    /** 근거 없는 주장을 사실처럼 남기지 않도록 문장을 정직하게 바꾼다. */
    static String honestReply(String reply, List<String> missing) {
        StringBuilder what = new StringBuilder();
        for (int i = 0; i < missing.size(); i++) {
            if (i > 0) what.append(", ");
            what.append(missing.get(i));
        }
        String body = reply == null ? "" : CLAIM.matcher(reply.trim()).replaceAll("하려고 했");
        return body + "\n\n다만 " + what + " 기록이 실제로는 남지 않았습니다. 아직 처리되지 않았으니 이어서 진행할게요.";
    }

    /**
     * 그래프 실행. AiChat.send 를 model 노드로 쓰고, verify 결과에 따라 다시 돈다.
     */
    static AiChat.Result run(Store store, Map<String, String> cfg, String system, String userText,
                             List<String[]> history, int maxSteps, int agentId) {
        int limit = Math.max(1, Math.min(maxSteps <= 0 ? MAX_TOOL_CALLS : maxSteps, MAX_TOOL_CALLS));
        List<String[]> convo = new ArrayList<String[]>(history == null ? new ArrayList<String[]>() : history);
        List<Map<String, Object>> all = new ArrayList<Map<String, Object>>();

        AiChat.Result last = null;
        for (int attempt = 0; attempt <= MAX_VERIFY_RETRIES; attempt++) {
            last = AiChat.send(store, cfg, system, userText, convo, limit, agentId);
            if (last == null) return null;
            if (!last.ok()) return last;
            all.addAll(last.steps);
            last.steps = all;

            List<String> missing = unverifiedClaims(last.reply, all);
            if (missing.isEmpty()) return last;
            if (attempt == MAX_VERIFY_RETRIES) {
                last.reply = honestReply(last.reply, missing);
                return last;
            }
            // 검증 실패 → 근거를 요구하는 메시지를 덧붙여 다시 실행(같은 사용자 요청 유지)
            StringBuilder ask = new StringBuilder(userText == null ? "" : userText);
            ask.append("\n\n[검증] 방금 답변에 실제로 하지 않은 일이 섞여 있습니다(");
            for (int i = 0; i < missing.size(); i++) {
                if (i > 0) ask.append(", ");
                ask.append(missing.get(i));
            }
            ask.append(" 기록 없음). 지금 도구를 실제로 호출해 처리하고, 처리한 것만 말해 주세요. ")
               .append("도구로 할 수 없는 일이면 솔직히 못 한다고 적어 주세요.");
            userText = ask.toString();
        }
        return last;
    }
}
