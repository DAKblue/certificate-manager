# 第三方组件与许可证

本项目原创代码采用仓库根目录 [`LICENSE`](../LICENSE) 中的 MIT License（`Copyright (c) 2026 DAKblue`）。第三方组件仍适用各自许可证，本项目许可证不替代任何第三方组件许可要求。

下列版本为 `V1.0`（2026-12-28）本机构建与测试环境中解析到的实际版本：

| 组件 | 用途 | 本机解析版本 | 许可证信息 |
|---|---|---:|---|
| PySide6 / Qt for Python | 原生桌面窗口、控件与 Qt 图形/PDF 合成 | 6.11.2 | LGPLv3 / GPLv3（以所安装发行包附带许可为准） |
| shiboken6 | PySide6 运行时绑定组件 | 6.11.2 | LGPLv3 / GPLv3 |
| Werkzeug | 密码安全哈希工具（`werkzeug.security`） | 3.1.9 | BSD-3-Clause |
| cryptography | AES-256-GCM 认证加密底层实现 | 51.0.1 | Apache-2.0 / BSD-3-Clause 双许可 |
| Nuitka | Windows 单文件 GUI EXE 构建工具（仅构建期） | 4.2.2 | AGPLv3（附官方 Runtime Library Exception） |
| python-docx | 软著配套 Word 文档生成工具（仅开发工具期，不打入 EXE） | 1.2.0 | MIT |

## 鸿蒙字体

界面内置华为官方原始 `HarmonyOS_Sans_SC.ttf` 可变字库（约 19.66 MiB），未裁剪、转换或修改。来源记录见 `desktop_ui/assets/fonts/SOURCE.json`，许可原文见 `desktop_ui/assets/fonts/LICENSE.txt`。应用通过 Qt 私有字体接口在进程内加载，不向 Windows 系统安装字体；构建发布时同步复制许可文件至 `dist/licenses/HarmonyOS-Sans.txt`。

该字体适用随附的 HarmonyOS Sans Fonts License Agreement；项目 MIT 许可不替代字体许可。

## 图标与资源说明

- `app.ico` 及 `desktop_ui/assets/*.svg` 随本项目原创发布。
- 界面内所有功能图标由 `desktop_ui/icons.py` 通过 Qt `QPainter` 矢量实时绘制，无外部商业图标库依赖。

## 官方许可参考

- [Qt for Python 许可说明](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt LGPL/GPL 分发义务](https://www.qt.io/development/open-source-lgpl-obligations)
- [cryptography 许可证](https://github.com/pyca/cryptography/blob/main/LICENSE)
- [Nuitka Runtime Library Exception](https://github.com/Nuitka/Nuitka/blob/develop/LICENSE-RUNTIME.txt)
