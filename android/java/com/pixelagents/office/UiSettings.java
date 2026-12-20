package com.pixelagents.office;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * UiSettings — 사이드바 설정 패널(원본 webview-ui)의 값을 앱을 껐다 켜도 유지한다.
 *
 * 원본 UI는 값을 바꿀 때마다 set* 메시지를 웹소켓으로 보내고, 접속할 때 settingsLoaded 로 값을 받는다.
 * 앱은 지금까지 이 메시지를 받지 않아서 재시작하면 전부 기본값으로 돌아갔다.
 *
 * 저장: ui_settings.txt  (한 줄 = "키=JSON값")
 */
public final class UiSettings {

    private static final String FILE = "ui_settings.txt";

    private UiSettings() {}

    /** 이 메시지 타입이면 설정 변경이다. */
    public static boolean handles(String type) {
        if (type == null) return false;
        return type.equals("setSoundEnabled") || type.equals("setSound")
            || type.equals("setAgentLabel") || type.equals("setPermissionMode")
            || type.equals("setWatchAllSessions") || type.equals("setGhostHeadlessAgents")
            || type.equals("setShowAreas") || type.equals("setShowHostDirectories")
            || type.equals("setUploadDirectory") || type.equals("setHooksEnabled")
            || type.equals("setLastSeenVersion") || type.equals("setDiscordInvite")
            || type.equals("setUsageBridgeEnabled") || type.equals("setOfficeMcpEnabled")
            || type.equals("saveCardOrder") || type.equals("saveAreaMappings")
            || type.equals("saveLayout") || type.equals("saveAgentSeats")
            || type.equals("saveCharacterProfiles");
    }

    private static Map<String, String> load(Store st) {
        Map<String, String> m = new LinkedHashMap<String, String>();
        String raw = st.readText(FILE);
        if (raw == null) return m;
        String[] lines = raw.split("\n");
        for (int i = 0; i < lines.length; i++) {
            int eq = lines[i].indexOf('=');
            if (eq <= 0) continue;
            m.put(lines[i].substring(0, eq), lines[i].substring(eq + 1));
        }
        return m;
    }

    private static void save(Store st, Map<String, String> m) {
        StringBuilder b = new StringBuilder();
        for (Map.Entry<String, String> e : m.entrySet()) {
            b.append(e.getKey()).append('=').append(e.getValue().replace("\n", " ")).append('\n');
        }
        st.writeText(FILE, b.toString());
    }

    /** 변경 메시지 하나를 저장한다. 저장했으면 true. */
    public static synchronized boolean apply(Store st, Map<String, Object> msg) {
        String type = String.valueOf(msg.get("type"));
        if (!handles(type)) return false;
        Map<String, String> m = load(st);
        if (type.equals("setSoundEnabled")) {
            m.put("soundEnabled", String.valueOf(Boolean.TRUE.equals(msg.get("enabled"))));
        } else if (type.equals("setSound")) {
            Object v = msg.get("sound");
            if (v == null) v = msg.get("value");
            if (v != null) m.put("sound", MiniJson.write(v));
        } else if (type.equals("setAgentLabel")) {
            Object v = msg.get("label");
            if (v == null) v = msg.get("agentLabel");
            if (v != null) m.put("agentLabel", MiniJson.write(v));
        } else if (type.equals("setPermissionMode")) {
            Object v = msg.get("mode");
            if (v != null) m.put("permissionMode", MiniJson.write(v));
        } else if (type.equals("setWatchAllSessions")) {
            m.put("watchAllSessions", String.valueOf(Boolean.TRUE.equals(msg.get("enabled"))));
        } else if (type.equals("setGhostHeadlessAgents")) {
            m.put("ghostHeadlessAgents", String.valueOf(Boolean.TRUE.equals(msg.get("enabled"))));
        } else if (type.equals("setShowAreas")) {
            m.put("showAreas", String.valueOf(Boolean.TRUE.equals(msg.get("enabled"))));
        } else if (type.equals("setShowHostDirectories")) {
            m.put("showHostDirectories", String.valueOf(Boolean.TRUE.equals(msg.get("enabled"))));
        } else if (type.equals("setUploadDirectory")) {
            Object v = msg.get("path");
            m.put("uploadDirectory", v == null ? "null" : MiniJson.write(v));
        } else if (type.equals("saveLayout")) {
            Object v = msg.get("layout");
            if (v != null) st.writeText("ui_layout.json", MiniJson.write(v));
            return true;
        } else if (type.equals("saveAgentSeats")) {
            Object v = msg.get("seats");
            if (v != null) st.writeText("ui_seats.json", MiniJson.write(v));
            return true;
        } else if (type.equals("saveCharacterProfiles")) {
            Map<String, Object> copy2 = new LinkedHashMap<String, Object>();
            copy2.put("profiles", msg.get("profiles"));
            copy2.put("items", msg.get("items"));
            st.writeText("ui_profiles.json", MiniJson.write(copy2));
            return true;
        } else {
            // 그 밖의 설정(마지막 본 버전·카드 순서·영역 매핑 등)은 메시지 전체를 키 이름으로 보관
            Map<String, Object> copy = new LinkedHashMap<String, Object>(msg);
            copy.remove("type");
            m.put("x:" + type, MiniJson.write(copy));
        }
        save(st, m);
        return true;
    }

    /** 저장된 큰 파일(레이아웃·좌석·프로필)의 원문. 없으면 null. */
    public static String savedFile(Store st, String name) {
        String v = st.readText(name);
        return (v == null || v.trim().length() == 0) ? null : v.trim();
    }

    /** 접속 때 스냅샷에 덧붙일 복원 메시지들(카드 순서·영역 매핑). */
    public static java.util.List<String> extraLoaded(Store st) {
        java.util.List<String> out = new java.util.ArrayList<String>();
        Map<String, String> m = load(st);
        String co = m.get("x:saveCardOrder");
        if (co != null) {
            Map<String, Object> o = MiniJson.parseObject(co);
            if (o != null && o.get("order") != null) {
                out.add("{\"type\":\"cardOrderLoaded\",\"order\":" + MiniJson.write(o.get("order")) + "}");
            }
        }
        String am = m.get("x:saveAreaMappings");
        if (am != null) {
            Map<String, Object> o = MiniJson.parseObject(am);
            if (o != null && o.get("mappings") != null) {
                out.add("{\"type\":\"areaMappingsLoaded\",\"mappings\":" + MiniJson.write(o.get("mappings")) + "}");
            }
        }
        return out;
    }

    /** 접속 때 UI에 돌려줄 settingsLoaded 메시지(저장값이 없으면 null → 기본값 사용). */
    public static synchronized String loadedMessage(Store st) {
        Map<String, String> m = load(st);
        StringBuilder b = new StringBuilder("{\"type\":\"settingsLoaded\"");
        // UI 가 아는 키만 그대로 싣는다
        String[] keys = {"soundEnabled", "sound", "agentLabel", "permissionMode",
            "watchAllSessions", "ghostHeadlessAgents", "showAreas", "showHostDirectories", "uploadDirectory"};
        int n = 0;
        for (int i = 0; i < keys.length; i++) {
            String v = m.get(keys[i]);
            if (v == null) continue;
            b.append(",\"").append(keys[i]).append("\":").append(v);
            n++;
        }
        if (m.get("x:setLastSeenVersion") != null) {
            Map<String, Object> o = MiniJson.parseObject(m.get("x:setLastSeenVersion"));
            if (o != null && o.get("version") != null) {
                b.append(",\"lastSeenVersion\":").append(MiniJson.write(o.get("version")));
            }
        }
        if (n == 0 && m.get("x:setLastSeenVersion") == null) return null;
        b.append("}");
        return b.toString();
    }
}
