package com.pixelagents.office;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * ApkProvider — 내려받은 APK 를 시스템 설치 화면에 content:// 로 넘긴다.
 *
 * 안드로이드 7(API 24)부터 file:// 를 다른 앱에 넘기면 FileUriExposedException 이 나므로,
 * 이 앱 안에서만 쓰는 작은 ContentProvider 로 안전하게 전달한다(외부 라이브러리 불필요).
 */
public class ApkProvider extends ContentProvider {

    public static final String AUTHORITY = "com.pixelagents.office.apk";

    /** 설치 화면에 넘길 파일(다운로드가 끝나면 여기에 담긴다). */
    private static volatile File shared = null;

    public static Uri uriFor(Context ctx, File f) {
        shared = f;
        return Uri.parse("content://" + AUTHORITY + "/" + Uri.encode(f.getName()));
    }

    @Override
    public boolean onCreate() { return true; }

    @Override
    public String getType(Uri uri) { return "application/vnd.android.package-archive"; }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File f = shared;
        if (f == null || !f.isFile()) throw new FileNotFoundException("APK 가 없습니다");
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String sel, String[] selArgs, String order) {
        File f = shared;
        String[] cols = projection != null ? projection
            : new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor c = new MatrixCursor(cols, 1);
        Object[] row = new Object[cols.length];
        for (int i = 0; i < cols.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(cols[i])) row[i] = f == null ? "termux.apk" : f.getName();
            else if (OpenableColumns.SIZE.equals(cols[i])) row[i] = Long.valueOf(f == null ? 0 : f.length());
            else row[i] = null;
        }
        c.addRow(row);
        return c;
    }

    @Override
    public Uri insert(Uri uri, ContentValues v) { return null; }

    @Override
    public int delete(Uri uri, String s, String[] a) { return 0; }

    @Override
    public int update(Uri uri, ContentValues v, String s, String[] a) { return 0; }
}
