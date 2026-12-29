package com.pixelagents.office;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Store — 앱을 꺼도 남는 데이터(직원 명단·AI 설정·대화 기록).
 *
 * JSON 라이브러리 없이 동작하도록 단순 텍스트로 저장한다.
 *   agents.txt      : 한 줄에 "이름|역할|팔레트"
 *   ai_settings.txt : 한 줄에 "키=값"
 *   chat/agent-N.txt: 한 줄에 "role\t내용"
 */
public class Store {

    private final File dir;

    /** 사용자가 파일 관리자로 찾기 쉬운 외부 앱 폴더(있으면 결과물을 여기에도 둔다). */
    public static File EXTERNAL = null;

    /** 권한 확인·설정 화면 이동에 쓰는 앱 컨텍스트. */
    public static Context CTX = null;


    /* ── 이름표 정보(컨텍스트 사용량·작업 폴더·브랜치) ───────────── */

    public String setting(String key, String def) {
        Map<String, String> m = loadSettings();
        String v = m.get(key);
        return (v == null || v.trim().isEmpty()) ? def : v.trim();
    }

    public void putSetting(String key, String value) {
        Map<String, String> m = loadSettings();
        m.put(key, value == null ? "" : value);
        saveSettings(m);
    }

    /** 직원의 현재 작업 폴더 이름(없으면 project). */
    public String projectDirOf(int id) { return setting("agent_dir_" + id, "project"); }

    /** 지금 프로젝트 폴더의 표시 이름(이름표에 뜨는 작업 폴더). */
    public static String currentProjectDir(Store store) {
        try { return store.projectDir().getName(); } catch (Exception e) { return "project"; }
    }

    public String branchOf(int id) { return setting("agent_branch_" + id, "main"); }

    /** 마지막 요청에서 쓴 컨텍스트 토큰 수(모르면 최근 대화 길이로 추정). */
    public int contextTokensOf(int id) {
        String v = setting("agent_ctx_" + id, "");
        try { if (!v.isEmpty()) return Integer.parseInt(v); } catch (Exception ignored) {}
        int chars = 0;
        List<String[]> hist = readChat(id);
        for (String[] h : hist) if (h != null && h.length > 1 && h[1] != null) chars += h[1].length();
        return Math.max(0, chars / 2);
    }

    public void setContextTokens(int id, int tokens) { putSetting("agent_ctx_" + id, String.valueOf(Math.max(0, tokens))); }

    public void setAgentDir(int id, String dirName, String branch) {
        if (dirName != null && !dirName.trim().isEmpty()) putSetting("agent_dir_" + id, dirName.trim());
        if (branch != null && !branch.trim().isEmpty()) putSetting("agent_branch_" + id, branch.trim());
    }

    public Store(Context ctx) {
        this(new File(ctx.getFilesDir(), "data"));
        CTX = ctx;
        try { EXTERNAL = ctx.getExternalFilesDir(null); } catch (Exception e) { EXTERNAL = null; }
    }

    /**
     * 결과물 저장 폴더(project). 권한이 있으면 폰에서 바로 보이는 /sdcard/project,
     * 없으면 앱 전용 외부 폴더, 그것도 안 되면 내부 저장소를 쓴다.
     */
    /** 앱 컨텍스트(서비스 알림 등). 없으면 null. */
    public Context context() { return CTX; }

    public File projectDir() {
        Context c = CTX;
        // 1) 공용 폴더: 모든 파일 접근 권한이 있을 때만
        try {
            if (c != null && Perms.canWritePublic(c)) {
                File f = new File(android.os.Environment.getExternalStorageDirectory(), "project");
                if (!f.exists()) f.mkdirs();
                if (f.isDirectory() && f.canWrite()) return f;
            }
        } catch (Throwable t) { /* 다음 후보 */ }
        // 2) 앱 전용 외부 폴더: 권한 없이도 쓸 수 있다
        try {
            if (EXTERNAL != null) {
                File f = new File(EXTERNAL, "project");
                if (!f.exists()) f.mkdirs();
                if (f.isDirectory() && f.canWrite()) return f;
            }
        } catch (Throwable t) { /* 다음 후보 */ }
        // 3) 내부 저장소(항상 쓸 수 있음)
        File f = new File(dir, "project");
        if (!f.exists()) f.mkdirs();
        return f;
    }

    /** 지금 결과물이 저장되는 위치 설명. */
    public String projectRootLabel() {
        File f = projectDir();
        String path = f.getAbsolutePath();
        if (path.indexOf("/Android/data/") >= 0) return "앱 전용 폴더(권한 없음): " + path;
        if (path.indexOf("/project") >= 0 && path.startsWith("/storage")) return "공용 폴더: " + path;
        return "앱 내부 폴더: " + path;
    }

    /** 테스트·재사용용: 폴더를 직접 받는다. */
    public Store(File dir) {
        this.dir = dir;
        if (!this.dir.exists()) this.dir.mkdirs();
    }

    /** data 폴더 안 작은 텍스트 파일 읽기/쓰기. */
    public String readText(String name) {
        File f = file(name);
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

    public void writeText(String name, String text) {
        try {
            File f = file(name);
            if (f.getParentFile() != null) f.getParentFile().mkdirs();
            java.io.FileOutputStream fo = new java.io.FileOutputStream(f);
            fo.write(text == null ? new byte[0] : text.getBytes("UTF-8"));
            fo.close();
        } catch (Exception e) { /* 무시 */ }
    }

    public File dir() {
        return dir;
    }

    public File file(String name) {
        return new File(dir, name);
    }

    // ── 직원 ─────────────────────────────────────────────
    public List<String[]> loadAgents() {
        List<String[]> out = new ArrayList<String[]>();
        File f = file("agents.txt");
        if (!f.exists()) return out;
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) {
                if (line.trim().length() == 0) continue;
                String[] p = line.split("\\|", -1);
                if (p.length >= 2) out.add(new String[] { p[0], p[1], p.length > 2 ? p[2] : "0" });
            }
            r.close();
        } catch (Exception e) { /* 무시 */ }
        return out;
    }

    public void saveAgents(List<String[]> agents) {
        try {
            OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(file("agents.txt")), "UTF-8");
            for (String[] a : agents) w.write(a[0] + "|" + a[1] + "|" + a[2] + "\n");
            w.close();
        } catch (Exception e) { /* 무시 */ }
    }

    // ── AI 설정 ──────────────────────────────────────────
    public Map<String, String> loadSettings() {
        Map<String, String> m = new LinkedHashMap<String, String>();
        m.put("provider", "openrouter");
        m.put("base_url", "https://openrouter.ai/api/v1");
        m.put("model", "google/gemini-2.0-flash-exp:free");
        m.put("api_key", "");
        File f = file("ai_settings.txt");
        if (!f.exists()) return m;
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) {
                int i = line.indexOf('=');
                if (i > 0) m.put(line.substring(0, i), line.substring(i + 1));
            }
            r.close();
        } catch (Exception e) { /* 무시 */ }
        return m;
    }

    public void saveSettings(Map<String, String> m) {
        try {
            OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(file("ai_settings.txt")), "UTF-8");
            for (Map.Entry<String, String> e : m.entrySet()) w.write(e.getKey() + "=" + e.getValue() + "\n");
            w.close();
        } catch (Exception e) { /* 무시 */ }
    }

    // ── 대화 기록 ────────────────────────────────────────
    private File chatFile(int agentId) {
        File d = new File(dir, "chat");
        if (!d.exists()) d.mkdirs();
        return new File(d, "agent-" + agentId + ".txt");
    }

    public void appendChat(int agentId, String role, String text) {
        try {
            OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(chatFile(agentId), true), "UTF-8");
            w.write(role + "\t" + text.replace("\n", " ") + "\n");
            w.close();
        } catch (Exception e) { /* 무시 */ }
    }

    public void clearChat(int agentId) {
        try {
            File f = chatFile(agentId);
            if (f.exists()) f.delete();
        } catch (Exception e) { /* 무시 */ }
    }

    public List<String[]> readChat(int agentId) {
        List<String[]> out = new ArrayList<String[]>();
        File f = chatFile(agentId);
        if (!f.exists()) return out;
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) {
                int i = line.indexOf('\t');
                if (i > 0) out.add(new String[] { line.substring(0, i), line.substring(i + 1) });
            }
            r.close();
        } catch (Exception e) { /* 무시 */ }
        return out;
    }
}
