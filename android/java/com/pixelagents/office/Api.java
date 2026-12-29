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
 * Api — 앱 안에서 도는 REST API (직원 추가·AI 설정·대화).
 *
 * 모든 응답은 JSON 문자열로 직접 만든다(외부 라이브러리 없이 동작).
 * 저장은 Store 가 담당하므로 앱을 꺼도 값이 남는다.
 */
public class Api {

    private final Store store;

    public Api(Store store) {
        this.store = store;
    }

    // ── JSON 도우미 ──────────────────────────────────────
    public static String jstr(String s) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.append('"').toString();
    }

    /** 아주 작은 JSON 파서: {"a":"b","c":1} 수준만 읽는다. */
    public static Map<String, String> parseFlat(String json) {
        Map<String, String> out = new LinkedHashMap<String, String>();
        if (json == null) return out;
        int i = 0;
        while (true) {
            int k = json.indexOf('"', i);
            if (k < 0) break;
            int k2 = json.indexOf('"', k + 1);
            if (k2 < 0) break;
            String key = json.substring(k + 1, k2);
            int c = json.indexOf(':', k2);
            if (c < 0) break;
            int v = c + 1;
            while (v < json.length() && Character.isWhitespace(json.charAt(v))) v++;
            if (v >= json.length()) break;
            String val;
            if (json.charAt(v) == '{') {
                int depth = 0, e = v;
                boolean inStr = false;
                for (; e < json.length(); e++) {
                    char ch = json.charAt(e);
                    if (ch == '\\' && inStr) { e++; continue; }
                    if (ch == '"') inStr = !inStr;
                    else if (!inStr && ch == '{') depth++;
                    else if (!inStr && ch == '}') { depth--; if (depth == 0) break; }
                }
                String inner = json.substring(v, Math.min(e + 1, json.length()));
                Map<String, String> sub = parseFlat(inner.substring(1, inner.length() - 1));
                for (Map.Entry<String, String> en : sub.entrySet()) {
                    out.put(key + "." + en.getKey(), en.getValue());
                    if (!out.containsKey(en.getKey())) out.put(en.getKey(), en.getValue());
                }
                i = e + 1;
                continue;
            }
            if (json.charAt(v) == '"') {
                StringBuilder sb = new StringBuilder();
                int p = v + 1;
                while (p < json.length()) {
                    char ch = json.charAt(p);
                    if (ch == '\\' && p + 1 < json.length()) {
                        char n = json.charAt(p + 1);
                        if (n == 'n') { sb.append('\n'); p += 2; continue; }
                        if (n == 't') { sb.append('\t'); p += 2; continue; }
                        if (n == 'r') { sb.append('\r'); p += 2; continue; }
                        if (n == 'u' && p + 5 < json.length()) {
                            // 유니코드 이스케이프(u + 4자리 16진수)를 실제 글자로 되돌린다
                            try {
                                sb.append((char) Integer.parseInt(json.substring(p + 2, p + 6), 16));
                                p += 6;
                                continue;
                            } catch (Exception e) { /* 아래 일반 처리 */ }
                        }
                        sb.append(n);
                        p += 2;
                        continue;
                    }
                    if (ch == '"') break;
                    sb.append(ch);
                    p++;
                }
                val = sb.toString();
                i = p + 1;
            } else {
                int p = v;
                while (p < json.length() && ",}".indexOf(json.charAt(p)) < 0) p++;
                val = json.substring(v, p).trim();
                i = p;
            }
            out.put(key, val);
        }
        return out;
    }

    // ── 직원 ─────────────────────────────────────────────
    public String agentsJson() {
        List<String[]> agents = store.loadAgents();
        StringBuilder b = new StringBuilder("{\"ok\":true,\"count\":" + agents.size() + ",\"agents\":[");
        for (int i = 0; i < agents.size(); i++) {
            String[] a = agents.get(i);
            if (i > 0) b.append(',');
            b.append("{\"id\":").append(i + 1)
             .append(",\"name\":").append(jstr(a[0]))
             .append(",\"role\":").append(jstr(a[1]))
             .append(",\"status\":\"idle\",\"seatId\":\"seat-").append(i + 1).append("\"}");
        }
        return b.append("]}").toString();
    }

    public String addAgent(Map<String, String> body) {
        List<String[]> agents = store.loadAgents();
        String name = body.get("name");
        if (name == null || name.trim().length() == 0) name = "직원" + (agents.size() + 1);
        String role = body.get("role");
        if (role == null || role.trim().length() == 0) role = "직원";
        int palette = agents.size() % 7;
        agents.add(new String[] { name.trim(), role.trim(), String.valueOf(palette) });
        store.saveAgents(agents);
        return "{\"ok\":true,\"id\":" + agents.size() + ",\"name\":" + jstr(name) + ",\"role\":" + jstr(role) + "}";
    }

    public String removeAgent(Map<String, String> body) {
        int id = 0;
        try { id = Integer.parseInt(String.valueOf(body.get("id"))); } catch (Exception e) { }
        List<String[]> agents = store.loadAgents();
        if (id < 1 || id > agents.size()) return "{\"ok\":false,\"error\":\"직원을 찾을 수 없습니다\"}";
        agents.remove(id - 1);
        store.saveAgents(agents);
        return "{\"ok\":true,\"closed\":" + id + "}";
    }

    // ── AI 설정 ──────────────────────────────────────────
    private static final String[][] PRESETS = {
        { "openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "google/gemini-2.0-flash-exp:free" },
        { "openai", "OpenAI", "https://api.openai.com/v1", "gpt-4o-mini" },
        { "groq", "Groq (무료 티어)", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile" },
        { "together", "Together AI", "https://api.together.xyz/v1", "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free" },
        { "gemini", "Google Gemini (OpenAI 호환)", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash" },
        { "ollama", "Ollama (로컬·무료)", "http://127.0.0.1:11434/v1", "qwen2.5:3b" },
        { "lmstudio", "LM Studio (로컬·무료)", "http://127.0.0.1:1234/v1", "local-model" },
        { "custom", "직접 입력", "", "" },
    };

    public String settingsJson() {
        Map<String, String> s = store.loadSettings();
        String key = s.get("api_key") == null ? "" : s.get("api_key");
        StringBuilder b = new StringBuilder("{\"ok\":true,\"settings\":{");
        b.append("\"provider\":").append(jstr(s.get("provider")))
         .append(",\"base_url\":").append(jstr(s.get("base_url")))
         .append(",\"model\":").append(jstr(s.get("model")))
         .append(",\"api_key\":\"\"")
         .append(",\"api_key_set\":").append(key.length() > 0)
         .append(",\"api_key_preview\":").append(jstr(key.length() > 12 ? key.substring(0, 6) + "…" + key.substring(key.length() - 4) : (key.length() > 0 ? "설정됨" : "")))
         .append("},\"presets\":{");
        for (int i = 0; i < PRESETS.length; i++) {
            String[] p = PRESETS[i];
            if (i > 0) b.append(',');
            b.append(jstr(p[0])).append(":{\"label\":").append(jstr(p[1]))
             .append(",\"base_url\":").append(jstr(p[2]))
             .append(",\"model\":").append(jstr(p[3]))
             .append(",\"needs_key\":").append(!"ollama".equals(p[0]) && !"lmstudio".equals(p[0])).append('}');
        }
        return b.append("}}").toString();
    }

    public String saveSettings(Map<String, String> body) {
        Map<String, String> s = store.loadSettings();
        for (String k : new String[] { "provider", "base_url", "model", "api_key" }) {
            String v = body.get(k);
            if (v != null && v.length() > 0) s.put(k, v);
        }
        String base = s.get("base_url") == null ? "" : s.get("base_url");
        while (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        s.put("base_url", base);
        store.saveSettings(s);
        return settingsJson();
    }

    // ── AI 호출 ──────────────────────────────────────────
    public String chat(String baseUrl, String model, String apiKey, String userText) {
        return chat(baseUrl, model, apiKey, userText, null, null);
    }

    public String chat(String baseUrl, String model, String apiKey, String userText,
                       String system, List<String[]> history) {
        Map<String, String> s = store.loadSettings();
        String base = baseUrl != null && baseUrl.length() > 0 ? baseUrl : s.get("base_url");
        String m = model != null && model.length() > 0 ? model : s.get("model");
        String key = apiKey != null && apiKey.length() > 0 ? apiKey : s.get("api_key");
        if (base == null || base.length() == 0) return "{\"ok\":false,\"error\":\"base_url 이 비어 있습니다\"}";
        if (m == null || m.length() == 0) return "{\"ok\":false,\"error\":\"모델명이 비어 있습니다\"}";
        String url = base.endsWith("/chat/completions") ? base : (base.replaceAll("/+$", "") + "/chat/completions");
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setRequestMethod("POST");
            c.setConnectTimeout(15000);
            c.setReadTimeout(90000);
            c.setRequestProperty("Content-Type", "application/json");
            if (key != null && key.length() > 0) c.setRequestProperty("Authorization", "Bearer " + key);
            c.setDoOutput(true);
            StringBuilder mb = new StringBuilder();
            if (system != null && system.length() > 0) {
                mb.append("{\"role\":\"system\",\"content\":").append(jstr(system)).append("},");
            }
            if (history != null) {
                int from = Math.max(0, history.size() - 20);
                for (int i = from; i < history.size(); i++) {
                    String r = history.get(i)[0];
                    if (!"user".equals(r) && !"assistant".equals(r)) continue;
                    mb.append("{\"role\":\"").append(r).append("\",\"content\":").append(jstr(history.get(i)[1])).append("},");
                }
            }
            // 방금 보낸 메시지가 history 마지막에 이미 있으면 중복으로 넣지 않는다
            boolean dup = history != null && !history.isEmpty()
                && "user".equals(history.get(history.size() - 1)[0])
                && userText.equals(history.get(history.size() - 1)[1]);
            if (!dup) mb.append("{\"role\":\"user\",\"content\":").append(jstr(userText)).append("},");
            if (mb.length() > 0 && mb.charAt(mb.length() - 1) == ',') mb.setLength(mb.length() - 1);
            String body = "{\"model\":" + jstr(m) + ",\"messages\":[" + mb + "]}";
            OutputStream os = c.getOutputStream();
            os.write(body.getBytes("UTF-8"));
            os.close();
            int code = c.getResponseCode();
            InputStream is = code >= 400 ? c.getErrorStream() : c.getInputStream();
            BufferedReader r = new BufferedReader(new InputStreamReader(is, "UTF-8"));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = r.readLine()) != null) sb.append(line);
            r.close();
            String text = sb.toString();
            if (code >= 400) {
                return "{\"ok\":false,\"status\":" + code + ",\"url\":" + jstr(url) + ",\"error\":" + jstr(text.length() > 400 ? text.substring(0, 400) : text) + "}";
            }
            String reply = extractContent(text);
            return "{\"ok\":true,\"status\":" + code + ",\"url\":" + jstr(url) + ",\"model\":" + jstr(m) + ",\"reply\":" + jstr(reply) + "}";
        } catch (Exception e) {
            return "{\"ok\":false,\"url\":" + jstr(url) + ",\"error\":" + jstr(e.getClass().getSimpleName() + ": " + e.getMessage()) + "}";
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** 혹시 모델 원문 JSON 이 답으로 들어오면 사람이 읽을 수 있는 문장으로 바꾼다. */
    static String cleanReply(String reply) {
        if (reply == null) return "";
        String t = reply.trim();
        if (t.length() == 0) return "";
        boolean looksJson = (t.startsWith("{") && t.indexOf("\"choices\"") >= 0)
                || t.indexOf("\"tool_calls\"") >= 0
                || t.indexOf("\"finish_reason\"") >= 0
                || t.indexOf("\"thought_signature\"") >= 0;
        if (!looksJson) return reply;
        Map<String, Object> j = MiniJson.parseObject(t);
        if (j != null) {
            java.util.List<Object> ch = MiniJson.arr(j.get("choices"));
            if (!ch.isEmpty()) {
                Map<String, Object> m = MiniJson.obj(MiniJson.obj(ch.get(0)).get("message"));
                String c = MiniJson.str(m.get("content"));
                if (c.trim().length() > 0 && c.indexOf("\"tool_calls\"") < 0) return c;
            }
            String direct = MiniJson.str(j.get("reply"));
            if (direct.trim().length() > 0) return direct;
        }
        return "도구 실행 결과를 정리하지 못했어요. 다시 한 번 말씀해 주세요.";
    }

    /** OpenAI 응답에서 message.content 만 뽑는다. */
    private static String extractContent(String json) {
        return extractField(json, "content");
    }

    /** JSON 문자열에서 "key":"값" 의 값을 이스케이프를 풀어 꺼낸다. */
    static String extractField(String json, String key) {
        int k = json.indexOf("\"" + key + "\"");
        if (k < 0) return json.length() > 300 ? json.substring(0, 300) : json;
        int q = json.indexOf('"', json.indexOf(":", k) + 1);
        if (q < 0) return "";
        StringBuilder sb = new StringBuilder();
        int p = q + 1;
        while (p < json.length()) {
            char ch = json.charAt(p);
            if (ch == '\\' && p + 1 < json.length()) {
                char n = json.charAt(p + 1);
                if (n == 'n') sb.append('\n');
                else if (n == 't') sb.append('\t');
                else if (n == 'u' && p + 5 < json.length()) {
                    try {
                        sb.append((char) Integer.parseInt(json.substring(p + 2, p + 6), 16));
                    } catch (Exception e) { }
                    p += 6;
                    continue;
                } else sb.append(n);
                p += 2;
                continue;
            }
            if (ch == '"') break;
            sb.append(ch);
            p++;
        }
        return sb.toString();
    }

    // ── 직원 대화 ────────────────────────────────────────
    public String chatJson(int agentId) {
        List<String[]> hist = store.readChat(agentId);
        StringBuilder b = new StringBuilder("{\"ok\":true,\"agent\":" + jstr("직원" + agentId) + ",\"messages\":[");
        for (int i = 0; i < hist.size(); i++) {
            if (i > 0) b.append(',');
            b.append("{\"role\":").append(jstr(hist.get(i)[0]))
             .append(",\"text\":").append(jstr(hist.get(i)[1])).append('}');
        }
        return b.append("]}").toString();
    }

    public String sendChat(int agentId, Map<String, String> body) {
        List<String[]> known = store.loadAgents();
        if (agentId < 1 || agentId > known.size()) {
            return "{\"ok\":false,\"error\":\"없는 직원입니다(번호 " + agentId + ")\"}";
        }
        String text = body.get("text");
        if (text == null || text.trim().length() == 0) return "{\"ok\":false,\"error\":\"메시지가 비어 있습니다\"}";
        store.appendChat(agentId, "user", text);
        List<String[]> agents = store.loadAgents();
        String role = (agentId >= 1 && agentId <= agents.size()) ? agents.get(agentId - 1)[1] : "직원";
        String name = (agentId >= 1 && agentId <= agents.size()) ? agents.get(agentId - 1)[0] : "직원";
        String system = Prompts.build(store, name, role, agentId);
        // 도구를 연속해서 쓰는 채팅(최대 5단계). 최종 글만 저장한다.
        Map<String, String> cfg = new java.util.LinkedHashMap<String, String>();
        Map<String, String> saved = store.loadSettings();
        if (saved != null) cfg.putAll(saved);
        AiChat.Result r = AgentGraph.run(store, cfg, system, text, store.readChat(agentId), AgentGraph.MAX_TOOL_CALLS, agentId);
        if (r != null) {
            int used = r.contextTokens > 0 ? r.contextTokens
                    : (system == null ? 0 : system.length() / 2) + (text == null ? 0 : text.length() / 2)
                      + (r.reply == null ? 0 : r.reply.length() / 2);
            store.setContextTokens(agentId, used);
            store.setAgentDir(agentId, Store.currentProjectDir(store), "main");
        }
        if (r.ok()) {
            String reply = cleanReply(r.reply);
            // 코드가 그대로 말풍선에 붙지 않게: 파일로 저장하고 요약 + 파일 목록으로 바꾼다
            if (reply.indexOf("```") >= 0) {
                try {
                    java.util.List<String> files = Collab.saveChatDeliverables(store, text, reply);
                    String plain = Collab.stripCode(reply).trim();
                    if (plain.length() == 0) plain = "요청하신 결과물을 만들었습니다.";
                    if (files != null && !files.isEmpty()) {
                        StringBuilder fb = new StringBuilder();
                        for (int i = 0; i < files.size() && i < 10; i++) {
                            if (i > 0) fb.append(", ");
                            fb.append(files.get(i));
                        }
                        reply = plain + "\n\n결과물 " + files.size() + "개를 project 폴더에 저장했습니다 (" + fb + ")";
                        store.appendChat(agentId, "assistant", "[결과물] " + fb);
                    } else {
                        reply = plain;
                    }
                } catch (Throwable t) { /* 저장 실패해도 답변은 보여 준다 */ }
            }
            // 모델이 도구 출력을 그대로 옮겨 적은 경우(종료 코드/→ 표시)는 사람 말로 교체한다
            if (reply.length() == 0 || reply.indexOf("종료 코드:") >= 0 || reply.indexOf(" → ") >= 0) {
                reply = AiChat.summarizeSteps(r.steps);
            }
            // 상사가 만들기/개발 요청을 받았는데 배정 도구를 한 번도 안 썼다면 실제로 배정한다
            boolean workReq = text.matches("(?s).*(만들|구현|개발|수정|고쳐|추가|작성|리팩|배포|사이트|앱|챗봇).*");
            boolean bossRole = agentId == 1 || role.contains("상사") || role.contains("팀장")
                || role.contains("PM") || role.contains("총괄") || role.contains("기획");
            boolean dispatched = false;
            for (int i = 0; i < r.steps.size(); i++) {
                String tn = MiniJson.str(r.steps.get(i).get("tool"));
                if ("dispatch_orders".equals(tn) || "delegate_work".equals(tn) || "create_task".equals(tn)) {
                    dispatched = true;
                    break;
                }
            }
            if (workReq && bossRole && !dispatched) {
                Map<String, Object> ga = new java.util.LinkedHashMap<String, Object>();
                ga.put("goal", text);
                String dres = Tools.executeText(store, "dispatch_orders", ga, agentId);
                if (dres != null && dres.indexOf("배정") >= 0) {
                    // 모델이 쓸 만한 답을 못 냈으면 배정 결과를 답으로 삼는다(회피 문구 제거)
                    boolean generic = reply.indexOf("번 더 말씀") >= 0
                        || reply.indexOf("단계를 실제로 실행해") >= 0
                        || reply.indexOf("개를 실행해 확인했어요") >= 0;
                    if (generic) {
                        String who = AiChat.assigneeOf(dres);
                        String num = AiChat.between(dres, "#", ")");
                        StringBuilder rb = new StringBuilder("요청하신 작업을 ");
                        rb.append(who.length() > 0 ? who : "담당 직원");
                        if (num.length() > 0) rb.append("에게 업무 #").append(num).append("로");
                        else rb.append("에게 업무로");
                        rb.append(" 배정했습니다. 지시서에 목표·산출물·완료 기준을 담아 전달했고 지금 실행 중입니다.");
                        if (dres.indexOf("직접 진행") >= 0) rb.append(" 다른 직원이 없어 직접 진행합니다.");
                        rb.append(" 끝나면 결과물이 project 폴더에 저장되고, 하단 📁 결과물에서 바로 확인할 수 있습니다.");
                        reply = rb.toString();
                    } else {
                        reply = reply + "\n\n담당 직원에게 지시서를 전달하고 실행을 시작했습니다.";
                    }
                    Map<String, Object> step = new java.util.LinkedHashMap<String, Object>();
                    step.put("tool", "dispatch_orders");
                    step.put("input", ga);
                    step.put("output", dres.length() > 1200 ? dres.substring(0, 1200) : dres);
                    r.steps.add(step);
                }
            }
            store.appendChat(agentId, "assistant", reply);
            StringBuilder st = new StringBuilder("[");
            for (int i = 0; i < r.steps.size(); i++) {
                if (i > 0) st.append(',');
                Map<String, Object> s1 = r.steps.get(i);
                st.append("{\"tool\":").append(jstr(MiniJson.str(s1.get("tool"))))
                  .append(",\"output\":").append(jstr(MiniJson.str(s1.get("output")))).append('}');
            }
            st.append(']');
            return "{\"ok\":true,\"reply\":" + jstr(reply) + ",\"steps\":" + st + "}";
        }
        String err = r.error == null ? "알 수 없는 오류" : r.error;
        store.appendChat(agentId, "error", err);
        return "{\"ok\":false,\"error\":" + jstr(err) + "}";
    }
}
