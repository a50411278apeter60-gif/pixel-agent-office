package com.pixelagents.office;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/** Tools — 실제 셸 명령을 실행하는 도구 실행기(앱 내부 /system/bin/sh). 모의 응답 없음. */
public class Tools {

    private static final long TIMEOUT_SEC = 40;

    static String quote(String v, String def) {
        String s = v == null ? "" : v.trim();
        if (s.length() == 0 || "값".equals(s) || "예".equals(s) || "선택".equals(s) || "없음".equals(s)
            || "none".equals(s) || "null".equals(s) || "-".equals(s) || "예시".equals(s)) s = def;
        return "'" + s.replace("'", "'\"'\"'") + "'";
    }

    public static String catalogJson() {
        StringBuilder b = new StringBuilder("{\"ok\":true,\"count\":" + (ToolsTable.ROWS.length + Collab.TOOLS.length + DevTools.count()) + ",\"tools\":[");
        for (int i = 0; i < ToolsTable.ROWS.length; i++) {
            Object[] r = ToolsTable.ROWS[i];
            if (i > 0) b.append(',');
            b.append("{\"name\":").append(Api.jstr((String) r[0]))
             .append(",\"desc\":").append(Api.jstr((String) r[1]))
             .append(",\"cmd\":").append(Api.jstr((String) r[2])).append(",\"args\":[");
            String[][] a = (String[][]) r[3];
            for (int k = 0; k < a.length; k++) {
                if (k > 0) b.append(',');
                b.append("{\"name\":").append(Api.jstr(a[k][0]))
                 .append(",\"default\":").append(Api.jstr(a[k][1]))
                 .append(",\"desc\":").append(Api.jstr(a[k][2])).append('}');
            }
            b.append("]}");
        }
        return b.append(Collab.catalogJson()).append(DevTools.catalogJson()).append("]}").toString();
    }

    public static String run(Store store, Map<String, String> body) {
        String name = body.get("name");
        if (name == null) name = body.get("tool");
        if (name == null || name.length() == 0) return "{\"ok\":false,\"error\":\"도구 이름이 없습니다\"}";
        // 협업 도구·개발 도구(파일 IO·터미널·파이썬·깃)도 같은 창구에서 실행한다
        if (Collab.handles(name) || DevTools.handles(name)) {
            java.util.Map<String, Object> args = new java.util.LinkedHashMap<String, Object>();
            if (body != null) for (java.util.Map.Entry<String, String> e : body.entrySet()) {
                String k = e.getKey();
                if (k == null || k.equals("name") || k.equals("tool")) continue;
                if (k.startsWith("args.")) k = k.substring(5);
                args.put(k, e.getValue());
            }
            String text = executeText(store, name, args, 0);
            return "{\"ok\":" + lookedOk(text) + ",\"tool\":" + Api.jstr(name)
                + ",\"output\":" + Api.jstr(text) + "}";
        }
        Object[] row = null;
        for (Object[] r : ToolsTable.ROWS) if (r[0].equals(name)) { row = r; break; }
        if (row == null) return "{\"ok\":false,\"error\":" + Api.jstr("알 수 없는 도구: " + name) + "}";
        String cmd = (String) row[2];
        String[][] spec = (String[][]) row[3];
        // 인자는 body 에 "args.키" 형태 또는 키 그대로 들어온다(평면 파서)
        for (String[] a : spec) {
            String v = body.get(a[0]);
            if (v == null) v = body.get("args." + a[0]);
            cmd = cmd.replace("{" + a[0] + "}", quote(v, a[1]));
        }
        File work = store.file("../workspace");
        if (!work.exists()) work.mkdirs();
        String sh = new File("/system/bin/sh").exists() ? "/system/bin/sh" : "sh";
        try {
            ProcessBuilder pb = new ProcessBuilder(sh, "-c", cmd);
            pb.directory(work);
            pb.redirectErrorStream(true);
            pb.environment().put("HOME", work.getAbsolutePath());
            Process p = pb.start();
            StringBuilder out = new StringBuilder();
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream(), "UTF-8"));
            char[] buf = new char[2048];
            long end = System.currentTimeMillis() + TIMEOUT_SEC * 1000;
            int n;
            while (System.currentTimeMillis() < end && (n = r.read(buf)) > 0) {
                out.append(buf, 0, n);
                if (out.length() > 16000) break;
            }
            boolean done = p.waitFor(1, TimeUnit.SECONDS);
            if (!done) { p.destroy(); }
            int code = done ? p.exitValue() : -1;
            String text = out.length() > 8000 ? out.substring(out.length() - 8000) : out.toString();
            return "{\"ok\":" + (code == 0) + ",\"cmd\":" + Api.jstr(cmd) + ",\"code\":" + code
                 + ",\"output\":" + Api.jstr(text) + "}";
        } catch (Exception e) {
            return "{\"ok\":false,\"cmd\":" + Api.jstr(cmd) + ",\"error\":"
                 + Api.jstr(e.getClass().getSimpleName() + ": " + e.getMessage()) + "}";
        }
    }

    /** 도구 이름 → OpenAI function 정의(모델이 실제로 호출할 수 있게). */
    public static String schemaJson() {
        StringBuilder b = new StringBuilder("[");
        for (int i = 0; i < ToolsTable.ROWS.length; i++) {
            Object[] r = ToolsTable.ROWS[i];
            String[][] a = (String[][]) r[3];
            if (i > 0) b.append(',');
            b.append("{\"type\":\"function\",\"function\":{\"name\":").append(Api.jstr((String) r[0]))
             .append(",\"description\":").append(Api.jstr((String) r[1] + " — " + (String) r[2]))
             .append(",\"parameters\":{\"type\":\"object\",\"properties\":{");
            for (int k = 0; k < a.length; k++) {
                if (k > 0) b.append(',');
                b.append(Api.jstr(a[k][0])).append(":{\"type\":\"string\",\"description\":")
                 .append(Api.jstr(a[k][2] + (a[k][1].length() > 0 ? " (기본 " + a[k][1] + ")" : ""))).append('}');
            }
            b.append("},\"required\":[]}}}");
        }
        // 협업 도구(업무 배정·직원 목록 등)와 개발 도구(파일·터미널·python·pip·git)도 모델이 볼 수 있어야 한다
        b.append(Collab.schemaJson());
        b.append(DevTools.schemaJson());
        return b.append(']').toString();
    }

    /** 도구 출력이 성공인지 판정(실패 문구로 시작하거나 종료 코드가 0이 아니면 실패). */
    static boolean lookedOk(String text) {
        if (text == null || text.length() == 0) return false;
        String[] bad = {"실행 실패", "실행하지 못", "저장하지 못", "읽지 못", "삭제하지 않", "만들지 못",
                        "설치하지 않", "알 수 없는", "폴더가 아닙니다", "이미 없습니다", "저장 확인 실패"};
        for (int i = 0; i < bad.length; i++) if (text.startsWith(bad[i])) return false;
        int ci = text.indexOf("종료 코드: ");
        if (ci >= 0) {
            int e = text.indexOf('\n', ci);
            String code = text.substring(ci + 7, e < 0 ? text.length() : e).trim();
            if (!code.equals("0")) return false;
        }
        return true;
    }

    /** 이름+인자로 실제 명령을 실행하고, 모델에게 돌려줄 텍스트를 만든다. */
    public static String executeText(Store store, String name, java.util.Map<String, Object> args) {
        return executeText(store, name, args, 0);
    }

    public static String executeText(Store store, String name, java.util.Map<String, Object> args, int agentId) {
        // 협업 도구(업무 배정·동료 대화)는 셸이 아니라 실제 업무로 처리한다
        if (Collab.handles(name)) return Collab.execute(store, name, args, agentId);
        if (DevTools.handles(name)) return DevTools.execute(store, name, args, agentId);
        Object[] row = null;
        for (Object[] r : ToolsTable.ROWS) if (r[0].equals(name)) { row = r; break; }
        if (row == null) return "알 수 없는 도구입니다: " + name;
        String cmd = (String) row[2];
        String[][] spec = (String[][]) row[3];
        for (String[] a : spec) {
            Object v = args == null ? null : args.get(a[0]);
            cmd = cmd.replace("{" + a[0] + "}", quote(v == null ? null : String.valueOf(v), a[1]));
        }
        // 표에 있는 명령도 같은 실행기를 쓴다: Termux(python·pip·git 가능) → 폰 기본 셸. 작업 폴더는 project.
        Shell.Out o = Shell.run(store, cmd, null);
        if (o.error != null) return "실행하지 못했습니다(" + name + "): " + o.error;
        String text = o.text.length() > 6000 ? o.text.substring(o.text.length() - 6000) : o.text;
        return "명령: " + cmd + "\n실행 환경: " + (o.via.equals("termux") ? "Termux" : "폰 기본 셸")
            + "\n종료 코드: " + o.code + "\n출력:\n" + (text.length() == 0 ? "(출력 없음)" : text);
    }
}
