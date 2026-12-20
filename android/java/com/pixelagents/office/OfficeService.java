package com.pixelagents.office;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * OfficeService — AI 작업이 백그라운드에서도 계속 돌게 지켜 주는 포그라운드 서비스.
 *
 * 안드로이드는 화면을 벗어난 앱의 프로세스를 곧바로 얼리거나 네트워크를 끊는다.
 * 포그라운드 서비스(알림 표시) + PARTIAL_WAKE_LOCK + WifiLock 을 잡아 두면
 * 사용자가 앱을 나가도 큐에 쌓인 AI 작업이 끝까지 진행된다.
 * 남은 작업이 없으면 스스로 멈춘다.
 */
public class OfficeService extends Service {
    static final String CH = "pa_office";
    static final int NID = 4401;
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;

    public static void start(Context ctx) {
        try {
            Intent i = new Intent(ctx, OfficeService.class);
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i);
            else ctx.startService(i);
        } catch (Throwable t) { /* 백그라운드 시작 제한 등 — 큐는 남으므로 다음에 이어서 */ }
    }

    public static void stopIfIdle(Context ctx) {
        try {
            if (ChatJobs.pending(new Store(ctx)) == 0) ctx.stopService(new Intent(ctx, OfficeService.class));
        } catch (Throwable t) { }
    }

    /** 알림 문구를 현재 큐 상태로 갱신한다(작업이 없으면 서비스를 멈춘다). */
    public static void refresh(Store store) {
        try {
            Context ctx = store.context();
            if (ctx == null) return;
            int n = ChatJobs.pending(store);
            if (n == 0) {
                ctx.stopService(new Intent(ctx, OfficeService.class));
                return;
            }
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NID, build(ctx, n));
        } catch (Throwable t) { }
    }

    static Notification build(Context ctx, int pending) {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CH, "AI 작업", NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("직원 AI가 백그라운드에서 일하는 동안 표시됩니다");
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.createNotificationChannel(ch);
            b = new Notification.Builder(ctx, CH);
        } else {
            b = new Notification.Builder(ctx);
        }
        b.setContentTitle("AI 직원이 일하는 중")
         .setContentText(pending + "건 진행 중 · 앱을 나가도 계속됩니다")
         .setSmallIcon(android.R.drawable.stat_notify_sync)
         .setOngoing(true);
        try {
            Intent open = new Intent(ctx, MainActivity.class);
            open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            int flags = Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
                                                   : PendingIntent.FLAG_UPDATE_CURRENT;
            b.setContentIntent(PendingIntent.getActivity(ctx, 0, open, flags));
        } catch (Throwable t) { }
        return b.build();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        super.onStartCommand(intent, flags, startId);
        Store store = new Store(this);
        try {
            startForeground(NID, build(this, Math.max(1, ChatJobs.pending(store))));
        } catch (Throwable t) { }
        try {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null && wake == null) {
                wake = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "pixelagents:aiwork");
                wake.setReferenceCounted(false);
                wake.acquire(30 * 60 * 1000L);   // 최대 30분
            }
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm != null && wifi == null) {
                wifi = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "pixelagents:wifi");
                wifi.setReferenceCounted(false);
                wifi.acquire();
            }
        } catch (Throwable t) { }
        ChatJobs.reviveStale(store);
        ChatWorker.kick(store, new Api(store));
        ChatWorker.broadcastStatus(store);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        try { if (wake != null && wake.isHeld()) wake.release(); } catch (Throwable t) { }
        try { if (wifi != null && wifi.isHeld()) wifi.release(); } catch (Throwable t) { }
        wake = null; wifi = null;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
