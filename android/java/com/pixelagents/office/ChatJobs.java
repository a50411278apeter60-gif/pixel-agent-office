package com.pixelagents.office;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * ChatJobs — AI 작업 큐. 앱을 나가도 작업이 사라지지 않도록 파일에 남긴다.
 *
 * 화면(WebView)은 /api/chat/enqueue 로 "요청만" 넣고 바로 빠지며, 실제 AI 호출은
 * 앱 프로세스의 백그라운드 워커(ChatWorker)가 이어서 한다. 결과는 /api/chat/job 으로 받아 간다.
 * 상태: queued(대기) → running(진행) → done(완료) / error(실패)
 */
public class ChatJobs {
    static final String FILE = "chat_jobs.json";
    static final int MAX_KEEP = 40;
    static final long STALE_MS = 10 * 60 * 1000L;   // 10분 넘게 running 이면 멈춘 것으로 본다

    static synchronized List<Map<String, Object>> load(Store store) {
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        try {
            String raw = store.readText(FILE);
            if (raw == null || raw.trim().length() == 0) return out;
            Map<String, Object> j = MiniJson.parseObject(raw);
            List<Object> arr = MiniJson.arr(j == null ? null : j.get("jobs"));
            for (int i = 0; i < arr.size(); i++) {
                Map<String, Object> m = MiniJson.obj(arr.get(i));
                if (m != null) out.add(m);
            }
        } catch (Exception e) { /* 손상된 파일은 빈 큐로 취급 */ }
        return out;
    }

    static synchronized void save(Store store, List<Map<String, Object>> jobs) {
        while (jobs.size() > MAX_KEEP) {
            // 오래된 완료 작업부터 버린다(진행 중은 남긴다)
            int drop = -1;
            for (int i = 0; i < jobs.size(); i++) {
                String st = MiniJson.str(jobs.get(i).get("state"));
                if ("done".equals(st) || "error".equals(st)) { drop = i; break; }
            }
            if (drop < 0) break;
            jobs.remove(drop);
        }
        StringBuilder b = new StringBuilder("{\"jobs\":[");
        for (int i = 0; i < jobs.size(); i++) {
            if (i > 0) b.append(',');
            b.append(toJson(jobs.get(i)));
        }
        store.writeText(FILE, b.append("]}").toString());
    }

    static String toJson(Map<String, Object> m) {
        StringBuilder b = new StringBuilder("{");
        String[] keys = {"id", "agent", "text", "state", "reply", "error", "created", "updated", "tries"};
        for (int i = 0; i < keys.length; i++) {
            if (i > 0) b.append(',');
            b.append(Api.jstr(keys[i])).append(':');
            Object v = m.get(keys[i]);
            if (v == null) b.append("null");
            else if (v instanceof Number) b.append(v.toString());
            else b.append(Api.jstr(String.valueOf(v)));
        }
        return b.append('}').toString();
    }

    public static synchronized String enqueue(Store store, int agent, String text) {
        List<Map<String, Object>> jobs = load(store);
        long now = System.currentTimeMillis();
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        String id = "j" + now + "-" + (int) (Math.random() * 900 + 100);
        m.put("id", id);
        m.put("agent", Integer.valueOf(agent));
        m.put("text", text);
        m.put("state", "queued");
        m.put("reply", "");
        m.put("error", "");
        m.put("created", Long.valueOf(now));
        m.put("updated", Long.valueOf(now));
        m.put("tries", Integer.valueOf(0));
        jobs.add(m);
        save(store, jobs);
        return id;
    }

    /** 다음에 실행할 작업을 running 으로 바꿔 준다(없으면 null). */
    public static synchronized Map<String, Object> pickNext(Store store) {
        List<Map<String, Object>> jobs = load(store);
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if ("queued".equals(MiniJson.str(m.get("state")))) {
                m.put("state", "running");
                m.put("updated", Long.valueOf(System.currentTimeMillis()));
                m.put("tries", Integer.valueOf((int) MiniJson.num(m.get("tries"), 0) + 1));
                save(store, jobs);
                return m;
            }
        }
        return null;
    }

    public static synchronized void finish(Store store, String id, String reply, String error) {
        List<Map<String, Object>> jobs = load(store);
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if (id.equals(MiniJson.str(m.get("id")))) {
                m.put("state", error == null || error.length() == 0 ? "done" : "error");
                m.put("reply", reply == null ? "" : reply);
                m.put("error", error == null ? "" : error);
                m.put("updated", Long.valueOf(System.currentTimeMillis()));
            }
        }
        save(store, jobs);
    }

    /** 앱이 죽어 running 으로 남은 작업을 다시 대기로 되돌린다. */
    public static synchronized int reviveStale(Store store) {
        List<Map<String, Object>> jobs = load(store);
        long now = System.currentTimeMillis();
        int n = 0;
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if ("running".equals(MiniJson.str(m.get("state")))
                    && now - MiniJson.num(m.get("updated"), now) > STALE_MS) {
                m.put("state", "queued");
                m.put("updated", Long.valueOf(now));
                n++;
            }
        }
        if (n > 0) save(store, jobs);
        return n;
    }

    /** 앱이 새로 시작했을 때: running 으로 남은 작업은 실제로 돌고 있지 않으므로 모두 대기로 되돌린다. */
    public static synchronized int reviveAll(Store store) {
        List<Map<String, Object>> jobs = load(store);
        long now = System.currentTimeMillis();
        int n = 0;
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if ("running".equals(MiniJson.str(m.get("state")))) {
                m.put("state", "queued");
                m.put("updated", Long.valueOf(now));
                n++;
            }
        }
        if (n > 0) save(store, jobs);
        return n;
    }

    public static synchronized int pending(Store store) {
        int n = 0;
        List<Map<String, Object>> jobs = load(store);
        for (int i = 0; i < jobs.size(); i++) {
            String st = MiniJson.str(jobs.get(i).get("state"));
            if ("queued".equals(st) || "running".equals(st)) n++;
        }
        return n;
    }

    public static synchronized boolean cancel(Store store, String id) {
        List<Map<String, Object>> jobs = load(store);
        boolean ok = false;
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if (id.equals(MiniJson.str(m.get("id"))) && "queued".equals(MiniJson.str(m.get("state")))) {
                m.put("state", "error");
                m.put("error", "사용자가 취소했습니다");
                m.put("updated", Long.valueOf(System.currentTimeMillis()));
                ok = true;
            }
        }
        if (ok) save(store, jobs);
        return ok;
    }

    public static synchronized String listJson(Store store) {
        List<Map<String, Object>> jobs = load(store);
        StringBuilder b = new StringBuilder("{\"ok\":true,\"jobs\":[");
        for (int i = 0; i < jobs.size(); i++) {
            if (i > 0) b.append(',');
            b.append(toJson(jobs.get(i)));
        }
        return b.append("]}").toString();
    }

    public static synchronized String oneJson(Store store, String id) {
        List<Map<String, Object>> jobs = load(store);
        for (int i = 0; i < jobs.size(); i++) {
            Map<String, Object> m = jobs.get(i);
            if (id.equals(MiniJson.str(m.get("id")))) {
                return "{\"ok\":true,\"job\":" + toJson(m) + "}";
            }
        }
        return "{\"ok\":false,\"error\":\"없는 작업입니다\"}";
    }
}
