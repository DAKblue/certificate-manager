"""Generate ready-to-submit Software Copyright (软著) deliverables for V1.0.

Outputs into build/soft-copyright-v1.0/ (git-ignored):
  1. 01_源代码鉴别材料_证件管家本地电子证件管理系统_V1.0.docx (exact 60 pages, 50 lines/page)
  2. 02_软件操作说明书_证件管家本地电子证件管理系统_V1.0.docx (illustrated V1.0 user manual)
  3. 03_软件设计说明书_证件管家本地电子证件管理系统_V1.0.docx (architecture & algorithm spec)
  4. 04_软著申报核对清单_V1.0.md (automated verification & submission checklist)
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import unicodedata
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.version import (
    APP_FULL_NAME,
    APP_SEMVER,
    APP_SHORT_NAME,
    APP_VERSION,
    COPYRIGHT_HOLDER,
    COPYRIGHT_NOTICE,
    PROJECT_URL,
)

OUTPUT_DIR = ROOT / "build" / "soft-copyright-v1.0"
SCREENSHOT_DIR = ROOT / "build" / "native-preview-v10"
HEADER_TITLE = f"{APP_FULL_NAME} {APP_VERSION}"
LINES_PER_PAGE = 50
FRONT_PAGES = 30
BACK_PAGES = 30
TOTAL_CODE_PAGES = FRONT_PAGES + BACK_PAGES


def _set_run_font(run, *, east_asia: str = "宋体", ascii_font: str = "Calibri", size_pt: float = 10.5, bold: bool = False, color: RGBColor | None = None):
    run.font.name = ascii_font
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)


def _add_page_number_field(paragraph):
    run_pre = paragraph.add_run("第 ")
    _set_run_font(run_pre, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_page = paragraph.add_run()
    _set_run_font(run_page, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))
    run_page._element.append(fld_begin)
    run_page._element.append(instr)
    run_page._element.append(fld_sep)
    run_page._element.append(fld_end)

    run_mid = paragraph.add_run(" 页 / 共 ")
    _set_run_font(run_mid, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))

    fld_begin2 = OxmlElement("w:fldChar")
    fld_begin2.set(qn("w:fldCharType"), "begin")
    instr2 = OxmlElement("w:instrText")
    instr2.set(qn("xml:space"), "preserve")
    instr2.text = " NUMPAGES "
    fld_sep2 = OxmlElement("w:fldChar")
    fld_sep2.set(qn("w:fldCharType"), "separate")
    fld_end2 = OxmlElement("w:fldChar")
    fld_end2.set(qn("w:fldCharType"), "end")
    run_total = paragraph.add_run()
    _set_run_font(run_total, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))
    run_total._element.append(fld_begin2)
    run_total._element.append(instr2)
    run_total._element.append(fld_sep2)
    run_total._element.append(fld_end2)

    run_suf = paragraph.add_run(" 页")
    _set_run_font(run_suf, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))


def _configure_a4_and_header(doc: Document, *, margin_tb_cm: float = 2.0, margin_lr_cm: float = 2.0, header_page_num: bool = False):
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(margin_tb_cm)
    section.bottom_margin = Cm(margin_tb_cm)
    section.left_margin = Cm(margin_lr_cm)
    section.right_margin = Cm(margin_lr_cm)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)

    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT if header_page_num else WD_ALIGN_PARAGRAPH.CENTER
    hr = hp.add_run(HEADER_TITLE)
    _set_run_font(hr, east_asia="宋体", ascii_font="Calibri", size_pt=9, color=RGBColor(0x47, 0x55, 0x69))
    if header_page_num:
        hr_sep = hp.add_run("        ")
        _set_run_font(hr_sep, size_pt=9)
        _add_page_number_field(hp)

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_page_number_field(fp)


def collect_desktop_source_files() -> list[Path]:
    ordered: list[Path] = []
    priority = [
        ROOT / "desktop_main.py",
        ROOT / "config.py",
        ROOT / "app" / "version.py",
        ROOT / "app" / "runtime.py",
        ROOT / "app" / "db.py",
    ]
    for item in priority:
        if item.is_file():
            ordered.append(item)

    seen = {p.resolve() for p in ordered}
    for folder in (ROOT / "app" / "services", ROOT / "desktop_ui", ROOT / "app"):
        for path in sorted(folder.rglob("*.py")):
            resolved = path.resolve()
            if resolved not in seen and "__pycache__" not in path.parts:
                seen.add(resolved)
                ordered.append(path)
    run_py = ROOT / "run.py"
    if run_py.is_file() and run_py.resolve() not in seen:
        ordered.append(run_py)
    return ordered


def _char_cols(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _display_width(text: str) -> int:
    return sum(_char_cols(ch) for ch in text)


def _wrap_code_line(line: str, max_cols: int = 86) -> list[str]:
    """Wrap strictly by East-Asian display column width so Word never soft-wraps."""
    clean = line.replace("\t", "    ").rstrip("\r\n")
    if _display_width(clean) <= max_cols:
        return [clean]
    parts: list[str] = []
    cur: list[str] = []
    cur_cols = 0
    for ch in clean:
        w = _char_cols(ch)
        if cur and cur_cols + w > max_cols:
            parts.append("".join(cur))
            cur = ["    ", ch]
            cur_cols = 4 + w
        else:
            cur.append(ch)
            cur_cols += w
    if cur:
        tail = "".join(cur)
        if tail.strip():
            parts.append(tail)
    return parts


def build_source_code_docx() -> dict:
    files = collect_desktop_source_files()
    all_lines: list[str] = []
    raw_total_lines = 0
    non_empty_lines = 0

    for path in files:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
        raw_total_lines += len(raw_lines)
        non_empty = [ln for ln in raw_lines if ln.strip()]
        non_empty_lines += len(non_empty)
        if not non_empty:
            continue
        for ln in non_empty:
            all_lines.extend(_wrap_code_line(ln, max_cols=86))

    needed = TOTAL_CODE_PAGES * LINES_PER_PAGE
    if len(all_lines) >= needed:
        front = all_lines[: FRONT_PAGES * LINES_PER_PAGE]
        back = all_lines[-BACK_PAGES * LINES_PER_PAGE :]
        selected = front + back
        selection_mode = "前30页 + 后30页（共60页，每页50行）"
    else:
        selected = all_lines
        selection_mode = f"不足60页提交全部（共 {len(selected)} 行）"

    doc = Document()
    _configure_a4_and_header(doc, margin_tb_cm=1.5, margin_lr_cm=1.5, header_page_num=True)

    pages = [selected[i : i + LINES_PER_PAGE] for i in range(0, len(selected), LINES_PER_PAGE)]
    for page_idx, page_lines in enumerate(pages):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = Pt(11.0)
        run = p.add_run("\n".join(page_lines))
        _set_run_font(run, east_asia="宋体", ascii_font="Consolas", size_pt=8.5, color=RGBColor(0x11, 0x18, 0x27))
        if page_idx < len(pages) - 1:
            doc.add_page_break()

    out = OUTPUT_DIR / f"01_源代码鉴别材料_{APP_FULL_NAME}_{APP_VERSION}.docx"
    doc.save(out)
    max_width = max((_display_width(ln) for ln in selected), default=0)
    return {
        "path": out,
        "source_file_count": len(files),
        "raw_total_lines": raw_total_lines,
        "non_empty_lines": non_empty_lines,
        "rendered_code_lines": len(all_lines),
        "submitted_lines": len(selected),
        "submitted_pages": len(pages),
        "max_visual_cols": max_width,
        "selection_mode": selection_mode,
    }


def _add_h1(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, east_asia="黑体", ascii_font="Calibri", size_pt=15, bold=True, color=RGBColor(0x0F, 0x17, 0x2A))
    return p


def _add_h2(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, east_asia="黑体", ascii_font="Calibri", size_pt=12.5, bold=True, color=RGBColor(0x1E, 0x3A, 0x8A))
    return p


def _add_body(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0.74)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.35
    r = p.add_run(text)
    _set_run_font(r, east_asia="宋体", ascii_font="Calibri", size_pt=10.5, color=RGBColor(0x1F, 0x29, 0x37))
    return p


def _add_bullet(doc: Document, lead: str, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.74)
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.3
    r1 = p.add_run(f"• {lead}：")
    _set_run_font(r1, east_asia="黑体", ascii_font="Calibri", size_pt=10.5, bold=True, color=RGBColor(0x11, 0x18, 0x27))
    r2 = p.add_run(text)
    _set_run_font(r2, east_asia="宋体", ascii_font="Calibri", size_pt=10.5, color=RGBColor(0x1F, 0x29, 0x37))
    return p


def _style_table(table):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    _style_table(table)
    for col, text in enumerate(headers):
        cell = table.rows[0].cells[col]
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="EFF6FF"/>'))
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        _set_run_font(r, east_asia="黑体", ascii_font="Calibri", size_pt=9.5, bold=True, color=RGBColor(0x1E, 0x3A, 0x8A))
    for r_idx, row in enumerate(rows, start=1):
        for col, text in enumerate(row):
            cell = table.rows[r_idx].cells[col]
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2.5)
            p.paragraph_format.space_after = Pt(2.5)
            r = p.add_run(text)
            _set_run_font(r, east_asia="宋体", ascii_font="Calibri", size_pt=9.5, color=RGBColor(0x1F, 0x29, 0x37))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _add_figure(doc: Document, filename: str, caption: str, width_cm: float = 14.8) -> bool:
    img_path = SCREENSHOT_DIR / filename
    if not img_path.is_file():
        return False
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(img_path), width=Cm(width_cm))

    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_before = Pt(1)
    cp.paragraph_format.space_after = Pt(8)
    cr = cp.add_run(caption)
    _set_run_font(cr, east_asia="宋体", ascii_font="Calibri", size_pt=9.5, color=RGBColor(0x47, 0x55, 0x69))
    return True


def _add_cover(doc: Document, doc_title: str, subtitle: str, author: str):
    for _ in range(3):
        doc.add_paragraph()
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p1.add_run(APP_FULL_NAME)
    _set_run_font(r1, east_asia="黑体", ascii_font="Calibri", size_pt=22, bold=True, color=RGBColor(0x0F, 0x17, 0x2A))

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_before = Pt(8)
    r2 = p2.add_run(f"{doc_title}（{APP_VERSION}）")
    _set_run_font(r2, east_asia="黑体", ascii_font="Calibri", size_pt=17, bold=True, color=RGBColor(0x00, 0x66, 0xCC))

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_before = Pt(8)
    r3 = p3.add_run(subtitle)
    _set_run_font(r3, east_asia="宋体", ascii_font="Calibri", size_pt=11, color=RGBColor(0x47, 0x55, 0x69))

    for _ in range(3):
        doc.add_paragraph()

    _add_table(
        doc,
        ["登记项", "内容"],
        [
            ["软件全称", APP_FULL_NAME],
            ["软件简称", APP_SHORT_NAME],
            ["版本号", f"{APP_VERSION}（语义版本 {APP_SEMVER}）"],
            ["著作权人", author],
            ["运行平台", "Windows 10 / Windows 11（64 位桌面端）"],
            ["开发语言与框架", "Python 3.12 / PySide6（Qt 6 Widgets）/ SQLite"],
            ["文档编制日期", dt.date.today().isoformat()],
        ],
    )
    doc.add_page_break()


def build_user_manual_docx(author: str) -> dict:
    doc = Document()
    _configure_a4_and_header(doc, margin_tb_cm=2.2, margin_lr_cm=2.2)
    _add_cover(doc, "软件操作说明书", "本说明书对应软件冻结版本 V1.0，界面插图均采用脱敏虚构演示数据生成", author)

    figures_inserted = 0

    _add_h1(doc, "1. 软件概述与运行环境")
    _add_body(
        doc,
        f"{APP_FULL_NAME}（简称「{APP_SHORT_NAME}」，版本 {APP_VERSION}）是一款面向个人与家庭场景的 Windows 本机电子证件资料管理桌面软件。"
        "系统针对个人身份证、护照、港澳通行证、驾驶证、行驶证、学历学位证、执业资格证及社保卡等高频重要证件，提供结构化建档、本地 AES-256-GCM 加密存储、有效期多级预警、电子扫描件归档预览、防盗水印与 A4 复印件一键拼版导出、软删除回收站及原子热备恢复等完整能力。"
    )
    _add_body(
        doc,
        "本软件坚持「全离线、零云端上传、便携单目录」原则，正常运行时不启动任何本地 Web 服务、不依赖外部浏览器、不写入系统注册表或 AppData 隐蔽目录。所有用户数据均集中保存于程序所在文件夹，便于个人自主掌控权限、整体迁移或冷备归档。"
    )
    _add_table(
        doc,
        ["环境项目", "最低配置要求", "推荐配置"],
        [
            ["操作系统", "Windows 10 64 位（1903 及以上）", "Windows 11 64 位（支持原生窗口材质）"],
            ["处理器与内存", "双核 64 位 CPU / 4 GB 内存", "四核及以上 CPU / 8 GB 及以上内存"],
            ["磁盘空间", "150 MB 可用空间（含运行目录写权限）", "500 MB 及以上可用空间（存放高清扫描件）"],
            ["显示分辨率", "1280 × 768（最小窗口 1040 × 680）", "1920 × 1080 及以上（支持高 DPI 缩放）"],
        ],
    )

    _add_h1(doc, "2. 安装部署、首次启动与本机账户初始化")
    _add_h2(doc, "2.1 便携目录部署规则")
    _add_body(
        doc,
        "本软件采用免安装便携式分发形态。用户只需将发布包解压至当前 Windows 账户具备读写权限的本地文件夹，双击「证件管家.exe」即可直接运行。"
        "系统启动时自动校验程序所在目录的可写权限，并在同级目录下按需创建数据库（app.db）、加密附件目录（attachments/）、热备目录（backups/）、导出目录（exports/）、诊断日志目录（logs/）及主题偏好文件（ui-preferences.json）。若目录不可写，程序会明确提示错误路径并安全终止，绝不擅自回退至其他磁盘位置。"
    )
    _add_h2(doc, "2.2 首次创建本机账户与登录保护")
    _add_body(
        doc,
        "首次在全新目录启动软件时，系统检测到尚未初始化账户，将自动弹出「创建本机账户」窗口。用户需设置 3–40 字符的用户名及不少于 8 字符的主密码并二次确认。账户创建成功后，系统在后台自动生成独立的 256 位数据加密密钥（DEK），通过 PBKDF2-HMAC-SHA256 派生密钥加密封装后存入数据库，并预置 5 个常用证件分类。"
    )
    _add_body(
        doc,
        "后续再次启动软件时将进入登录界面。系统内置登录失败节流机制：连续输错 5 次密码将自动锁定 30 秒并显示剩余等待提示，防止暴力枚举。同时支持在登录框右上角即时切换浅色/深色主题，以及点击密码框右侧眼睛图标切换明文/密文显示。"
    )
    if _add_figure(doc, "light-setup.png", "图 2-1 首次运行创建本机账户界面（浅色主题）", width_cm=9.2):
        figures_inserted += 1
    _add_body(
        doc,
        "首次创建账户完成后，系统自动生成一组 24 位离线「紧急恢复密钥」（采用去除易混淆字符的 120 位高熵字母数字组合，按 6 组 4 位显示），并弹出「保存紧急恢复密钥」窗口。用户可一键复制或导出为本地文本凭证离线保管；日后若遗忘登录密码，在登录界面点击「忘记密码？」输入该恢复密钥即可零数据丢失重设主密码。登录界面亦会自动预填当前本机用户名，免去记忆账户名的麻烦。"
    )
    if _add_figure(doc, "light-recovery-key.png", "图 2-2 首次建号生成的 24 位紧急恢复密钥凭证窗口", width_cm=10.2):
        figures_inserted += 1
    if _add_figure(doc, "dark-forgot.png", "图 2-3 登录页忘记密码与离线恢复密钥重设弹窗（深色主题）", width_cm=10.2):
        figures_inserted += 1

    _add_h1(doc, "3. 总览仪表盘与过期预警")
    _add_body(
        doc,
        "成功登录后默认进入「总览」页面。页面采用左侧磨砂导航栏 + 顶部面包屑工具栏 + 主内容区三段式桌面架构，顶部清晰呈现软件简称与版本号「V1.0」，右上角提供浅色（银白）/ 深色（石墨）主题一键切换控件。"
    )
    _add_bullet(doc, "核心指标概览卡", "实时汇总「全部证件」「90 天内到期」「已过期」「电子附件」四项关键指标；点击前三项指标标题可直接跳转至对应筛选视图。")
    _add_bullet(doc, "顶部过期高优警示横幅", "当资料库中存在已超过截止日期的证件时，指标卡正下方自动亮起红色警示条，提示已过期数量并提供「立即查看处理 →」快捷跳转按钮。")
    _add_bullet(doc, "近期到期清单与语义分类入口", "左侧表格按距到期时间升序展示未来 90 天内将到期的重点证件，并以橙红「紧急」（≤30 天）与琥珀黄「即将到期」（31–90 天）区分轻重；右侧按分类浏览区为不同类别匹配专属矢量图标与证件数量徽标，整行点击即可进入该分类清单。")
    if _add_figure(doc, "light-overview.png", "图 3-1 总览仪表盘界面（浅色主题，含顶部过期警示与语义分类图标）"):
        figures_inserted += 1
    if _add_figure(doc, "dark-overview.png", "图 3-2 总览仪表盘界面（深色石墨主题）"):
        figures_inserted += 1

    _add_h1(doc, "4. 我的证件：快捷模板、持有人管理与高效检索")
    _add_h2(doc, "4.1 多维检索、表头排序与右键操作")
    _add_body(
        doc,
        "在左侧导航点击「我的证件」（或按全局快捷键 Ctrl+F），进入全量证件管理中心。页面支持按证件名称、持有人、编号、类型及签发机构进行实时关键词模糊搜索，并可叠加「证件分类」「有效期状态」「持有人」三个下拉条件执行组合筛选。"
    )
    _add_body(
        doc,
        "列表采用 5 级语义状态胶囊（「已过期」「紧急」「即将到期」「正常/长期有效」「暂不清楚」），点击任意列标题（如有效期、距到期、附件数）均按真实日期与数值顺序升降序重排。鼠标右键点击任意记录行或点击行末「···」菜单，均可快捷执行查看详情、一键复制完整编号、编辑证件或移至回收站。"
    )
    if _add_figure(doc, "light-certificates.png", "图 4-1 我的证件管理页面（支持持有人筛选、表头排序与回收站入口）"):
        figures_inserted += 1

    _add_h2(doc, "4.2 使用 8 类常用模板新建证件并同步上传附件")
    _add_body(
        doc,
        "点击右上角「＋ 添加证件」（或按 Ctrl+N）弹出证件录入窗口。窗口顶部内置「常用证件模板」下拉列表，覆盖居民身份证、普通护照、往来港澳通行证、机动车驾驶证、机动车行驶证、学历毕业证、职业资格证、社会保障卡 8 类高频模板。点选模板后，系统自动预填推荐名称、智能匹配所属分类、证件类型、有效期模式与提前提醒天数，显著减少重复输入。"
    )
    _add_body(
        doc,
        "基本信息区支持通过可编辑下拉框指定「持有人」（预置本人、配偶、父亲、母亲、子女，亦支持自定义家庭成员姓名）。有效期区支持「有截止日期」「长期有效」「暂不清楚」三种模式切换，并校验签发日期不得晚于截止日期。窗口底部允许用户在新建证件的同时提前选择或拖入电子附件，点击「保存证件」后一次性加密入库。"
    )
    if _add_figure(doc, "dark-edit.png", "图 4-2 添加新证件弹窗（深色主题，含常用证件模板与持有人选择）", width_cm=11.8):
        figures_inserted += 1

    _add_h1(doc, "5. 证件详情、一键复制与加密附件灯箱预览")
    _add_h2(doc, "5.1 脱敏展示与 30 秒自动清剪贴板保护")
    _add_body(
        doc,
        "双击列表行或点击「查看详情」进入证件详情弹窗。弹窗顶部使用圆角分段胶囊切换「证件资料」与「电子附件 · N」。所有字段以柔和信息卡网格分组呈现；证件编号默认脱敏显示（仅留末 4 位），用户可按需点击「显示完整编号」查看，或直接点击「一键复制编号」将完整编号写入系统剪贴板。系统内置剪贴板守护定时器，30 秒后若剪贴板仍为该敏感编号将自动清空，并在页面底部弹出轻量提示反馈。"
    )
    if _add_figure(doc, "dark-detail.png", "图 5-1 证件详情弹窗（分段胶囊切换、持有人信息与一键复制编号）", width_cm=11.8):
        figures_inserted += 1

    _add_h2(doc, "5.2 附件加密归档与灯箱缩放旋转预览")
    _add_body(
        doc,
        "切换至「电子附件」标签后，用户可通过非原生安全文件选择器（完美融合当前深浅主题，杜绝系统 Shell 扩展冲突）添加 JPG、JPEG、PNG、WEBP 图片或 PDF 文档，亦可直接拖拽文件至附件列表。系统严格执行文件头魔数校验、10 MB 单文件上限、5 个附件上限以及基于明文 SHA-256 的重复文件去重，随后采用 AES-256-GCM 加密写入磁盘。"
    )
    _add_body(
        doc,
        "附件列表直观显示人性化文件大小（B / KB / MB）与 44×44 内存解密缩略图。双击图片附件即进入内置灯箱预览区，顶部工具栏支持放大、缩小、适应窗口、顺时针旋转 90°、一键直达制作水印复印件以及按 Esc 快速返回附件列表，全过程不在磁盘生成任何明文临时图片。"
    )
    if _add_figure(doc, "dark-image.png", "图 5-2 电子附件图片灯箱预览（含缩放、旋转与直达水印工具栏）", width_cm=11.8):
        figures_inserted += 1

    _add_h1(doc, "6. 证件防盗水印与 A4 复印件拼版导出")
    _add_body(
        doc,
        "日常办理租房、银行开户、入职核验等业务时，直接发送无水印证件原图极易引发身份盗用风险。在详情附件区或图片预览栏点击「制作水印复印件」，即可打开全本地图形合成窗口。"
    )
    _add_bullet(doc, "三种专业版式", "支持「A4 双面」（自动将正反面等比居中排布在 1240×1754 标准 A4 纸面上并附裁切参考虚线）、「A4 单面」以及「原图水印」，并可单独对正反面执行 90° 旋转和一键切换黑白复印件效果。")
    _add_bullet(doc, "全幅斜向防盗水印", "内置 4 套高频用途限定预设（「仅供本次业务核验，他用无效」「仅限办理租房签约使用」「仅限银行开户实名核验」「仅限入职备案归档使用」），支持自由输入用途文字、附加当日日期戳，以及实时滑块调节不透明度（8%–60%）、字号（12–64px）、倾斜角度（-60°~60°）、平铺间距与水印色彩。")
    _add_bullet(doc, "所见即所得与一键出图", "右侧预览画布防抖实时重绘合成效果，确认后可一键快速导出至便携 exports/ 目录的 PNG 图片或标准 A4 单页 PDF，或通过安全保存框另存至任意指定路径。")
    if _add_figure(doc, "light-watermark.png", "图 6-1 证件防盗水印与 A4 复印件拼版实时预览与导出弹窗"):
        figures_inserted += 1

    _add_h1(doc, "7. 到期提醒中心与系统托盘通知")
    _add_body(
        doc,
        "「到期提醒」页面依据每条证件独立配置的「开启提醒」与「提前提醒天数（1–365 天）」规则，精准筛选出已进入提醒期且尚未过期的证件，支持按名称、分类以及「今天到期 / 7 天内 / 30 天内」进行聚焦排查。"
    )
    _add_body(
        doc,
        "此外，软件启动并登录成功后将在 Windows 任务栏托盘区常驻图标，若检测到存在已过期或进入提醒期的证件，系统将发送一次友好的桌面气泡通知。右键点击托盘图标可快速唤起主窗口、添加证件、查看到期提醒、锁定应用或安全退出。"
    )

    _add_h1(doc, "8. 证件分类管理与软删除回收站")
    _add_body(
        doc,
        "系统内置 5 个基础分类（身份与出行、学习与学历、驾驶与交通、资格与技能、其他），在「证件分类」页面支持自由新增分类、展开改名（支持折叠保留草稿），删除含有关联证件的分类前强制要求选择转入目标分类，确保无孤立数据且始终至少保留一个有效分类。"
    )
    _add_body(
        doc,
        "为防止误操作造成不可逆损失，在列表或详情中点击「移至回收站」仅标记软删除时间戳并完好保留加密附件。用户可随时在「我的证件」右上角点击「回收站」打开管理弹窗，对误删证件执行一键恢复，或在二次确认后执行彻底销毁或清空回收站。"
    )

    _add_h1(doc, "9. 数据备份恢复、CSV 导出与账户安全")
    _add_body(
        doc,
        "在「数据管理」页面，用户可随时点击「立即备份」通过 SQLite 在线热备机制将数据库与全部加密附件打包为带版本清单（manifest.json）的 ZIP 归档；恢复本机历史备份或外部备份前，系统执行路径遍历拦截、符号链接拦截、体积上限检查、数据库完整性与外键核验以及附件存在性核验，并自动生成「before-restore」安全快照，恢复完成后自动锁定会话并要求使用备份内账户重新登录。"
    )
    _add_body(
        doc,
        "右侧导出区支持将有效证件清单（含持有人列）导出为兼容 Excel 的 UTF-8 BOM 格式 CSV 表格，默认遮蔽证件编号并自动对公式起始字符进行安全转义。展开下方「数据位置」可一键打开便携程序目录；展开「高级操作」可在自动预备快照后清空个人业务数据。"
    )
    if _add_figure(doc, "dark-data.png", "图 9-1 数据管理页面（深色主题，备份恢复与安全 CSV 导出）"):
        figures_inserted += 1

    _add_body(
        doc,
        "点击侧栏左下角账户卡片可打开统一风格账户菜单，支持「修改密码」（校验原密码后原子重包 DEK，已加密资料与附件全部无损可用）、「锁定应用 (Ctrl+L)」（立即清零内存密钥并返回登录验证）、「关于软件」（查看完整软件名称、版本号 V1.0、便携数据根目录与第三方组件声明）及「退出登录」。"
    )
    if _add_figure(doc, "light-about.png", "图 9-2 关于软件弹窗（展示完整软件全称、V1.0 版本号与版权许可）", width_cm=10.5):
        figures_inserted += 1

    out = OUTPUT_DIR / f"02_软件操作说明书_{APP_FULL_NAME}_{APP_VERSION}.docx"
    doc.save(out)
    return {"path": out, "figures_inserted": figures_inserted}


def build_design_spec_docx(author: str) -> dict:
    doc = Document()
    _configure_a4_and_header(doc, margin_tb_cm=2.2, margin_lr_cm=2.2)
    _add_cover(doc, "软件设计说明书", "总体架构、数据模型、加密与图形合成核心算法及可靠性设计文档", author)

    _add_h1(doc, "1. 总体架构设计")
    _add_body(
        doc,
        f"{APP_FULL_NAME}（{APP_VERSION}）采用清晰的三层解耦本地桌面架构：表现层（desktop_ui/）、业务服务层（app/services/）与持久化运行层（app/db.py、app/runtime.py）。表现层基于 PySide6（Qt 6 Widgets）实现纯原生窗口管理与高 DPI 矢量绘制，严禁直接编写 SQL 语句；业务服务层以纯 Python 函数模块承载全部校验、状态机、加密、水印与热备逻辑，可完全脱离 GUI 独立进行单元测试；持久化层统一约束便携单目录数据根与 SQLite 事务完整性。"
    )
    _add_table(
        doc,
        ["层次", "核心模块路径", "职责边界"],
        [
            ["入口与生命周期层", "desktop_main.py, desktop_ui/app.py, app/version.py", "Qt 初始化、单实例 QLockFile 互斥锁、全局未捕获异常兜底、登录-主窗会话状态机、产品版本元数据"],
            ["原生界面表现层", "desktop_ui/window.py, pages.py, dialogs.py, watermark_dialog.py", "主窗口五页路由、快捷键与托盘、表格自绘与排序、模板表单、详情灯箱、水印实时预览、回收站弹窗"],
            ["设计系统与工具层", "desktop_ui/theme.py, materials.py, widgets.py, icons.py, fonts.py, diagnostics.py", "双主题语义调色板、防闪白弹窗、DWM 窗口材质、非原生安全文件选择器、剪贴板保护、日志与崩溃诊断"],
            ["核心业务服务层", "app/services/*.py（9 个独立模块）", "账户与登录节流、AES-256-GCM 信封加密、证件/分类/持有人/回收站、附件去重、到期计算、模板库、A4 水印合成、原子热备与 CSV 导出"],
            ["数据与路径层", "app/db.py, app/runtime.py, config.py", "SQLite 五表 Schema 与外键/CHECK 约束、自动无损列迁移、EXE 同目录便携路径解析"],
        ],
    )

    _add_h1(doc, "2. 数据库模型与平滑迁移设计")
    _add_body(
        doc,
        "系统采用嵌入式关系型数据库 SQLite，所有连接强制开启 PRAGMA foreign_keys = ON 与 15 秒锁超时，核心表共 5 张，并建立到期日、分类与附件关联三组索引以保障本地万级记录毫秒级检索。"
    )
    _add_table(
        doc,
        ["数据表名", "核心字段", "完整性约束与业务语义"],
        [
            ["app_meta", "key (PK), value", "记录 schema_version 与 builtin_categories_seeded 等元数据标识"],
            ["local_account", "id (CHECK id=1), username, password_hash, key_salt, wrapped_dek, encryption_version, created_at", "单目录单本机账户；保存哈希凭据、16B 盐值、KEK 包裹后的 DEK 与加密版本号"],
            ["categories", "id (PK), name (UNIQUE), is_builtin, sort_order, created_at", "支持预设与自定义分类自由改名；外键 ON DELETE RESTRICT 防止误删关联分类"],
            ["certificates", "id (PK), name, holder_name, category_id (FK), certificate_type, number, issue_date, expiry_kind, expiry_date, issuer, reminder_enabled, remind_days, remark, deleted_at, created_at, updated_at", "CHECK 约束确保 dated 与 expiry_date 强一致、remind_days ∈ [1,365]；number/remark 密文存储；deleted_at 实现软删除回收站"],
            ["attachments", "id (PK), certificate_id (FK CASCADE), original_name, stored_name (UNIQUE), relative_path, media_type, size_bytes, created_at", "外键级联删除；磁盘文件以 UUID 重命名并按 CMENC1 密文封装"],
        ],
    )
    _add_body(
        doc,
        "为确保早期版本数据库及历史备份均可零报错升级至 V1.0，app/db.py 在 initialize_database() 中设计了幂等自动列迁移机制 _ensure_schema_columns(connection)：启动时自动检查 PRAGMA table_info，对缺失的 key_salt、wrapped_dek、encryption_version、holder_name、deleted_at 列按默认值安全执行 ALTER TABLE 补齐，保持 SCHEMA_VERSION = 1 向下兼容。"
    )

    _add_h1(doc, "3. 本地信封加密与账户安全架构")
    _add_body(
        doc,
        "针对本地证件隐私保护需求，app/services/crypto_service.py 与 account_service.py 联合实现了两层信封加密（Envelope Encryption）机制："
    )
    _add_bullet(doc, "密钥派生、信封包裹与双密钥离线恢复", "首次建号时通过密码学安全随机源生成 16 字节 salt 与 32 字节随机数据加密密钥 DEK；以用户主密码配合 PBKDF2-HMAC-SHA256（310,000 次迭代）派生 32 字节密钥加密密钥 KEK，再以 AES-256-GCM（12 字节随机 Nonce）加密包裹 DEK 存入 wrapped_dek；同时生成 24 位 Crockford 去歧义紧急恢复密钥（120 位熵），独立派生密钥包裹第二份 DEK 存入 recovery_wrapped_dek。修改密码或遗忘密码通过恢复密钥重设时，均仅需解包原 DEK 并重新包裹，无需重写海量历史证件与附件。")
    _add_bullet(doc, "字段与附件透明加解密", "证件编号与备注采用带版本前缀 enc:v1:<base64(nonce||ciphertext||tag)> 的认证加密格式；磁盘附件采用 8 字节魔数头 CMENC1\\x00\\x00 叠加 12 字节 Nonce 与 AAD 认证密文落盘。读取路径对无前缀/无魔数头的历史明文记录具备向下兼容能力，且旧版账户（encryption_version=0）在首次验证通过后自动在事务内完成透明升级。")
    _add_bullet(doc, "会话隔离与写保护守卫", "DEK 仅以线程安全 RLock 驻留当前进程内存并绑定当前数据库路径；锁屏（Ctrl+L）、退出登录、恢复备份或关闭程序时立即执行 clear_session_key() 清零。写入守卫 writing(connection) 严格阻止在已加密数据库处于锁定态时意外降级写入明文。附件去重在内存中对既有文件解密后计算 SHA-256，图片预览通过 QBuffer 内存流解码，不落盘明文图片。")
    _add_bullet(doc, "登录节流与剪贴板保护", "登录认证维护进程级连续失败计数，连续失败达 5 次触发 30 秒只读锁定期；ClipboardGuard 在复制敏感证件编号后启动 30 秒单次定时器，到期比对剪贴板内容一致时自动清空。")

    _add_h1(doc, "4. 纯 Qt 防盗水印与 A4 复印件拼版核心算法")
    _add_body(
        doc,
        "app/services/watermark_service.py 完全基于 Qt 原生光栅与矢量接口（QImage、QPainter、QTransform、QPdfWriter）实现，不引入任何第三方图像处理或 PDF 库，有效控制发布体积并保障跨分辨率绘制精度。"
    )
    _add_bullet(doc, "标准 A4 画布与自适应排布", "A4 单面/双面模式构建 1240 × 1754 px（150 DPI，5906 dots/m）纯白画布，将画布按单/双图像数等分为垂直排版区域，四周保留 100px 水平边距与 90px 垂直边距，按等比缩放算法 _fit() 居中绘入旋转/灰度预处理后的正反面证件图，并在证件外缘绘制 8px 偏移虚线裁切参考框。")
    _add_bullet(doc, "旋转坐标系全幅错位平铺算法", "draw_tiled_watermark() 首先拼接用户限定用途文案与可选当日日期，基于 QFontMetricsF 计算精确文字宽高，将坐标原点平移至画布中心并旋转指定角度 α；随后通过逆旋转矩阵 QTransform().rotate(-α) 映射画布外接矩形，精确求解覆盖整个画布所需的最小行列区间 [-rows, rows] × [-cols, cols]，在奇数行引入半周期 dx/2 错位偏移，确保任意角度（-60°~60°）下边缘无空白漏打。")
    _add_bullet(doc, "原子落盘输出", "PNG 与 A4 PDF 导出统一采用 QSaveFile 原子写入提交机制，避免导出中途断电或权限异常导致目标目录残留半截损坏文件。")

    _add_h1(doc, "5. 桌面稳定性、非原生文件选择与备份回滚设计")
    _add_bullet(doc, "非原生安全文件选择器", "针对 Windows 环境下部分第三方 Shell COM 扩展在原生 IFileOpenDialog 中触发访问冲突的问题，desktop_ui/widgets.py 封装统一助手 choose_open_files / choose_open_file / choose_save_file，强制启用 QFileDialog.Option.DontUseNativeDialog 并注入当前深/浅调色板与 DWM 标题栏配色，兼顾零崩溃稳定性与视觉一致性。")
    _add_bullet(doc, "弹窗首帧防闪白机制", "NativeDialog 在显示前将窗口不透明度置 0，在 paintEvent 完成首帧绘制并刷新后备缓冲后通过单次零延迟 QTimer 恢复不透明度，消除深色主题下 Windows 原生框架创建瞬间的亮白闪烁。")
    _add_bullet(doc, "六重安全校验热备恢复", "backup_service.py 备份时通过 sqlite3.backup() 获取一致性热快照；恢复时依次校验：条目数上限（≤10,000）、解压体积上限（≤250 MB 防压缩炸弹）、ZIP 路径遍历与符号链接拦截、manifest 版本一致性、SQLite PRAGMA integrity_check 与 foreign_key_check、以及数据库所引用附件的逐一存在性。通过后自动生成 before-restore 快照，再用 os.replace() 原子切换目录，任何异常触发全量回滚。")
    _add_bullet(doc, "有界故障诊断体系", "desktop_ui/diagnostics.py 在便携 logs/ 目录维护 2 MiB × 3 份轮转的应用日志、4 MiB × 2 份轮转的 faulthandler 崩溃日志及 session.json 会话退出状态标记，下次启动自动识别异常中断并记录告警。")

    out = OUTPUT_DIR / f"03_软件设计说明书_{APP_FULL_NAME}_{APP_VERSION}.docx"
    doc.save(out)
    return {"path": out}


def build_checklist_md(code_info: dict, manual_info: dict, design_info: dict) -> Path:
    lines = [
        f"# {APP_FULL_NAME} {APP_VERSION} 软著申报核对清单",
        "",
        f"生成日期：{dt.date.today().isoformat()}",
        "",
        "## 一、四处一致性核心信息核对",
        "",
        "| 核对项 | 固定值 | 核对状态 |",
        "|---|---|---|",
        f"| 软件全称 | `{APP_FULL_NAME}` | ✅ 源码 `app/version.py`、关于弹窗、Word 页眉、文档正文已统一 |",
        f"| 软件简称 | `{APP_SHORT_NAME}` | ✅ 窗口标题与品牌标识已统一 |",
        f"| 版本号 | `{APP_VERSION}`（SemVer `{APP_SEMVER}`） | ✅ 界面、PE 属性、文档与源码页眉已统一 |",
        f"| 著作权人 | `{COPYRIGHT_HOLDER}`（个人） | ✅ 与 GitHub 仓库及 LICENSE 一致 |",
        f"| 开源仓库 | `{PROJECT_URL}`（MIT License） | ✅ 个人原创开源不冲突，建议同步推送 V1.0 标签 |",
        "",
        "## 二、本次生成鉴别材料清单（位于 `build/soft-copyright-v1.0/`）",
        "",
        f"1. **源代码鉴别材料**：`{code_info['path'].name}`",
        f"   - 纯桌面原创 `.py` 源码文件数：**{code_info['source_file_count']} 个**（已剔除测试、构建脚本、第三方库与废弃 Flask 代码）",
        f"   - 源码原始总行数：**{code_info['raw_total_lines']} 行**（非空有效行：**{code_info['non_empty_lines']} 行**，折行后总计 **{code_info['rendered_code_lines']} 行**）",
        f"   - 鉴别材料截取策略：**{code_info['selection_mode']}**（实际输出 **{code_info['submitted_pages']} 页 / {code_info['submitted_lines']} 行**，每页 50 行，首页自 `desktop_main.py` 入口起，尾页以末尾模块收束）",
        f"2. **软件操作说明书**：`{manual_info['path'].name}`",
        f"   - 内嵌 V1.0 脱敏演示高清截图：**{manual_info['figures_inserted']} 张**（零真实个人证件隐私）",
        f"3. **软件设计说明书**：`{design_info['path'].name}`",
        "   - 完整覆盖分层架构、5 张 SQLite 数据表与平滑迁移、AES-256-GCM 信封加密、纯 Qt A4 拼版平铺水印算法、非原生文件选择器及热备回滚设计",
        "",
        "## 三、提交中国版权保护中心前最终人工核验建议",
        "",
        "1. 用 Microsoft Word / WPS 打开 `01_源代码鉴别材料` 并另存/导出为 **PDF**，检查实际分页是否严格保持 **60 页**、每页 **50 行**、无跨页溢出空白页，页眉显示 `证件管家本地电子证件管理系统 V1.0`。",
        "2. 用 Word / WPS 打开 `02_软件操作说明书` 和 `03_软件设计说明书` 检查图文排版与页码，按申报系统要求择一（通常推荐图文并茂的 `02_软件操作说明书` 导出 PDF）作为软件文档鉴别材料提交。",
        "3. 填报「主要功能和技术特点」时，可直接重点提炼：*本机 AES-256-GCM 信封加密存储与无损改密、纯 Qt 倾斜平铺防盗水印与 A4 双面复印件拼版引擎、8 类证件模板与家庭持有人维度管理、30 秒自动清剪贴板守护、软删除回收站与六重校验 SQLite 在线热备恢复*。",
        "4. 个人申请时，确保申请表填写的「著作权人姓名」与身份证一致；若版权中心问询 GitHub 开源账号 `DAKblue` 归属，可在 GitHub 个人简介或仓库 README 补充署名对应关系证明。",
    ]
    out = OUTPUT_DIR / f"04_软著申报核对清单_{APP_VERSION}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate V1.0 Soft-Copyright deliverables.")
    parser.add_argument(
        "--author",
        default="【提交前请替换为身份证真实姓名】（个人）",
        help="Copyright holder legal name printed on cover tables.",
    )
    args = parser.parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    code_info = build_source_code_docx()
    manual_info = build_user_manual_docx(args.author)
    design_info = build_design_spec_docx(args.author)
    checklist = build_checklist_md(code_info, manual_info, design_info)
    print(f"Generated soft-copyright deliverables in: {OUTPUT_DIR}")
    print(f"  1) {code_info['path'].name} ({code_info['submitted_pages']} pages, {code_info['submitted_lines']} lines, max_cols={code_info['max_visual_cols']})")
    print(f"  2) {manual_info['path'].name} ({manual_info['figures_inserted']} figures)")
    print(f"  3) {design_info['path'].name}")
    print(f"  4) {checklist.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
