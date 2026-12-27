# LaTeX Web Editor

一个跑在本机的 **Overleaf 式 LaTeX 编辑器**：左边写 `.tex`，右边实时出 PDF，编译全部在你自己的电脑上完成，不依赖任何在线服务。

![界面截图](docs/screenshot.jpg)

## 特点

- **左编辑 / 右预览**：基于 CodeMirror 的 LaTeX 语法高亮、行号、括号自动补全、当前行高亮；右侧原生 PDF 预览，中间分隔条可拖动
- **自动编译**：停止输入约 0.9 秒后自动调用 `latexmk -xelatex`，编译成功即刷新预览
- **错误定位**：编译失败时列出「第 N 行：错误信息」，点击直接跳到出错行
- **零第三方依赖**：后端只用 Python 标准库，CodeMirror 资源已本地化，断网可用
- **纯本地**：只监听 `127.0.0.1`，文档不外传

## 环境要求

| 组件 | 说明 |
| --- | --- |
| Windows | 需要 `latexmk.exe`（TeX Live 自带） |
| TeX Live | 已在 TeX Live 2026 + XeLaTeX 上验证；默认路径 `D:\texlive\2026\bin\windows` |
| Python | 3.9 及以上（无第三方包） |

> 装了 TeX Live 但路径不同，改 `server.py` 顶部的 `TEX_BIN` 即可。

## 快速开始

双击 `start.bat`，或手动执行：

```bash
cd latex-web
python server.py
```

浏览器会自动打开 <http://127.0.0.1:8765/>。若不想自动开浏览器：

```bash
python server.py --no-open
```

## 使用说明

| 操作 | 说明 |
| --- | --- |
| `Ctrl + S` | 保存并立即编译 |
| 顶栏「编译」 | 手动编译一次 |
| 「自动编译」开关 | 关闭后需手动触发编译 |
| 「下载 PDF」 | 下载当前 `main.pdf` |
| 「分栏 / 仅编辑器 / 仅预览」 | 切换布局，窄屏时可只看一侧 |
| 拖动中间分隔条 | 调整编辑器与预览的宽度比例 |

文档固定为 `docs/main.tex`，直接编辑即可；想换初始内容，改这个文件后刷新页面。

## 目录结构

```
latex-web/
├── server.py            # HTTP 服务 + 编译接口（Python 标准库）
├── start.bat            # 双击启动
├── docs/
│   ├── main.tex         # 你正在编辑的文档
│   ├── main.pdf         # 编译产物
│   └── screenshot.jpg   # 界面截图
└── static/
    ├── index.html       # 页面结构
    ├── style.css        # 界面样式
    ├── app.js           # 前端逻辑
    └── vendor/          # 本地化的 CodeMirror
```

## HTTP 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 编辑器页面 |
| GET | `/pdf` | 返回 `docs/main.pdf`；带 `?download=1` 触发下载 |
| GET | `/api/source` | 读取 `main.tex` 内容 |
| GET | `/api/state` | 最近一次编译结果（状态、耗时、日志、错误列表） |
| POST | `/api/save` | 保存正文，body 为 `{"content": "..."}` |
| POST | `/api/compile` | 触发一次编译，返回 `{ok, seconds, errors, log}` |

编译接口有并发锁，同时只跑一个任务；单次编译超时 180 秒。

## 配置

集中在 `server.py` 顶部：

```python
TEX_BIN = r"D:\texlive\2026\bin\windows"   # TeX Live 可执行文件目录
HOST = "127.0.0.1"                          # 改成 0.0.0.0 可让局域网访问
PORT = 8765
COMPILE_TIMEOUT = 180                       # 编译超时（秒）
```

## 已知限制

- 单文档模式，暂不支持 `\input` 多文件工程
- 没有版本历史与 Git 集成
- PDF 预览使用浏览器内置阅读器，刷新后会回到第一页
- 编译失败时保留上一次成功的 PDF，不会清空预览

## License

MIT
