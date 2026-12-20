package com.pixelagents.office;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.util.concurrent.TimeUnit;

/**
 * Shell — 실제 터미널 명령 실행기(목업 없음).
 *
 * 우선순위
 *   1) Termux  : python·pip·git·bash 전부 가능(권한·allow-external-apps 필요)
 *   2) 폰 기본 셸(/system/bin/sh): ls·cat·mkdir 같은 기본 명령만 가능
 *   3) 둘 다 불가: 정직한 오류와 해결 방법
 *
 * 파이썬·pip·git 처럼 폰 기본 셸에 없는 명령은 Termux 가 없으면 실행하지 않고 이유를 알려 준다.
 */
public final class Shell {

    public static final int TIMEOUT_SEC = 60;

    private Shell() {}

    /** 실행 결과. */
    public static final class Out {
        public String text = "";
        public int code = -1;
        public String via = "";     // "termux" | "sh"
        public String error = null; // 실행 자체를 못 한 이유
    }

    /** 이 명령이 폰 기본 셸에 없는 도구(python·pip·git·node …)를 쓰는가. */
    public static boolean needsTermux(String cmd) {
        if (cmd == null) return false;
        String[] heavy = {"python", "python3", "pip", "pip3", "git ", "git\n", "node ", "npm ", "npx ", "pkg ", "gcc", "make "};
        String c = " " + cmd.replace(";", " ; ").replace("&&", " && ").replace("|", " | ") + " ";
        for (int i = 0; i < heavy.length; i++) {
            String h = heavy[i].trim();
            if (c.indexOf(" " + h + " ") >= 0 || c.indexOf(" " + h + "\n") >= 0
                || c.startsWith(" " + h)) return true;
        }
        return cmd.startsWith("git") || cmd.startsWith("python") || cmd.startsWith("pip");
    }

    public static Out run(Store store, String cmd, String cwd) {
        Out o = new Out();
        Context c = Store.CTX;
        boolean heavy = needsTermux(cmd);

        // 1) Termux 가 쓸 수 있으면 항상 거기서 실행(실제 python·pip·git)
        if (c != null && TermuxBridge.installed(c) && TermuxBridge.permitted(c)) {
            String[] r = TermuxBridge.run(c, cmd, termuxCwd(cwd), TIMEOUT_SEC + 30);
            if (r[2] == null) {
                o.text = r[0];
                try { o.code = Integer.parseInt(r[1]); } catch (Exception e) { o.code = -1; }
                o.via = "termux";
                return o;
            }
            // Termux 설정 문제 → 무거운 명령이면 여기서 멈추고 이유를 알린다
            if (heavy) {
                o.error = r[2] + termuxHelp(c);
                return o;
            }
        } else if (heavy) {
            o.error = "이 명령은 python·pip·git 같은 도구가 필요한데 폰 기본 셸에는 없습니다. "
                + termuxHelp(c);
            return o;
        }

        // 2) 폰 기본 셸
        File work = workDir(store, cwd);
        String sh = new File("/system/bin/sh").exists() ? "/system/bin/sh" : "sh";
        try {
            ProcessBuilder pb = new ProcessBuilder(sh, "-c", cmd);
            if (work.isDirectory()) pb.directory(work);
            pb.redirectErrorStream(true);
            pb.environment().put("HOME", work.getAbsolutePath());
            pb.environment().put("PATH", "/system/bin:/system/xbin:/vendor/bin:/usr/bin:/bin");
            Process p = pb.start();
            StringBuilder out = new StringBuilder();
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream(), "UTF-8"));
            char[] buf = new char[2048];
            long end = System.currentTimeMillis() + TIMEOUT_SEC * 1000L;
            int n;
            while (System.currentTimeMillis() < end && (n = r.read(buf)) > 0) {
                out.append(buf, 0, n);
                if (out.length() > 12000) break;
            }
            boolean done = p.waitFor(1, TimeUnit.SECONDS);
            if (!done) p.destroy();
            o.code = done ? p.exitValue() : -1;
            o.text = out.length() > 6000 ? out.substring(out.length() - 6000) : out.toString();
            o.via = "sh";
            return o;
        } catch (Exception e) {
            o.error = "셸 실행 실패: " + e.getClass().getSimpleName() + ": " + e.getMessage();
            return o;
        }
    }

    /** 명령을 돌릴 작업 폴더: 결과물 폴더(project)를 기본으로 한다. */
    public static File workDir(Store store, String cwd) {
        if (cwd != null && cwd.trim().length() > 0 && cwd.startsWith("/")) {
            File f = new File(cwd.trim());
            if (f.isDirectory()) return f;
        }
        File w = store.projectDir();
        if (!w.exists()) w.mkdirs();
        return w;
    }

    private static String termuxCwd(String cwd) {
        if (cwd != null && cwd.trim().startsWith("/")) return cwd.trim();
        return null;
    }

    /** Termux 를 쓰려면 사용자가 해야 할 일(짧게). */
    public static String termuxHelp(Context c) {
        if (c == null) return " [해결] Termux 를 설치하고, 앱의 [Termux 설치] 안내를 따라 주세요.";
        if (!TermuxBridge.installed(c)) {
            return " [해결] Termux 를 설치하세요(F-Droid 버전). 앱의 '터미널 준비' 안내를 따르면 됩니다.";
        }
        if (!TermuxBridge.permitted(c)) {
            return " [해결] 설정 → 앱 → Pixel Agent Office → 권한 → 추가 권한 → 'Termux 에서 명령 실행'을 허용하세요.";
        }
        return " [해결] Termux 를 열어 `mkdir -p ~/.termux && echo 'allow-external-apps=true' >> ~/.termux/termux.properties` 를 실행한 뒤 Termux 를 완전히 종료하고 다시 여세요.";
    }
}
