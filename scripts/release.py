# -*- coding: utf-8 -*-
"""把打包好的 C 版 EXE 与使用说明 PDF 发布到 GitHub Releases（v1.2.0）。

注意：GitHub 会改写非 ASCII 的附件名，所以附件用英文名。
"""
import json
import os
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
TAG = "v1.2.0"
TITLE = "v1.2.0 报销单排版助手（C 版 · A4 两联 2 刀裁剪）"
BODY = (
    "Windows 桌面小工具单文件 exe（Windows 10/11 64 位，免装 Python）：\n\n"
    "- 发票 PDF / PNG → 自动适配 210 × 120 mm，支持批量导入、手动微调\n"
    "- 默认 A4 每页上下 2 份：上格 0–120 mm 贴纸顶、下格 177–297 mm 贴纸底，"
    "页眉页码在中间 57 mm 裁剪区；整页只需裁 2 刀（120 / 177 mm）\n"
    "- 支持批量合并导出、单个导出、分别导出和直接打印\n\n"
    "附件：\n"
    "- receipt-layout-assistant-v1.2.0.exe —— 主程序（下载后改不改名都不影响使用）\n"
    "- receipt-layout-assistant-user-manual-v1.2.0.pdf —— 使用说明\n\n"
    "源码与说明见仓库。首次运行如提示未知发布者，点“更多信息 → 仍要运行”；"
    "打印机如有不可打印边距，请在打印属性里选“无边距 / 满版”。"
)
ASSETS = [
    ("C版_报销单排版助手.exe", "receipt-layout-assistant-v1.2.0.exe"),
    (os.path.join("docs", "manual.pdf"), "receipt-layout-assistant-user-manual-v1.2.0.pdf"),
]
API = "https://api.github.com"

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def report(title, body):
    """把错误信息发到仓库 Issue，方便在外面排查（没权限就忽略）。"""
    if not TOKEN or not REPO:
        return
    data = json.dumps({"title": title, "body": body[:60000]}).encode("utf-8")
    req = urllib.request.Request(
        f"{API}/repos/{REPO}/issues",
        data=data,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "release-script",
        },
    )
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def call(method, url, data=None, content_type="application/json"):
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "release-script",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = None
    if data is not None:
        if content_type == "application/json":
            body = json.dumps(data).encode("utf-8")
        else:
            body = data
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def main():
    if not TOKEN or not REPO:
        raise RuntimeError("缺少 GITHUB_TOKEN / GITHUB_REPOSITORY 环境变量")
    for local, _ in ASSETS:
        if not os.path.exists(local):
            raise RuntimeError(f"缺少待发布文件: {local}")

    # 1. 清理同名的旧 Release（包括之前失败留下的草稿）
    st, rels = call("GET", f"{API}/repos/{REPO}/releases?per_page=100")
    if st == 200 and isinstance(rels, list):
        for r in rels:
            if r.get("tag_name") == TAG:
                st2, _ = call("DELETE", f"{API}/repos/{REPO}/releases/{r['id']}")
                print("清理旧 Release:", r["id"], "draft=" + str(r.get("draft")), st2, flush=True)
    st, _ = call("DELETE", f"{API}/repos/{REPO}/git/refs/tags/{TAG}")
    print("清理旧 tag:", st, flush=True)

    # 2. 新建 Release（tag 不存在会自动建）
    st, rel = call(
        "POST",
        f"{API}/repos/{REPO}/releases",
        {
            "tag_name": TAG,
            "target_commitish": "main",
            "name": TITLE,
            "body": BODY,
            "draft": False,
            "prerelease": False,
        },
    )
    print("创建 Release:", st, flush=True)
    if st != 201:
        raise RuntimeError(f"创建 Release 失败: {st} {rel}")
    upload_url = rel["upload_url"].split("{")[0]

    # 3. 逐个上传附件
    for local, remote in ASSETS:
        with open(local, "rb") as f:
            data = f.read()
        url = upload_url + "?name=" + urllib.parse.quote(remote)
        st, res = call("POST", url, data, "application/octet-stream")
        got = res.get("name") if isinstance(res, dict) else str(res)[:200]
        print("上传:", remote, "<-", local, "->", st, got, flush=True)
        if st != 201:
            raise RuntimeError(f"上传 {remote} 失败: {st} {res}")
    print("Release 发布完成", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        tb = traceback.format_exc()
        print(tb, flush=True)
        report("构建日志：发布 Release 失败", tb)
        sys.exit(1)