# 证件管家本地电子证件管理系统（V1.0）

面向 Windows 的本机电子证件资料管理、隐私加密存储与有效期提醒桌面应用，采用 Python / PySide6（Qt Widgets）原生构建。双击即可使用，不启动本地 Web 服务、不打开浏览器，也不依赖命令行。

## 核心特性（V1.0）

- **本地 AES-256-GCM 隐私加密存储与离线恢复**：采用 PBKDF2-HMAC-SHA256（310,000 次迭代）+ KEK/DEK 信封加密架构；证件编号、备注与上传的电子附件均以密文落盘，支持 24 位紧急恢复密钥（离线零损重置密码 + 导出凭证）、登录页自动预填用户名、无损修改密码、一键锁屏（`Ctrl+L`）、连续失败登录节流及旧版明文库平滑自动迁移。
- **证件防盗水印与 A4 复印件拼版引擎**：内置纯 Qt 图形合成引擎，支持原图水印、A4 单面与 A4 正反面标准拼版，自定义用途限定文字水印、日期戳、透明度、字号、旋转角度、颜色及黑白复印件效果，一键导出高清 PNG 或标准 A4 打印 PDF。
- **家庭成员/持有人与常用证件模板**：内置 8 类中国高频证件快捷模板（身份证、护照、港澳通行证、驾驶证、行驶证、学历毕业证、职业资格证、社保卡）与持有人维度筛选，支持新建证件时同步选择或拖入电子附件。
- **高效取用与防误删保护**：详情与列表支持一键复制完整编号（30 秒后自动清空剪贴板防止隐私残留）、表头多维度数值/日期排序、右键上下文菜单、全局快捷键（`Ctrl+N` 新建、`Ctrl+F` 搜索、`Ctrl+L` 锁屏）以及软删除回收站（支持单条恢复、彻底销毁与一键清空）。
- **有效期预警与系统托盘通知**：总览页顶部高优先级过期警示条、90 天内到期清单与专属到期提醒页；支持系统托盘常驻与桌面气泡到期通知。
- **便携单目录数据模型与热备回滚**：所有运行数据（`app.db`、`attachments/`、`backups/`、`exports/`、`logs/`、`ui-preferences.json`、单实例锁文件）均保存在程序同目录，绝不写入 AppData 或注册表。备份采用 `sqlite3.backup()` 热备，恢复前自动生成快照并在校验失败时原子回滚；CSV 导出内置防公式注入与默认编号脱敏。
- **精致双主题视觉与安全文件选择**：银白 / 石墨双主题、5 级语义状态色彩、分类专属矢量图标、内置 HarmonyOS Sans SC 字体、图片灯箱缩放/旋转预览，并采用主题一致的非原生安全文件选择框，规避 Windows Shell COM 扩展冲突。

## 下载与运行

将发布版解压至当前用户具备写入权限的文件夹后双击 `证件管家.exe` 即可运行。若目录不可写，程序会明确提示路径并中止启动，不会隐式回退至 AppData。

从源码运行、测试与打包（Windows / Python 3.12+）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B desktop_main.py
.\build_release.ps1
```

开发者可运行：
- `.\.venv\Scripts\python.exe -B tools\render_native_preview.py` 生成浅/深双主题原生界面预览图（输出至 `build/native-preview-v10/`）。
- `.\.venv\Scripts\python.exe -B tools\generate_copyright_materials.py` 生成 V1.0 软著申报配套文档（输出至 `build/soft-copyright-v1.0/`）。

## 数据安全边界

- 证件编号、备注与附件文件采用本机账户主密码派生的 AES-256-GCM 密钥保护；本软件无云端同步与在线找回密码功能，请妥善牢记主密码并定期使用应用内备份功能保存离线副本。
- 导出至 `exports/` 目录的 CSV 表格、水印 PNG/PDF 复印件属于用户主动导出的外部使用文件，不进行加密存储。

## 许可证与第三方说明

- 本项目原创代码采用 **MIT License**（`Copyright (c) 2026 DAKblue`），见 [`LICENSE`](LICENSE)。
- 第三方组件（PySide6/Qt、Werkzeug、cryptography、Nuitka）及内置原始 HarmonyOS Sans SC 字体适用各自许可证，详见 [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)。
