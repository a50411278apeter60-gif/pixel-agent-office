package com.pixelagents.office;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * DevTools — 목업 없는 실제 개발 도구.
 *
 *  · 파일 입출력: 자바가 직접 읽고 쓴다(따옴표·줄바꿈이 깨지지 않고, 권한 오류를 정확히 알려 준다)
 *  · 터미널·git·python·pip: Shell(Termux 우선 → 폰 셸)로 실제 실행한다
 *
 * 상대 경로는 모두 결과물 폴더(project/) 기준이라, 만든 파일이 [📁 결과물]에 바로 보인다.
 */
public final class DevTools {

    private DevTools() {}

    // 이름 | 설명 | 인자 {이름, 설명}
    private static final String[][] SPEC = {
        {"term_run", "터미널 명령을 실제로 실행합니다(Termux가 있으면 python·pip·git 사용 가능). 결과는 종료 코드와 출력.", "cmd|실행할 명령(여러 줄 가능)", "cwd|작업 폴더(비우면 project 폴더)"},
        {"write_file", "파일을 만들거나 통째로 덮어씁니다. 상대 경로는 project 폴더 기준. 코드를 만들 때 반드시 이 도구로 저장하세요.", "path|파일 경로(예: chatbot/index.html)", "content|파일 전체 내용"},
        {"append_file", "파일 끝에 내용을 덧붙입니다(없으면 새로 만듭니다).", "path|파일 경로", "content|덧붙일 내용"},
        {"read_file", "파일 내용을 읽습니다(최대 8000자).", "path|파일 경로"},
        {"list_dir", "폴더 안의 파일·폴더 목록을 보여 줍니다.", "path|폴더 경로(비우면 project 폴더)"},
        {"make_dir", "폴더를 만듭니다(중간 폴더 포함).", "path|폴더 경로"},
        {"delete_path", "파일 또는 폴더를 삭제합니다.", "path|삭제할 경로"},
        {"py_install", "Termux에 파이썬과 pip를 설치합니다(처음 한 번). 이미 있으면 버전만 확인합니다.", },
        {"py_run", "파이썬 코드를 실제로 실행하고 출력을 돌려줍니다. Termux 파이썬을 사용합니다.", "code|실행할 파이썬 코드"},
        {"py_file", "project 안의 파이썬 파일을 실행합니다.", "path|파이썬 파일 경로", "args|인자(선택)"},
        {"pip_install", "pip로 파이썬 패키지를 설치합니다.", "package|패키지 이름(공백으로 여러 개)"},
        {"pip_list", "설치된 pip 패키지 목록을 봅니다.", },
        {"git_init", "폴더에 git 저장소를 만듭니다.", "path|폴더(비우면 project 폴더)"},
        {"git_state", "git 상태와 최근 커밋을 봅니다.", "path|저장소 폴더"},
        {"git_save", "변경을 모두 스테이징하고 커밋합니다.", "path|저장소 폴더", "message|커밋 메시지"},
        {"git_clone", "원격 저장소를 복제합니다.", "url|저장소 주소", "dest|복제할 폴더 이름(선택)"},
        {"git_pull", "원격 변경을 가져옵니다.", "path|저장소 폴더"},
        {"git_push_remote", "커밋을 원격으로 올립니다(인증이 필요하면 실패 이유를 알려 줍니다).", "path|저장소 폴더"},
        {"git_diff", "변경 내용을 diff로 봅니다.", "path|저장소 폴더"},
        {"env_check", "실행 환경(Termux·python·pip·git·저장 위치)을 점검합니다.", },
    };

    public static int count() { return SPEC.length; }

    public static boolean handles(String name) {
        if (name == null) return false;
        for (int i = 0; i < SPEC.length; i++) if (SPEC[i][0].equals(name)) return true;
        return false;
    }

    // ── 모델에게 줄 함수 정의 ────────────────────────────────

    /** schemaJson 배열에 이어 붙일 항목들(앞에 쉼표 포함). */
    public static String schemaJson() {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < SPEC.length; i++) {
            String[] sp = SPEC[i];
            b.append(",{\"type\":\"function\",\"function\":{\"name\":").append(Api.jstr(sp[0]))
             .append(",\"description\":").append(Api.jstr(sp[1]))
             .append(",\"parameters\":{\"type\":\"object\",\"properties\":{");
            List<String> req = new ArrayList<String>();
            for (int k = 2; k < sp.length; k++) {
                String[] a = sp[k].split("\\|", 2);
                if (k > 2) b.append(',');
                b.append(Api.jstr(a[0])).append(":{\"type\":\"string\",\"description\":")
                 .append(Api.jstr(a.length > 1 ? a[1] : a[0])).append('}');
                if (a.length > 1 && a[1].indexOf("선택") < 0 && a[1].indexOf("비우면") < 0) req.add(a[0]);
            }
            b.append("},\"required\":[");
            for (int k = 0; k < req.size(); k++) { if (k > 0) b.append(','); b.append(Api.jstr(req.get(k))); }
            b.append("]}}}");
        }
        return b.toString();
    }

    /** 카탈로그(JSON 목록) 항목들(앞에 쉼표 포함). */
    public static String catalogJson() {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < SPEC.length; i++) {
            b.append(",{\"name\":").append(Api.jstr(SPEC[i][0]))
             .append(",\"desc\":").append(Api.jstr(SPEC[i][1])).append(",\"cmd\":\"(실제 실행)\",\"args\":[]}");
        }
        return b.toString();
    }

    // ── 실행 ────────────────────────────────────────────────

    private static String arg(Map<String, Object> a, String k) {
        Object v = a == null ? null : a.get(k);
        if (v == null) return "";
        String s = String.valueOf(v);
        // 안내용 글자가 그대로 들어오는 경우를 비운다
        String t = s.trim();
        if (t.equals("값") || t.equals("예") || t.equals("선택") || t.equals("없음") || t.equals("null")) return "";
        return s;
    }

    /** project 기준 절대 경로. project 밖으로 나가는 ../ 는 막는다. */
    private static File resolve(Store st, String path) {
        File base = st.projectDir();
        String p = path == null ? "" : path.trim();
        if (p.length() == 0) return base;
        File f = p.startsWith("/") ? new File(p) : new File(base, p);
        try {
            String bc = base.getCanonicalPath();
            String fc = f.getCanonicalPath();
            // 절대 경로를 명시한 경우(/sdcard/… 등)는 허용, 상대 경로의 ../ 탈출만 막는다
            if (!p.startsWith("/") && !(fc.equals(bc) || fc.startsWith(bc + "/"))) return null;
        } catch (Exception e) { return null; }
        return f;
    }

    public static String execute(Store st, String name, Map<String, Object> a, int agentId) {
        try {
            if (name.equals("write_file") || name.equals("append_file")) return writeFile(st, name, a);
            if (name.equals("read_file")) return readFile(st, a);
            if (name.equals("list_dir")) return listDir(st, a);
            if (name.equals("make_dir")) return makeDir(st, a);
            if (name.equals("delete_path")) return deletePath(st, a);
            if (name.equals("env_check")) return envCheck(st);
            return terminal(st, name, a);
        } catch (Throwable t) {
            return "실행 실패(" + name + "): " + t.getClass().getSimpleName() + ": " + t.getMessage();
        }
    }

    private static String writeFile(Store st, String name, Map<String, Object> a) {
        String path = arg(a, "path");
        if (path.length() == 0) return "저장하지 못했습니다: path(파일 경로)가 비어 있습니다.";
        File f = resolve(st, path);
        if (f == null) return "저장하지 못했습니다: project 폴더 밖으로 나가는 경로는 쓸 수 없습니다.";
        String content = a.get("content") == null ? "" : String.valueOf(a.get("content"));
        boolean append = name.equals("append_file");
        try {
            File parent = f.getParentFile();
            if (parent != null && !parent.exists() && !parent.mkdirs()) {
                return "저장하지 못했습니다: 폴더를 만들 수 없습니다(" + parent.getAbsolutePath() + "). "
                    + permHint(st);
            }
            FileOutputStream out = new FileOutputStream(f, append);
            out.write(content.getBytes("UTF-8"));
            out.close();
            if (!f.isFile()) return "저장 확인 실패: 파일이 만들어지지 않았습니다. " + permHint(st);
            return (append ? "덧붙였습니다" : "저장했습니다") + ": " + f.getAbsolutePath()
                + " (" + f.length() + "바이트)";
        } catch (java.io.IOException e) {
            return "저장하지 못했습니다: " + e.getMessage() + " (" + f.getAbsolutePath() + "). " + permHint(st);
        }
    }

    private static String permHint(Store st) {
        try {
            if (Store.CTX != null && !Perms.canWritePublic(Store.CTX)) {
                return "저장소 권한이 없어 앱 전용 폴더를 쓰고 있습니다. 하단의 [권한 설정]에서 '모든 파일 접근'을 허용하세요.";
            }
        } catch (Throwable t) { /* 무시 */ }
        return "";
    }

    private static String readFile(Store st, Map<String, Object> a) throws java.io.IOException {
        File f = resolve(st, arg(a, "path"));
        if (f == null) return "읽지 못했습니다: project 폴더 밖 경로입니다.";
        if (!f.isFile()) return "읽지 못했습니다: 파일이 없습니다(" + f.getAbsolutePath() + ").";
        byte[] raw = new byte[(int) Math.min(f.length(), 24000)];
        FileInputStream in = new FileInputStream(f);
        int got = 0;
        while (got < raw.length) { int r = in.read(raw, got, raw.length - got); if (r <= 0) break; got += r; }
        in.close();
        String t = new String(raw, 0, got, "UTF-8");
        if (t.length() > 8000) t = t.substring(0, 8000) + "\n…(이후 생략, 전체 " + f.length() + "바이트)";
        return f.getAbsolutePath() + " (" + f.length() + "바이트)\n" + t;
    }

    private static String listDir(Store st, Map<String, Object> a) {
        File d = resolve(st, arg(a, "path"));
        if (d == null) return "목록을 볼 수 없습니다: project 폴더 밖 경로입니다.";
        if (!d.isDirectory()) return "폴더가 아닙니다: " + d.getAbsolutePath();
        File[] fs = d.listFiles();
        if (fs == null || fs.length == 0) return d.getAbsolutePath() + " — 비어 있습니다.";
        java.util.Arrays.sort(fs);
        StringBuilder b = new StringBuilder(d.getAbsolutePath()).append('\n');
        for (int i = 0; i < fs.length && i < 200; i++) {
            b.append(fs[i].isDirectory() ? "[폴더] " : "[파일] ").append(fs[i].getName());
            if (fs[i].isFile()) b.append("  (").append(fs[i].length()).append("바이트)");
            b.append('\n');
        }
        return b.toString();
    }

    private static String makeDir(Store st, Map<String, Object> a) {
        File d = resolve(st, arg(a, "path"));
        if (d == null) return "폴더를 만들 수 없습니다: project 폴더 밖 경로입니다.";
        boolean ok = d.isDirectory() || d.mkdirs();
        return ok ? "폴더 준비됨: " + d.getAbsolutePath() : "폴더를 만들지 못했습니다: " + d.getAbsolutePath() + ". " + permHint(st);
    }

    private static String deletePath(Store st, Map<String, Object> a) {
        String p = arg(a, "path");
        if (p.length() == 0) return "삭제하지 않았습니다: 경로가 비어 있습니다.";
        File f = resolve(st, p);
        if (f == null) return "삭제하지 않았습니다: project 폴더 밖 경로입니다.";
        if (f.equals(st.projectDir())) return "삭제하지 않았습니다: project 폴더 자체는 지울 수 없습니다.";
        if (!f.exists()) return "이미 없습니다: " + f.getAbsolutePath();
        int n = deleteTree(f);
        return "삭제했습니다: " + f.getAbsolutePath() + " (" + n + "개)";
    }

    private static int deleteTree(File f) {
        int n = 0;
        File[] kids = f.isDirectory() ? f.listFiles() : null;
        if (kids != null) for (int i = 0; i < kids.length; i++) n += deleteTree(kids[i]);
        if (f.delete()) n++;
        return n;
    }

    private static String envCheck(Store st) {
        StringBuilder b = new StringBuilder();
        android.content.Context c = Store.CTX;
        b.append("저장 위치: ").append(st.projectRootLabel()).append('\n');
        if (c == null) {
            b.append("Termux: 확인 불가(앱이 실행 중일 때만 점검할 수 있습니다)\n");
            return b.toString();
        }
        b.append("저장소 권한: ").append(Perms.canWritePublic(c) ? "허용됨(공용 project 폴더 사용)" : "없음(앱 전용 폴더 사용)").append('\n');
        boolean inst = TermuxBridge.installed(c);
        b.append("Termux 설치: ").append(inst ? "예" : "아니오").append('\n');
        if (inst) {
            b.append("Termux 명령 권한: ").append(TermuxBridge.permitted(c) ? "허용됨" : "없음").append('\n');
            if (TermuxBridge.permitted(c)) {
                b.append("Termux 점검:\n").append(TermuxBridge.probe(c));
            }
        }
        if (!inst || !TermuxBridge.permitted(c)) b.append(Shell.termuxHelp(c));
        return b.toString();
    }

    // ── 터미널·파이썬·pip·git ────────────────────────────────

    private static String q(String s) {
        return "'" + (s == null ? "" : s).replace("'", "'\"'\"'") + "'";
    }

    /** 저장소 폴더(상대 경로는 project 기준)를 셸 인자로 만든다. */
    private static String repo(Store st, Map<String, Object> a) {
        File d = resolve(st, arg(a, "path"));
        return d == null ? null : d.getAbsolutePath();
    }

    private static String terminal(Store st, String name, Map<String, Object> a) {
        String cmd;
        String cwd = null;
        if (name.equals("term_run")) {
            cmd = arg(a, "cmd");
            if (cmd.trim().length() == 0) return "실행하지 않았습니다: cmd(명령)가 비어 있습니다.";
            String c = arg(a, "cwd");
            if (c.length() > 0) { File d = resolve(st, c); cwd = d == null ? null : d.getAbsolutePath(); }
        } else if (name.equals("py_install")) {
            cmd = "command -v python >/dev/null 2>&1 || pkg install -y python; python --version; pip --version";
        } else if (name.equals("py_run")) {
            String code = a.get("code") == null ? "" : String.valueOf(a.get("code"));
            if (code.trim().length() == 0) return "실행하지 않았습니다: code(파이썬 코드)가 비어 있습니다.";
            // 코드를 임시 파일로 저장한 뒤 실행(따옴표·줄바꿈 안전)
            File tmp = new File(st.projectDir(), ".run_" + System.currentTimeMillis() + ".py");
            try {
                FileOutputStream o = new FileOutputStream(tmp); o.write(code.getBytes("UTF-8")); o.close();
            } catch (java.io.IOException e) { return "코드를 저장하지 못했습니다: " + e.getMessage() + " " + permHint(st); }
            cmd = "cd " + q(st.projectDir().getAbsolutePath()) + " && python " + q(tmp.getAbsolutePath())
                + "; rc=$?; rm -f " + q(tmp.getAbsolutePath()) + "; exit $rc";
        } else if (name.equals("py_file")) {
            File f = resolve(st, arg(a, "path"));
            if (f == null || !f.isFile()) return "실행하지 않았습니다: 파이썬 파일이 없습니다.";
            cmd = "cd " + q(f.getParentFile().getAbsolutePath()) + " && python " + q(f.getAbsolutePath()) + " " + arg(a, "args");
        } else if (name.equals("pip_install")) {
            String pk = arg(a, "package");
            if (pk.trim().length() == 0) return "설치하지 않았습니다: package 가 비어 있습니다.";
            if (!pk.matches("[A-Za-z0-9_.,=<>!~\\[\\] -]+")) return "설치하지 않았습니다: 패키지 이름에 허용되지 않는 문자가 있습니다.";
            cmd = "pip install " + pk;
        } else if (name.equals("pip_list")) {
            cmd = "pip list";
        } else if (name.equals("git_clone")) {
            String url = arg(a, "url");
            if (url.length() == 0) return "복제하지 않았습니다: url 이 비어 있습니다.";
            String dest = arg(a, "dest");
            cmd = "cd " + q(st.projectDir().getAbsolutePath()) + " && git clone " + q(url) + (dest.length() > 0 ? " " + q(dest) : "");
        } else {
            String r = repo(st, a);
            if (r == null) return "실행하지 않았습니다: project 폴더 밖 경로입니다.";
            if (name.equals("git_init")) cmd = "mkdir -p " + q(r) + " && cd " + q(r) + " && git init && git status --short | head -20";
            else if (name.equals("git_state")) cmd = "cd " + q(r) + " && git status --short --branch && echo --- && git log --oneline -n 8";
            else if (name.equals("git_save")) {
                String msg = arg(a, "message");
                if (msg.length() == 0) msg = "업무 결과물 저장";
                cmd = "cd " + q(r) + " && git add -A && git -c user.name='Pixel Agent' -c user.email='agent@pixel.local' commit -m " + q(msg) + " && git log --oneline -n 3";
            }
            else if (name.equals("git_pull")) cmd = "cd " + q(r) + " && git pull --ff-only";
            else if (name.equals("git_push_remote")) cmd = "cd " + q(r) + " && git push";
            else if (name.equals("git_diff")) cmd = "cd " + q(r) + " && git diff --stat && git diff | head -150";
            else return "알 수 없는 도구입니다: " + name;
        }
        Shell.Out o = Shell.run(st, cmd, cwd);
        if (o.error != null) return "실행하지 못했습니다(" + name + "): " + o.error;
        return "명령: " + firstLine(cmd) + "\n실행 환경: " + (o.via.equals("termux") ? "Termux" : "폰 기본 셸")
            + "\n종료 코드: " + o.code + "\n출력:\n" + (o.text.length() == 0 ? "(출력 없음)" : o.text);
    }

    private static String firstLine(String s) {
        String t = s.trim();
        int i = t.indexOf('\n');
        if (i >= 0) t = t.substring(0, i) + " …";
        return t.length() > 200 ? t.substring(0, 200) + "…" : t;
    }
}
