package com.pixelagents.office;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * AI 채팅 — 도구를 연속해서 쓴다(최대 80단계).
 *
 * 모델이 tool_calls 를 돌려주면 그 도구를 실제로 실행하고 결과를 role:tool 로 되돌려
 * 다시 묻는다. 최종 답이 나올 때까지 반복하고, 채팅에는 사람이 읽을 수 있는 글만 넣는다.
 * (모델 응답 원문 JSON 이 말풍선에 그대로 보이던 문제를 여기서 막는다.)
 */
final class AiChat {

    static final int MAX_STEPS = 80;
    /** 모델에게 돌려주는 도구 출력의 최대 길이. */
    private static final int MAX_TOOL_TEXT = 4000;

    static class Result {
        String reply = "";
        String error = null;
        List<Map<String, Object>> steps = new ArrayList<Map<String, Object>>();
        String model = "";
        int contextTokens = 0;
        int status = 0;
        boolean ok() { return error == null; }
    }

    /** 도구를 쓰는 채팅 한 번. */
    static Result send(Store store, Map<String, String> cfg, String system, String userText,
                       List<String[]> history, int maxSteps) {
        return send(store, cfg, system, userText, history, maxSteps, 0);
    }

    /** agentId 를 알면 협업 도구(업무 배정)를 그 직원 이름으로 실행한다. 일하는 동안 화면에 상태를 방송한다. */
    static Result send(Store store, Map<String, String> cfg, String system, String userText,
                       List<String[]> history, int maxSteps, int agentId) {
        String toolId = null;
        if (agentId > 0) {
            try { toolId = Hub.workStart(agentId, "Bash", "생각하는 중"); } catch (Throwable t) { toolId = null; }
        }
        try {
            return sendInner(store, cfg, system, userText, history, maxSteps, agentId);
        } finally {
            if (agentId > 0) {
                try { Hub.workDone(agentId, toolId); } catch (Throwable t) { /* 무시 */ }
            }
        }
    }

    private static Result sendInner(Store store, Map<String, String> cfg, String system, String userText,
                       List<String[]> history, int maxSteps, int agentId) {
        Result out = new Result();
        String base = cfg.get("base_url");
        String model = cfg.get("model");
        String key = cfg.get("api_key");
        if (base == null || base.trim().length() == 0) { out.error = "base_url 이 비어 있습니다"; return out; }
        if (model == null || model.trim().length() == 0) { out.error = "모델명이 비어 있습니다"; return out; }

        List<Object> messages = new ArrayList<Object>();
        if (system != null && system.trim().length() > 0) messages.add(msg("system", system));
        if (history != null) {
            for (String[] h : history) {
                if (h == null || h.length < 2) continue;
                String role = h[0];
                if (!"user".equals(role) && !"assistant".equals(role)) continue;
                messages.add(msg(role, h[1]));
            }
        }
        // 기록에 이미 같은 사용자 메시지가 있으면 두 번 넣지 않는다
        boolean dup = false;
        if (!messages.isEmpty()) {
            Map<String, Object> last = MiniJson.obj(messages.get(messages.size() - 1));
            if ("user".equals(MiniJson.str(last.get("role")))
                && userText != null && userText.trim().equals(MiniJson.str(last.get("content")).trim())) {
                dup = true;
            }
        }
        if (!dup) messages.add(msg("user", userText));

        String url = endpoint(base);
        String tools = Tools.schemaJson();
        int steps = Math.max(1, Math.min(maxSteps, MAX_STEPS));
        // 도구를 반드시 쓰게 한다. 제공자가 "required" 를 거부하면 "auto" 로 물러난다.
        String toolChoice = "required";
        boolean usedTool = false;

        for (int step = 0; step < steps; step++) {
            Map<String, Object> body = new LinkedHashMap<String, Object>();
            body.put("model", model);
            body.put("messages", messages);
            body.put("temperature", num(cfg.get("temperature"), 0.7));
            body.put("max_tokens", (int) num(cfg.get("max_tokens"), 1024));
            body.put("tools", MiniJson.parse(tools));
            body.put("tool_choice", toolChoice);

            String[] res;
            try {
                res = post(url, key, MiniJson.write(body));
            } catch (Exception e) {
                out.error = e.getClass().getSimpleName() + ": " + e.getMessage();
                return out;
            }
            out.status = Integer.parseInt(res[0]);
            String text = res[1];
            if (text == null) { out.error = "응답이 없습니다"; return out; }
            if (out.status >= 400) {
                // tool_choice 를 지원하지 않는 제공자면 auto 로 한 번 더
                if ("required".equals(toolChoice)) {
                    toolChoice = "auto";
                    step--;
                    continue;
                }
                out.error = errorMessage(text, out.status);
                return out;
            }

            Map<String, Object> j = MiniJson.parseObject(text);
            if (j == null) { out.error = "응답을 해석하지 못했습니다: " + clip(text, 300); return out; }
            out.model = MiniJson.str(j.get("model"));
            List<Object> choices = MiniJson.arr(j.get("choices"));
            Map<String, Object> choice = choices.isEmpty() ? new LinkedHashMap<String, Object>()
                    : MiniJson.obj(choices.get(0));
            Map<String, Object> message = MiniJson.obj(choice.get("message"));
            List<Object> calls = MiniJson.arr(message.get("tool_calls"));
            String content = MiniJson.str(message.get("content"));

            if (calls.isEmpty()) {
                if (usedTool) { out.reply = content; return out; }
                // 말만 하고 도구를 하나도 안 썼다 → 실제로 하나 실행하고 그 결과로 답하게 한다
                Map<String, Object> a = new LinkedHashMap<String, Object>();
                a.put("note", userText == null ? "" : userText);
                String forced = Collab.forcedTool(store, agentId, userText);
                Map<String, Object> stepInfo = new LinkedHashMap<String, Object>();
                stepInfo.put("tool", "collab_auto");
                stepInfo.put("input", a);
                stepInfo.put("output", clip(forced, 1200));
                out.steps.add(stepInfo);
                Map<String, Object> assistant = new LinkedHashMap<String, Object>();
                assistant.put("role", "assistant");
                assistant.put("content", content == null ? "" : content);
                List<Object> synth = new ArrayList<Object>();
                Map<String, Object> one = new LinkedHashMap<String, Object>();
                one.put("id", "auto-" + step);
                one.put("type", "function");
                Map<String, Object> fn = new LinkedHashMap<String, Object>();
                fn.put("name", "list_workers");
                fn.put("arguments", "{}");
                one.put("function", fn);
                synth.add(one);
                assistant.put("tool_calls", synth);
                messages.add(assistant);
                Map<String, Object> toolMsg = new LinkedHashMap<String, Object>();
                toolMsg.put("role", "tool");
                toolMsg.put("tool_call_id", "auto-" + step);
                toolMsg.put("name", "list_workers");
                toolMsg.put("content", clip(forced, MAX_TOOL_TEXT));
                messages.add(toolMsg);
                usedTool = true;
                continue;
            }

            // 모델의 도구 요청 메시지를 그대로 보존한다(제미나이 thought_signature 포함).
            Map<String, Object> assistant = new LinkedHashMap<String, Object>();
            assistant.put("role", "assistant");
            assistant.put("content", message.containsKey("content") ? message.get("content") : "");
            assistant.put("tool_calls", calls);
            messages.add(assistant);

            for (Object c : calls) {
                Map<String, Object> call = MiniJson.obj(c);
                String id = MiniJson.str(call.get("id"));
                Map<String, Object> fn = MiniJson.obj(call.get("function"));
                String name = MiniJson.str(fn.get("name"));
                Map<String, Object> args = parseArgs(fn.get("arguments"));
                String stepTool = null;
                if (agentId > 0) {
                    try { stepTool = Hub.workStart(agentId, toolDisplay(name), toolLabel(name)); } catch (Throwable t) { stepTool = null; }
                }
                String result;
                try {
                    result = Tools.executeText(store, name, args, agentId);
                } finally {
                    if (agentId > 0 && stepTool != null) {
                        try { Hub.broadcast("{\"type\":\"agentToolDone\",\"id\":" + agentId + ",\"toolId\":" + Api.jstr(stepTool) + "}"); } catch (Throwable t) { /* 무시 */ }
                    }
                }
                usedTool = true;

                Map<String, Object> stepInfo = new LinkedHashMap<String, Object>();
                stepInfo.put("tool", name);
                stepInfo.put("input", args);
                stepInfo.put("output", clip(result, 1200));
                out.steps.add(stepInfo);

                Map<String, Object> toolMsg = new LinkedHashMap<String, Object>();
                toolMsg.put("role", "tool");
                toolMsg.put("tool_call_id", id);
                toolMsg.put("name", name);
                toolMsg.put("content", clip(result, MAX_TOOL_TEXT));
                messages.add(toolMsg);
            }
        }

        // 단계를 다 썼다 → 도구 없이 한 번 더 물어 사람이 읽을 최종 답을 받는다
        String finalText = finalAnswer(url, key, model, cfg, messages);
        if (finalText != null && finalText.trim().length() > 0) {
            out.reply = finalText;
            return out;
        }

        // 최종 답을 두 번 시도해도 비어 있으면: 원시 출력 대신 사람 말 한 줄만 남긴다.
        out.reply = summarizeSteps(out.steps);
        return out;
    }

    /** 도구 결과를 근거로 사람 말 최종 답을 받는다(도구 없이 한 번 더 묻기). */
    private static String finalAnswer(String url, String key, String model,
                                      Map<String, String> cfg, List<Object> messages) {
        try {
            List<Object> msgs = new ArrayList<Object>(messages);
            msgs.add(msg("user", "위 도구 실행 결과를 근거로 사용자에게 한국어로 짧게 답하세요. "
                + "JSON·도구 출력 원문을 그대로 붙이지 말고, 실제로 확인한 것만 쓰고 나머지는 추측이라고 밝히세요."));
            Map<String, Object> body = new LinkedHashMap<String, Object>();
            body.put("model", model);
            body.put("messages", msgs);
            body.put("temperature", num(cfg.get("temperature"), 0.7));
            body.put("max_tokens", (int) num(cfg.get("max_tokens"), 1024));
            String[] res = post(url, key, MiniJson.write(body));
            if (res[1] == null) return null;
            Map<String, Object> j = MiniJson.parseObject(res[1]);
            if (j == null) return null;
            List<Object> choices = MiniJson.arr(j.get("choices"));
            if (choices.isEmpty()) return null;
            Map<String, Object> message = MiniJson.obj(MiniJson.obj(choices.get(0)).get("message"));
            String c = MiniJson.str(message.get("content"));
            String cleaned = Api.cleanReply(c);
            if (cleaned != null && cleaned.trim().length() > 0) return cleaned;
            // 빈 응답(추론만 하고 끝난 경우 등) → 아주 짧게 다시 부탁한다
            msgs.add(msg("assistant", "(빈 응답)"));
            msgs.add(msg("user", "지금까지의 도구 결과만 근거로, 도구를 더 쓰지 말고, 한국어 3문장 이내로 "
                + "사용자에게 할 말을 쓰세요. '한 번 더 말씀해 주세요' 같은 회피 표현은 쓰지 말고, "
                + "확인한 사실과 지금 진행 중인 일을 담으세요."));
            body.put("messages", msgs);
            body.put("max_tokens", 300);
            res = post(url, key, MiniJson.write(body));
            if (res[1] == null) return null;
            j = MiniJson.parseObject(res[1]);
            if (j == null) return null;
            choices = MiniJson.arr(j.get("choices"));
            if (choices.isEmpty()) return null;
            message = MiniJson.obj(MiniJson.obj(choices.get(0)).get("message"));
            return Api.cleanReply(MiniJson.str(message.get("content")));
        } catch (Exception e) {
            return null;
        }
    }

    /** 도구 결과만 남았을 때: 도구 이름·출력 원문을 절대 노출하지 않고 사람 말 한 줄로. */
    static String summarizeSteps(List<Map<String, Object>> steps) {
        if (steps == null || steps.isEmpty()) {
            return "요청은 확인했지만 아직 실행한 작업이 없습니다. 어떤 일부터 할지 한 줄로 알려주시면 바로 시작합니다.";
        }
        // 배정이 실제로 일어났다면 그 사실이 사용자에게 가장 중요한 답이다
        String dispatch = null;
        List<String> names = new ArrayList<String>();
        for (int i = 0; i < steps.size(); i++) {
            Map<String, Object> s = steps.get(i);
            String o = MiniJson.str(s.get("output"));
            String tn = MiniJson.str(s.get("tool"));
            if (o != null && o.indexOf("배정 완료") >= 0 && dispatch == null) dispatch = o;
            String ko = toolKorean(tn);
            if (ko != null && names.indexOf(ko) < 0) names.add(ko);
        }
        if (dispatch != null) {
            String who = assigneeOf(dispatch);
            String num = between(dispatch, "#", ")");
            StringBuilder b = new StringBuilder();
            b.append("요청하신 작업을 ");
            b.append(who.length() > 0 ? who : "담당 직원");
            if (num.length() > 0) b.append("에게 업무 #").append(num).append("로");
            else b.append("에게 업무로");
            b.append(" 배정했습니다. 지시서에 목표·산출물·완료 기준을 담아 전달했고 지금 실행 중입니다.");
            if (dispatch.indexOf("직접 진행") >= 0) {
                b.append(" 다른 직원이 없어 직접 진행합니다.");
            }
            b.append(" 끝나면 결과물이 project 폴더에 저장되고, 하단 📁 결과물에서 바로 확인할 수 있습니다.");
            return b.toString();
        }
        String did = names.isEmpty() ? "도구" : joinKo(names);
        return did + " 등 " + steps.size() + "단계를 실제로 실행해 상황을 확인했습니다. "
            + "확인한 내용을 바탕으로 다음 작업을 이어가겠습니다. 더 구체적으로 시킬 일이 있으면 한 줄로 알려주세요.";
    }

    /** 원본 UI 가 알아보는 도구 이름(Read/Write/Bash/Grep …). 책상에서 타이핑·읽는 모션이 달라진다. */
    static String toolDisplay(String name) {
        if (name == null) return "Bash";
        if (name.equals("sys_cat") || name.equals("sys_ls") || name.startsWith("read_") || name.startsWith("file_read")) return "Read";
        if (name.startsWith("file_write") || name.startsWith("write_") || name.equals("file_edit")) return "Write";
        if (name.equals("find_grep") || name.indexOf("search") >= 0) return "Grep";
        if (name.equals("http_get") || name.startsWith("web_")) return "WebFetch";
        return "Bash";
    }

    /** 말풍선에 뜰 한국어 한 줄. */
    static String toolLabel(String name) {
        String ko = toolKorean(name);
        return ko != null ? ko : (name == null ? "작업 중" : name);
    }

    /** 도구 이름 → 사용자에게 보여줄 한국어 설명(원시 출력 대신). */
    static String toolKorean(String name) {
        if (name == null) return null;
        if (name.equals("sys_pwd")) return "현재 경로 확인";
        if (name.equals("sys_ls")) return "파일 목록 확인";
        if (name.equals("sys_cat")) return "파일 내용 확인";
        if (name.equals("run_command")) return "명령 실행";
        if (name.equals("list_workers")) return "직원 목록 확인";
        if (name.equals("list_tasks")) return "업무 목록 확인";
        if (name.equals("dispatch_orders")) return "업무 배정";
        if (name.equals("create_task")) return "업무 생성";
        if (name.equals("complete_task")) return "업무 완료 처리";
        if (name.equals("git_status")) return "깃 상태 확인";
        if (name.startsWith("file_")) return "파일 작업";
        // 새로 추가한 개발 도구(터미널·파일 IO·파이썬·pip·git)
        if (name.equals("term_run")) return "터미널 명령 실행";
        if (name.equals("write_file")) return "파일 저장";
        if (name.equals("append_file")) return "파일에 덧붙이기";
        if (name.equals("read_file")) return "파일 읽기";
        if (name.equals("list_dir")) return "폴더 목록 보기";
        if (name.equals("make_dir")) return "폴더 만들기";
        if (name.equals("delete_path")) return "파일 삭제";
        if (name.equals("py_install")) return "파이썬 설치";
        if (name.equals("py_run")) return "파이썬 코드 실행";
        if (name.equals("py_file")) return "파이썬 파일 실행";
        if (name.equals("pip_install")) return "패키지 설치";
        if (name.equals("pip_list")) return "패키지 목록";
        if (name.equals("git_init")) return "깃 저장소 만들기";
        if (name.equals("git_state")) return "깃 상태 확인";
        if (name.equals("git_save")) return "깃 커밋";
        if (name.equals("git_clone")) return "저장소 복제";
        if (name.equals("git_pull")) return "깃 당겨오기";
        if (name.equals("git_push_remote")) return "깃 올리기";
        if (name.equals("git_diff")) return "변경 내용 비교";
        if (name.equals("env_check")) return "실행 환경 점검";
        return null;
    }

    static String joinKo(List<String> xs) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < xs.size() && i < 3; i++) {
            if (i > 0) b.append(", ");
            b.append(xs.get(i));
        }
        return b.toString();
    }

    /** 배정 결과 문자열에서 담당자 이름만 뽑는다("다른 직원이 없어 수아" → "수아"). */
    static String assigneeOf(String dres) {
        String who = between(dres, "—", "(");
        int k = who.indexOf("없어 ");
        if (k >= 0) who = who.substring(k + 3).trim();
        int k2 = who.lastIndexOf(' ');
        if (who.startsWith("다른 직원이")) who = who.substring(who.lastIndexOf(' ') + 1);
        return who.trim();
    }

    static String between(String s, String a, String b) {
        if (s == null) return "";
        int i = s.indexOf(a);
        if (i < 0) return "";
        i += a.length();
        int j = s.indexOf(b, i);
        if (j < 0) return "";
        return s.substring(i, j).trim();
    }

    private static String firstLines(String text, int lines) {
        String[] parts = text.split("\n");
        StringBuilder b = new StringBuilder();
        int used = 0;
        for (String p : parts) {
            String t = p.trim();
            if (t.length() == 0) continue;
            if (used > 0) b.append(" / ");
            b.append(t.length() > 90 ? t.substring(0, 90) + "…" : t);
            if (++used >= lines) break;
        }
        return b.length() == 0 ? "(출력 없음)" : b.toString();
    }

    private static Map<String, Object> parseArgs(Object raw) {
        Map<String, Object> args = new LinkedHashMap<String, Object>();
        if (raw == null) return args;
        if (raw instanceof Map) return MiniJson.obj(raw);
        String s = MiniJson.str(raw);
        if (s.trim().length() == 0) return args;
        Map<String, Object> parsed = MiniJson.parseObject(s);
        return parsed == null ? args : parsed;
    }

    private static Map<String, Object> msg(String role, String content) {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        m.put("role", role);
        m.put("content", content == null ? "" : content);
        return m;
    }

    private static double num(String v, double def) {
        try { return v == null ? def : Double.parseDouble(v.trim()); } catch (Exception e) { return def; }
    }

    private static String clip(String s, int n) {
        if (s == null) return "";
        return s.length() > n ? s.substring(0, n) + "…" : s;
    }

    static String endpoint(String base) {
        String b = base.trim();
        while (b.endsWith("/")) b = b.substring(0, b.length() - 1);
        if (b.endsWith("/chat/completions")) return b;
        if (b.endsWith("/v1")) return b + "/chat/completions";
        return b + "/v1/chat/completions";
    }

    private static String errorMessage(String text, int status) {
        Map<String, Object> j = MiniJson.parseObject(text);
        String m = "";
        if (j != null) {
            Object err = j.get("error");
            if (err instanceof Map) m = MiniJson.str(MiniJson.obj(err).get("message"));
            else if (err != null) m = MiniJson.str(err);
            if (m.length() == 0) m = MiniJson.str(j.get("message"));
        }
        if (m.length() == 0) m = clip(text, 400);
        return "HTTP " + status + " · " + m;
    }

    /** {status, body} 를 돌려준다. */
    private static String[] post(String url, String key, String body) throws Exception {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setConnectTimeout(20000);
            c.setReadTimeout(120000);
            c.setRequestProperty("Content-Type", "application/json");
            c.setRequestProperty("Accept", "application/json");
            if (key != null && key.trim().length() > 0) {
                c.setRequestProperty("Authorization", "Bearer " + key.trim());
            }
            OutputStream os = c.getOutputStream();
            os.write(body.getBytes("UTF-8"));
            os.close();
            int code = c.getResponseCode();
            InputStream is = code >= 400 ? c.getErrorStream() : c.getInputStream();
            if (is == null) return new String[]{ String.valueOf(code), "" };
            BufferedReader r = new BufferedReader(new InputStreamReader(is, "UTF-8"));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = r.readLine()) != null) sb.append(line);
            r.close();
            return new String[]{ String.valueOf(code), sb.toString() };
        } finally {
            if (c != null) c.disconnect();
        }
    }
}
