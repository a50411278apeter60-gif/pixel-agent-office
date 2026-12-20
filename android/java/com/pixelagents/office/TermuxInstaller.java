package com.pixelagents.office;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.LinearLayout;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * TermuxInstaller — Termux 가 없으면 APK 를 내려받아 시스템 설치 화면을 띄운다.
 *
 * 안드로이드 정책상 앱이 다른 앱을 조용히 설치할 수는 없다. 그래서
 *   1) 안내 팝업 → 2) APK 다운로드(진행률 표시) → 3) '이 출처 설치 허용' 권한 확인 → 4) 시스템 설치 화면
 * 순서로 사용자가 버튼 한 번씩만 누르면 끝나게 만든다.
 */
public final class TermuxInstaller {

    private static final String FALLBACK_VERSION = "v0.118.3";
    private static final String LATEST_API = "https://api.github.com/repos/termux/termux-app/releases/latest";

    private static volatile boolean downloading = false;
    private static volatile boolean askedThisRun = false;
    /** 다운로드가 끝나 설치 화면으로 보낼 파일(설치 권한을 허용하고 돌아오면 이어서 설치). */
    private static File pendingApk = null;

    private TermuxInstaller() {}

    // ── 기기에 맞는 APK 고르기 ───────────────────────────────

    /** 이 기기가 쓰는 CPU 구조 이름(arm64-v8a / armeabi-v7a / x86_64 / x86). */
    public static String abi() {
        try {
            String[] abis = Build.SUPPORTED_ABIS;
            if (abis != null && abis.length > 0) return abis[0];
        } catch (Throwable t) { /* 아래 폴백 */ }
        return "arm64-v8a";
    }

    /** GitHub API 에서 최신 릴리스의 맞는 APK 주소를 찾는다. 실패하면 고정 주소(폴백). */
    static String[] resolveApk() {
        String abi = abi();
        String want = abi.equals("x86_64") ? "universal" : abi;  // x86_64 전용 빌드는 없다 → universal
        String url = null, name = null, ver = FALLBACK_VERSION;
        try {
            String json = httpGet(LATEST_API);
            if (json != null) {
                java.util.Map<String, Object> root = MiniJson.parseObject(json);
                if (root != null) {
                    String tag = MiniJson.str(root.get("tag_name"));
                    if (tag != null && tag.length() > 0) ver = tag;
                    java.util.List<Object> assets = MiniJson.arr(root.get("assets"));
                    for (int i = 0; i < assets.size(); i++) {
                        java.util.Map<String, Object> a = MiniJson.obj(assets.get(i));
                        String n = MiniJson.str(a.get("name"));
                        if (n == null || !n.endsWith(".apk")) continue;
                        if (n.indexOf("_" + want + ".apk") > 0) {
                            url = MiniJson.str(a.get("browser_download_url"));
                            name = n;
                            break;
                        }
                    }
                }
            }
        } catch (Throwable t) { /* 폴백 */ }
        if (url == null) {
            name = "termux-app_" + FALLBACK_VERSION + "+github-debug_" + want + ".apk";
            url = "https://github.com/termux/termux-app/releases/download/" + FALLBACK_VERSION + "/"
                + name.replace("+", "%2B");
        }
        return new String[]{url, name, ver};
    }

    private static String httpGet(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
        c.setConnectTimeout(8000);
        c.setReadTimeout(8000);
        c.setRequestProperty("Accept", "application/vnd.github+json");
        c.setRequestProperty("User-Agent", "PixelAgentOffice");
        if (c.getResponseCode() != 200) return null;
        InputStream in = c.getInputStream();
        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        in.close();
        return new String(bo.toByteArray(), "UTF-8");
    }

    // ── 팝업 ────────────────────────────────────────────────

    /** Termux 가 없으면 안내 팝업을 띄운다(앱을 켤 때마다 한 번). */
    public static void promptIfMissing(final Activity act) {
        if (act == null || askedThisRun) return;
        if (TermuxBridge.installed(act)) return;
        askedThisRun = true;
        showInstallDialog(act);
    }

    /** 사용자가 직접 부를 때(버튼)도 쓴다. */
    public static void showInstallDialog(final Activity act) {
        if (act == null) return;
        act.runOnUiThread(new Runnable() {
            public void run() {
                try {
                    AlertDialog.Builder b = new AlertDialog.Builder(act);
                    b.setTitle("Termux 설치가 필요합니다");
                    b.setMessage("파이썬 실행, pip 설치, git 같은 실제 터미널 도구는 Termux 안에서 동작합니다.\n\n"
                        + "지금 Termux 설치 파일을 내려받을까요?\n"
                        + "• 내 기기: " + abi() + "\n"
                        + "• 크기: 약 " + (abi().equals("x86_64") ? "118" : (abi().startsWith("armeabi") ? "32" : "35")) + "MB (Wi-Fi 권장)\n"
                        + "• 받은 뒤 안드로이드 설치 화면이 열리면 '설치'를 눌러 주세요.");
                    b.setPositiveButton("내려받기", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { startDownload(act); }
                    });
                    b.setNeutralButton("F-Droid에서 받기", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) {
                            try {
                                act.startActivity(new Intent(Intent.ACTION_VIEW,
                                    Uri.parse("https://f-droid.org/packages/com.termux/")));
                            } catch (Throwable t) { /* 무시 */ }
                        }
                    });
                    b.setNegativeButton("나중에", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) { d.dismiss(); }
                    });
                    b.show();
                } catch (Throwable t) { /* 팝업을 못 띄워도 앱은 계속 */ }
            }
        });
    }

    // ── 다운로드(진행률 팝업) ─────────────────────────────────

    public static void startDownload(final Activity act) {
        if (downloading) return;
        downloading = true;
        final Handler ui = new Handler(Looper.getMainLooper());

        LinearLayout box = new LinearLayout(act);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (18 * act.getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad, pad, pad / 2);
        final TextView label = new TextView(act);
        label.setText("다운로드 주소를 확인하는 중…");
        final ProgressBar bar = new ProgressBar(act, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        box.addView(label);
        box.addView(bar);
        final AlertDialog dlg = new AlertDialog.Builder(act)
            .setTitle("Termux 내려받는 중").setView(box).setCancelable(false)
            .setNegativeButton("취소", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) { downloading = false; }
            }).create();
        try { dlg.show(); } catch (Throwable t) { /* 무시 */ }

        new Thread(new Runnable() {
            public void run() {
                String err = null;
                File out = null;
                try {
                    final String[] r = resolveApk();
                    ui.post(new Runnable() { public void run() { label.setText(r[1] + "  (" + r[2] + ")"); } });
                    File dir = act.getExternalFilesDir("download");
                    if (dir == null) dir = new File(act.getFilesDir(), "download");
                    dir.mkdirs();
                    out = new File(dir, "termux.apk");
                    HttpURLConnection c = (HttpURLConnection) new URL(r[0]).openConnection();
                    c.setInstanceFollowRedirects(true);
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(30000);
                    c.setRequestProperty("User-Agent", "PixelAgentOffice");
                    int code = c.getResponseCode();
                    if (code / 100 == 3) {   // GitHub 는 다른 호스트로 넘긴다
                        String loc = c.getHeaderField("Location");
                        if (loc != null) {
                            c = (HttpURLConnection) new URL(loc).openConnection();
                            c.setConnectTimeout(15000);
                            c.setReadTimeout(30000);
                            code = c.getResponseCode();
                        }
                    }
                    if (code != 200) throw new java.io.IOException("서버가 " + code + " 로 응답했습니다");
                    final long total = c.getContentLength();
                    InputStream in = c.getInputStream();
                    FileOutputStream fo = new FileOutputStream(out);
                    byte[] buf = new byte[65536];
                    long got = 0;
                    int n;
                    int lastPct = -1;
                    while (downloading && (n = in.read(buf)) > 0) {
                        fo.write(buf, 0, n);
                        got += n;
                        final int pct = total > 0 ? (int) (got * 100 / total) : 0;
                        if (pct != lastPct) {
                            lastPct = pct;
                            final long g = got;
                            ui.post(new Runnable() { public void run() {
                                bar.setProgress(pct);
                                label.setText((g / 1048576) + "MB / " + (total > 0 ? (total / 1048576) + "MB" : "?") + "  (" + pct + "%)");
                            } });
                        }
                    }
                    fo.close();
                    in.close();
                    if (!downloading) { out.delete(); err = "취소했습니다"; }
                    else if (total > 0 && got < total) { err = "다운로드가 중간에 끊겼습니다(" + (got / 1048576) + "MB)"; out.delete(); }
                } catch (Throwable t) {
                    err = t.getClass().getSimpleName() + ": " + t.getMessage();
                    if (out != null) out.delete();
                }
                downloading = false;
                final String fe = err;
                final File fout = out;
                ui.post(new Runnable() { public void run() {
                    try { dlg.dismiss(); } catch (Throwable t) { /* 무시 */ }
                    if (fe != null) showError(act, fe);
                    else install(act, fout);
                } });
            }
        }).start();
    }

    private static void showError(final Activity act, String msg) {
        try {
            new AlertDialog.Builder(act).setTitle("내려받지 못했습니다")
                .setMessage(msg + "\n\n인터넷 연결을 확인하고 다시 시도하거나, F-Droid에서 직접 받아 설치해 주세요.")
                .setPositiveButton("다시 시도", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) { startDownload(act); }
                })
                .setNeutralButton("F-Droid", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) {
                        try { act.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://f-droid.org/packages/com.termux/"))); } catch (Throwable t) { /* 무시 */ }
                    }
                })
                .setNegativeButton("닫기", null).show();
        } catch (Throwable t) { /* 무시 */ }
    }

    // ── 설치 화면 열기 ───────────────────────────────────────

    /** 시스템 설치 화면을 연다. '알 수 없는 앱 설치' 권한이 없으면 그 설정부터 안내한다. */
    public static void install(final Activity act, File apk) {
        if (apk == null || !apk.isFile()) { showError(act, "APK 파일이 없습니다"); return; }
        pendingApk = apk;
        try {
            if (Build.VERSION.SDK_INT >= 26 && !act.getPackageManager().canRequestPackageInstalls()) {
                new AlertDialog.Builder(act).setTitle("설치 허용이 필요합니다")
                    .setMessage("안드로이드는 앱이 다른 앱을 설치하려면 '이 출처 허용'이 필요합니다.\n"
                        + "다음 화면에서 'Pixel Agents'의 허용을 켜고 뒤로 돌아오세요. 설치 화면이 이어서 열립니다.")
                    .setPositiveButton("설정 열기", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int w) {
                            try {
                                act.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:" + act.getPackageName())));
                            } catch (Throwable t) { /* 무시 */ }
                        }
                    })
                    .setNegativeButton("취소", null).show();
                return;
            }
            openInstaller(act, apk);
        } catch (Throwable t) {
            showError(act, "설치 화면을 열지 못했습니다: " + t.getMessage());
        }
    }

    /** 설치 허용을 켜고 앱으로 돌아왔을 때 이어서 설치한다. */
    public static void resumeIfPending(Activity act) {
        File f = pendingApk;
        if (f == null || !f.isFile()) return;
        try {
            if (Build.VERSION.SDK_INT < 26 || act.getPackageManager().canRequestPackageInstalls()) {
                pendingApk = null;
                openInstaller(act, f);
            }
        } catch (Throwable t) { /* 무시 */ }
    }

    private static void openInstaller(Activity act, File apk) {
        Uri uri = ApkProvider.uriFor(act, apk);
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(uri, "application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        act.startActivity(i);
    }
}
