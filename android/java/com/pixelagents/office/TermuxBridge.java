package com.pixelagents.office;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * TermuxBridge — Termux 안에서 실제 명령(python·pip·git·bash)을 실행하고 결과를 받아 온다.
 *
 * 폰 기본 셸에는 python/pip/git 이 없다. Termux 가 설치돼 있고
 *   1) 이 앱에 com.termux.permission.RUN_COMMAND 권한이 허용되어 있고
 *   2) ~/.termux/termux.properties 에 allow-external-apps=true 가 있으면
 * RUN_COMMAND 인텐트로 Termux 의 실제 환경에서 명령을 돌릴 수 있다.
 */
public final class TermuxBridge {

    public static final String PKG = "com.termux";
    private static final String SERVICE = "com.termux.app.RunCommandService";
    private static final String ACTION = "com.termux.RUN_COMMAND";
    private static final String RESULT_ACTION = "com.pixelagents.office.TERMUX_RESULT";
    private static final String BIN = "/data/data/com.termux/files/usr/bin";
    private static final String HOME = "/data/data/com.termux/files/home";

    private static final ConcurrentHashMap<Integer, Object[]> WAIT = new ConcurrentHashMap<Integer, Object[]>();
    private static int seq = 100;
    private static boolean registered = false;

    private TermuxBridge() {}

    /** Termux 앱이 설치되어 있는가. */
    public static boolean installed(Context c) {
        try {
            c.getPackageManager().getPackageInfo(PKG, 0);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    /** 이 앱에 RUN_COMMAND 권한이 허용돼 있는가(API 23+ 는 런타임 권한). */
    public static boolean permitted(Context c) {
        try {
            if (Build.VERSION.SDK_INT < 23) return true;
            return c.checkSelfPermission("com.termux.permission.RUN_COMMAND")
                == PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    private static synchronized void ensureReceiver(final Context c) {
        if (registered) return;
        BroadcastReceiver r = new BroadcastReceiver() {
            @Override
            public void onReceive(Context ctx, Intent intent) {
                int id = intent.getIntExtra("exec_id", -1);
                Object[] slot = WAIT.get(id);
                if (slot == null) return;
                Bundle res = intent.getBundleExtra("result");
                StringBuilder sb = new StringBuilder();
                int code = -1;
                String err = null;
                if (res != null) {
                    String so = res.getString("stdout");
                    String se = res.getString("stderr");
                    code = res.getInt("exitCode", -1);
                    int ec = res.getInt("err", -1);
                    String em = res.getString("errmsg");
                    if (so != null) sb.append(so);
                    if (se != null && se.length() > 0) {
                        if (sb.length() > 0) sb.append('\n');
                        sb.append(se);
                    }
                    if (ec > 0 && em != null && em.length() > 0) err = em;
                }
                slot[1] = sb.toString();
                slot[2] = Integer.valueOf(code);
                slot[3] = err;
                ((CountDownLatch) slot[0]).countDown();
            }
        };
        IntentFilter f = new IntentFilter(RESULT_ACTION);
        if (Build.VERSION.SDK_INT >= 33) {
            c.registerReceiver(r, f, Context.RECEIVER_EXPORTED);
        } else {
            c.registerReceiver(r, f);
        }
        registered = true;
    }

    /**
     * Termux 에서 bash 스크립트를 실행한다. 반환: {출력, 종료코드(문자열), 오류(없으면 null)}.
     * 실패 이유(미설치·권한·설정)는 오류 문자열에 사람 말로 담는다.
     */
    public static String[] run(Context c, String script, String cwd, int timeoutSec) {
        if (c == null) return new String[]{"", "-1", "앱 컨텍스트가 없습니다."};
        if (!installed(c)) return new String[]{"", "-1", "Termux 가 설치되어 있지 않습니다."};
        if (!permitted(c)) return new String[]{"", "-1",
            "이 앱에 'Termux 에서 명령 실행' 권한이 없습니다. 설정 → 앱 → Pixel Agent Office → 권한 → 추가 권한에서 허용해 주세요."};
        try {
            ensureReceiver(c);
            int id;
            synchronized (TermuxBridge.class) { id = seq++; }
            CountDownLatch latch = new CountDownLatch(1);
            WAIT.put(id, new Object[]{latch, "", Integer.valueOf(-1), null});

            Intent result = new Intent(RESULT_ACTION);
            result.setPackage(c.getPackageName());
            result.putExtra("exec_id", id);
            int flags = PendingIntent.FLAG_ONE_SHOT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent pi = PendingIntent.getBroadcast(c, id, result, flags);

            Intent i = new Intent();
            i.setClassName(PKG, SERVICE);
            i.setAction(ACTION);
            i.putExtra("com.termux.RUN_COMMAND_PATH", BIN + "/bash");
            i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{"-lc", script});
            i.putExtra("com.termux.RUN_COMMAND_WORKDIR", cwd == null || cwd.length() == 0 ? HOME : cwd);
            i.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            i.putExtra("com.termux.RUN_COMMAND_PENDING_INTENT", pi);
            try {
                if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
            } catch (Throwable t) {
                WAIT.remove(id);
                return new String[]{"", "-1",
                    "Termux 에 명령을 보내지 못했습니다. Termux 를 한 번 열어 'allow-external-apps=true' 를 설정해 주세요. (" + t.getMessage() + ")"};
            }
            boolean ok = latch.await(timeoutSec, TimeUnit.SECONDS);
            Object[] slot = WAIT.remove(id);
            if (!ok || slot == null) {
                return new String[]{"", "-1", "Termux 응답 대기 시간(" + timeoutSec + "초)이 지났습니다."};
            }
            return new String[]{String.valueOf(slot[1]), String.valueOf(slot[2]),
                slot[3] == null ? null : String.valueOf(slot[3])};
        } catch (Throwable t) {
            return new String[]{"", "-1", "Termux 실행 오류: " + t.getClass().getSimpleName() + ": " + t.getMessage()};
        }
    }

    /** Termux 에 설치된 도구 확인용 한 줄(진단). */
    public static String probe(Context c) {
        String[] r = run(c, "echo termux-ok; command -v python python3 pip git 2>/dev/null; python --version 2>&1; git --version 2>&1", null, 20);
        if (r[2] != null) return r[2];
        return r[0];
    }
}
