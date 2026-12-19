# -*- coding: utf-8 -*-
"""首次运行时还原完整源码与文档。

GitHub 接口只能直接写文本文件，所以先把含二进制资源（图标、PDF、PNG）的
源码包上传到中转地址；首次工作流运行下载、校验 SHA256、解压回仓库并提交。
提交后仓库本身即包含全部源码，后续运行会自动跳过本步骤。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import traceback
import urllib.request

URL = "https://aka.doubaocdn.com/s/3BamKUbzhN"
SHA256 = "8A2BC26B9BE59B94A8F087291D1D0292168C78DE9C2702B0DACE046D46E6F446"
MARKER = os.path.join("源代码", "main.py")
ALLOWED_PREFIXES = ("源代码/", "docs/")


for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def report(title, body):
    """把错误信息发到仓库 Issue，方便在外面排查（没权限就忽略）。"""
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    data = json.dumps({"title": title, "body": body[:60000]}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "restore-script",
        },
    )
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout, flush=True)
    if r.stderr:
        print(r.stderr, flush=True)
    if r.returncode != 0:
        raise RuntimeError(f"命令失败({r.returncode}): {' '.join(cmd)}")


def main():
    if os.path.exists(MARKER):
        print("源码已存在，跳过还原", flush=True)
        return

    pkg_dir = "_payload"
    shutil.rmtree(pkg_dir, ignore_errors=True)
    os.makedirs(pkg_dir, exist_ok=True)
    pkg = os.path.join(pkg_dir, "payload.tar.gz")
    print("下载发布包...", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(pkg, "wb") as f:
        shutil.copyfileobj(resp, f)
    h = hashlib.sha256(open(pkg, "rb").read()).hexdigest().upper()
    print("sha256:", h, "大小:", os.path.getsize(pkg), flush=True)
    if h != SHA256:
        raise RuntimeError(f"源码包校验失败: {h}")

    members = []
    with tarfile.open(pkg, "r:gz") as tf:
        print("包内文件:", tf.getnames(), flush=True)
        for m in tf.getmembers():
            name = m.name.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                raise RuntimeError(f"非法路径: {name}")
            if name.startswith(ALLOWED_PREFIXES) or name in ("源代码", "docs"):
                members.append(m)
        tf.extractall(".", members=members, filter="data")
    shutil.rmtree(pkg_dir, ignore_errors=True)
    if not os.path.exists(MARKER):
        raise RuntimeError("还原后未找到 源代码/main.py")

    run("git", "config", "user.name", "github-actions[bot]")
    run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    run("git", "add", "-A")
    run("git", "commit", "-m", "feat: 补充 C 版源代码、使用说明与预览图")
    run("git", "push")
    print("源码已还原并提交", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        tb = traceback.format_exc()
        print(tb, flush=True)
        report("构建日志：还原源码失败", tb)
        sys.exit(1)