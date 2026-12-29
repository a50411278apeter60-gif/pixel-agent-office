package com.pixelagents.office;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {

    private WebView web;
    private LocalServer server;

    /** 파일 선택창 결과를 WebView 로 돌려주기 위한 콜백. */
    private ValueCallback<Uri[]> filePathCallback;
    private static final int FILE_REQ = 4321;
    private static final int PERM_REQ = 4322;
    private static final int PERM_TERMUX = 4323;
    /** 권한 안내 창을 한 번 띄웠는지(권한을 켜고 돌아오면 화면을 새로 고친다). */
    private boolean askedPerm = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        try {
            server = new LocalServer(getApplicationContext());
            server.start();
        } catch (Throwable t) {
            showStartupError("서버 시작 실패", t);
            return;
        }
        // 앱을 다시 켜면 남아 있던 업무를 이어서 실행한다
        new Thread(new Runnable() {
            public void run() {
                try { server.resumeTasks(); } catch (Exception e) { /* 무시 */ }
                // 앱을 나가도 이어서 돌도록: 남은 AI 작업이 있으면 포그라운드 서비스를 켠다
                try {
                    Store st = new Store(MainActivity.this);
                    int n = ChatJobs.reviveAll(st) + ChatJobs.pending(st);
                    if (n > 0) {
                        OfficeService.start(MainActivity.this);
                        ChatWorker.kick(st, new Api(st));
                    }
                } catch (Exception e) { /* 무시 */ }
            }
        }).start();

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setMediaPlaybackRequiresUserGesture(false);
        if (Build.VERSION.SDK_INT >= 21) s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, int code, String desc, String url) {
                showPageError("페이지 로드 오류 (" + code + ")\n" + desc + "\n" + url);
            }
            @Override
            public void onReceivedHttpError(WebView v, android.webkit.WebResourceRequest r,
                                            android.webkit.WebResourceResponse resp) {
                try {
                    if (r != null && r.isForMainFrame() && resp != null && resp.getStatusCode() >= 400) {
                        showPageError("HTTP " + resp.getStatusCode() + "\n" + r.getUrl());
                    }
                } catch (Throwable ignored) {}
            }
            @Override
            public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail d) {
                showPageError("웹 화면 프로세스가 종료됐습니다(메모리 부족 가능)\n다시 실행해 주세요.");
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                try {
                    if (m != null && m.messageLevel() == android.webkit.ConsoleMessage.MessageLevel.ERROR) {
                        lastJsError = m.message() + "  (" + m.sourceId() + ":" + m.lineNumber() + ")";
                    }
                } catch (Throwable ignored) {}
                return super.onConsoleMessage(m);
            }
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                // 외부 에셋 [파일]·[Folder] 버튼이 여기로 온다. 이게 없으면 눌러도 아무 일이 없다.
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                try {
                    Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                    i.addCategory(Intent.CATEGORY_OPENABLE);
                    i.setType("*/*");
                    i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    String[] accept = params != null ? params.getAcceptTypes() : null;
                    if (accept != null && accept.length > 0 && accept[0] != null && accept[0].length() > 0
                            && accept[0].indexOf(',') < 0 && accept[0].indexOf('*') < 0) {
                        i.setType(accept[0]);
                    }
                    startActivityForResult(Intent.createChooser(i, "파일 선택"), FILE_REQ);
                    return true;
                } catch (Exception e) {
                    filePathCallback = null;
                    return false;
                }
            }
        });
        web.setBackgroundColor(0xFF1E1E2E);
        setContentView(web);
        Perms.ACTIVITY = this;
        loadWhenReady(0);
        watchBlank();
        // 파일 저장 권한이 없으면 앱을 켤 때 안내 창을 띄운다
        web.postDelayed(new Runnable() {
            public void run() { askFilePermission(); }
        }, 1200);
        // Termux 가 없으면 설치 파일을 내려받을지 묻는 팝업을 띄운다
        web.postDelayed(new Runnable() {
            public void run() { TermuxInstaller.promptIfMissing(MainActivity.this); }
        }, 2200);
    }


    /** 마지막 웹 콘솔 오류(화면이 비었을 때 이유를 보여주기 위함). */
    private volatile String lastJsError = "";
    private boolean errorShown = false;

    /** 시작 단계 오류를 삼키지 않고 화면에 글자로 보여준다(빈 화면 대신). */
    private void showStartupError(String title, Throwable t) {
        java.io.StringWriter sw = new java.io.StringWriter();
        t.printStackTrace(new java.io.PrintWriter(sw));
        String msg = title + "\n\n" + t + "\n\n" + sw.toString();
        if (msg.length() > 2500) msg = msg.substring(0, 2500);
        showText(msg);
    }

    private void showPageError(String msg) {
        if (errorShown) return;
        errorShown = true;
        showText(msg + (lastJsError.isEmpty() ? "" : "\n\nJS 오류: " + lastJsError));
    }

    private void showText(final String msg) {
        runOnUiThread(new Runnable() {
            public void run() {
                try {
                    android.widget.ScrollView sv = new android.widget.ScrollView(MainActivity.this);
                    sv.setBackgroundColor(0xFF1E1E2E);
                    android.widget.TextView tv = new android.widget.TextView(MainActivity.this);
                    tv.setTextColor(0xFFFFB4B4);
                    tv.setTextSize(13);
                    tv.setPadding(32, 96, 32, 32);
                    tv.setText("Pixel Agents 시작 오류\n(이 화면을 캡처해서 보내 주세요)\n\n" + msg);
                    tv.setTextIsSelectable(true);
                    sv.addView(tv);
                    setContentView(sv);
                } catch (Throwable ignored) {}
            }
        });
    }

    /** 5초 뒤에도 앱(root)이 안 그려졌으면 원인을 보여준다. */
    private void watchBlank() {
        web.postDelayed(new Runnable() {
            public void run() {
                try {
                    web.evaluateJavascript(
                        "(function(){var r=document.getElementById('root');" +
                        "return JSON.stringify({root:r?r.children.length:-1,canvas:document.querySelectorAll('canvas').length," +
                        "len:document.body?document.body.innerText.length:-1});})()",
                        new ValueCallback<String>() {
                            public void onReceiveValue(String v) {
                                boolean blank = v == null || v.contains("\"root\":0") || v.contains("\"root\":-1")
                                        || v.contains("\"canvas\":0");
                                if (blank) showPageError("앱 화면이 그려지지 않았습니다\n상태: " + v);
                            }
                        });
                } catch (Throwable t) { /* 무시 */ }
            }
        }, 9000);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Perms.ACTIVITY = this;
        if (askedPerm && Perms.canWritePublic(this)) {
            askedPerm = false;
            try { web.reload(); } catch (Exception e) { /* 무시 */ }
        }
        // '출처 허용'을 켜고 돌아왔으면 설치 화면을 이어서 연다
        TermuxInstaller.resumeIfPending(this);
        // Termux 가 설치되어 있으면 'Termux 에서 명령 실행' 권한을 요청한다
        askTermuxPermission();
        // 화면으로 돌아오면 남은 AI 작업을 이어서(앱을 나가 있던 동안 큐에 남은 것)
        try {
            Store st = new Store(this);
            ChatJobs.reviveStale(st);
            if (ChatJobs.pending(st) > 0) {
                OfficeService.start(this);
                ChatWorker.kick(st, new Api(st));
            }
            ChatWorker.broadcastStatus(st);
        } catch (Exception e) { /* 무시 */ }
    }

    /** Termux RUN_COMMAND 런타임 권한(설치돼 있을 때만 의미 있음). */
    private void askTermuxPermission() {
        try {
            if (Build.VERSION.SDK_INT < 23) return;
            if (!TermuxBridge.installed(this)) return;
            if (TermuxBridge.permitted(this)) return;
            requestPermissions(new String[]{"com.termux.permission.RUN_COMMAND"}, PERM_TERMUX);
        } catch (Throwable t) { /* 무시 */ }
    }

    /** 저장소 권한을 확인하고, 없으면 설정으로 안내한다. */
    private void askFilePermission() {
        try {
            if (Build.VERSION.SDK_INT < 30 && Build.VERSION.SDK_INT >= 23
                    && !Perms.hasLegacyWrite(this)) {
                requestPermissions(new String[]{android.Manifest.permission.WRITE_EXTERNAL_STORAGE}, PERM_REQ);
            }
        } catch (Throwable t) { /* 무시 */ }
        if (Perms.canWritePublic(this)) return;
        askedPerm = true;
        Perms.promptIfNeeded(this);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == PERM_REQ) askFilePermission();
        if (requestCode == PERM_TERMUX && TermuxBridge.permitted(this)) {
            try { web.reload(); } catch (Exception e) { /* 무시 */ }
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_REQ) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    result = new Uri[n];
                    for (int i = 0; i < n; i++) result[i] = data.getClipData().getItemAt(i).getUri();
                } else if (data.getData() != null) {
                    result = new Uri[]{ data.getData() };
                }
            }
            if (filePathCallback != null) {
                filePathCallback.onReceiveValue(result);
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    /** 서버 소켓이 열린 뒤에 로드한다(먼저 열면 connection refused 로 빈 화면). */
    private void loadWhenReady(final int attempt) {
        if (server != null && server.isReady()) {
            web.loadUrl("http://127.0.0.1:" + LocalServer.PORT + "/");
            return;
        }
        if (attempt > 50) {
            web.loadUrl("http://127.0.0.1:" + LocalServer.PORT + "/");
            return;
        }
        web.postDelayed(new Runnable() {
            public void run() { loadWhenReady(attempt + 1); }
        }, 100);
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && web != null && web.canGoBack()) {
            web.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onDestroy() {
        try { if (web != null) web.destroy(); } catch (Exception e) {}
        try { if (server != null) server.stop(); } catch (Exception e) {}
        super.onDestroy();
    }
}
