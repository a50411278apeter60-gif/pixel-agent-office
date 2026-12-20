package com.pixelagents.office;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Prompts — 원본 규칙 뒤에 개인 설정을 붙인다(파이썬 core/prompts.py 와 같은 규칙).
 *
 * 저장: prompts.txt  (한 줄 = "키\t내용", 줄바꿈은 \\n 으로 접는다)
 *   키: "global" 또는 "agent:N"
 */
public class Prompts {

    /** 원본 Pixel Agents 프롬프트(그대로) + 이 오피스에 추가된 도구 설명. assets/base_prompt.txt */
    public static final String BASE_RULES = "";

    /** 기본 규칙을 assets 에서 읽는다(없으면 내장 문구). */
    static String baseRules(android.content.Context ctx) {
        if (BASE_RULES.length() > 0) return BASE_RULES;
        try {
            java.io.InputStream is = ctx.getAssets().open("base_prompt.txt");
            java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
            is.close();
            return new String(bos.toByteArray(), "UTF-8");
        } catch (Exception e) {
            return "You are an agent of the Pixel Agents office. Answer briefly and use the office tools.";
        }
    }

    private static File file(Store st) {
        return st.file("prompts.txt");
    }

    public static Map<String, String> load(Store st) {
        Map<String, String> m = new LinkedHashMap<String, String>();
        File f = file(st);
        if (!f.exists()) return m;
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) {
                int i = line.indexOf('\t');
                if (i > 0) m.put(line.substring(0, i), line.substring(i + 1).replace("\\n", "\n"));
            }
            r.close();
        } catch (Exception e) { /* 무시 */ }
        return m;
    }

    public static void save(Store st, Map<String, String> m) {
        try {
            OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(file(st)), "UTF-8");
            for (Map.Entry<String, String> e : m.entrySet()) {
                if (e.getValue() == null || e.getValue().trim().length() == 0) continue;
                w.write(e.getKey() + "\t" + e.getValue().replace("\r", "").replace("\n", "\\n") + "\n");
            }
            w.close();
        } catch (Exception e) { /* 무시 */ }
    }

    /** assets/base_prompt.txt 를 한 번만 읽어 캐시한다(빌드 경로에는 Context 가 없다). */
    private static String cachedBase = null;

    public static void warmBase(android.content.Context ctx) {
        if (cachedBase == null) cachedBase = baseRules(ctx);
    }

    private static String base() {
        return cachedBase != null ? cachedBase : BASE_RULES;
    }

    public static String build(Store st, String name, String role, int agentId) {
        Map<String, String> m = load(st);
        StringBuilder b = new StringBuilder(base());
        b.append("\n\n너의 이름은 ").append(name).append("이고 역할은 ")
         .append(role == null || role.length() == 0 ? "직원" : role).append("이다.");
        String g = m.get("global");
        if (g != null && g.trim().length() > 0) b.append("\n\n[전체 개인 설정]\n").append(g);
        String mine = m.get("agent:" + agentId);
        if (mine != null && mine.trim().length() > 0) b.append("\n\n[").append(name).append(" 전용 설정]\n").append(mine);
        return b.toString();
    }
}
