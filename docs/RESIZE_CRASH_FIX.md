# 窗口反复缩放闪退修复记录

日期：2026-10-07

## 证据与原因

用户提供操作：来回拖动窗口边框时直接闪退。

1. 现有 `dist/logs/application.log` 只有启动信息，未记录两次崩溃。
2. Windows Application 事件确认 13:44、13:45 的崩溃模块为 Qt6Gui.dll 6.11.2，偏移 `0x698e87`，EXE 的错误码为 `0xc000041d`。
3. 在独立虚构数据库下重现：第一组连续缩放即异常退出；faulthandler 捕获 `Windows fatal exception: stack overflow`，定位到 `EmptyState._fit_description` 的 `setFixedHeight`，由 `resizeEvent` 触发。复现的 Qt6Gui.dll 偏移同样为 `0x698e87`。
4. 原先在布局进行过程中，用子控件固定宽高反向影响父布局，导致底层布局递归。此前仅检查静态截图，未覆盖连续缩放，这是上一轮核验的遗漏。

原始复现堆栈保留于 `build/resize-check/reproduction-fault.log`。只使用虚构数据，未打开用户数据库。

## 修复

- 移除 EmptyState 的 resizeEvent 尺寸写入，让 QLabel 和布局管理换行高度。
- 分类名称的省略号改为绘制时计算，缩放不再调用 setText 反向影响布局。
- 总览布局断点切换移到当前布局完成后执行，加入宽度缓冲区；窄布局解除分类卡片固定宽度。
- 筛选栏重排同样延后，仅跨断点时调整。
- 侧栏只在目标宽度变化时调整，并在当前布局回调返回后处理。
- 异常提示延后显示并防止重复弹窗，避免从绘制/缩放异常处理器直接进入嵌套模态循环。

Qt 官方文档也提示在 resizeEvent 中修改几何尺寸存在递归风险：
https://doc.qt.io/qt-6/qwidget.html#resizeEvent

## 日志补全

新增 `desktop_ui/diagnostics.py`：轮换式应用日志、Qt 消息处理器、线程及无法传播的 Python 异常记录、faulthandler 崩溃记录、正常/异常结束标志。记录 Qt/Python/系统版本、页面与缩放结束尺寸，不主动记录表单内容或附件内容。

日志路径始终为既有 RuntimePaths.logs，即 EXE 同目录下 logs。源码核验的所有数据库与日志均位于项目 build 内。

## 检查

- 日志功能 3 项与运行路径隔离 4 项，共 7 项 unittest 通过。
- 离屏 Qt 环境完成 3,000 次窗口大小往返变化，覆盖五页、浅色/深色、空库及 12 条虚构证件。
- 原生界面 28 张渲染截图重新生成，检查说明文本与分类仍正常显示。
- Windows 原生窗口环境完成同样的 3,000 次缩放，退出码 0。离屏与 Windows 检查合计 6,000 次，结果分别见 `build/resize-check/result-offscreen.json` 和 `result.json`。检查是定时器驱动的实际窗口 resize，未模拟鼠标拖拽手势。
- 修正版 EXE 已重新编译并替换 `dist/证件管家.exe`，大小 42,584,576 字节。SHA256：`775e3a5f474a8fd29164557a92f4da5259ea03195f930207b589c5a5d48383c2`。原 EXE 和修改前界面源码备份于 `build/resize-fix-before-20261007-134740/`。
- 打包 EXE 在 `build/exe-resize-fix-20261007-135535/` 独立目录启动，成功产生应用日志、崩溃日志及会话文件，数据根路径为该 EXE 所在目录；通过正常窗口关闭请求退出。该检查未使用现有账户或读取发布目录数据库。

日志对可捕获的致命异常尽力记录，不保证断电、强制终止或严重进程损坏时仍能写出完整堆栈。本轮专项检查不等同于所有业务功能和所有 Windows 设备的回归验收。
