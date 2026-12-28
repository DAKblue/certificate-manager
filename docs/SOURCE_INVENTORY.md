# 源码与项目文件清单（V1.0）

## 纯桌面应用原创源码（30 个 `.py` 文件）

### 启动与配置
- `desktop_main.py`：Windows 桌面应用打包入口。
- `run.py`：源码开发快捷启动入口。
- `config.py`：附件大小、数量上限与数据库结构版本常量。

### 核心数据与业务服务层（`app/`）
- `app/__init__.py`：包初始化文件。
- `app/version.py`：软件全称（`证件管家本地电子证件管理系统`）、简称、版本号（`V1.0` / `1.0.0`）与版权元数据。
- `app/runtime.py`：便携单目录路径解析（`app.db`、`attachments/`、`backups/`、`exports/`、`logs/`），不回退 AppData。
- `app/db.py`：SQLite 数据库连接、五张核心表定义、外键与 CHECK 约束及自动无损列迁移。
- `app/services/account_service.py`：本机账户初始化、登录认证与失败节流、密码修改、锁屏与旧库加密平滑迁移。
- `app/services/crypto_service.py`：PBKDF2-HMAC-SHA256 + AES-256-GCM 信封加密、会话密钥管理、字段与附件字节加解密。
- `app/services/certificate_service.py`：证件增删改查、持有人维度查询、敏感字段透明加解密、软删除回收站（恢复/彻底销毁/清空）。
- `app/services/category_service.py`：预设与自定义分类管理、改名、带证件转移删除。
- `app/services/attachment_service.py`：附件魔数校验、内容去重、AES-256-GCM 密文落盘与内存解密读取。
- `app/services/expiry_service.py`：证件有效期状态机与剩余天数/提醒状态计算。
- `app/services/template_service.py`：8 类中国常用证件快捷模板库与智能分类匹配。
- `app/services/watermark_service.py`：纯 Qt 倾斜平铺防盗水印算法、黑白复印件转换、A4 单/双面拼版与 PNG/PDF 原子导出。
- `app/services/backup_service.py`：`sqlite3.backup()` 在线热备、ZIP 安全校验（路径遍历/符号链接/大小限制/外键与附件完整性）及事务回滚恢复。
- `app/services/data_service.py`：含持有人列的脱敏 CSV 导出（防公式注入）与带预备份的数据清空。

### 原生桌面表现层（`desktop_ui/`）
- `desktop_ui/__init__.py`：界面包初始化。
- `desktop_ui/app.py`：Qt 生命周期、同目录单实例锁、全局异常处理与登录-主窗会话循环。
- `desktop_ui/window.py`：主窗口框架、侧栏导航、主题切换、全局快捷键（`Ctrl+N` / `Ctrl+F` / `Ctrl+L`）、系统托盘与到期气泡通知。
- `desktop_ui/pages.py`：总览（含顶部过期警示条）、我的证件（筛选/排序/右键菜单/回收站入口）、到期提醒、证件分类与数据管理五大页面。
- `desktop_ui/dialogs.py`：登录与首次初始化、修改密码、关于软件、添加/编辑证件（含模板与同步附件）、证件详情（分段胶囊/缩略图/灯箱预览）、回收站管理弹窗。
- `desktop_ui/watermark_dialog.py`：防盗水印与 A4 拼版所见即所得预览与导出弹窗、纯内存图像解码器。
- `desktop_ui/widgets.py`：防闪白 `NativeDialog`、DWM 窗口材质适配、非原生主题安全文件选择器、`ClipboardGuard` 剪贴板自动清理、轻量 `Toast`、后台线程 `BusyDialog` 与自定义控件集。
- `desktop_ui/theme.py`：银白/石墨双主题语义调色板、精致字号阶梯与样式表持久化。
- `desktop_ui/materials.py`：应用内柔和氛围背景与浮层磨砂材质绘制。
- `desktop_ui/icons.py`：矢量应用图标、功能线性图标与分类语义图标映射。
- `desktop_ui/fonts.py`：进程内私有加载 HarmonyOS Sans SC 字体。
- `desktop_ui/diagnostics.py`：日志轮转、Qt 消息捕获、线程异常与崩溃辅助堆栈记录。

## 测试与工程工具（不打入正式 EXE）
- `tests/`：`test_app.py`、`test_crypto_and_watermark.py`、`test_sprint1b_features.py`、`test_desktop_ui.py`、`test_native_redesign.py`、`test_diagnostics.py`、`test_runtime_isolation.py`（共 56 项自动化测试）。
- `tools/`：`render_native_preview.py`（双主题原生截图渲染）、`generate_copyright_materials.py`（软著申报材料生成）、`check_packaged_startup.py`（打包后 EXE 启动验收）等。
- 打包配置：`pyproject.toml`、`pysidedeploy.spec`、`build_release.ps1`、`promote_release.ps1`、`requirements.txt`、`requirements-dev.txt`。
