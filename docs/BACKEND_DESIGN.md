# 桌面版底层结构基线

## 运行结构

正式运行链为 desktop_main.py → desktop_ui.app → Qt Widgets 主窗口和页面 → app/services → SQLite/本机文件。发布版由 Nuitka 生成单文件 GUI EXE。应用不启动 Flask、不监听本机 Web 端口、不使用浏览器；常规运行不要求用户安装 Python。

## 界面与业务分层

- desktop_ui：QApplication 生命周期、主窗口导航、页面、表单对话框、主题和后台文件操作。界面收集输入并呈现结果，不直接拼接业务 SQL。
- app/services：账户、证件、类别、附件、有效期、备份、CSV 和数据清理逻辑；CSV 导出文件由服务固定写入运行数据根目录的 exports 子目录。
- app/db.py：SQLite 连接、外键、事务和初始化。
- app/runtime.py：发布 EXE 优先根据 Nuitka 保留的 sys.argv[0] 原始启动路径定位 EXE 所在目录，并以 __compiled__.containing_dir 作为回退；证件数据库、附件、备份、CSV 导出和日志全部位于此目录内。源码调试时使用项目根目录。不会回退到 AppData、当前工作目录或其他用户目录。
- app/web.py 与旧 routes/templates/static：仅供历史 Flask 回归适配保留，不从桌面入口加载。适配器显式绑定自己的旧测试路径。

## 数据目录与隔离

正式发布版数据根目录就是证件管家.exe 所在目录，包含 app.db、attachments、backups、exports 和 logs；单实例锁证件管家.lock也在该目录。CSV 导出固定写入 exports，避免应用主动把数据文件保存到 EXE 外。新安装只在该目录初始化空数据库及默认类别，不扫描、读取或迁移 EXE 外的 instance、AppData 或当前工作目录数据。若目录不可写，程序报出路径并停止，不会回退写入其他位置。

此为便携式目录模型：不同 EXE 文件夹各自持有一套数据；具有同一目录访问权限的 Windows 账户会看到同一套账户和证件数据。因此目录访问权限决定资料可访问范围。源码模式则把运行数据放在项目根目录，测试通过显式临时路径隔离。

如需迁入旧版本资料，用户必须主动选择兼容备份进行恢复。恢复前先创建当前数据备份，再校验备份格式、数据库、外键及附件引用；校验失败不安装。清空个人数据会先备份，再清除数据库中的证件和自定义分类、附件文件及 exports 中的 CSV。账户密码保存为哈希，但数据库、附件和备份没有加密。

## 进程与窗口

Qt Widgets 提供原生窗口和文件选择器。QLockFile 在 EXE 目录限制单实例运行；备份、恢复和数据清理等文件操作从界面线程卸载。GUI 子系统关闭控制台窗口。Nuitka onefile 会将内置 Python、Qt 运行库和所需插件临时解包；该运行组件目录不承载用户证件数据。

## 打包范围

pyproject.toml 限定当前发布文件；PySide6 启用 Core、Gui、Widgets 和平台所需插件。requirements-dev.txt 中 Flask 只用于历史回归测试，发布清单不包含旧页面、测试或个人数据库/附件。打包配置使用当前项目虚拟环境，不绑定开发机绝对路径。
