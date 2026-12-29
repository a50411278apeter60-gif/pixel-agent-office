package com.pixelagents.office;

import android.content.Context;
import android.content.res.AssetManager;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * LocalServer — APK 안에서 도는 로컬 HTTP + WebSocket 서버.
 *
 * 왜 필요한가: file:// 페이지에서는 fetch(assets/*.json, PNG) 와 ws:// 가 막힌다.
 * assets 를 http://127.0.0.1:8738 로 서빙하면 원본 webview(React) 빌드가 그대로 뜨고,
 * /ws 로는 파이썬 백엔드가 만든 스냅샷(assets/protocol/snapshot.jsonl)을 흘려보내
 * 앱 단독으로도 오피스가 채워진다. 포트 고정(오리진 유지 → localStorage 보존).
 */
public class LocalServer {

    public static final int PORT = 8738;

    private final Context ctx;
    private final java.io.File webRoot;
    private final Store store;
    private final Api api;
    private ServerSocket socket;
    private Thread thread;
    private volatile boolean ready;

    /** 테스트용: 안드로이드 없이 실제 소켓으로 돌려 보기 위한 생성자. */
    public LocalServer(Store store, java.io.File webRoot) {
        this.ctx = null;
        this.store = store;
        this.api = new Api(store);
        this.webRoot = webRoot;
    }

    public LocalServer(Context ctx) {
        this.ctx = ctx.getApplicationContext();
        this.webRoot = null;
        this.store = new Store(this.ctx);
        this.api = new Api(this.store);
        seedAgents();
    }

    /** 처음 실행이면 기본 직원 5명을 만들어 저장한다. */
    private void seedAgents() {
        if (store.loadAgents().isEmpty()) {
            List<String[]> rows = new ArrayList<String[]>();
            rows.add(new String[] { "정우", "팀장", "0" });
            rows.add(new String[] { "민준", "백엔드 엔지니어", "1" });
            rows.add(new String[] { "서연", "프론트엔드 엔지니어", "2" });
            rows.add(new String[] { "지호", "QA 엔지니어", "3" });
            rows.add(new String[] { "유나", "디자이너", "4" });
            store.saveAgents(rows);
        }
    }

    public boolean isReady() {
        return ready;
    }

    public void start() {
        if (thread != null) return;
        if (ctx != null) Prompts.warmBase(ctx);
        thread = new Thread(new Runnable() {
            public void run() {
                try {
                    socket = new ServerSocket(PORT, 32, InetAddress.getByName("127.0.0.1"));
                    ready = true;
                    while (!socket.isClosed()) {
                        final Socket s = socket.accept();
                        new Thread(new Runnable() {
                            public void run() { handle(s); }
                        }).start();
                    }
                } catch (Exception e) {
                    /* 포트 사용 중이면 조용히 종료 */
                }
            }
        });
        thread.setDaemon(true);
        thread.start();
    }

    public void stop() {
        ready = false;
        try { if (socket != null) socket.close(); } catch (Exception e) {}
        socket = null; thread = null;
    }

    private void handle(Socket s) {
        try {
            s.setSoTimeout(0);
            InputStream in = s.getInputStream();
            String head = Ws.readHead(in);
            if (head == null || head.isEmpty()) { s.close(); return; }
            String[] first = head.split("\r\n")[0].split(" ");
            String rawPath = first.length >= 2 ? first[1] : "/";
            String path = rawPath;
            int q = path.indexOf('?');
            if (q >= 0) path = path.substring(0, q);

            if (path.equals("/api/external-assets")) {
                send(s, 200, "application/json", ExternalAssets.loadedMessage(store).getBytes("UTF-8"));
                return;
            }
            if (path.startsWith("/api/external-assets/import")) {
                handleImport(s, rawPath, head, in);
                return;
            }
            if (path.equals("/api/token")) {
                send(s, 200, "application/json", ("{\"token\":\"" + token() + "\"}").getBytes("UTF-8"));
                return;
            }
            if (path.startsWith("/api/")) {
                handleApi(s, path, head, in);
                return;
            }
            if (path.equals("/ws") || path.equals("/ws/")) {
                List<String> lines = snapshotLines();
                Ws.serve(in, s.getOutputStream(), head, lines, new Ws.TextHandler() {
                    public String onText(String msg) { return onWsText(msg); }
                });
                try { s.close(); } catch (Exception ignored) {}
                return;
            }
            if (path.equals("/") || path.isEmpty()) {
                if (path.indexOf("token=") < 0 && !head.split("\r\n")[0].contains("token=")) {
                    String tok = token();
                    send(s, 302, "text/plain", new byte[0], "Location: /?token=" + tok + "\r\n");
                    return;
                }
                path = "/index.html";
            }
            String rel = path.substring(1);
            if (rel.contains("..")) { send(s, 404, "text/plain", "bad path".getBytes("UTF-8")); return; }

            byte[] data = readAsset(rel);
            if (data == null && rel.indexOf('.') < 0) { data = readAsset("index.html"); rel = "index.html"; }
            if (data == null) { send(s, 404, "text/plain", ("not found: " + rel).getBytes("UTF-8")); return; }
            if (rel.equals("index.html") && !head.contains("token=")) {
                data = injectToken(data);   // 페이지가 스스로 토큰을 갖게 한다(가져오기 UI 활성화)
            }
            send(s, 200, mime(rel), data);
        } catch (Exception e) {
            try { s.close(); } catch (Exception ignored) {}
        }
    }

    /** /api/* — 직원·AI 설정·대화. POST 본문은 Content-Length 만큼 읽는다. */
    private void handleApi(Socket s, String path, String head, InputStream in) throws IOException {
        String method = head.split("\r\n")[0].split(" ")[0];
        String body = "";
        int len = 0;
        try {
            String cl = Ws.header(head, "Content-Length");
            if (cl != null) len = Integer.parseInt(cl.trim());
        } catch (Exception e) { len = 0; }
        if (len > 0) {
            byte[] buf = new byte[len];
            int off = 0;
            while (off < len) {
                int r = in.read(buf, off, len - off);
                if (r < 0) break;
                off += r;
            }
            body = new String(buf, 0, off, "UTF-8");
        }
        Map<String, String> kv = Api.parseFlat(body);
        // 쿼리 문자열도 인자로 받는다(GET /api/project/file?path=... 등)
        try {
            String target = head.split("\r\n")[0].split(" ")[1];
            int qi = target.indexOf('?');
            if (qi >= 0) {
                String[] pairs = target.substring(qi + 1).split("&");
                for (int i = 0; i < pairs.length; i++) {
                    int eq = pairs[i].indexOf('=');
                    if (eq < 0) continue;
                    String k = java.net.URLDecoder.decode(pairs[i].substring(0, eq), "UTF-8");
                    String v = java.net.URLDecoder.decode(pairs[i].substring(eq + 1), "UTF-8");
                    if (!kv.containsKey(k)) kv.put(k, v);
                }
            }
        } catch (Exception e) { /* 무시 */ }
        String out;
        if (path.equals("/api/agents")) {
            if ("GET".equals(method)) out = api.agentsJson();
            else if ("DELETE".equals(method)) out = api.removeAgent(kv);
            else out = api.addAgent(kv);
        } else if (path.equals("/api/ai/settings")) {
            out = "GET".equals(method) ? api.settingsJson() : api.saveSettings(kv);
        } else if (path.equals("/api/prompts")) {
            out = promptsApi(method, kv);
        } else if (path.equals("/api/termux")) {
            out = termuxJson();
        } else if (path.equals("/api/termux/install")) {
            boolean ok = false;
            try {
                android.app.Activity a = Perms.ACTIVITY;
                if (a != null) {
                    a.runOnUiThread(new Runnable() {
                        public void run() { TermuxInstaller.showInstallDialog(Perms.ACTIVITY); }
                    });
                    ok = true;
                }
            } catch (Throwable t) { ok = false; }
            out = "{\"ok\":" + ok + ",\"message\":" + Api.jstr(ok ? "설치 안내를 띄웠습니다." : "설치 안내를 띄우지 못했습니다(앱 화면에서 다시 시도해 주세요).") + "}";
        } else if (path.equals("/api/termux/permission")) {
            // 'Termux 에서 명령 실행' 런타임 권한 요청
            boolean ok = false;
            try {
                android.app.Activity a = Perms.ACTIVITY;
                if (a != null && TermuxBridge.installed(a) && !TermuxBridge.permitted(a)) {
                    a.runOnUiThread(new Runnable() {
                        public void run() {
                            try { Perms.ACTIVITY.requestPermissions(
                                new String[]{"com.termux.permission.RUN_COMMAND"}, 4323); } catch (Throwable t) { }
                        }
                    });
                    ok = true;
                }
            } catch (Throwable t) { ok = false; }
            out = "{\"ok\":" + ok + ",\"message\":" + Api.jstr(ok
                ? "권한 창을 띄웠습니다. 허용을 눌러 주세요."
                : "권한 창을 띄우지 못했습니다. 설정 → 앱 → Pixel Agent Office → 권한 → 추가 권한에서 허용해 주세요.") + "}";
        } else if (path.equals("/api/termux/open")) {
            // Termux 앱을 열어 allow-external-apps 설정을 안내한다
            boolean ok = false;
            try {
                android.app.Activity a = Perms.ACTIVITY;
                if (a != null) {
                    android.content.Intent i = a.getPackageManager().getLaunchIntentForPackage(TermuxBridge.PKG);
                    if (i != null) { i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK); a.startActivity(i); ok = true; }
                }
            } catch (Throwable t) { ok = false; }
            out = "{\"ok\":" + ok + ",\"message\":" + Api.jstr(ok
                ? "Termux 를 열었습니다. 아래 한 줄을 실행한 뒤 Termux 를 완전히 종료하고 다시 여세요:\n"
                  + "mkdir -p ~/.termux && echo 'allow-external-apps=true' >> ~/.termux/termux.properties"
                : "Termux 를 열지 못했습니다. 직접 실행해 주세요.") + "}";
        } else if (path.equals("/api/perm")) {
            out = permJson();
        } else if (path.equals("/api/perm/request")) {
            boolean ok = Perms.openSettings(ctx != null ? ctx : Store.CTX);
            out = "{\"ok\":" + ok + ",\"message\":\"" + (ok ? "설정 화면을 열었습니다." : "설정 화면을 열지 못했습니다.") + "\"}";
        } else if (path.equals("/api/project")) {
            out = projectJson();
        } else if (path.equals("/api/project/file")) {
            String rel = kv.get("path");
            out = projectFileJson(rel);
        } else if (path.equals("/api/layout") && "GET".equals(method)) {
            out = layoutJson();
        } else if (path.equals("/api/tools") && "GET".equals(method)) {
            out = Tools.catalogJson();
        } else if (path.equals("/api/tools") || path.equals("/api/tool/run")) {
            out = Tools.run(store, kv);
        } else if (path.equals("/api/ai/test")) {
            out = api.chat(kv.get("base_url"), kv.get("model"), kv.get("api_key"), "핑. 한 단어로만 답해줘.");
        } else if (path.equals("/api/chat/enqueue")) {
            // 화면은 요청만 넣고 바로 빠진다 → 앱을 나가도 백그라운드 워커가 이어서 처리
            int agent = 1;
            try { agent = Integer.parseInt(kv.get("agent")); } catch (Exception e) { }
            String text = kv.get("text");
            if (text == null || text.trim().length() == 0) {
                out = "{\"ok\":false,\"error\":\"메시지가 비어 있습니다\"}";
            } else {
                String id = ChatJobs.enqueue(store, agent, text);
                if (Store.CTX != null) OfficeService.start(Store.CTX);
                ChatWorker.kick(store, api);
                ChatWorker.broadcastStatus(store);
                out = "{\"ok\":true,\"id\":" + Api.jstr(id) + ",\"queued\":" + ChatJobs.pending(store) + "}";
            }
        } else if (path.equals("/api/chat/jobs")) {
            ensureWorker();
            out = ChatJobs.listJson(store);
        } else if (path.equals("/api/chat/job")) {
            ensureWorker();
            out = ChatJobs.oneJson(store, kv.get("id"));
        } else if (path.equals("/api/chat/cancel")) {
            out = "{\"ok\":" + ChatJobs.cancel(store, kv.get("id")) + "}";
        } else if (path.startsWith("/api/agents/") && path.endsWith("/chat")) {
            String mid = path.substring("/api/agents/".length(), path.length() - "/chat".length());
            int id = 1;
            try { id = Integer.parseInt(mid); } catch (Exception e) { }
            if ("DELETE".equals(method)) { store.clearChat(id); out = "{\"ok\":true,\"cleared\":" + id + "}"; }
            else out = "GET".equals(method) ? api.chatJson(id) : api.sendChat(id, kv);
        } else {
            out = "{\"ok\":false,\"error\":\"없는 경로\"}";
        }
        send(s, 200, "application/json; charset=utf-8", out.getBytes("UTF-8"));
    }

    /** 남은 작업이 있는데 워커가 없으면(앱 재시작·죽은 스레드) 다시 띄운다. */
    private static boolean STARTED = false;

    private void ensureWorker() {
        try {
            if (ChatJobs.pending(store) == 0) return;
            if (!STARTED) { STARTED = true; ChatJobs.reviveAll(store); }   // 앱 시작 직후: 남은 running 은 모두 대기로
            else ChatJobs.reviveStale(store);
            if (Store.CTX != null) OfficeService.start(Store.CTX);
            ChatWorker.kick(store, api);
        } catch (Throwable t) { }
    }

    /** 현재 오피스 레이아웃(타일·가구·영역) — 웹/파이썬과 같은 모양. */
    public String layoutJson() {
        try {
            java.util.List<String> lines = snapshotLines();
            for (int i = 0; i < lines.size(); i++) {
                String ln = lines.get(i);
                if (ln != null && ln.indexOf("\"layoutLoaded\"") >= 0) {
                    java.util.Map<String, Object> m = MiniJson.parseObject(ln);
                    Object lay = m == null ? null : m.get("layout");
                    if (lay != null) {
                        return "{\"ok\":true,\"layout\":" + MiniJson.write(lay) + "}";
                    }
                }
            }
        } catch (Throwable t) { }
        return "{\"ok\":false,\"error\":\"레이아웃을 읽지 못했습니다\"}";
    }

    /** 이 오피스의 토큰(?token=). 브라우저판 가져오기 UI 가 이걸 요구한다. */
    public String token() {
        try {
            File f = store.file("server_token.txt");
            if (f.exists()) {
                byte[] b = new byte[(int) f.length()];
                java.io.FileInputStream in2 = new java.io.FileInputStream(f);
                in2.read(b); in2.close();
                String t = new String(b, "UTF-8").trim();
                if (t.length() > 0) return t;
            }
            String t = java.util.UUID.randomUUID().toString().replace("-", "");
            java.io.FileOutputStream out = new java.io.FileOutputStream(f);
            out.write(t.getBytes("UTF-8")); out.close();
            return t;
        } catch (Exception e) { return "offline"; }
    }

    /** 외부 에셋 가져오기 — 본문이 바이너리라 문자열로 바꾸지 않고 그대로 받는다. */
    private void handleImport(Socket s, String path, String head, java.io.InputStream in) throws IOException {
        int len = 0;
        try {
            String cl = Ws.header(head, "Content-Length");
            if (cl != null) len = Integer.parseInt(cl.trim());
        } catch (Exception e) { len = 0; }
        byte[] body = new byte[len];
        int off = 0;
        while (off < len) {
            int r = in.read(body, off, len - off);
            if (r < 0) break;
            off += r;
        }
        boolean tokOk = path.contains("token=" + token()) || head.contains("token=" + token());
        if (!tokOk) {
            send(s, 401, "application/json", "{\"error\":\"이 페이지에서는 허용되지 않습니다\"}".getBytes("UTF-8"));
            return;
        }
        boolean replace = path.contains("replace=1");
        String answer = ExternalAssets.importBody(store, body, replace);
        int status = 500;
        String payload = answer;
        try {
            Map<String, String> a = Api.parseFlat(answer);
            status = Integer.parseInt(a.get("status"));
            payload = a.get("body");
        } catch (Exception e) { /* 그대로 */ }
        send(s, status, "application/json", payload.getBytes("UTF-8"));
    }

    /** 프롬프트 개인화: 전체 공통 + 직원별. */
    /** project/ 폴더 목록 — 앱에서 결과물을 보고 미리볼 수 있게. */
    /** Termux 상태 — 앱 화면이 '터미널 준비' 버튼을 띄울지 판단한다. */
    private String termuxJson() {
        Context c = ctx != null ? ctx : Store.CTX;
        boolean inst = c != null && TermuxBridge.installed(c);
        boolean perm = c != null && TermuxBridge.permitted(c);
        StringBuilder b = new StringBuilder("{\"ok\":true");
        b.append(",\"installed\":").append(inst);
        b.append(",\"permitted\":").append(perm);
        b.append(",\"abi\":").append(Api.jstr(TermuxInstaller.abi()));
        b.append(",\"help\":").append(Api.jstr(Shell.termuxHelp(c)));
        b.append("}");
        return b.toString();
    }

    /** 저장소 권한 상태 — 앱 화면 배너가 이 값을 보고 안내한다. */
    private String permJson() {
        Context c = ctx != null ? ctx : Store.CTX;
        boolean pub = c != null && Perms.canWritePublic(c);
        String root = "";
        try { root = store.projectDir().getAbsolutePath(); } catch (Throwable t) { root = ""; }
        StringBuilder b = new StringBuilder("{\"ok\":true");
        b.append(",\"public\":").append(pub);
        b.append(",\"sdk\":").append(android.os.Build.VERSION.SDK_INT);
        b.append(",\"allFiles\":").append(Perms.hasAllFiles());
        b.append(",\"root\":").append(Api.jstr(root));
        b.append(",\"label\":").append(Api.jstr(safeLabel()));
        b.append("}");
        return b.toString();
    }

    private String safeLabel() {
        try { return store.projectRootLabel(); } catch (Throwable t) { return ""; }
    }

    private String projectJson() {
        StringBuilder b = new StringBuilder("{\"ok\":true,\"root\":" + Api.jstr(safeLabel()) + ",\"dirs\":[");
        java.io.File base = store.projectDir();
        java.io.File[] dirs = base.listFiles();
        boolean first = true;
        int total = 0;
        if (dirs != null) {
            java.util.Arrays.sort(dirs);
            for (java.io.File d : dirs) {
                if (!d.isDirectory()) continue;
                java.io.File[] fs = d.listFiles();
                if (!first) b.append(',');
                first = false;
                b.append("{\"name\":").append(Api.jstr(d.getName())).append(",\"files\":[");
                boolean f1 = true;
                if (fs != null) {
                    java.util.Arrays.sort(fs);
                    for (java.io.File f : fs) {
                        if (!f.isFile()) continue;
                        if (!f1) b.append(',');
                        f1 = false;
                        b.append("{\"name\":").append(Api.jstr(f.getName()))
                         .append(",\"size\":").append(f.length()).append('}');
                        total++;
                    }
                }
                b.append("]}");
            }
        }
        b.append("],\"count\":").append(total).append('}');
        return b.toString();
    }

    /** project/ 안 파일 하나의 내용(미리보기). */
    private String projectFileJson(String rel) {
        if (rel == null || rel.trim().length() == 0) return "{\"ok\":false,\"error\":\"path 필요\"}";
        if (rel.indexOf("..") >= 0) return "{\"ok\":false,\"error\":\"잘못된 경로\"}";
        java.io.File f = new java.io.File(store.projectDir(), rel);
        if (!f.isFile()) return "{\"ok\":false,\"error\":\"파일 없음\"}";
        String text = Collab.readFileText(f);
        if (text.length() > 200000) text = text.substring(0, 200000);
        return "{\"ok\":true,\"path\":" + Api.jstr(rel) + ",\"size\":" + f.length()
            + ",\"content\":" + Api.jstr(text) + "}";
    }

    private String promptsApi(String method, Map<String, String> kv) {
        Map<String, String> m = Prompts.load(store);
        if (!"GET".equals(method)) {
            if (kv.containsKey("global")) m.put("global", kv.get("global"));
            String aid = kv.get("agent_id");
            if (aid != null && aid.length() > 0) {
                String text = kv.get("text");
                if (text == null || text.trim().length() == 0) m.remove("agent:" + aid);
                else m.put("agent:" + aid, text);
            }
            Prompts.save(store, m);
        }
        StringBuilder b = new StringBuilder("{\"ok\":true,\"global\":");
        b.append(Api.jstr(m.get("global") == null ? "" : m.get("global"))).append(",\"agents\":{");
        boolean first = true;
        for (Map.Entry<String, String> e : m.entrySet()) {
            if (!e.getKey().startsWith("agent:")) continue;
            if (!first) b.append(',');
            first = false;
            b.append(Api.jstr(e.getKey().substring(6))).append(':').append(Api.jstr(e.getValue()));
        }
        return b.append("},\"base\":").append(Api.jstr(Prompts.BASE_RULES)).append('}').toString();
    }

    /** assets/protocol/snapshot.jsonl — 파이썬 백엔드가 만든 프로토콜 메시지(한 줄에 하나). */
    /** 스냅샷의 externalAssetsLoaded 를 지금 저장된 목록으로 바꾼다. */
    private String rewriteAssets(String line) {
        if (line.indexOf("\"externalAssetsLoaded\"") >= 0) return ExternalAssets.loadedMessage(store);
        // 가져온 layout.json 이 있으면 오피스 레이아웃을 그것으로 바꾼다
        if (line.indexOf("\"layoutLoaded\"") >= 0) {
            String lay = ExternalAssets.importedLayout(store);
            if (lay != null) {
                return "{\"type\":\"layoutLoaded\",\"layout\":" + lay + ",\"changed\":\"import\"}";
            }
        }
        return line;
    }

    /** 앱이 웹소켓으로 보내는 요청 처리(에셋 제거·다시 읽기). */
    private String onWsText(String msg) {
        Map<String, Object> m = MiniJson.parseObject(msg);
        if (m == null) return null;
        String type = String.valueOf(m.get("type"));
        if ("removeExternalAsset".equals(type)) {
            String id = String.valueOf(m.get("id"));
            boolean ok = ExternalAssets.remove(store, id);
            System.out.println("[에셋] 제거 " + id + " → " + ok);
            return ExternalAssets.loadedMessage(store);
        }
        if ("reloadExternalAssets".equals(type)) {
            return ExternalAssets.loadedMessage(store);
        }
        // 사이드바 설정·레이아웃·좌석·프로필 변경은 파일에 저장해 재시작 후에도 남긴다
        if (UiSettings.handles(type)) {
            boolean ok = UiSettings.apply(store, m);
            System.out.println("[설정] 저장 " + type + " → " + ok);
        }
        return null;
    }

    /** 앱이 켜질 때 남아 있던 업무를 이어서 실행한다(재연결·재시작 복원). */
    public void resumeTasks() {
        try { Collab.resume(store); } catch (Exception e) { /* 무시 */ }
    }

    private List<String> snapshotLines() {
        List<String> out = new ArrayList<String>();
        // + 카드는 terminalAvailability(available=true) 가 있어야 눌린다
        out.add("{\"type\":\"terminalAvailability\",\"available\":true}");
        byte[] raw = readAsset("protocol/snapshot.jsonl");
        if (raw != null) {
            try {
                String text = new String(raw, "UTF-8");
                boolean sawAssets = false;
                for (String line : text.split("\n")) {
                    if (line.trim().length() == 0) continue;
                    if (line.startsWith("{\"type\":\"existingAgents\"")) continue;
                    if (line.indexOf("\"externalAssetsLoaded\"") >= 0) sawAssets = true;
                    // 이름·레이아웃·에셋 목록을 지금 상태로 바꿔 보낸다
                    out.add(rewriteAssets(renameProfiles(line)));
                }
            } catch (Exception e) { /* 무시 */ }
        }
        out.add(storedAgentsLine());
        // 이름표: 컨텍스트 게이지·작업 폴더·브랜치
        try {
            StringBuilder facts = new StringBuilder();
            appendAgentFacts(facts, store.loadAgents());
            for (String f : facts.toString().split("\n")) {
                if (f.trim().length() > 0) out.add(f.trim());
            }
        } catch (Exception e) { /* 무시 */ }
        out.add(ExternalAssets.loadedMessage(store));
        // 저장해 둔 설정·카드 순서·영역 매핑을 복원한다
        String sl = UiSettings.loadedMessage(store);
        if (sl != null) out.add(sl);
        out.addAll(UiSettings.extraLoaded(store));
        return restoreSaved(out);
    }

    /** 저장해 둔 레이아웃·캐릭터 프로필·좌석이 있으면 기본값 줄을 교체한다. */
    private List<String> restoreSaved(List<String> lines) {
        String lay = UiSettings.savedFile(store, "ui_layout.json");
        String prof = UiSettings.savedFile(store, "ui_profiles.json");
        String seats = UiSettings.savedFile(store, "ui_seats.json");
        List<String> res = new ArrayList<String>();
        for (int i = 0; i < lines.size(); i++) {
            String l = lines.get(i);
            if (lay != null && l.startsWith("{\"type\":\"layoutLoaded\"")) {
                l = "{\"type\":\"layoutLoaded\",\"layout\":" + lay + "}";
            } else if (prof != null && l.startsWith("{\"type\":\"characterProfilesLoaded\"")) {
                Map<String, Object> pm = MiniJson.parseObject(prof);
                Map<String, Object> cur = MiniJson.parseObject(l);
                if (pm != null && pm.get("profiles") != null && cur != null) {
                    cur.put("profiles", pm.get("profiles"));
                    if (pm.get("items") != null) cur.put("items", pm.get("items"));
                    l = MiniJson.write(cur);
                }
            }
            res.add(l);
        }
        return res;
    }

    /**
     * 원본 프로필의 "name":"Byte" 같은 값을 직원 이름으로 바꾼다.
     * 프로필은 팔레트 번호 순서(0~5)로 놓여 있으므로, 같은 팔레트를 쓰는 직원의 이름을 넣는다.
     */
    private String renameProfiles(String line) {
        List<String[]> agents = store.loadAgents();
        String[] byPalette = new String[6];
        for (int i = 0; i < agents.size(); i++) {
            int pal = 0;
            try { pal = Integer.parseInt(agents.get(i)[2]); } catch (Exception e) { pal = i; }
            if (pal >= 0 && pal < 6 && byPalette[pal] == null) byPalette[pal] = agents.get(i)[0];
        }
        StringBuilder out = new StringBuilder();
        int idx = 0, pos = 0;
        while (true) {
            int k = line.indexOf("\"name\":\"", pos);
            if (k < 0) { out.append(line.substring(pos)); break; }
            int vs = k + 8;
            int ve = line.indexOf('"', vs);
            if (ve < 0) { out.append(line.substring(pos)); break; }
            String nm = idx < 6 && byPalette[idx] != null ? byPalette[idx]
                      : (idx < agents.size() ? agents.get(idx)[0] : line.substring(vs, ve));
            out.append(line, pos, vs).append(nm.replace("\\", "\\\\").replace("\"", "\\\""));
            pos = ve;
            idx++;
        }
        return out.toString();
    }


    /** 직원별 작업 폴더 이름(이름표·영역 드롭다운에 쓰인다). */
    private String directoryNames(List<String[]> agents) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < agents.size(); i++) {
            if (i > 0) sb.append(',');
            String dir = store.projectDirOf(i + 1);
            sb.append('"').append(i + 1).append("\":").append(Api.jstr(dir));
        }
        return sb.toString();
    }

    /**
     * 이름표에 컨텍스트 사용량 게이지·폴더·브랜치를 띄우는 메시지들.
     * 원본 프로토콜: agentContextUsage{id,contextTokens,maxContextTokens}, agentWorktreeChanged{id,worktree{name,branch}}.
     */
    private void appendAgentFacts(StringBuilder out, List<String[]> agents) {
        int max = 8192;
        // 설정 파일을 매번 다시 읽지 않는다(스냅샷마다 파일 IO 가 쌓여 화면이 멈추던 원인)
        Map<String, String> settings;
        try { settings = store.loadSettings(); } catch (Exception e) { settings = null; }
        String cfgMax = settings == null ? null : settings.get("max_context_tokens");
        try { if (cfgMax != null) max = Integer.parseInt(cfgMax.trim()); } catch (Exception ignored) {}
        if (max <= 0) max = 8192;
        for (int i = 0; i < agents.size(); i++) {
            int id = i + 1;
            int used;
            try { used = Math.min(store.contextTokensOf(id), max); } catch (Exception e) { used = 0; }
            out.append("{\"type\":\"agentContextUsage\",\"id\":").append(id)
               .append(",\"contextTokens\":").append(used)
               .append(",\"maxContextTokens\":").append(max).append("}\n");
            String dir = "project", branch = "main";
            try {
                String d = settings == null ? null : settings.get("agent_dir_" + id);
                String b = settings == null ? null : settings.get("agent_branch_" + id);
                if (d != null && !d.trim().isEmpty()) dir = d.trim();
                if (b != null && !b.trim().isEmpty()) branch = b.trim();
            } catch (Exception ignored) {}
            out.append("{\"type\":\"agentWorktreeChanged\",\"id\":").append(id)
               .append(",\"worktree\":{\"name\":").append(Api.jstr(dir))
               .append(",\"branch\":").append(Api.jstr(branch)).append("}}\n");
        }
    }

    /** 저장된 직원 명단을 원본 프로토콜 모양(existingAgents)으로 만든다. */
    private String storedAgentsLine() {
        List<String[]> agents = store.loadAgents();
        // 사용자가 옮긴 자리·팔레트·repeat 를 그대로 복원한다(saveAgentSeats 로 저장된 값)
        Map<String, Object> seats = null;
        String savedSeats = UiSettings.savedFile(store, "ui_seats.json");
        if (savedSeats != null) seats = MiniJson.parseObject(savedSeats);
        StringBuilder ids = new StringBuilder();
        StringBuilder meta = new StringBuilder();
        StringBuilder ext = new StringBuilder();
        StringBuilder nick = new StringBuilder();
        for (int i = 0; i < agents.size(); i++) {
            String[] a = agents.get(i);
            if (i > 0) { ids.append(','); meta.append(','); ext.append(','); nick.append(','); }
            ext.append('"').append(i + 1).append("\":false");
            nick.append('"').append(i + 1).append("\":").append(Api.jstr(a[0]));
            ids.append(i + 1);
            String pal = a[2];
            String rep = "0";
            String seatJson = null;
            if (seats != null) {
                Map<String, Object> sm = MiniJson.obj(seats.get(String.valueOf(i + 1)));
                if (sm != null) {
                    Object sid = sm.get("seatId");
                    if (sid != null && String.valueOf(sid).length() > 0 && !"null".equals(String.valueOf(sid))) {
                        seatJson = MiniJson.write(sid);
                    }
                    Object pv = sm.get("palette");
                    if (pv != null) pal = String.valueOf(pv instanceof Double ? (int) ((Double) pv).doubleValue() : pv);
                    Object rv = sm.get("repeat");
                    if (rv != null) rep = String.valueOf(rv instanceof Double ? (int) ((Double) rv).doubleValue() : rv);
                }
            }
            meta.append('"').append(i + 1).append("\":{\"palette\":").append(pal)
                .append(",\"repeat\":").append(rep);
            if (seatJson != null) meta.append(",\"seatId\":").append(seatJson);
            meta.append("}");
        }
        return "{\"type\":\"existingAgents\",\"agents\":[" + ids + "],\"agentMeta\":{" + meta +
               "},\"directoryNames\":{" + directoryNames(agents) + "},\"externalAgents\":{" + ext + "},\"nicknames\":{" + nick + "}}";
    }

    /** index.html 의 <head> 바로 뒤에 토큰을 심는다. 스크립트보다 먼저 실행되므로 확실하다. */
    private byte[] injectToken(byte[] html) {
        try {
            String text = new String(html, "UTF-8");
            String tag = "<script>history.replaceState(null,'','/index.html?token=" + token() + "')</script>";
            int at = text.indexOf("<head>");
            text = at >= 0 ? text.substring(0, at + 6) + tag + text.substring(at + 6)
                           : tag + text;
            return text.getBytes("UTF-8");
        } catch (Exception e) { return html; }
    }

    private byte[] readAsset(String rel) {
        if (webRoot != null) {
            try {
                java.io.File f = new java.io.File(webRoot, rel);
                if (!f.isFile()) return null;
                byte[] b = new byte[(int) f.length()];
                java.io.FileInputStream in2 = new java.io.FileInputStream(f);
                int off = 0;
                while (off < b.length) {
                    int r = in2.read(b, off, b.length - off);
                    if (r < 0) break;
                    off += r;
                }
                in2.close();
                return b;
            } catch (Exception e) { return null; }
        }
        AssetManager am = ctx.getAssets();
        InputStream is = null;
        try {
            is = am.open(rel);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
            return bos.toByteArray();
        } catch (Exception e) {
            return null;
        } finally {
            try { if (is != null) is.close(); } catch (Exception e) {}
        }
    }

    private static String reason(int code) {
        switch (code) {
            case 200: return "OK";
            case 302: return "Found";
            case 400: return "Bad Request";
            case 401: return "Unauthorized";
            case 404: return "Not Found";
            case 409: return "Conflict";
            case 413: return "Payload Too Large";
            case 500: return "Internal Server Error";
            default: return "OK";
        }
    }

    private void send(Socket s, int code, String type, byte[] body, String extra) throws IOException {
        StringBuilder h = new StringBuilder();
        h.append("HTTP/1.1 ").append(code).append(" ").append(reason(code)).append("\r\n");
        h.append("Content-Type: ").append(type).append("\r\n");
        h.append("Content-Length: ").append(body.length).append("\r\n");
        h.append("Cache-Control: no-store\r\n");
        h.append("Connection: close\r\n");
        if (extra != null) h.append(extra);
        h.append("\r\n");
        java.io.OutputStream os = s.getOutputStream();
        os.write(h.toString().getBytes("UTF-8"));
        os.write(body);
        os.flush();
    }

    private void send(Socket s, int code, String type, byte[] body) throws IOException {
        OutputStream out = s.getOutputStream();
        String head = "HTTP/1.1 " + code + (code == 200 ? " OK" : " Not Found") + "\r\n"
                + "Content-Type: " + type + "\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n\r\n";
        out.write(head.getBytes("UTF-8"));
        out.write(body);
        out.flush();
        try { s.close(); } catch (Exception e) {}
    }

    private String mime(String rel) {
        String r = rel.toLowerCase();
        if (r.endsWith(".html")) return "text/html; charset=utf-8";
        if (r.endsWith(".js") || r.endsWith(".mjs")) return "application/javascript; charset=utf-8";
        if (r.endsWith(".css")) return "text/css; charset=utf-8";
        if (r.endsWith(".json")) return "application/json; charset=utf-8";
        if (r.endsWith(".png")) return "image/png";
        if (r.endsWith(".jpg") || r.endsWith(".jpeg")) return "image/jpeg";
        if (r.endsWith(".svg")) return "image/svg+xml";
        if (r.endsWith(".woff2")) return "font/woff2";
        if (r.endsWith(".woff")) return "font/woff";
        if (r.endsWith(".jsonl")) return "text/plain; charset=utf-8";
        return "application/octet-stream";
    }
}
