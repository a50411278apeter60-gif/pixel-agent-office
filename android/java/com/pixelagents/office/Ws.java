package com.pixelagents.office;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;

/**
 * Ws — 안드로이드 APK 안에서 도는 최소 WebSocket 서버(RFC 6455).
 *
 * 원본 webview(React)는 ws://.../ws 로 붙어 오피스 상태를 받는다.
 * 여기서는 파이썬 백엔드가 만든 스냅샷(assets/protocol/snapshot.jsonl)을
 * 그대로 흘려보내 앱만으로도 오피스가 채워지게 한다.
 */
public final class Ws {

    private static final String GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";

    private Ws() {}

    /** Sec-WebSocket-Accept = base64(sha1(key + GUID)) */
    public static String acceptKey(String key) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            byte[] d = md.digest((key.trim() + GUID).getBytes("UTF-8"));
            return base64(d);
        } catch (Exception e) {
            return "";
        }
    }

    /** 서버→클라 텍스트 프레임(마스크 없음). */
    public static byte[] textFrame(String payload) {
        byte[] p = payload.getBytes(utf8());
        return frame(0x1, p);
    }

    public static byte[] pongFrame(byte[] payload) {
        return frame(0xA, payload == null ? new byte[0] : payload);
    }

    public static byte[] closeFrame() {
        return frame(0x8, new byte[0]);
    }

    public static byte[] frame(int opcode, byte[] p) {
        ByteArrayOutputStream out = new ByteArrayOutputStream(p.length + 10);
        out.write(0x80 | (opcode & 0x0F));
        int n = p.length;
        if (n < 126) {
            out.write(n);
        } else if (n < 65536) {
            out.write(126);
            out.write((n >> 8) & 0xFF);
            out.write(n & 0xFF);
        } else {
            out.write(127);
            long L = n;
            for (int i = 7; i >= 0; i--) out.write((int) ((L >> (8 * i)) & 0xFF));
        }
        out.write(p, 0, n);
        return out.toByteArray();
    }

    /** HTTP 헤더를 \r\n\r\n 까지 읽는다(바디를 미리 삼키지 않도록 1바이트씩). */
    public static String readHead(InputStream in) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        int prev3 = -1, prev2 = -1, prev1 = -1, c;
        while ((c = in.read()) != -1) {
            bos.write(c);
            if (prev3 == '\r' && prev2 == '\n' && prev1 == '\r' && c == '\n') break;
            prev3 = prev2; prev2 = prev1; prev1 = c;
            if (bos.size() > 65536) break;
        }
        return new String(bos.toByteArray(), "UTF-8");
    }

    public static String header(String head, String name) {
        for (String line : head.split("\r\n")) {
            int i = line.indexOf(':');
            if (i > 0 && line.substring(0, i).trim().equalsIgnoreCase(name)) {
                return line.substring(i + 1).trim();
            }
        }
        return null;
    }

    /** 클라 프레임 하나 읽기 → {opcode, payload} (마스크 해제 포함). */
    public static Object[] readFrame(InputStream in) throws IOException {
        int b0 = in.read();
        int b1 = in.read();
        if (b0 < 0 || b1 < 0) return null;
        int opcode = b0 & 0x0F;
        boolean masked = (b1 & 0x80) != 0;
        long len = b1 & 0x7F;
        if (len == 126) {
            len = ((in.read() & 0xFF) << 8) | (in.read() & 0xFF);
        } else if (len == 127) {
            len = 0;
            for (int i = 0; i < 8; i++) len = (len << 8) | (in.read() & 0xFF);
        }
        byte[] mask = new byte[4];
        if (masked) {
            for (int i = 0; i < 4; i++) mask[i] = (byte) in.read();
        }
        byte[] p = new byte[(int) len];
        int off = 0;
        while (off < len) {
            int r = in.read(p, off, (int) len - off);
            if (r < 0) break;
            off += r;
        }
        if (masked) for (int i = 0; i < p.length; i++) p[i] ^= mask[i % 4];
        return new Object[] { opcode, p };
    }

    /**
     * 핸드셰이크 + 스냅샷 전송 + 연결 유지. LocalServer 가 /ws 에서 호출하고,
     * JVM 테스트에서도 그대로 검증한다.
     */
    /** 클라이언트 글을 받아 돌려줄 메시지(없으면 null)를 만드는 처리기. */
    public interface TextHandler {
        String onText(String message);
    }

    public static void serve(InputStream in, OutputStream out, String head,
                             java.util.List<String> lines) throws IOException {
        serve(in, out, head, lines, null);
    }

    public static void serve(InputStream in, OutputStream out, String head,
                             java.util.List<String> lines, TextHandler handler) throws IOException {
        String key = header(head, "Sec-WebSocket-Key");
        if (key == null) key = "";
        String resp = "HTTP/1.1 101 Switching Protocols\r\n"
                + "Upgrade: websocket\r\n"
                + "Connection: Upgrade\r\n"
                + "Sec-WebSocket-Accept: " + acceptKey(key) + "\r\n\r\n";
        out.write(resp.getBytes("UTF-8"));
        out.flush();
        for (String line : lines) {
            if (line == null || line.isEmpty()) continue;
            synchronized (out) { out.write(textFrame(line)); out.flush(); }
            try { Thread.sleep(2); } catch (InterruptedException ignored) {}
        }
        // 스냅샷이 끝나면 방송을 받을 수 있게 등록한다(직원 상태 실시간 반영)
        Hub.add(out);
        try {
            while (true) {
                Object[] fr;
                try { fr = readFrame(in); } catch (IOException e) { return; }
                if (fr == null) return;
                int op = (Integer) fr[0];
                byte[] payload = (byte[]) fr[1];
                if (op == 0x8) { synchronized (out) { out.write(closeFrame()); out.flush(); } return; }
                if (op == 0x9) { synchronized (out) { out.write(pongFrame(payload)); out.flush(); } continue; }
                if (op == 0x1 && handler != null) {
                    // 앱이 보낸 요청(에셋 제거·설정 저장 등)을 실제로 처리하고 결과를 되돌려 준다
                    String msg = new String(payload, "UTF-8");
                    String reply = null;
                    try { reply = handler.onText(msg); } catch (Exception e) { reply = null; }
                    if (reply != null) { synchronized (out) { out.write(textFrame(reply)); out.flush(); } }
                }
            }
        } finally {
            Hub.remove(out);
        }
    }

    /** 표준 base64 (안드로이드 의존 없이 JVM 에서도 검증 가능). */
    public static String base64(byte[] src) {
        final String A = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        StringBuilder sb = new StringBuilder();
        int i = 0;
        while (i + 2 < src.length) {
            int n = ((src[i] & 0xFF) << 16) | ((src[i + 1] & 0xFF) << 8) | (src[i + 2] & 0xFF);
            sb.append(A.charAt((n >> 18) & 63)).append(A.charAt((n >> 12) & 63))
              .append(A.charAt((n >> 6) & 63)).append(A.charAt(n & 63));
            i += 3;
        }
        if (src.length - i == 1) {
            int n = (src[i] & 0xFF) << 16;
            sb.append(A.charAt((n >> 18) & 63)).append(A.charAt((n >> 12) & 63)).append("==");
        } else if (src.length - i == 2) {
            int n = ((src[i] & 0xFF) << 16) | ((src[i + 1] & 0xFF) << 8);
            sb.append(A.charAt((n >> 18) & 63)).append(A.charAt((n >> 12) & 63))
              .append(A.charAt((n >> 6) & 63)).append('=');
        }
        return sb.toString();
    }

    private static java.nio.charset.Charset utf8() {
        return java.nio.charset.Charset.forName("UTF-8");
    }
}
