"""
Markdown → Word (.docx) 转换脚本
将锂离子电池建模与老化分析报告转为格式化的 Word 文档
"""

import re
import markdown
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
REPORT_MD = SCRIPT_DIR / "锂离子电池建模与老化分析_报告.md"
OUTPUT_DOCX = SCRIPT_DIR / "锂离子电池建模与老化分析_报告.docx"
PROJECT_ROOT = SCRIPT_DIR


def parse_markdown_sections(md_text: str):
    """将 Markdown 按标题层级拆分为节"""
    lines = md_text.split("\n")
    sections = []
    current_section = {"level": 0, "title": "", "content": []}

    for line in lines:
        header_match = re.match(r'^(#{1,6})\s+(.+)$', line)
        if header_match:
            if current_section["content"] or current_section["title"]:
                sections.append(current_section)
            level = len(header_match.group(1))
            title = header_match.group(2)
            current_section = {"level": level, "title": title, "content": []}
        else:
            current_section["content"].append(line)

    if current_section["content"] or current_section["title"]:
        sections.append(current_section)

    return sections


def extract_image_path(line: str) -> str | None:
    """从 Markdown 图片语法中提取路径: ![alt](path)"""
    m = re.search(r'!\[.*?\]\((.+?)\)', line)
    return m.group(1) if m else None


def is_table_line(line: str) -> bool:
    """判断是否表格行"""
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith("|") and stripped.endswith("|"):
        return True
    # 分隔行: |---|---|
    if re.match(r'^\|[\s\-:]+\|', stripped):
        return True
    return False


def parse_table_lines(lines: list[str]) -> list[list[str]] | None:
    """解析 Markdown 表格，返回二维列表"""
    table_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            break
        if re.match(r'^\|.*\|$', stripped):
            table_lines.append(stripped)
        elif re.match(r'^\|[\s\-:]+\|$', stripped):
            continue  # 跳过分隔行
        else:
            break

    if len(table_lines) < 2:
        return None

    # 解析表头和数据行
    rows = []
    for tl in table_lines:
        cells = [c.strip() for c in tl.strip("|").split("|")]
        rows.append(cells)

    return rows


def md_to_docx():
    """主转换函数"""
    md_text = REPORT_MD.read_text(encoding="utf-8")
    doc = Document()

    # 设置默认样式
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Microsoft YaHei"
    font.size = Pt(11)

    # 设置页面边距
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    sections = parse_markdown_sections(md_text)
    table_buffer = []
    in_code_block = False
    code_block_text = []

    for sec in sections:
        # 处理标题
        if sec["title"]:
            if sec["level"] == 1:
                p = doc.add_heading(sec["title"], level=0)
            elif sec["level"] <= 4:
                p = doc.add_heading(sec["title"], level=sec["level"])

        # 处理内容行
        for line in sec["content"]:
            stripped = line.strip()

            # 代码块处理
            if stripped.startswith("```"):
                if in_code_block:
                    # 结束代码块
                    if code_block_text:
                        code_text = "\n".join(code_block_text)
                        p = doc.add_paragraph()
                        run = p.add_run(code_text)
                        run.font.name = "Consolas"
                        run.font.size = Pt(9)
                        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
                        p.paragraph_format.left_indent = Cm(1)
                    code_block_text = []
                    in_code_block = False
                else:
                    in_code_block = True
                continue

            if in_code_block:
                code_block_text.append(stripped)
                continue

            if not stripped:
                continue

            # 表格处理
            if is_table_line(line):
                table_buffer.append(line)
                continue
            elif table_buffer:
                # 表格结束，渲染
                rows = parse_table_lines(table_buffer)
                if rows and len(rows) >= 2:
                    max_cols = max(len(r) for r in rows)
                    if max_cols < 2:
                        table_buffer = []
                        continue
                    table = doc.add_table(rows=len(rows), cols=max_cols)
                    table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    table.style = "Light Grid Accent 1"
                    for i, row_data in enumerate(rows):
                        for j, cell_text in enumerate(row_data):
                            if j < max_cols:
                                cell = table.cell(i, j)
                                cell.text = cell_text
                                if i == 0:  # 表头加粗
                                    for paragraph in cell.paragraphs:
                                        for run in paragraph.runs:
                                            run.bold = True
                table_buffer = []

            # 图片处理
            img_path = extract_image_path(line)
            if img_path:
                full_path = PROJECT_ROOT / img_path
                if full_path.exists():
                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = p.add_run()
                    run.add_picture(str(full_path), width=Inches(5.5))
                    # 找到图片的标题文本
                    caption_match = re.search(r'!\[(.*?)\]', line)
                    if caption_match and caption_match.group(1):
                        cap = doc.add_paragraph(caption_match.group(1))
                        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        cap.paragraph_format.space_before = Pt(0)
                        for run in cap.runs:
                            run.font.size = Pt(9)
                            run.font.italic = True
                continue

            # 普通段落（支持内联格式）
            p = doc.add_paragraph()

            # 处理加粗 **text**
            parts = re.split(r'(\*\*.*?\*\*)', stripped)
            for part in parts:
                if part.startswith("**") and part.endswith("**"):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                else:
                    p.add_run(part)

            p.paragraph_format.line_spacing = Pt(20)

    # 保存
    doc.save(str(OUTPUT_DOCX))
    print(f"✅ 已生成: {OUTPUT_DOCX}")


if __name__ == "__main__":
    md_to_docx()
