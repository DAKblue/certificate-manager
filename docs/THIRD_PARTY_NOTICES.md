# 第三方组件与许可证

本项目原创代码采用仓库根目录 `LICENSE` 中的 MIT License。第三方组件仍适用其各自的许可证；本项目许可证不会替代这些组件的许可证。

下列版本是 2026-10-07 本机开发环境中解析到的版本。`requirements.txt` 使用版本范围而非精确锁定，因此其他人的环境可能安装不同版本。

| 组件 | 用途 | 本机解析版本 | 许可证信息 |
|---|---|---:|---|
| PySide6 / Qt for Python | 桌面窗口和控件 | 6.11.2 | Qt for Python Community Edition 适用 LGPLv3/GPLv3；以所安装组件所附许可文本为准 |
| shiboken6 | PySide6 的运行时绑定组件 | 6.11.2 | 适用 LGPLv3/GPLv3；以所安装组件所附许可文本为准 |
| Werkzeug | 文件名与业务工具 | 3.1.9 | BSD-3-Clause |
| Flask | 旧版 Web 回归适配器测试 | 3.1.3 | BSD-3-Clause |
| Nuitka | Windows EXE 构建工具 | 4.2.2 | AGPLv3；其官方 Runtime Library Exception 适用于符合条件的编译输出，不改变 Nuitka 编译器本身的许可证 |

## 图标来源

`app.ico` 由 Codex 为本项目生成。项目发布者确认将该图标随本项目一并发布。

## EXE 发布核对

本文件记录项目直接依赖，不是完整的软件物料清单。发布 EXE 前，需根据实际打包内容核对 Qt、PySide6、其传递依赖和系统运行库，并在发布包中附上实际包含组件要求的许可证文本与声明。当前构建日志曾提示缺少 `dumpbin`、Qt 依赖扫描跳过，因此不能仅凭本清单确认二进制包已完成全部第三方许可核对。

官方许可资料：

- [Qt for Python 许可说明](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt LGPL/GPL 使用和分发义务](https://www.qt.io/development/open-source-lgpl-obligations)
- [Nuitka 许可证与编译输出例外](https://nuitka.net/doc/download.html)
- [Nuitka Runtime Library Exception](https://github.com/Nuitka/Nuitka/blob/develop/LICENSE-RUNTIME.txt)
