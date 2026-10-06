# 证件管家

面向 Windows 的本机证件资料与有效期管理桌面应用，使用 PySide6 / Qt Widgets。正常运行时不启动 Web 服务、不打开浏览器，也不要求用户使用命令行。

## 下载与使用

普通用户应从 GitHub Releases 获取正式发布包；源码仓库不提交 `dist/` 中的 EXE、数据库或用户运行数据。首次公开发布包尚未生成时，请按下方说明从源码构建。

将程序解压到当前用户有写入权限的目录后运行。应用数据保存在 EXE 所在目录：`app.db`、`attachments/`、`backups/`、`exports/`、`logs/application.log` 及单实例锁文件。EXE 目录不可写时，程序会显示路径和错误并停止启动，不会回退到 AppData 或其他目录。迁移资料时请整体复制数据文件夹，或使用应用内备份与恢复。

源码运行时，开发数据保存在项目根目录；打包 EXE 运行时，数据保存在该 EXE 所在目录。不同 EXE 文件夹各自独立；同一个 EXE 目录会由具有目录访问权限的 Windows 账户共享。

Nuitka 单文件程序可能把程序组件临时解包到系统临时目录；应用不会在该临时目录保存用户证件资料、附件、备份或日志。

## 功能范围

- 本机账户、证件资料和可编辑分类
- 附件管理、有效期提醒与 CSV 导出
- 本机备份与恢复

当前版本不包含云同步、组织账户、OCR、短信/微信提醒或证件真伪验证。账户提供应用内访问控制，数据库、附件和备份文件本身不加密；请妥善设置 Windows 文件夹权限并保护备份。

## 从源码运行与构建

需要 Windows、Python 3.10 或更新版本。PowerShell 中执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\build_release.ps1
```

开发入口为 `desktop_main.py`。`build_release.ps1` 使用项目虚拟环境和 `pysidedeploy.spec` 构建单文件程序；构建输出位于 `dist/`。若程序仍在运行，构建脚本会暂存新版本；正常退出程序后运行 `promote_release.ps1` 完成替换。

`app/web.py`、`app/routes/`、`app/templates/` 和 `app/static/` 是保留的历史 Flask 回归适配代码，仅供相关测试使用。桌面入口不加载它们，也不启动本地 Web 服务。

## 项目文档

架构、用户操作、产品规格、开发计划和测试范围见 `docs/`。

## 许可证

本项目原创代码采用 MIT License，见仓库根目录 [`LICENSE`](LICENSE)。PySide6/Qt、Werkzeug、Flask、Nuitka 等第三方组件仍适用各自的许可证，详见 [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)。MIT 许可不替代这些第三方组件的许可证要求。
