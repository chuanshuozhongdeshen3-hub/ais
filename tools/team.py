"""知衡团队 Git 助手。所有写入操作均由用户显式选择。"""
import argparse
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWNER = "chuanshuozhongdeshen3-hub"
MEMBERS = (OWNER, "efghgdry", "member3")
URL = f"https://github.com/{OWNER}/ais"


def git(*args, capture=False):
    proc = subprocess.run(["git", "-c", "core.quotepath=false", *args],
                          stdout=subprocess.PIPE if capture else None, check=True)
    if capture:
        return proc.stdout.decode("utf-8").rstrip("\r\n")


def read(*args):
    return git(*args, capture=True)


def branch():
    return read("branch", "--show-current")


def confirm(prompt):
    if input(prompt + " [y/N] ").strip().lower() != "y":
        raise SystemExit("已取消，未执行下一步。")


def check_origin():
    allowed = {URL, f"git@github.com:{OWNER}/ais", f"ssh://git@github.com/{OWNER}/ais"}
    for opts in [(), ("--push",)]:
        urls = read("remote", "get-url", *opts, "--all", "origin").splitlines()
        if len(urls) != 1 or urls[0].removesuffix(".git") not in allowed:
            raise ValueError("origin 与团队仓库不匹配，请先核对 git remote -v。")


def idle():
    for state in ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
                  "rebase-merge", "sequencer", "BISECT_LOG"]:
        if Path(read("rev-parse", "--git-path", state)).exists():
            raise ValueError("有未完成的 Git 操作。先运行 git status 按提示处理。")


def clean():
    idle()
    if read("status", "--porcelain"):
        git("status", "-sb")
        raise ValueError("有未提交文件，请先保存工作再同步或切换分支。")


def member():
    name = read("config", "--local", "--default", "", "--get", "ais.member")
    if name not in MEMBERS:
        raise ValueError("请先执行 01 初始化。")
    return name


def personal():
    name = "dev/" + member()
    if branch() != name:
        raise ValueError(f"仅能操作自己的 {name}。请从个人工作目录运行。")
    return name


def initialize():
    clean()
    git("fetch", "origin")
    for i, name in enumerate(MEMBERS, 1):
        print(i, name)
    choice = input("请选择自己对应的编号，第三位成员选 3：").strip()
    if choice not in ("1", "2", "3"):
        raise ValueError("编号无效。")
    name = MEMBERS[int(choice) - 1]
    previous = read("config", "--local", "--default", "", "--get", "ais.member")
    if previous and previous != name:
        raise ValueError(f"此仓库已绑定 {previous}。不同成员应分别克隆。")
    target = "dev/" + name
    if branch() not in ("main", "develop", target):
        raise ValueError("请从新克隆的 main 或本人分支运行。")
    read("rev-parse", "--verify", "refs/remotes/origin/" + target)
    confirm(f"将这个本地仓库绑定到 {target} 并切换当前目录，确认吗？")
    if read("branch", "--list", target):
        git("switch", target)
        git("merge", "--ff-only", "origin/" + target)
    else:
        git("switch", "--track", "origin/" + target)
    git("config", "--local", "ais.member", name)
    print("个人目录已就绪。下一步运行 02 同步。")


def sync():
    clean()
    current = branch()
    if current not in ("main", "develop"):
        personal()
    git("fetch", "origin")
    if current in ("main", "develop") and read("rev-list", f"origin/{current}..HEAD"):
        raise ValueError("共享分支有本地提交，请先保存到独立分支并核对。")
    git("merge", "--ff-only", "origin/" + current)
    if current.startswith("dev/"):
        print("正在合入公共测试分支。若出现冲突，请按协作说明处理。", flush=True)
        git("merge", "--no-edit", "origin/develop")
    git("status", "-sb")


def changed():
    # 使用 NUL 分隔，包含空格及中文的路径无需额外转义。
    raw = read("status", "--porcelain=v1", "--no-renames", "-z", "-uall")
    return [(s[:2], s[3:]) for s in raw.split("\0") if s]


def check_files(paths):
    for path in paths:
        f = Path(path)
        lower = f.name.lower()
        if (path.startswith(("交付/", ".work/")) or
                (lower.startswith(".env") and lower != ".env.example") or
                re.search(r"\.(sqlite.*|db|pem|key|pfx|gguf|safetensors|exe|zip)$", lower)):
            raise ValueError(f"常规提交不接受此文件，请单独核查：{path}")


def submit():
    idle()
    target = personal()
    git("fetch", "origin")
    if read("rev-list", "--count", f"HEAD..origin/{target}") != "0":
        raise ValueError("远端个人分支有新提交。先单独保存本地改动，再执行 02。")
    rows = changed()
    if rows:
        git("status", "--short")
        if not read("diff", "--cached", "--name-only", "-z"):
            for i, (state, path) in enumerate(rows, 1):
                print(f"{i:3} {state} {path}")
            ids = input("输入要提交的文件编号（空格分隔，回车取消）：").split()
            if not ids or not all(n.isdecimal() and 1 <= int(n) <= len(rows) for n in ids):
                raise ValueError("未选择有效文件。")
            paths = [rows[int(i)-1][1] for i in ids]
            check_files(paths)
            git("--literal-pathspecs", "add", "--", *paths)
        else:
            print("已有暂存内容，本次只提交暂存区。")
        check_files(read("diff", "--cached", "--no-renames", "--name-only", "-z").split("\0")[:-1])
        git("diff", "--cached", "--stat")
        git("diff", "--cached", "--check")
        msg = input("确认暂存内容后输入提交说明（回车取消，保留暂存）：").strip()
        if not msg:
            raise ValueError("已取消提交。")
        git("commit", "-m", msg)
    if not read("rev-list", f"origin/{target}..HEAD"):
        print("没有待推送的提交。")
        return
    git("log", "--oneline", f"origin/{target}..HEAD")
    git("diff", "--stat", "origin/" + target, "HEAD")
    confirm(f"确认所有待推送提交均可公开到 {target} 吗？")
    git("push", "origin", "HEAD:refs/heads/" + target)
    if read("rev-list", f"origin/develop..HEAD"):
        page(f"/compare/develop...{target}?expand=1")


def page(path):
    print("请在浏览器中核对并完成操作：", URL + path)
    if input("现在打开链接吗？[y/N] ").strip().lower() == "y":
        webbrowser.open(URL + path)


def overview():
    git("fetch", "origin")
    git("status", "-sb")
    git("worktree", "list")
    for target in ["dev/" + name for name in MEMBERS] + ["develop"]:
        base = "main" if target == "develop" else "develop"
        print(f"\n{target} 尚未合入 {base} 的提交（最近 10 条）", flush=True)
        git("log", "--oneline", "-10", f"origin/{base}..origin/{target}")


def test():
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "src", "-v"], check=True)
    subprocess.run(["node", "--test", "src/test_ledger.cjs"], check=True)


def release():
    if member() != OWNER:
        raise ValueError("请联系负责人操作发布。")
    clean()
    git("fetch", "origin", "--tags")
    if branch() == "develop":
        if read("rev-parse", "HEAD") != read("rev-parse", "origin/develop"):
            raise ValueError("请先同步 develop。")
        if not read("diff", "--name-only", "origin/main", "origin/develop"):
            raise ValueError("没有需要发布的文件变化。")
        git("diff", "--stat", "origin/main", "origin/develop")
        test()
        page("/compare/main...develop?expand=1")
    elif branch() == "main":
        sha = read("rev-parse", "HEAD")
        if sha != read("rev-parse", "origin/main"):
            raise ValueError("请先同步 main。")
        git("log", "-1", "--oneline")
        tag = input("已合并并验收的版本号（如 v3.2.0）：").strip()
        if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or read("tag", "--list", tag):
            raise ValueError("版本号无效或已存在。")
        test()
        confirm(f"确认给正式提交 {sha[:10]} 创建并公开推送标签 {tag} 吗？")
        git("tag", "-a", tag, sha, "-m", "知衡 " + tag)
        git("push", "origin", "refs/tags/" + tag)
        page("/releases/new?tag=" + tag)
    else:
        raise ValueError("先在 develop 目录发起发布申请，合并后在 main 目录打标签。")


def main():
    actions = dict(init=initialize, sync=sync, submit=submit, status=overview,
                   test=test, release=release)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    action = parser.parse_args().action
    os.chdir(ROOT)
    if action != "test":
        check_origin()
        print(f"目录 {ROOT}   当前分支 {branch()}", flush=True)
    actions[action]()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, EOFError, KeyboardInterrupt) as exc:
        print(f"操作已停止。{exc}\n请核对以上提示及 git status。", file=sys.stderr)
        sys.exit(1)
