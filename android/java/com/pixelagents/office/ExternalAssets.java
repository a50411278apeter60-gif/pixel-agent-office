package com.pixelagents.office;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * ExternalAssets — 외부 에셋 가져오기(파일 탐색기·폴더·드래그).
 *
 * 원본 계약과 같은 본문: 첫 줄 JSON {"files":[{"path","size"},..]}\n + 파일 바이트들.
 * 저장: data/external_assets/<이름>/ , 목록: data/external_assets.txt
 */
public class ExternalAssets {

    static final long MAX_BYTES = 50L * 1024 * 1024;
    static final int MAX_FILES = 2000;

    static File dir(Store st) {
        File d = new File(st.dir(), "external_assets");
        if (!d.exists()) d.mkdirs();
        return d;
    }

    static String slug(String name) {
        String s = name == null ? "" : name.toLowerCase().replaceAll("[^a-z0-9_-]+", "-");
        s = s.replaceAll("^-+|-+$", "");
        return s.length() == 0 ? "asset" : s;
    }

    static String safeRel(String path) {
        if (path == null) return null;
        String p = path.replace("\\", "/").trim();
        while (p.startsWith("/")) p = p.substring(1);
        if (p.length() == 0 || p.contains("..")) return null;
        if (p.matches("^[A-Za-z]:.*")) return null;
        return p;
    }

    /** 가져오기 본문을 저장한다. {"status":..,"body":..} 를 돌려준다. */
    public static String importBody(Store st, byte[] body, boolean replace) {
        int nl = -1;
        for (int i = 0; i < body.length; i++) if (body[i] == '\n') { nl = i; break; }
        if (nl < 0) return answer(400, "{\"error\":\"가져오기 형식이 아닙니다\"}");
        String headJson;
        try { headJson = new String(body, 0, nl, "UTF-8"); }
        catch (Exception e) { return answer(400, "{\"error\":\"본문을 읽지 못했습니다\"}"); }
        Map<String, String> head = Api.parseFlat(headJson);
        // files 배열은 평탄 파서로는 부족하므로 직접 훑는다
        List<String[]> list = new ArrayList<String[]>();   // {path, size}
        int idx = 0;
        while (true) {
            int p = headJson.indexOf("\"path\"", idx);
            if (p < 0) break;
            int q1 = headJson.indexOf('"', headJson.indexOf(':', p) + 1);
            int q2 = headJson.indexOf('"', q1 + 1);
            if (q1 < 0 || q2 < 0) break;
            String path = headJson.substring(q1 + 1, q2);
            int s = headJson.indexOf("\"size\"", q2);
            long size = 0;
            if (s > 0) {
                int c = headJson.indexOf(':', s) + 1;
                int e = c;
                while (e < headJson.length() && (Character.isDigit(headJson.charAt(e)) || headJson.charAt(e) == ' ')) e++;
                try { size = Long.parseLong(headJson.substring(c, e).trim()); } catch (Exception ex) { size = 0; }
            }
            list.add(new String[]{path, String.valueOf(size)});
            idx = q2 + 1;
        }
        if (list.isEmpty()) return answer(400, "{\"error\":\"가져올 파일이 없습니다\"}");
        if (list.size() > MAX_FILES) return answer(413, "{\"error\":\"파일이 너무 많습니다\"}");

        List<String> rels = new ArrayList<String>();
        long total = 0;
        for (String[] f : list) {
            String rel = safeRel(f[0]);
            if (rel == null) return answer(400, "{\"error\":" + Api.jstr("허용되지 않는 경로: " + f[0]) + "}");
            rels.add(rel);
            total += Long.parseLong(f[1]);
        }
        if (total > MAX_BYTES) return answer(413, "{\"error\":\"너무 큽니다(최대 50MB)\"}");
        long have = body.length - nl - 1;
        if (have != total) return answer(400, "{\"error\":" + Api.jstr("본문 길이가 목록과 다릅니다(" + have + " != " + total + ")") + "}");

        // 이름 정하기: 폴더 하나를 통째로 → 그 폴더, manifest 있으면 그 id, 아니면 첫 파일 이름
        String name = null;
        java.util.Set<String> tops = new java.util.HashSet<String>();
        for (String r : rels) tops.add(r.contains("/") ? r.substring(0, r.indexOf('/')) : r);
        if (tops.size() == 1 && rels.get(0).contains("/")) name = slug(tops.iterator().next());
        if (name == null) {
            int off = nl + 1;
            for (int i = 0; i < rels.size(); i++) {
                if (!rels.get(i).endsWith("manifest.json")) { off += Long.parseLong(list.get(i)[1]); continue; }
                int len = Integer.parseInt(list.get(i)[1]);
                try {
                    String man = new String(body, off, len, "UTF-8");
                    Map<String, String> m = Api.parseFlat(man);
                    if (m.get("id") != null) name = slug(m.get("id"));
                } catch (Exception e) { /* 무시 */ }
                break;
            }
        }
        if (name == null) {
            String first = rels.get(0);
            String base = first.contains("/") ? first.substring(first.lastIndexOf('/') + 1) : first;
            int dot = base.lastIndexOf('.');
            name = slug(dot > 0 ? base.substring(0, dot) : base);
        }

        File dest = new File(dir(st), name);
        if (dest.exists() && !replace) return answer(409, "{\"collision\":" + Api.jstr(name) + "}");
        if (dest.exists()) deleteTree(dest);
        dest.mkdirs();
        int off = nl + 1;
        for (int i = 0; i < rels.size(); i++) {
            int len = Integer.parseInt(list.get(i)[1]);
            File out = new File(dest, rels.get(i));
            if (out.getParentFile() != null) out.getParentFile().mkdirs();
            try {
                FileOutputStream fo = new FileOutputStream(out);
                fo.write(body, off, len);
                fo.close();
            } catch (Exception e) {
                return answer(500, "{\"error\":" + Api.jstr("저장 실패: " + e.getMessage()) + "}");
            }
            off += len;
        }
        // layout.json 처럼 레이아웃 JSON 이 들어 있으면 오피스 레이아웃으로도 인식한다
        String layoutJson = findLayout(dest);
        int[] counts = describe(dest);
        String entry = "{\"id\":" + Api.jstr(name) + ",\"kind\":" + (layoutJson != null ? "\"layout\"" : "\"pack\"")
            + ",\"origin\":\"imported\",\"path\":"
            + Api.jstr(dest.getAbsolutePath()) + ",\"counts\":{\"furniture\":" + counts[0]
            + ",\"characters\":" + counts[1] + ",\"pets\":" + counts[2]
            + "},\"loaded\":{\"furniture\":[],\"characters\":[],\"pets\":[]},\"problems\":[]}";
        saveEntry(st, entry);
        String extra = "";
        if (layoutJson != null) {
            try {
                File out = new File(st.dir(), "layout_import.json");
                FileOutputStream fo = new FileOutputStream(out);
                fo.write(layoutJson.getBytes("UTF-8"));
                fo.close();
                extra = ",\"layout\":" + layoutJson;
            } catch (Exception e) { /* 저장 실패는 무시하고 에셋으로만 남긴다 */ }
        }
        return answer(200, "{\"name\":" + Api.jstr(name) + ",\"asset\":" + entry + extra + "}");
    }

    /** 가져온 에셋을 지운다(폴더 + 목록 항목). */
    public static boolean remove(Store st, String id) {
        boolean ok = false;
        File dest = new File(new File(st.dir(), "external_assets"), id);
        if (dest.exists()) ok = deleteTree(dest);
        String reg = st.readText("external_assets.txt");
        StringBuilder keep = new StringBuilder();
        if (reg != null) {
            for (String line : reg.split("\n")) {
                if (line.trim().isEmpty()) continue;
                Map<String, Object> e = MiniJson.parseObject(line);
                if (e != null && id.equals(String.valueOf(e.get("id")))) { ok = true; continue; }
                keep.append(line).append("\n");
            }
        }
        st.writeText("external_assets.txt", keep.toString());
        return ok;
    }

    static boolean deleteTree(File f) {
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteTree(k);
        }
        return f.delete();
    }

    /** 폴더 안에서 layout.json 같은 레이아웃 JSON 을 찾아 원문을 돌려준다(없으면 null). */
    static String findLayout(File root) {
        java.util.List<File> stack = new ArrayList<File>();
        stack.add(root);
        while (!stack.isEmpty()) {
            File f = stack.remove(stack.size() - 1);
            File[] kids = f.listFiles();
            if (kids == null) continue;
            for (File k : kids) {
                if (k.isDirectory()) { stack.add(k); continue; }
                String n = k.getName().toLowerCase();
                if (!n.endsWith(".json")) continue;
                String txt;
                try {
                    byte[] raw = new byte[(int) k.length()];
                    java.io.FileInputStream in = new java.io.FileInputStream(k);
                    int got = 0;
                    while (got < raw.length) {
                        int r = in.read(raw, got, raw.length - got);
                        if (r <= 0) break;
                        got += r;
                    }
                    in.close();
                    txt = new String(raw, 0, got, "UTF-8");
                } catch (Exception e) { continue; }
                Map<String, Object> j = MiniJson.parseObject(txt);
                if (j == null) continue;
                Object candObj = j.get("layout");
                Map<String, Object> cand = candObj instanceof Map ? MiniJson.obj(candObj) : j;
                if (!cand.containsKey("tiles") && !cand.containsKey("cols")) continue;
                return MiniJson.write(cand);
            }
        }
        return null;
    }

    /** 앱에 저장된 가져오기 레이아웃(없으면 null). */
    static String importedLayout(Store st) {
        File f = new File(st.dir(), "layout_import.json");
        if (!f.isFile()) return null;
        try {
            byte[] raw = new byte[(int) f.length()];
            java.io.FileInputStream in = new java.io.FileInputStream(f);
            int got = 0;
            while (got < raw.length) {
                int r = in.read(raw, got, raw.length - got);
                if (r <= 0) break;
                got += r;
            }
            in.close();
            return new String(raw, 0, got, "UTF-8");
        } catch (Exception e) {
            return null;
        }
    }

    /** 가구 manifest·캐릭터 시트·펫을 세어 {furniture, characters, pets}. */
    static int[] describe(File root) {
        int f = 0, c = 0, p = 0;
        List<File> stack = new ArrayList<File>();
        stack.add(root);
        while (!stack.isEmpty()) {
            File cur = stack.remove(stack.size() - 1);
            File[] kids = cur.listFiles();
            if (kids == null) continue;
            for (File k : kids) {
                if (k.isDirectory()) stack.add(k);
                else if (k.getName().equals("manifest.json")) f++;
                else if (k.getName().matches("char_\\d+\\.png")) c++;
                else if (k.getName().equals("pet.png")) p++;
            }
        }
        return new int[]{f, c, p};
    }

    static File regFile(Store st) { return new File(st.dir(), "external_assets.txt"); }

    static void saveEntry(Store st, String json) {
        try {
            List<String> lines = new ArrayList<String>();
            String myId = json.substring(6, json.indexOf(',', 6));   // "id" 값 그대로
            File reg = regFile(st);
            if (reg.exists()) {
                java.io.BufferedReader r = new java.io.BufferedReader(
                    new java.io.InputStreamReader(new java.io.FileInputStream(reg), "UTF-8"));
                String line;
                while ((line = r.readLine()) != null) {
                    if (line.contains("\"id\":" + myId)) continue;   // 같은 이름은 교체
                    lines.add(line);
                }
                r.close();
            }
            lines.add(json);
            java.io.OutputStreamWriter w = new java.io.OutputStreamWriter(new FileOutputStream(regFile(st)), "UTF-8");
            for (String l : lines) w.write(l + "\n");
            w.close();
        } catch (Exception e) { /* 무시 */ }
    }

    /** 원본 UI(ExternalAsset 타입)가 요구하는 필드를 모두 채운 항목 하나. */
    static String uiEntry(Store st, String raw) {
        String id = "";
        try {
            java.util.Map<String, Object> m = MiniJson.parseObject(raw);
            if (m != null && m.get("id") != null) id = String.valueOf(m.get("id"));
        } catch (Exception e) { /* 무시 */ }
        if (id.length() == 0) return null;
        File folder = new File(dir(st), id);
        int[] c = describe(folder);
        String path = folder.getAbsolutePath();
        return "{\"id\":" + Api.jstr(id) + ",\"name\":" + Api.jstr(id) + ",\"kind\":\"pack\","
             + "\"origin\":\"imported\",\"path\":" + Api.jstr(path) + ","
             + "\"counts\":{\"furniture\":" + c[0] + ",\"characters\":" + c[1] + ",\"pets\":" + c[2] + "},"
             + "\"loaded\":{\"furniture\":[],\"characters\":[],\"pets\":[]},"
             + "\"problems\":[]}";
    }

    public static String loadedMessage(Store st) {
        StringBuilder b = new StringBuilder("{\"type\":\"externalAssetsLoaded\",\"assets\":[");
        try {
            if (regFile(st).exists()) {
                java.io.BufferedReader r = new java.io.BufferedReader(
                    new java.io.InputStreamReader(new java.io.FileInputStream(regFile(st)), "UTF-8"));
                String line; boolean first = true;
                while ((line = r.readLine()) != null) {
                    if (line.trim().length() == 0) continue;
                    String entry = uiEntry(st, line.trim());
                    if (entry == null) continue;
                    if (!first) b.append(',');
                    first = false;
                    b.append(entry);
                }
                r.close();
            }
        } catch (Exception e) { /* 무시 */ }
        return b.append("]}").toString();
    }

    static String answer(int status, String body) {
        return "{\"status\":" + status + ",\"body\":" + Api.jstr(body) + "}";
    }
}
