# 弹窗闪白补充修复（2026-10-09）

> 后续复核：用户反馈本方案仍闪白。实际日志已确认 cloak 和 DwmFlush 路径执行，但不能证明完整首帧已呈现；同时发现原生句柄生命周期警告。本文为历史实施记录，后续计划见 DIALOG_FLASH_ANALYSIS_PLAN_20261009.md。

## 用户反馈与修复范围

用户确认其他调整正常，但深色主题下打开弹窗仍闪白。本次仅调整共用 NativeDialog 的显示生命周期，覆盖登录、添加/编辑证件、证件详情、确认操作和后台任务进度窗。未修改业务数据、界面布局和数据保存路径。

## 上一版遗漏

在 setVisible 前设置 Qt 调色板和 DWM 标题栏颜色，只保证了主题属性提前配置；没有保证用户看到窗口时 Qt 已经提交完整内容。Windows 首次呈现或窗口过渡可能先暴露尚未绘制的表面。这是针对现有代码与用户反馈的原因判断，未用屏幕逐帧采集证明具体闪白来源。

## 本次实现

1. 为每次从隐藏到显示的原生弹窗建立首帧呈现保护。
2. 创建句柄并配置主题后，关闭该弹窗的 DWM 窗口过渡，提前设置 DWMWA_CLOAK。该属性让窗口继续被合成，但暂时不对用户显示。
3. Qt 显示流程完成后，在对象自有的单次事件循环回调中重新确认布局和主题，主动 repaint，并处理该窗口的 UpdateRequest。
4. 调用 DwmFlush，再解除遮蔽。没有固定时长的淡入动画，也不通过 processEvents 开启任意重入。
5. 系统拒绝 cloak 时降级为初始化期间窗口不透明度为零，结束后恢复原值。
6. 隐藏、快速完成任务、异常路径都会清理保护和定时器。解除 cloak 失败时关闭该对话框，避免留下不可见的模态窗口阻塞应用。
7. 主题属性设置函数不再主动重绘尚未显示或处于首帧准备中的窗口。

## 日志

沿用 EXE 所在目录的 logs/application.log。记录 `Dialog first frame`，包含弹窗类名、主题、保护方式和 DwmFlush 返回值；记录 DWM 属性调用失败以及解除遮蔽失败。日志不包含证件字段或账号内容。

## 交付边界

本次重新打包 EXE，未执行可见窗口操作、拉伸测试或回归测试。不能把构建成功等同于已经实测消除闪白；实际桌面首帧效果仍待使用反馈。

## 依据

- [Microsoft DWMWINDOWATTRIBUTE](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute)：DWMWA_CLOAK 与 DWMWA_TRANSITIONS_FORCEDISABLED。
- [Microsoft DwmFlush](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/nf-dwmapi-dwmflush)。
- [Qt QWidget](https://doc.qt.io/qt-6/qwidget.html)：repaint 和窗口显示行为。
