# Clear — Windows 清理工具

> 轻量、安全、无广告的 Windows 垃圾清理工具，基于 Winapp2.ini 社区标准。

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Platform](https://img.shields.io/badge/Windows-10%2F11-blue)

---

## 📊 项目概述

| 项目 | 详情 |
|------|------|
| **名称** | Clear |
| **类型** | Windows 系统清理工具 |
| **技术栈** | Python 3.10+ / tkinter / Win32 API |
| **规则引擎** | Winapp2.ini（3715 条社区验证规则） |
| **界面风格** | Windows 11 Fluent Design |
| **许可** | MIT |

---

## 💰 项目价值

| 模块 | 功能 | 开发工时 | 市场参考价 |
|------|------|:---:|:---:|
| Winapp2.ini 规则引擎 | 解析 3715 条社区规则，精准匹配清理路径 | 8h | $1,200 |
| 智能安全过滤 | `_is_garbage_path()` 目录识别 + 17 项白名单 + 可执行文件保护 | 6h | $900 |
| 注册表扫描/清理 | 无效卸载信息、启动项、文件关联 | 5h | $800 |
| 快捷方式检测 | COM API 解析 .lnk + Shell 命名空间豁免 | 4h | $600 |
| 使用痕迹扫描 | 运行历史、文件夹历史、最近文档 | 3h | $450 |
| Win11 UI 设计 | 无边框窗口、Fluent Design、图标、任务栏集成 | 10h | $1,500 |
| 多线程并行清理 | ThreadPoolExecutor 8 线程、实时进度反馈 | 3h | $450 |
| PyInstaller 打包 | 单文件 .exe，含图标、数据文件集成 | 2h | $300 |
| 测试 + 缺陷修复 | 42 项测试、18 个缺陷修复 | 8h | $1,200 |
| **合计** | | **49h** | **$7,400** |

---

## 🎯 功能模块

### 🗑️ 系统垃圾
- Windows 临时文件（%TEMP%、C:\Windows\Temp）
- 回收站（动态检测所有盘符）
- 系统日志（CBS、DISM）
- 内存转储（MEMORY.DMP、Minidump）
- 更新缓存（SoftwareDistribution）
- 缩略图 / 图标缓存
- 预读取文件（Prefetch）
- 错误报告（WER、LiveKernelReports）
- 传递优化

### 📦 软件垃圾（3715 条规则）
- 浏览器：Chrome、Edge、Firefox、QQBrowser、360 等
- 智能过滤：只删缓存 / 临时文件，不碰 .exe/.dll
- 重要目录保护：bin、plugins、locales、resources 自动跳过

### 📝 注册表垃圾
- 无效卸载信息（含 WOW6432Node）
- 无效启动项（Run / RunOnce）
- 无效文件关联（HKCR\Applications）

### 🔗 快捷方式垃圾
- 桌面 / 开始菜单 / 任务栏无效快捷方式
- Shell 命名空间豁免（库、控制面板等虚拟文件夹）

### 👣 使用痕迹
- 最近文档、运行对话框历史、文件资源管理器历史

---

## 🔒 安全机制（5 层防护）

| 层级 | 保护措施 |
|:---:|------|
| ① | 白名单：17 项系统路径（C:\Windows、System32、Program Files 等） |
| ② | 后缀过滤：排除 .exe .dll .sys .drv .msi .pdb 等 18 种 |
| ③ | 目录识别：只在 cache/temp/log/dump 目录中删除 |
| ④ | 无管理员运行：Windows 自身阻止越权操作 |
| ⑤ | 逐文件勾选：Cookie / 密码 / 书签 / 自动填充默认不删除 |

---

## 📁 项目结构

```
Clear/
├── main.py                     # 程序入口
├── requirements.txt            # 依赖清单
├── Clear.ico                   # 应用图标
├── app/
│   ├── gui.py                  # Win11 主界面 (~1000 行)
│   ├── scanner.py              # 扫描引擎 + 智能过滤
│   ├── cleaner.py              # 清理执行器（递归删注册表）
│   └── utils.py                # 环境变量、白名单、安全删除
├── rules/
│   ├── winapp_parser.py        # Winapp2.ini 解析器（O(1) 查找）
│   ├── system_rules.py         # 系统垃圾补充规则（15 条）
│   ├── registry_rules.py       # 注册表扫描（含垃圾类型标记）
│   └── shortcut_rules.py       # 快捷方式 + Shell 命名空间豁免
└── data/
    └── Winapp2.ini             # 社区规则库（3715 条）
```

---

## 🚀 快速开始

### 运行

```bash
pip install -r requirements.txt
python main.py
```

### 打包

```bash
python -m PyInstaller --onefile --noconsole --name "Clear" ^
  --icon "Clear.ico" ^
  --add-data "data\Winapp2.ini;data" ^
  --add-data "Clear.ico;." ^
  main.py
```

---

## 📋 测试报告

见 [测试报告.md](./测试报告.md) — 42 项测试，18 个缺陷已全部修复。

---

## 📄 License

MIT © 2026
