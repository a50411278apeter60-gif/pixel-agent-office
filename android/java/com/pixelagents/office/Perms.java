package com.pixelagents.office;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;

/**
 * Perms — 결과물 파일 저장에 필요한 저장소 권한을 확인하고, 없으면 설정 화면으로 안내한다.
 *
 * 안드로이드 11(API 30)부터는 /sdcard 아래 임의 폴더에 쓰려면
 * "모든 파일 접근"(MANAGE_EXTERNAL_STORAGE) 권한이 필요하다. 앱 전용 폴더
 * (Android/data/<패키지>/files)는 권한 없이도 쓸 수 있으므로, 권한이 없으면
 * 그쪽에 저장하고 사용자에게 배너로 알린다.
 */
public class Perms {

    /** 설정 화면을 바로 띄우기 위한 액티비티(없으면 앱 컨텍스트로 시도). */
    public static Activity ACTIVITY = null;

    /** 모든 파일 접근 권한이 있는가(API 30+). API 29 이하는 런타임 권한으로 판단. */
    public static boolean hasAllFiles() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                return Environment.isExternalStorageManager();
            } catch (Throwable t) {
                return false;
            }
        }
        return true;
    }

    /** API 29 이하에서 필요한 WRITE_EXTERNAL_STORAGE 런타임 권한. */
    public static boolean hasLegacyWrite(Context c) {
        if (Build.VERSION.SDK_INT >= 30) return true;
        if (Build.VERSION.SDK_INT < 23) return true;
        try {
            return c.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    /** /sdcard 같은 공용 폴더에 쓸 수 있는 상태인가. */
    public static boolean canWritePublic(Context c) {
        return hasAllFiles() && hasLegacyWrite(c);
    }

    /** 설정 화면 인텐트(모든 파일 접근 → 앱 정보 순으로 폴백). */
    public static Intent settingsIntent(Context c) {
        Intent i;
        if (Build.VERSION.SDK_INT >= 30) {
            i = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                Uri.parse("package:" + c.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (i.resolveActivity(c.getPackageManager()) != null) return i;
            i = new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (i.resolveActivity(c.getPackageManager()) != null) return i;
        }
        i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.parse("package:" + c.getPackageName()));
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return i;
    }

    /** 설정 화면 열기. 실패하면 false. */
    public static boolean openSettings(Context c) {
        try {
            c.startActivity(settingsIntent(c));
            return true;
        } catch (Throwable t) {
            try {
                Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + c.getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                c.startActivity(i);
                return true;
            } catch (Throwable t2) {
                return false;
            }
        }
    }

    /** 앱을 켤 때 권한이 없으면 안내 창을 띄운다(한 번만). */
    public static void promptIfNeeded(final Activity act) {
        if (act == null || canWritePublic(act)) return;
        try {
            AlertDialog.Builder b = new AlertDialog.Builder(act);
            b.setTitle("파일 저장 권한이 필요합니다");
            b.setMessage("업무 결과물을 폰의 project 폴더에 저장하려면 '모든 파일 접근' 권한이 필요합니다.\n\n"
                + "설정 → 권한 → 파일 및 미디어 → '모든 파일 허용'을 켜 주세요.\n"
                + "권한을 켜지 않으면 앱 전용 폴더(Android/data/" + act.getPackageName()
                + "/files/project)에 저장됩니다.");
            b.setPositiveButton("설정 열기", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) { openSettings(act); }
            });
            b.setNegativeButton("나중에", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int w) { d.dismiss(); }
            });
            b.setCancelable(true);
            b.show();
        } catch (Throwable t) { /* 창을 못 띄워도 앱은 계속 */ }
    }
}
