"""知衡三人协作助手。每人使用独立克隆，共同维护 main。"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import webbrowser
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "chuanshuozhongdeshen3-hub/ais"
URL = "https://github.com/" + REPO


def git(*args, capture=False):
    p = subprocess.run(["git", "--no-pager", "-c", "core.quotepath=false", *args],
                       stdout=subprocess.PIPE if capture else None, check=True)
    if capture:
        return p.stdout.decode("utf-8").rstrip("\r\n")


def read(*args):
    return git(*args, capture=True)


def confirm(prompt):
    if input(prompt + " [y/N] ").strip().lower() != "y":
        raise SystemExit("已取消，已有本地文件和提交保留。")


def check_repo():
    allowed = {URL, f"git@github.com:{REPO}", f"ssh://git@github.com/{REPO}"}
    for opts in [(), ("--push",)]:
        urls = read("remote", "get-url", *opts, "--all", "origin").splitlines()
        if len(urls) != 1 or urls[0].removesuffix(".git") not in allowed:
            raise ValueError("origin 与团队仓库不符，请核对 git remote -v。")
    if read("branch", "--show-current") != "main":
        raise ValueError("请在 ais 的 main 上运行。助手不会自动切换分支。")


def idle():
    for state in ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
                  "rebase-merge", "sequencer", "BISECT_LOG"]:
        if Path(read("rev-parse", "--git-path", state)).exists():
            raise ValueError("有未完成的 Git 操作。请按 git status 处理。")


def clean():
    idle()
    if read("status", "--porcelain", "-uall"):
        git("status", "-sb")
        raise ValueError("有未提交文件，已停止同步。用 03 保存拟提交的内容。")


def fetch():
    git("fetch", "origin", "refs/heads/main:refs/remotes/origin/main")


def overview():
    fetch()
    git("status", "-sb")
    print("团队新提交（最多 15 条）", flush=True)
    git("log", "--oneline", "-15", "HEAD..origin/main")
    print("本地待上传提交", flush=True)
    git("log", "--oneline", "origin/main..HEAD")


def initialize():
    for key in ("user.name", "user.email"):
        if not read("config", "--default", "", "--get", key):
            raise ValueError(f"请按照协作说明配置 {key}。")
    git("--version")
    print(sys.version, flush=True)
    subprocess.run(["node", "--version"], check=True)
    overview()
    print("检查完成。开始工作前运行 02。")


def sync():
    clean()
    fetch()
    if read("rev-list", "HEAD..origin/main"):
        git("log", "--oneline", "-15", "HEAD..origin/main")
        if read("rev-list", "origin/main..HEAD"):
            confirm("双方均有提交，尝试在本地合并？遇到冲突会停止")
            git("merge", "--no-edit", "origin/main")
        else:
            git("merge", "--ff-only", "origin/main")
    git("status", "-sb")


def check_files(paths):
    for path in paths:
        lower = Path(path).name.lower()
        if (path.startswith(("交付/", ".work/")) or
                (lower.startswith(".env") and lower != ".env.example") or
                re.search(r"\.(sqlite.*|db|pem|key|pfx|gguf|safetensors|exe|zip)$", lower)):
            raise ValueError(f"常规提交不接受此文件，请单独核查：{path}")


def save():
    raw = read("status", "--porcelain=v1", "--no-renames", "-z", "-uall")
    if not raw:
        return
    if not read("diff", "--cached", "--name-only", "-z"):
        rows = [s for s in raw.split("\0") if s]
        for i, row in enumerate(rows, 1):
            print(f"{i:3} {row}")
        ids = input("输入文件编号（空格分隔，重命名选新旧两项，回车取消）：").split()
        if not ids or not all(n.isdecimal() and 1 <= int(n) <= len(rows) for n in ids):
            raise ValueError("未选择有效文件。")
        paths = [rows[int(i)-1][3:] for i in ids]
        check_files(paths)
        git("--literal-pathspecs", "add", "--", *paths)
    else:
        print("已有暂存内容，本次只提交暂存区。", flush=True)
    check_files(read("diff", "--cached", "--no-renames", "--name-only", "-z").split("\0")[:-1])
    git("diff", "--cached", "--stat")
    git("diff", "--cached", "--check")
    msg = input("核对后输入提交说明（回车取消，保留暂存）：").strip()
    if not msg:
        raise ValueError("已取消提交。")
    git("commit", "-m", msg)


def test(cwd=ROOT):
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "src", "-v"],
                   cwd=cwd, check=True)
    subprocess.run(["node", "--test", "src/test_ledger.cjs"], cwd=cwd, check=True)


def verify_commit(sha):
    # 只测试待推送提交，未选文件与本地数据库不会进入临时目录。
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "source.zip"
        git("archive", "--format=zip", "-o", str(archive), sha, "src")
        with zipfile.ZipFile(archive) as z:
            z.extractall(temp)
        test(temp)


def submit():
    idle()
    save()
    fetch()
    if read("rev-list", "HEAD..origin/main"):
        raise ValueError("同事有新提交，本地工作已保留。请在工作区干净后执行 02，再运行 03。")
    sha = read("rev-parse", "HEAD")
    if sha == read("rev-parse", "origin/main"):
        print("没有待上传的提交。")
        return
    pending = "origin/main.." + sha
    git("log", "--oneline", pending)
    git("diff", "--stat", "origin/main", sha)
    check_files(read("log", "--format=", "--name-only", "--no-renames", "-z", pending).split("\0"))
    confirm("确认全部待上传提交均可公开？测试通过后将直接推送到 main")
    verify_commit(sha)
    if read("rev-parse", "HEAD") != sha:
        raise ValueError("测试期间本地提交发生变化，请重新运行 03。")
    git("push", "origin", sha + ":refs/heads/main")


def release():
    clean()
    fetch()
    sha = read("rev-parse", "HEAD")
    if sha != read("rev-parse", "origin/main"):
        raise ValueError("本地与远端不一致，请先同步并核对。")
    git("log", "-1", "--oneline")
    tag = input("仅负责人操作。输入已验收版本号（如 v3.2.0）：").strip()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or read("tag", "--list", tag):
        raise ValueError("版本号无效或已存在。")
    if read("ls-remote", "--tags", "origin", "refs/tags/" + tag):
        raise ValueError("远端已存在此版本。")
    confirm(f"确认测试通过后给提交 {sha[:10]} 创建并公开推送标签 {tag} 吗？")
    verify_commit(sha)
    fetch()
    if sha != read("rev-parse", "origin/main") or sha != read("rev-parse", "HEAD"):
        raise ValueError("测试期间版本变化，请重新核对。")
    git("tag", "-a", tag, sha, "-m", "知衡 " + tag)
    git("push", "origin", "refs/tags/" + tag)
    link = URL + "/releases/new?tag=" + tag
    print("请在网页检查附件并完成发布", link)
    webbrowser.open(link)


def main():
    actions = dict(init=initialize, sync=sync, submit=submit, status=overview,
                   test=test, release=release)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    action = parser.parse_args().action
    os.chdir(ROOT)
    if action != "test":
        check_repo()
        print(f"目录 {ROOT}   分支 main", flush=True)
    actions[action]()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, EOFError, KeyboardInterrupt) as exc:
        print(f"操作已停止。{exc}\n请核对以上提示及 git status。", file=sys.stderr)
        sys.exit(1)
