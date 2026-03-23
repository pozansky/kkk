#!/usr/bin/env python3
"""将 src/rules.md 导出为 Word (.docx) 或 PDF。需要安装 Pandoc。"""
import os
import subprocess
import sys

def main():
    root = os.path.dirname(os.path.abspath(__file__))
    src_md = os.path.join(root, "src", "rules.md")
    if not os.path.isfile(src_md):
        print(f"未找到: {src_md}")
        sys.exit(1)

    # 检测 pandoc
    try:
        subprocess.run(["pandoc", "--version"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("未检测到 Pandoc。请先安装: https://pandoc.org/installing.html")
        print("Windows 可用: winget install --id JohnMacFarlane.Pandoc")
        sys.exit(1)

    out_docx = os.path.join(root, "rules.docx")
    out_pdf = os.path.join(root, "rules.pdf")

    for out_path, fmt in [(out_docx, "docx"), (out_pdf, "pdf")]:
        try:
            subprocess.run(
                ["pandoc", src_md, "-o", out_path],
                check=True,
                capture_output=True,
                text=True,
            )
            print(f"已导出: {out_path}")
        except subprocess.CalledProcessError as e:
            if fmt == "pdf" and (e.stderr or "").strip():
                print(f"PDF 导出失败（若未装 LaTeX，可只使用 Word）: {e.stderr[:200]}")
            else:
                print(f"导出失败 {out_path}: {e}")

if __name__ == "__main__":
    main()
