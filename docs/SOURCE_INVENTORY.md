# 源码与项目文件清单

## 桌面程序源码

- desktop_main.py：桌面应用入口。
- desktop_ui/app.py：Qt 应用初始化、EXE 同目录数据路径、同目录单实例锁和登录循环。
- desktop_ui/window.py：主窗口和页面导航。
- desktop_ui/pages.py：总览、证件、提醒、分类和数据管理页面。
- desktop_ui/dialogs.py：本机账户、证件编辑、详情及附件选择对话框。
- desktop_ui/theme.py、icons.py：界面样式与程序图标。
- desktop_ui/fonts.py：注册应用私有鸿蒙字体；不安装系统字体。
- desktop_ui/materials.py：应用内背景模糊、共享材质绘制及内存中的菜单背景采样；不采集桌面或其他应用。
- desktop_ui/assets/：官方原始 HarmonyOS Sans SC 字库、许可与来源，以及下拉箭头资源。
- desktop_ui/widgets.py：共享控件、主题切换、系统窗口材料适配、集中确认与后台操作弹窗。
- tools/render_native_preview.py：开发用的隔离原生界面渲染，不进入 EXE。
- tools/check_packaged_startup.py：在项目 build 子目录启动发布 EXE 副本，核对 GUI、首次运行数据库及图片插件，并只关闭自身启动进程的窗口。
- tests/test_native_redesign.py：主题路径、折叠分类、附件、提醒、认证和备份恢复的隔离核验。
- app/runtime.py：发布 EXE 目录与源码项目目录的运行时路径解析；数据库、附件、备份、导出、日志和运行锁均定位到运行数据根目录；不使用 AppData 回退。
- app/db.py：SQLite 数据库结构、连接与初始化。
- app/services/：账户、证件、类别、附件、有效期、备份及数据服务。
- config.py：历史 Web 测试适配器的路径和限制配置；桌面 EXE 不用其项目 instance 路径。
- run.py：桌面开发入口。

## 打包与依赖

- pysidedeploy.spec：PySide6/Nuitka 单文件 GUI 打包配置，不绑定开发机 Python 路径。
- build_release.ps1：使用当前项目虚拟环境构建；运行中保护旧 EXE，并把修正版暂存。
- promote_release.ps1：确认应用已退出后，原子替换发布 EXE。
- pyproject.toml：桌面发布需包含的 Python 文件清单。
- requirements.txt：PySide6 和业务运行依赖。
- requirements-dev.txt：历史 Web 回归测试和打包工具依赖。
- app.ico：由 Codex 为本项目生成的程序图标；来源说明见 docs/THIRD_PARTY_NOTICES.md。
- dist\证件管家.exe：当前发布路径；运行后的用户数据与该 EXE 同目录。

## 历史兼容和测试

app/web.py、app/routes/、app/templates/、app/static/ 保留作历史 Flask 回归适配及旧界面源码，不由桌面入口加载，也不在当前 Qt 发布清单中。适配器显式绑定自己的测试路径。tests/ 包含业务回归和便携 EXE 路径隔离测试；历史兼容代码不会在普通桌面使用中启动。

## 项目文档

docs/PRODUCT_SPEC.md 为产品需求基线；docs/BACKEND_DESIGN.md 描述桌面底层结构；docs/USER_GUIDE.md 为桌面版操作说明；docs/DEVELOPMENT_PLAN.md 为阶段规划；docs/STARTUP_ISOLATION_AUDIT.md 记录数据路径审计；docs/REGISTRATION_REVIEW.md 为软著材料核对提示。

## 不属于源码提交的运行数据

dist/ 中的 EXE 运行后会在 EXE 同目录创建 app.db、attachments、backups、exports 和 logs；源码运行会在项目根目录创建同类数据。instance/ 保留着旧 Flask 适配器数据，不属于当前桌面 EXE 数据且不会被其读取；.venv/ 含开发环境；构建缓存和 __pycache__/ 属于开发产物。整理源码或软著材料前应排除真实账户资料、证件附件和备份。
