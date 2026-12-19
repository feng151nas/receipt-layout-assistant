# 报销单排版助手（C 版）

一个自用的 Windows 桌面小工具：把发票 PDF、PNG 或常见图片拖进程序，自动保持比例放大到最合适的大小装入 **210 × 120 mm** 报销单区域；支持批量导入、手动微调、批量导出 A4 PDF（带裁剪线）和直接调用打印机打印。

默认 A4 每页上下放 2 份：**上格 0–120 mm 贴纸顶、下格 177–297 mm 贴纸底，上下边距都是 0**；页眉和页码放在中间 57 mm 裁剪区，打印后只需裁 **2 刀**（沿距纸顶 120 / 177 mm 两条线）。

## 下载

到 [Releases](https://github.com/feng151nas/receipt-layout-assistant/releases/latest) 下载最新版：

| 下载文件 | 说明 | 大小 |
| --- | --- | --- |
| `receipt-layout-assistant-v1.2.0.exe` | 主程序：单文件绿色版，Windows 10/11 64 位，免装 Python | 约 121 MB |
| `receipt-layout-assistant-user-manual-v1.2.0.pdf` | C 版使用说明 | 约 128 KB |

> 附件名用英文是因为 GitHub 会改写中文附件名；下载后改不改名都不影响使用。
> 首次运行 Windows 可能提示“未知发布者”，点“更多信息 → 仍要运行”即可。
> 两联上下都贴纸边，打印机若有 3–5 mm 不可打印边距，请在打印属性里选“无边距 / 满版”。

## 界面预览

![主界面](docs/preview.png)

![两联导出第 1 页预览](docs/preview-2up.png)

## 功能

- **自动适配**：保持原始宽高比，`scale = min(210 ÷ 宽, 120 ÷ 高)`；横版保持正向，竖版自动顺时针旋转 90°。
- **输入格式**：PDF、PNG、JPG/JPEG、BMP、WebP、TIF/TIFF；多页 PDF 按页拆成多条；同一文件不重复加入。
- **手动调整**：旋转 0°/90°/180°/270°、缩放 40%–250%、水平/垂直偏移、鼠标拖动微调、一键恢复自动适配。
- **批量导出**：合并为一个 A4 PDF（每页 2 份，或切换每页 1 份）；也可单个导出、逐个分别导出，重名自动加序号。
- **两刀版式**：两联上格 0–120 mm、下格 177–297 mm；中间 120–177 mm 裁剪带印页眉与页码，导出只有 120、177 mm 两条横向裁剪线。单份 / 每页 1 份居中 88.5–208.5 mm，也是 2 刀。
- **直接打印**：QtPrintSupport 系统打印对话框选打印机；锁定 A4 纵向、满页 100%，按 300 DPI 逐页发送；支持 Ctrl+P。
- **文件保护**：PDF 保持矢量嵌入；图片自动 EXIF 转正、透明底铺白；超出槽位部分自动裁切；加密或损坏的 PDF 跳过并提示。
- **本地处理**：全程本机运行，不联网、不上传文件。

详细说明见 [docs/manual.md](docs/manual.md)。

## 从源码运行与打包

```powershell
# 安装依赖（Python 3.12）
pip install -r 源代码/requirements.txt

# 直接运行源码
python 源代码/main.py

# 单元测试（17 项）
python -m unittest discover -s 源代码/tests -v

# 无界面自检
python 源代码/main.py --self-test D:\check

# 重新打包单文件 EXE（输出到仓库根目录）
pwsh -File 源代码/build_exe.ps1
```

推送到 `main` 分支后，GitHub Actions 会自动在 Windows 环境运行单元测试、打包 EXE、执行 34 项内置自检，并把 EXE 和使用说明 PDF 发布到 Releases（见 `.github/workflows/build-release.yml`）。

## 目录结构

```text
.
├─ .github/workflows/build-release.yml   自动测试、打包并发布 Release
├─ scripts/                              CI 引导与 Release 上传脚本
├─ 源代码/                                完整 Python 源码、测试与打包脚本
├─ docs/                                 使用说明与界面预览图
├─ LICENSE                               MIT
└─ README.md
```

## 许可

[MIT](LICENSE)