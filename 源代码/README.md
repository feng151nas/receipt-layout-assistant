# 报销单排版助手 C 版 · 源代码说明

版本 v1.2.0：在 v1.1.0 基础上把两联上格也贴到 A4 纸顶（上下边距均为 0），并把页眉与页码挪进中间 57 mm 裁剪区；整页裁剪由 3 刀减为 2 刀（120 / 177 mm 两条线）。

## 目录结构

```
源代码/
├─ main.py                     程序入口（GUI + --self-test 命令行自检）
├─ requirements.txt            依赖清单（Python 3.12）
├─ build_exe.ps1               一键打包单文件 EXE（C版_报销单排版助手.exe）
├─ assets/
│  ├─ app.ico                  应用图标
│  └─ app_icon.png             应用图标 PNG
├─ receipt_layout/
│  ├─ engine.py                排版、适配、旋转、裁切、A4 两联 PDF 导出
│  ├─ printing.py              直接打印（系统打印对话框 + QPrinter 逐页发送）
│  ├─ main_window.py           主窗口、队列、预览联动、导出与打印流程
│  ├─ widgets.py               左侧卡片、A4 预览控件、提示条
│  ├─ theme.py                 浅色蓝白主题 QSS
│  ├─ paths.py                 资源路径（兼容 PyInstaller 单文件）
│  └─ selftest.py              内置自检逻辑（含 2 条裁剪线与页眉位置校验）
├─ tests/
│  ├─ test_engine.py           15 项引擎单元测试
│  └─ test_printing.py         2 项直接打印单元测试
└─ tools/
   ├─ make_icon.py             生成图标
   ├─ make_samples.py          生成示例票据与示例输出
   └─ make_manual_pdf.py       生成《C版_使用说明.pdf》
```

## 常用命令

```powershell
# 安装依赖
pip install -r requirements.txt

# 直接运行源码
python main.py

# 单元测试（17 项）
python -m unittest discover -s tests -v

# 无界面自检（生成报告、样例 PDF）
python main.py --self-test D:\check

# 重新打包单文件 EXE（输出到上一级目录：C版_报销单排版助手.exe）
pwsh -File .\build_exe.ps1
```

## 核心口径

- 报销单区域：210 × 120 mm；A4 纸：210 × 297 mm 竖版。
- 两联默认位置：上格 top=0 mm（0–120 mm，贴住 A4 纸顶），下格 top=177 mm（177–297 mm，贴住 A4 纸底）；上下边距均为 0，中间裁剪带 120–177 mm（57 mm）。
- 两联裁剪线：横向灰虚线只在 120 / 177 mm 共 2 条；顶边与底边即 A4 纸边，不画线。
- 页眉与页码：两联时画在中间 120–177 mm 裁剪区垂直居中位置（左侧“报销单粘贴页 · 210 × 120 mm”，右侧“第 x / y 页”），随空白带裁掉；单份 / 每页 1 份时保留在顶部 11.2 mm 空白区。
- 单份 / 每页 1 份：槽位居中，top=88.5 mm（88.5–208.5 mm），上下共 2 条裁剪线。
- 自动适配：保持宽高比，`scale = min(210 / 宽, 120 / 高)`；竖版自动顺时针旋转 90°。
- 裁剪线：未贴纸边的边界画灰色虚线（0.45 pt）+ 对应两角短竖线；空位不画线。
- PDF 源文件保持矢量嵌入；图片自动 EXIF 转正、透明底铺白；超出槽位部分自动裁切。
- 导出：合并（每页 2 份或 1 份）、当前单个（1 页居中）、分别导出（每项 1 个居中 PDF），重名自动加序号。
- 直接打印：QtPrintSupport 系统打印对话框选打印机；锁定 A4 纵向、FullPage 满页；按 300 DPI 逐页渲染并发送；按钮「直接打印」或 Ctrl+P。