package com.pixelagents.office;

import java.util.List;
import java.util.Map;

/**
 * ChatWorker — 큐에 쌓인 AI 작업을 앱 화면과 무관하게 백그라운드에서 처리한다.
 *
 * 화면을 닫거나 앱을 나가도 이 스레드는 계속 돈다(포그라운드 서비스가 프로세스를 지켜 준다).
 * 네트워크 오류는 3회까지 다시 시도하고, 그래도 실패하면 사유를 남겨 사용자에게 보여 준다.
 */
public class ChatWorker {
    private static Thread thread;
    private static volatile boolean running;
    static final int MAX_TRIES = 3;

    public static synchronized void kick(final Store store, final Api api) {
        if (running) return;
        running = true;
        thread = new Thread(new Runnable() {
            public void run() {
                try {
                    loop(store, api);
                } catch (Throwable t) {
                    // 워커가 죽어도 큐는 남는다 → 다음 kick 에서 이어서 처리
                } finally {
                    running = false;
                    try { OfficeService.refresh(store); } catch (Throwable t) { }
                }
            }
        }, "chat-worker");
        thread.setDaemon(true);
        thread.start();
    }

    private static void loop(Store store, Api api) {
        while (true) {
            Map<String, Object> job = ChatJobs.pickNext(store);
            if (job == null) return;
            String id = MiniJson.str(job.get("id"));
            int agent = (int) MiniJson.num(job.get("agent"), 1);
            String text = MiniJson.str(job.get("text"));
            int tries = (int) MiniJson.num(job.get("tries"), 1);
            try { OfficeService.refresh(store); } catch (Throwable t) { }

            String reply = "";
            String error = "";
            int attempt = 0;
            for (attempt = 1; attempt <= MAX_TRIES; attempt++) {
                try {
                    Map<String, String> body = new java.util.LinkedHashMap<String, String>();
                    body.put("text", text);
                    String raw = api.sendChat(agent, body);
                    Map<String, Object> j = MiniJson.parseObject(raw);
                    boolean ok = j != null && Boolean.TRUE.equals(j.get("ok"));
                    reply = j == null ? "" : MiniJson.str(j.get("reply"));
                    if (ok && reply != null && reply.trim().length() > 0) { error = ""; break; }
                    error = j == null ? "응답을 읽지 못했습니다" : MiniJson.str(j.get("error"));
                    if (error == null || error.length() == 0) error = "빈 응답을 받았습니다";
                } catch (Throwable t) {
                    error = (t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage());
                }
                if (attempt < MAX_TRIES) {
                    // 일시적인 네트워크 끊김/제공자 지연은 잠깐 쉬고 다시
                    try { Thread.sleep(2500L * attempt); } catch (InterruptedException ie) { }
                }
            }
            if (reply != null && reply.trim().length() > 0 && (error == null || error.length() == 0)) {
                ChatJobs.finish(store, id, reply, "");
            } else {
                String why = (error == null || error.length() == 0) ? "알 수 없는 오류" : error;
                String tries_note = attempt > MAX_TRIES ? ("재시도 " + MAX_TRIES + "회 후 실패")
                                                       : ("시도 " + Math.min(attempt, MAX_TRIES) + "회");
                ChatJobs.finish(store, id, "", why + " (" + tries_note + ")");
            }
            try { OfficeService.refresh(store); } catch (Throwable t) { }
        }
    }

    /** 화면(대시보드)이 진행 상황을 바로 보여 줄 수 있게 상태를 한 번 방송한다. */
    public static void broadcastStatus(Store store) {
        try {
            List<Map<String, Object>> jobs = ChatJobs.load(store);
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < jobs.size(); i++) {
                Map<String, Object> m = jobs.get(i);
                String st = MiniJson.str(m.get("state"));
                if (!"queued".equals(st) && !"running".equals(st)) continue;
                if (b.length() > 0) b.append(", ");
                b.append("업무 #").append(MiniJson.str(m.get("id")))
                 .append(" (직원 ").append(MiniJson.str(m.get("agent"))).append(')');
            }
            Hub.send("{\"type\":\"chatJobs\",\"pending\":" + ChatJobs.pending(store)
                + ",\"items\":[" + jobsJson(jobs) + "]}");
        } catch (Throwable t) { }
    }

    private static String jobsJson(List<Map<String, Object>> jobs) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < jobs.size(); i++) {
            if (i > 0) b.append(',');
            b.append(ChatJobs.toJson(jobs.get(i)));
        }
        return b.toString();
    }
}
