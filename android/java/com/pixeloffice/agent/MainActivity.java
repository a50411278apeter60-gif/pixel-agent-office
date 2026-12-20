package com.pixeloffice.agent;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * Pixel Agent Office - Android WebView 래퍼
 *
 * assets 를 작은 로컬 HTTP 서버(127.0.0.1)로 서빙하고 그 주소를 WebView 에 띄운다.
 * 이렇게 하면 WASM 런타임 로드와 모델 다운로드가 file:// 제약 없이 동작해서,
 * 앱이 로컬 모델을 직접 띄울 수 있다(외부 서버 불필요).
 */
public class MainActivity extends Activity {
    private android.webkit.ValueCallback<android.net.Uri[]> filePathCallback;
    private static final int FILE_REQ = 4321;

    private WebView web;
    private LocalServer server;
    private TermuxBridge termux;

    /** JS 에서 window.PAO.* 로 네이티브 기능을 쓴다. */
    public class Bridge {
        @JavascriptInterface
        public boolean isNative() { return true; }

        @JavascriptInterface
        public String platform() { return "android"; }

        /* ---------------- Termux (셸/파이썬/pip) ---------------- */
        @JavascriptInterface
        public boolean termuxAvailable() { return termux != null && termux.available(); }

        @JavascriptInterface
        public boolean termuxOpen() { return termux != null && termux.openTermux(); }

        /* ---------------- 셸 환경 정보 / Termux 설치 도우미 ---------------- */
        @JavascriptInterface
        public String shInfo() {
            StringBuilder sb = new StringBuilder();
            sb.append("{\"termux\":").append(termux != null && termux.available());
            sb.append(",\"sh\":").append(hasSh());
            sb.append(",\"paths\":[");
            String[] cand = new String[]{"/system/bin/sh", "/system/xbin/sh", "/vendor/bin/sh"};
            boolean first = true;
            for (String c : cand) {
                java.io.File f = new java.io.File(c);
                if (!f.exists()) continue;
                if (!first) sb.append(",");
                first = false;
                sb.append(org.json.JSONObject.quote(c));
            }
            sb.append("]}");
            return sb.toString();
        }

        @JavascriptInterface
        public boolean hasSh() {
            String[] cand = new String[]{"/system/bin/sh", "/system/xbin/sh", "/vendor/bin/sh"};
            for (String c : cand) { if (new java.io.File(c).exists()) return true; }
            return false;
        }

        /* Termux 설치 페이지 열기 (자동 설치는 안드로이드 정책상 불가 → 설치 화면으로 바로 이동) */
        @JavascriptInterface
        public boolean openTermuxInstall() {
            try {
                android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW,
                        android.net.Uri.parse("https://f-droid.org/packages/com.termux/"));
                i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                return true;
            } catch (Exception e) {
                try {
                    android.content.Intent i2 = new android.content.Intent(android.content.Intent.ACTION_VIEW,
                            android.net.Uri.parse("market://details?id=com.termux"));
                    i2.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i2);
                    return true;
                } catch (Exception e2) { return false; }
            }
        }

        /* ---------------- 앱 내부 셸 (Termux 없이 실제 명령 실행) ---------------- */
        @JavascriptInterface
        public String shell(String cmd, String cwd, int timeoutSec) {
            try {
                String shPath = "sh";
                String[] cand = new String[]{"/system/bin/sh", "/system/xbin/sh", "/vendor/bin/sh"};
                for (String c : cand) { if (new java.io.File(c).exists()) { shPath = c; break; } }
                java.util.List<String> argv = new java.util.ArrayList<>();
                argv.add(shPath); argv.add("-c"); argv.add(cmd);
                ProcessBuilder pb = new ProcessBuilder(argv);
                java.util.Map<String, String> env = pb.environment();
                env.put("PATH", "/system/bin:/system/xbin:/vendor/bin:" + (env.containsKey("PATH") ? env.get("PATH") : ""));
                env.put("HOME", getFilesDir() != null ? getFilesDir().getAbsolutePath() : "/data/data/com.pixeloffice.agent/files");
                env.put("TMPDIR", getCacheDir() != null ? getCacheDir().getAbsolutePath() : "/data/local/tmp");
                if (cwd != null && cwd.trim().length() > 0) {
                    java.io.File d = new java.io.File(cwd.trim());
                    if (d.isDirectory()) pb.directory(d);   /* 없는 경로/placeholder("값")는 무시 */
                }
                Process proc;
                try {
                    proc = pb.start();
                } catch (java.io.IOException ioe) {
                    ProcessBuilder pb2 = new ProcessBuilder(argv);
                    pb2.directory(null);
                    proc = pb2.start();
                }
                final Process procF = proc;
                final StringBuilder out = new StringBuilder();
                final StringBuilder err = new StringBuilder();
                Thread t1 = new Thread(new Runnable() {
                    public void run() {
                        try {
                            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(procF.getInputStream()));
                            String line;
                            while ((line = r.readLine()) != null) out.append(line).append('\n');
                        } catch (Exception e) {}
                    }
                });
                Thread t2 = new Thread(new Runnable() {
                    public void run() {
                        try {
                            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(procF.getErrorStream()));
                            String line;
                            while ((line = r.readLine()) != null) err.append(line).append('\n');
                        } catch (Exception e) {}
                    }
                });
                t1.start(); t2.start();
                boolean finished = procF.waitFor(Math.max(1, timeoutSec), java.util.concurrent.TimeUnit.SECONDS);
                if (!finished) procF.destroyForcibly();
                try { t1.join(800); } catch (Exception e) {}
                try { t2.join(800); } catch (Exception e) {}
                int code = 124;
                if (finished) { try { code = procF.exitValue(); } catch (Exception e) {} }
                return "{\"done\":true,\"exitCode\":" + code + ",\"stdout\":" + org.json.JSONObject.quote(out.toString())
                        + ",\"stderr\":" + org.json.JSONObject.quote(err.toString()) + "}";
            } catch (Exception e) {
                return "{\"done\":true,\"exitCode\":1,\"stdout\":\"\",\"stderr\":" + org.json.JSONObject.quote(String.valueOf(e)) + "}";
            }
        }

        @JavascriptInterface
        public String termuxRun(String id, String cmd, String workdir, int timeoutSec) {
            return termux == null ? "NO_TERMUX" : termux.run(cmd, workdir, timeoutSec);
        }

        @JavascriptInterface
        public String termuxPoll(String id) {
            return termux == null ? "{\"done\":false}" : termux.poll(id);
        }

        /* ---------------- 앱 저장소 파일 ---------------- */
        @JavascriptInterface
        public String workspacePath() { return termux == null ? "" : termux.workspacePath(); }

        @JavascriptInterface
        public String dataPath() { return termux == null ? "" : termux.dataPath(); }

        @JavascriptInterface
        public boolean hasAllFiles() { return termux != null && termux.hasAllFiles(); }

        @JavascriptInterface
        public boolean requestAllFiles() { return termux != null && termux.requestAllFiles(); }

        @JavascriptInterface
        public boolean fileWrite(String path, String content) {
            return termux != null && termux.fileWrite(path, content);
        }

        @JavascriptInterface
        public String fileRead(String path, int maxChars) {
            return termux == null ? "" : termux.fileRead(path, maxChars);
        }

        @JavascriptInterface
        public String fileList(String path) { return termux == null ? "" : termux.fileList(path); }

        @JavascriptInterface
        public boolean fileDelete(String path) { return termux != null && termux.fileDelete(path); }

        @JavascriptInterface
        public boolean openExternal(String target) {
            return termux != null && termux.openExternal(target);
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        Window w = getWindow();
        w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            w.setStatusBarColor(Color.parseColor("#12141e"));
            w.setNavigationBarColor(Color.parseColor("#12141e"));
        }

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#12141e"));

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setUseWideViewPort(false);
        s.setLoadWithOverviewMode(false);
        s.setTextZoom(100);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        web.setWebViewClient(new WebViewClient() {
            private int retries = 0;
            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req == null || !req.isForMainFrame()) return;
                int code = (Build.VERSION.SDK_INT >= 23 && err != null) ? err.getErrorCode() : -1;
                /* 로컬 서버가 죽었거나 포트가 막히면 새 포트로 한 번 더 시도 */
                if (retries < 2) {
                    retries++;
                    try {
                        if (server != null) { server.stop(); server = null; }
                        server = new LocalServer(getApplicationContext());
                        int port = server.start();
                        view.loadUrl("http://127.0.0.1:" + port + "/index.html");
                        return;
                    } catch (Exception ignored) { }
                }
                /* 마지막 수단: 내장 자산으로 화면만이라도 띄운다 */
                view.loadUrl("file:///android_asset/index.html");
                android.widget.Toast.makeText(MainActivity.this,
                        "로컬 서버를 띄우지 못했습니다. 내장 모델은 꺼진 상태로 실행합니다.",
                        android.widget.Toast.LENGTH_LONG).show();
            }
        });
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        installCrashGuard();
        termux = new TermuxBridge(getApplicationContext());
        /* prompt()/alert()/console 이 WebView 에서도 동작하도록 */
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v,
                    android.webkit.ValueCallback<android.net.Uri[]> cb,
                    FileChooserParams params) {
                if (filePathCallback != null) { filePathCallback.onReceiveValue(null); }
                filePathCallback = cb;
                try {
                    android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_GET_CONTENT);
                    i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
                    i.setType("*/*");
                    i.putExtra(android.content.Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(android.content.Intent.createChooser(i, "파일 선택"), FILE_REQ);
                    return true;
                } catch (Exception e) {
                    filePathCallback = null;
                    return false;
                }
            }
        });
        web.addJavascriptInterface(new Bridge(), "PAO");
        setContentView(web);

        String url = "file:///android_asset/index.html";
        try {
            server = new LocalServer(getApplicationContext());
            int port = server.start();
            url = "http://127.0.0.1:" + port + "/index.html";
        } catch (Exception e) {
            server = null;   /* 서버 실패 시 file:// 로 폴백 (모델은 비활성) */
            android.widget.Toast.makeText(this, "로컬 서버 시작 실패: " + e.getMessage(),
                    android.widget.Toast.LENGTH_LONG).show();
        }
        web.loadUrl(url);
    }

    /** 처리되지 않은 예외로 앱이 갑자기 닫히지 않게 하고, 원인을 파일에 남긴다. */
    private void installCrashGuard() {
        final Thread.UncaughtExceptionHandler prev = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            @Override public void uncaughtException(Thread t, Throwable e) {
                try {
                    java.io.File dir = new java.io.File(getFilesDir(), "data");
                    if (!dir.exists()) dir.mkdirs();
                    java.io.File f = new java.io.File(dir, "crash.log");
                    java.io.PrintWriter w = new java.io.PrintWriter(new java.io.FileWriter(f, true));
                    w.println("=== " + new java.util.Date() + " [" + t.getName() + "]");
                    e.printStackTrace(w);
                    w.close();
                } catch (Throwable ignored) { }
                if (isFinishing()) {
                    if (prev != null) prev.uncaughtException(t, e);
                } else {
                    /* 화면 스레드가 아니면 앱은 계속 살려둔다 */
                    android.util.Log.e("PAO", "crash guarded: " + e);
                }
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, android.content.Intent data) {
        if (requestCode == FILE_REQ) {
            if (filePathCallback != null) {
                filePathCallback.onReceiveValue(
                    android.webkit.WebChromeClient.FileChooserParams.parseResult(resultCode, data));
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    public void onBackPressed() {
        finish();
    }

    @Override
    protected void onDestroy() {
        if (server != null) { server.stop(); server = null; }
        termux = null;
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
