package com.pixelagents.office;

import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * Hub — 연결된 웹소켓 화면 전체에 메시지를 밀어 주는 방송 창구.
 *
 * 업무가 시작되면 직원이 책상에서 일하는 모습(agentStatus working, agentToolStart)을,
 * 끝나면 쉬는 모습(agentToolDone, agentStatus idle)을 화면에 보낸다.
 * 이게 없으면 모든 직원이 계속 "대기" 로만 보인다.
 */
public final class Hub {

    private static final List<OutputStream> CLIENTS = new ArrayList<OutputStream>();

    private Hub() {}

    public static void add(OutputStream out) {
        synchronized (CLIENTS) { CLIENTS.add(out); }
    }

    public static void remove(OutputStream out) {
        synchronized (CLIENTS) { CLIENTS.remove(out); }
    }

    public static int count() {
        synchronized (CLIENTS) { return CLIENTS.size(); }
    }

    /** 모든 화면에 한 줄(JSON) 전송. 끊긴 연결은 정리한다. */
    /** broadcast 의 짧은 이름(큐 상태 방송 등에서 사용). */
    public static void send(String json) { broadcast(json); }

    public static void broadcast(String json) {
        if (json == null || json.length() == 0) return;
        byte[] frame = Ws.textFrame(json);
        List<OutputStream> dead = new ArrayList<OutputStream>();
        synchronized (CLIENTS) {
            for (int i = 0; i < CLIENTS.size(); i++) {
                OutputStream o = CLIENTS.get(i);
                try {
                    synchronized (o) { o.write(frame); o.flush(); }
                } catch (Exception e) {
                    dead.add(o);
                }
            }
            CLIENTS.removeAll(dead);
        }
    }

    // ── 직원 상태 방송(원본 프로토콜과 같은 메시지 이름) ───────────────

    private static long toolSeq = 1;

    /** 일을 시작한다: 책상에 앉아 일하는 상태. 도구 ID 를 돌려준다(끝낼 때 사용). */
    public static String workStart(int agentId, String toolName, String label) {
        String toolId;
        synchronized (Hub.class) { toolId = "t" + (toolSeq++); }
        broadcast("{\"type\":\"agentStatus\",\"id\":" + agentId + ",\"status\":\"active\"}");
        broadcast("{\"type\":\"agentToolStart\",\"id\":" + agentId + ",\"toolId\":" + Api.jstr(toolId)
            + ",\"toolName\":" + Api.jstr(toolName == null ? "Bash" : toolName)
            + ",\"status\":" + Api.jstr(label == null ? "작업 중" : label) + "}");
        return toolId;
    }

    /** 일이 끝났다: 도구 종료 → 대기(쉬러 간다). */
    public static void workDone(int agentId, String toolId) {
        if (toolId != null) {
            broadcast("{\"type\":\"agentToolDone\",\"id\":" + agentId + ",\"toolId\":" + Api.jstr(toolId) + "}");
        }
        broadcast("{\"type\":\"agentToolsClear\",\"id\":" + agentId + "}");
        // UI 는 active 가 아니면 쉬는 상태로 본다. waiting 이면 "턴 끝남" 말풍선이 뜬다.
        broadcast("{\"type\":\"agentStatus\",\"id\":" + agentId + ",\"status\":\"waiting\",\"awaitingInput\":false}");
    }
}
