package com.pixeloffice.agent;

import android.content.Context;
import android.content.res.AssetManager;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URL;
import java.net.URLDecoder;
import java.util.HashMap;
import java.util.Map;

/**
 * LocalServer — APK 안에서만 쓰는 아주 작은 HTTP 서버.
 *
 * 왜 필요한가:
 *   file:// 페이지에서는  (1) Web Worker, (2) fetch(wasm/모델), (3) 큰 모델 다운로드 가
 *   모두 막히거나 불안정하다. assets 를 http://127.0.0.1:<port> 로 서빙하면
 *   앱이 스스로 로컬 모델을 띄울 수 있다(외부 서버 불필요).
 *
 * 제공 경로:
 *   /                     -> assets/index.html
 *   /vendor/...           -> assets/vendor/...
 *   /model.gguf           -> 내려받은 GGUF (앱 전용 저장소)
 *   /api/model/fetch      -> POST, 모델 다운로드 시작
 *   /api/model/status     -> GET,  {"state":"idle|downloading|ready|error","progress":0..1,...}
 */
public class LocalServer {

    public static final String MODEL_FILE = "model.gguf";

    private final Context ctx;
    private final AssetManager assets;
    private ServerSocket server;
    private int port = 0;

    /* 다운로드 상태 (여러 스레드에서 읽는다) */
    private volatile String state = "idle";
    private volatile String message = "";
    private volatile long done = 0, total = 0;
    private volatile String currentName = "";

    public LocalServer(Context ctx) {
        this.ctx = ctx;
        this.assets = ctx.getAssets();
    }

    public int start() throws IOException {
        /* 고정 포트: 매번 포트가 바뀌면 http://127.0.0.1:PORT 오리진이 달라져
           localStorage(설정/대화)가 사라진 것처럼 보인다. */
        ServerSocket ss = null;
        int[] want = {8734, 8735, 8736, 8737};
        for (int p : want) {
            try { ss = new ServerSocket(p, 16, InetAddress.getByName("127.0.0.1")); break; }
            catch (Exception ignored) { }
        }
        if (ss == null) ss = new ServerSocket(0, 16, InetAddress.getByName("127.0.0.1"));
        server = ss;
        port = server.getLocalPort();
        Thread t = new Thread(new Runnable() {
            @Override public void run() { loop(); }
        }, "pao-http");
        t.setDaemon(true);
        t.start();
        return port;
    }

    public void stop() {
        try { if (server != null) server.close(); } catch (Exception ignored) {}
        server = null;
    }

    private void loop() {
        while (server != null && !server.isClosed()) {
            Socket s = null;
            try {
                s = server.accept();
                handle(s);
            } catch (Exception e) {
                /* 한 요청 실패가 서버를 죽이지 않게 */
            } finally {
                try { if (s != null) s.close(); } catch (Exception ignored) {}
            }
        }
    }

    private void handle(Socket socket) throws IOException {
        socket.setSoTimeout(30000);
        BufferedReader in = new BufferedReader(new InputStreamReader(socket.getInputStream(), "UTF-8"));
        String request = in.readLine();
        if (request == null) return;
        String method = "GET";
        String path = "/";
        String[] parts = request.split(" ");
        if (parts.length >= 2) { method = parts[0]; path = parts[1]; }
        while (true) {
            String h = in.readLine();
            if (h == null || h.isEmpty()) break;
        }

        OutputStream out = socket.getOutputStream();
        String route = path;
        int q = route.indexOf('?');
        String query = "";
        if (q >= 0) { query = route.substring(q + 1); route = route.substring(0, q); }

        if (route.equals("/") || route.equals("/index.html")) {
            sendAsset(out, "index.html", "text/html; charset=utf-8");
        } else if (route.startsWith("/vendor/")) {
            sendAsset(out, route.substring(1), contentType(route));
        } else if (route.equals("/api/model/status")) {
            sendJson(out, statusJson());
        } else if (route.equals("/api/model/reset")) {
            try {
                File f = modelFile();
                if (f.exists()) f.delete();
                File part = new File(modelDir(), MODEL_FILE + ".part");
                if (part.exists()) part.delete();
                state = "idle"; done = 0; total = 0; message = "";
                sendText(out, 200, "{\"ok\":true}");
            } catch (Exception e) {
                sendText(out, 200, "{\"ok\":false,\"error\":\"" + esc(String.valueOf(e.getMessage())) + "\"}");
            }
        } else if (route.equals("/api/model/fetch")) {
            Map<String, String> p = parseQuery(query);
            String name = p.containsKey("name") ? p.get("name") : "model";
            String url = p.containsKey("url") ? p.get("url") : "";
            if (url.isEmpty()) { sendJson(out, "{\"ok\":false,\"message\":\"url 없음\"}"); return; }
            startDownload(name, url);
            sendJson(out, "{\"ok\":true}");
        } else if (route.equals("/model.gguf")) {
            File f = modelFile();
            if (!f.exists()) { sendText(out, 404, "model not ready"); return; }
            sendFile(out, f);
        } else {
            sendText(out, 404, "not found");
        }
    }

    /* ------------------------------------------------------------ 모델 ---- */
    private File modelDir() {
        /* 모델도 data/ 안에 (업데이트해도 유지) */
        File d = new File(new File(ctx.getFilesDir(), "data"), "models");
        File old = new File(ctx.getFilesDir(), "models");
        if (!d.exists() && old.exists()) { try { old.renameTo(d); } catch (Exception ignored) {} }
        if (!d.exists()) d.mkdirs();
        return d;
    }

    public File modelFile() { return new File(modelDir(), MODEL_FILE); }

    private File modelIdFile() { return new File(modelDir(), "model.id"); }

    private String savedModelId() {
        try {
            File f = modelIdFile();
            if (!f.exists()) return "";
            byte[] b = new byte[(int) f.length()];
            FileInputStream in = new FileInputStream(f);
            in.read(b); in.close();
            return new String(b, "UTF-8").trim();
        } catch (Exception e) { return ""; }
    }

    private void writeModelId(String id) {
        try {
            FileOutputStream out = new FileOutputStream(modelIdFile());
            out.write(String.valueOf(id).getBytes("UTF-8"));
            out.close();
        } catch (Exception ignored) { }
    }

    private String statusJson() {
        File f = modelFile();
        boolean ready = f.exists() && f.length() > 1024 * 1024;
        String st = ready ? "ready" : state;
        return "{\"state\":\"" + st + "\",\"progress\":" + (ready ? 1.0 : progress())
                + ",\"done\":" + (ready ? f.length() : done) + ",\"total\":" + total
                + ",\"name\":\"" + currentName + "\",\"size\":" + (f.exists() ? f.length() : 0)
                + ",\"message\":\"" + esc(message) + "\"}";
    }

    private double progress() {
        if (total <= 0) return 0;
        double p = (double) done / (double) total;
        return p > 1 ? 1 : p;
    }

    private synchronized void startDownload(final String name, final String url) {
        if ("downloading".equals(state)) return;
        /* 모델을 바꿨으면 기존 파일을 버리고 새로 받는다 */
        if (modelFile().exists() && modelFile().length() > 1024 * 1024) {
            String saved = savedModelId();
            if (saved.isEmpty() || saved.equals(String.valueOf(name))) {
                if (saved.isEmpty()) writeModelId(String.valueOf(name));
                state = "ready";
                return;
            }
            try { modelFile().delete(); } catch (Exception ignored) { }
        }
        state = "downloading";
        message = "";
        done = 0; total = 0;
        currentName = name;
        Thread t = new Thread(new Runnable() {
            @Override public void run() { download(name, url); }
        }, "pao-model");
        t.setDaemon(true);
        t.start();
    }

    private void download(String name, String url) {
        File tmp = new File(modelDir(), MODEL_FILE + ".part");
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setInstanceFollowRedirects(true);
            conn.setConnectTimeout(20000);
            conn.setReadTimeout(60000);
            conn.setRequestProperty("User-Agent", "pixel-agent-office-android");
            int code = conn.getResponseCode();
            if (code >= 400) throw new IOException("HTTP " + code);
            total = conn.getContentLength();
            InputStream is = new BufferedInputStream(conn.getInputStream(), 1 << 16);
            FileOutputStream fos = new FileOutputStream(tmp);
            byte[] buf = new byte[1 << 16];
            long last = 0;
            int n;
            while ((n = is.read(buf)) > 0) {
                fos.write(buf, 0, n);
                done += n;
                long now = System.currentTimeMillis();
                if (now - last > 400) { last = now; }   /* 상태는 volatile 로 바로 보임 */
            }
            fos.flush();
            fos.close();
            is.close();
            /* 잘린 파일을 ready 로 올리면 모델 로드/생성이 (ABORT) 로 죽는다 */
            if (total > 0 && done != total) {
                throw new IOException("다운로드가 중간에 끊겼습니다 (" + done + "/" + total + " bytes)");
            }
            if (tmp.length() < 1024 * 1024) throw new IOException("모델 파일이 너무 작습니다: " + tmp.length());
            File dst = modelFile();
            if (dst.exists()) dst.delete();
            if (!tmp.renameTo(dst)) throw new IOException("파일 저장 실패");
            writeModelId(name);
            state = "ready";
        } catch (Exception e) {
            state = "error";
            message = String.valueOf(e.getMessage());
            try { if (tmp.exists()) tmp.delete(); } catch (Exception ignored) {}
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /* ------------------------------------------------------------ 응답 ---- */
    private void sendAsset(OutputStream out, String assetPath, String type) throws IOException {
        InputStream is;
        try {
            is = assets.open(assetPath);
        } catch (IOException e) {
            sendText(out, 404, "asset not found: " + assetPath);
            return;
        }
        byte[] data = readAll(is);
        writeHeaders(out, 200, type, data.length);
        out.write(data);
        out.flush();
    }

    private void sendFile(OutputStream out, File f) throws IOException {
        writeHeaders(out, 200, "application/octet-stream", (int) Math.min(f.length(), Integer.MAX_VALUE));
        FileInputStream fis = new FileInputStream(f);
        byte[] buf = new byte[1 << 16];
        int n;
        while ((n = fis.read(buf)) > 0) out.write(buf, 0, n);
        fis.close();
        out.flush();
    }

    private void sendJson(OutputStream out, String json) throws IOException {
        byte[] b = json.getBytes("UTF-8");
        writeHeaders(out, 200, "application/json; charset=utf-8", b.length);
        out.write(b);
        out.flush();
    }

    private void sendText(OutputStream out, int code, String text) throws IOException {
        byte[] b = text.getBytes("UTF-8");
        writeHeaders(out, code, "text/plain; charset=utf-8", b.length);
        out.write(b);
        out.flush();
    }

    private void writeHeaders(OutputStream out, int code, String type, int len) throws IOException {
        StringBuilder sb = new StringBuilder();
        sb.append("HTTP/1.1 ").append(code).append(" OK\r\n");
        sb.append("Content-Type: ").append(type).append("\r\n");
        sb.append("Content-Length: ").append(len).append("\r\n");
        sb.append("Cache-Control: no-store\r\n");
        sb.append("Access-Control-Allow-Origin: *\r\n");
        sb.append("Connection: close\r\n\r\n");
        out.write(sb.toString().getBytes("UTF-8"));
    }

    private static byte[] readAll(InputStream is) throws IOException {
        java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[1 << 16];
        int n;
        while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
        return bos.toByteArray();
    }

    private static String contentType(String path) {
        String p = path.toLowerCase();
        if (p.endsWith(".html")) return "text/html; charset=utf-8";
        if (p.endsWith(".js")) return "application/javascript; charset=utf-8";
        if (p.endsWith(".wasm")) return "application/wasm";
        if (p.endsWith(".css")) return "text/css; charset=utf-8";
        if (p.endsWith(".json")) return "application/json; charset=utf-8";
        if (p.endsWith(".png")) return "image/png";
        return "application/octet-stream";
    }

    private static Map<String, String> parseQuery(String q) {
        Map<String, String> map = new HashMap<String, String>();
        if (q == null || q.isEmpty()) return map;
        for (String pair : q.split("&")) {
            int i = pair.indexOf('=');
            try {
                if (i > 0) map.put(URLDecoder.decode(pair.substring(0, i), "UTF-8"),
                                   URLDecoder.decode(pair.substring(i + 1), "UTF-8"));
            } catch (Exception ignored) {}
        }
        return map;
    }

    private static String esc(String s) {
        if (s == null) return "";
        return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", " ");
    }
}
