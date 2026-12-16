package com.pixeloffice.agent;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;

import java.io.File;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * TermuxBridge — 안드로이드에서도 셸/파이썬/pip 을 실제로 실행한다.
 *
 * 원리:
 *   Termux 의 RUN_COMMAND 서비스(com.termux/com.termux.app.RunCommandService)에
 *   인텐트를 보내고, 결과는 PendingIntent 브로드캐스트로 받는다.
 *
 * 준비물(사용자):
 *   1) Termux 설치 (F-Droid 또는 Play 스토어)
 *   2) Termux 에서  echo "allow-external-apps=true" >> ~/.termux/termux.properties
 *   3) (선택) pkg install python git  → run_python / pip / git 도구 사용
 *
 * 준비가 안 되어 있으면 JS 쪽에 이유를 돌려주고, 앱은 계속 동작한다.
 */
public class TermuxBridge {

    public static final String TERMUX_PKG = "com.termux";
    private static final String SERVICE = "com.termux.app.RunCommandService";
    private static final String ACTION_RESULT = "com.pixeloffice.agent.TERMUX_RESULT";

    private final Context ctx;
    private final Map<String, Map<String, Object>> results = new HashMap<>();
    private BroadcastReceiver receiver;

    public TermuxBridge(Context ctx) {
        this.ctx = ctx;
        registerReceiver();
    }

    private void registerReceiver() {
        if (receiver != null) return;
        receiver = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent intent) {
                String id = intent.getStringExtra("pao_id");
                if (id == null) return;
                Bundle b = intent.getBundleExtra("result");
                Map<String, Object> out = new HashMap<>();
                out.put("done", true);
                if (b != null) {
                    out.put("stdout", b.getString("stdout", ""));
                    out.put("stderr", b.getString("stderr", ""));
                    out.put("exitCode", b.getInt("exitCode", -1));
                    out.put("errmsg", b.getString("errmsg", ""));
                } else {
                    out.put("stdout", "");
                    out.put("stderr", "결과를 받지 못했습니다 (Termux 버전 확인)");
                    out.put("exitCode", -1);
                }
                synchronized (results) { results.put(id, out); }
            }
        };
        IntentFilter f = new IntentFilter(ACTION_RESULT);
        if (Build.VERSION.SDK_INT >= 33) {
            ctx.registerReceiver(receiver, f, Context.RECEIVER_EXPORTED);
        } else {
            ctx.registerReceiver(receiver, f);
        }
    }

    /** Termux 가 설치되어 있는지 */
    public boolean available() {
        try {
            ctx.getPackageManager().getPackageInfo(TERMUX_PKG, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    /** Termux 앱 열기 (설치/설정 안내용) */
    public boolean openTermux() {
        try {
            Intent i = ctx.getPackageManager().getLaunchIntentForPackage(TERMUX_PKG);
            if (i == null) {
                i = new Intent(Intent.ACTION_VIEW, Uri.parse("https://f-droid.org/packages/com.termux/"));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(i);
                return true;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(i);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** 명령 실행 시작. 결과는 poll(id) 로 가져간다. */
    public String run(String cmd, String workdir, int timeoutSec) {
        if (!available()) return "NO_TERMUX";
        final String id = UUID.randomUUID().toString().substring(0, 8);
        try {
            Intent intent = new Intent();
            intent.setClassName(TERMUX_PKG, SERVICE);
            intent.putExtra("com.termux.RUN_COMMAND_PATH",
                    "/data/data/com.termux/files/usr/bin/bash");
            intent.putExtra("com.termux.RUN_COMMAND_ARGUMENTS",
                    new String[]{"-lc", cmd});
            intent.putExtra("com.termux.RUN_COMMAND_WORKDIR",
                    (workdir == null || workdir.isEmpty())
                            ? "/data/data/com.termux/files/home" : workdir);
            intent.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            intent.putExtra("com.termux.RUN_COMMAND_SESSION_ACTION", "0");
            intent.putExtra("com.termux.RUN_COMMAND_COMMAND_LABEL", "Pixel Agent Office");

            Intent result = new Intent(ACTION_RESULT);
            result.setPackage(ctx.getPackageName());
            result.putExtra("pao_id", id);
            android.app.PendingIntent pi = android.app.PendingIntent.getBroadcast(
                    ctx, id.hashCode(), result,
                    android.app.PendingIntent.FLAG_UPDATE_CURRENT
                            | (Build.VERSION.SDK_INT >= 23 ? android.app.PendingIntent.FLAG_IMMUTABLE : 0));
            intent.putExtra("com.termux.RUN_COMMAND_PENDING_INTENT", pi);

            ctx.startService(intent);
            synchronized (results) { results.remove(id); }
            return id;
        } catch (Exception e) {
            return "ERR:" + e.getClass().getSimpleName();
        }
    }

    /** 결과 조회. {"done":false} 또는 {"done":true,"stdout":...,"exitCode":...} */
    public String poll(String id) {
        Map<String, Object> r;
        synchronized (results) { r = results.get(id); }
        if (r == null) return "{\"done\":false}";
        return toJson(r);
    }

    public void forget(String id) {
        synchronized (results) { results.remove(id); }
    }

    /* ---------------------------------------------------- 앱 저장소 파일 ---- */
    /** 모든 데이터(설정/대화/모델)는 files/data 에 저장 → 업데이트해도 유지 */
    public File dataDir() {
        File d = new File(ctx.getFilesDir(), "data");
        if (!d.exists()) d.mkdirs();
        return d;
    }

    /**
     * 작업 폴더: 최상위(내부 저장소)의 project 폴더.
     *   /sdcard/project  → 권한 없으면  Android/data/<pkg>/files/project  → files/project
     */
    public File projectDir() {
        try {
            File ext = android.os.Environment.getExternalStorageDirectory();
            File top = new File(ext, "project");
            if (top.exists() || top.mkdirs()) {
                File probe = new File(top, ".pao_probe");
                if (probe.exists() || probe.createNewFile()) { probe.delete(); return top; }
            }
        } catch (Exception ignored) { }
        try {
            File ext2 = ctx.getExternalFilesDir(null);
            if (ext2 != null) {
                File p2 = new File(ext2, "project");
                if (p2.exists() || p2.mkdirs()) return p2;
            }
        } catch (Exception ignored) { }
        File p3 = new File(ctx.getFilesDir(), "project");
        p3.mkdirs();
        return p3;
    }

    /** 'All files access' 설정 화면 열기 (Android 11+) */
    public boolean requestAllFiles() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                Intent i = new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + ctx.getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(i);
                return true;
            }
            Intent i = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + ctx.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(i);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    public boolean hasAllFiles() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                return android.os.Environment.isExternalStorageManager();
            }
            return ctx.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Exception e) {
            return false;
        }
    }

    private File workDir() {
        return projectDir();
    }

    public String workspacePath() { return workDir().getAbsolutePath(); }

    public String dataPath() { return dataDir().getAbsolutePath(); }

    private File resolve(String path) {
        if (path == null || path.trim().isEmpty()) return workDir();
        File f = new File(path.trim());
        return f.isAbsolute() ? f : new File(workDir(), path.trim());
    }

    public boolean fileWrite(String path, String content) {
        try {
            File f = resolve(path);
            File p = f.getParentFile();
            if (p != null && !p.exists()) p.mkdirs();
            java.io.FileOutputStream fos = new java.io.FileOutputStream(f);
            fos.write(content.getBytes("UTF-8"));
            fos.close();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    public String fileRead(String path, int maxChars) {
        try {
            File f = resolve(path);
            if (!f.exists()) return "";
            byte[] buf = new byte[(int) Math.min(f.length(), Math.max(1024, maxChars * 2))];
            java.io.FileInputStream fis = new java.io.FileInputStream(f);
            int n = fis.read(buf);
            fis.close();
            String s = new String(buf, 0, Math.max(0, n), "UTF-8");
            return s.length() > maxChars ? s.substring(0, maxChars) : s;
        } catch (Exception e) {
            return "";
        }
    }

    public String fileList(String path) {
        try {
            File d = resolve(path);
            File[] items = d.listFiles();
            if (items == null) return "";
            StringBuilder sb = new StringBuilder();
            java.util.Arrays.sort(items, (a, b) -> a.getName().compareToIgnoreCase(b.getName()));
            for (File f : items) {
                sb.append(f.isDirectory() ? "DIR\t" : f.length() + "\t").append(f.getName()).append("\n");
            }
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    public boolean fileDelete(String path) {
        try {
            File f = resolve(path);
            return deleteRec(f);
        } catch (Exception e) {
            return false;
        }
    }

    private boolean deleteRec(File f) {
        if (f == null || !f.exists()) return false;
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteRec(k);
        }
        return f.delete();
    }

    /** 외부 브라우저로 파일/URL 열기 (미리보기) */
    public boolean openExternal(String target) {
        try {
            Intent i;
            if (target.startsWith("http://") || target.startsWith("https://")) {
                i = new Intent(Intent.ACTION_VIEW, Uri.parse(target));
            } else {
                File f = resolve(target);
                i = new Intent(Intent.ACTION_VIEW);
                i.setDataAndType(Uri.fromFile(f), guessMime(f.getName()));
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ctx.startActivity(i);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private static String guessMime(String name) {
        String n = name.toLowerCase();
        if (n.endsWith(".html") || n.endsWith(".htm")) return "text/html";
        if (n.endsWith(".png")) return "image/png";
        if (n.endsWith(".jpg") || n.endsWith(".jpeg")) return "image/jpeg";
        if (n.endsWith(".pdf")) return "application/pdf";
        if (n.endsWith(".txt") || n.endsWith(".md") || n.endsWith(".py")) return "text/plain";
        return "application/octet-stream";
    }

    /* ------------------------------------------------------------- JSON ---- */
    private static String toJson(Map<String, Object> m) {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Object> e : m.entrySet()) {
            if (!first) sb.append(",");
            first = false;
            sb.append('"').append(e.getKey()).append("\":");
            Object v = e.getValue();
            if (v instanceof Integer) sb.append(v);
            else if (v instanceof Boolean) sb.append(v);
            else sb.append('"').append(esc(String.valueOf(v))).append('"');
        }
        return sb.append("}").toString();
    }

    private static String esc(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder();
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(' ');
                    else sb.append(c);
            }
        }
        return sb.toString();
    }
}
