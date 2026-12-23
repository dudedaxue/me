#!/usr/bin/env python3
"""
读取当前目录下的 index.html，利用其内置的 I18N_ZH / I18N_EN / I18N_TW 字典与 DOM 规则，
生成 CN/index.html、EN/index.html、HK/index.html 三个独立静态语言版本。

用法：
    python build_i18n.py
    python build_i18n.py --input index-v5.html
"""

import argparse
import html as html_lib
import json
import os
import re
from pathlib import Path
from bs4 import BeautifulSoup

# 与页面 script 中保持一致的选择器与固定替换项
TEXT_SELECTOR = ",".join([
    ".logo-name",
    ".nav-links > a",
    ".hero-badge",
    ".hero h1",
    ".hero p.subtitle",
    ".hero-actions a",
    ".stat-num",
    ".stat-label",
    ".section-tag",
    ".section-title",
    ".section-desc",
    ".badge",
    "h3",
    ".card > div > p",
    ".card-links a",
    ".paper-venue",
    ".paper-abstract summary",
    ".paper-abstract p",
    ".cert-badge > div",
    ".mentorship-list li",
    ".photo-banner p",
    ".photo-banner a",
    ".photo-tag",
    "#fContact",
    "#fAcademic",
    "#fCopyright",
])

HERO_TITLE_HTML = {
    "tw": '探索計算邊界，<br><span>連接雲端教學與無線電波</span>',
    "en": 'Pushing the Boundaries of Computing,<br><span>Connecting Cloud Teaching &amp; Radio Waves</span>',
}

DOC_TITLE = {
    "zh": "陈明博士 | 学者 · 云计算教育者 · 极客 · 摄影师",
    "tw": "陳明博士 | 學者 · 雲端運算教育者 · 極客 · 攝影師",
    "en": "Dr. Ming Chen | Scholar · Cloud Educator · Geek · Photographer",
}

HTML_LANG = {
    "zh": "zh-CN",
    "tw": "zh-Hant-HK",
    "en": "en",
}

OUT_DIRS = {
    "zh": "CN",
    "en": "EN",
    "tw": "HK",
}


def extract_js_object(source: str, var_name: str) -> dict:
    """从 HTML 的 <script> 中提取形如 `const I18N_EN = { ... };` 的 JSON 对象。"""
    pattern = rf"const\s+{re.escape(var_name)}\s*=\s*(\{{.*?\}});"
    m = re.search(pattern, source, re.S)
    if not m:
        raise ValueError(f"未在 HTML 中找到变量定义: const {var_name} = {{...}};")
    raw = m.group(1)
    # 去掉对象末尾可能存在的多余逗号，确保可被 json.loads 解析
    raw = re.sub(r",\s*}", "}", raw)
    return json.loads(raw)


def key_of(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "<br>", s, flags=re.I)
    s = html_lib.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def plain_key(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def build_variant(raw_html: str, lang: str, dicts: dict) -> str:
    soup = BeautifulSoup(raw_html, "html.parser")
    if soup.html is not None:
        soup.html["lang"] = HTML_LANG[lang]
    if soup.title is not None:
        soup.title.string = DOC_TITLE[lang]

    mapping = dicts[lang]
    plain_mapping = {plain_key(k): v for k, v in mapping.items()}

    # 逐个替换匹配的节点内容
    for el in soup.select(TEXT_SELECTOR):
        inner = el.decode_contents()
        k = key_of(inner)
        pk = plain_key(inner)
        translated = mapping.get(k)
        if translated is None:
            translated = plain_mapping.get(pk)
        if translated is not None:
            el.clear()
            frag = BeautifulSoup(translated, "html.parser")
            el.append(frag)

    # 单独处理 hero h1（与前端 applyLang 逻辑保持一致）
    hero_h1 = soup.select_one(".hero h1")
    if hero_h1 is not None and lang in HERO_TITLE_HTML:
        hero_h1.clear()
        hero_h1.append(BeautifulSoup(HERO_TITLE_HTML[lang], "html.parser"))

    # 更新语言切换按钮的 active 状态
    for btn in soup.select(".lang-switch button"):
        classes = [c for c in btn.get("class", []) if c != "active"]
        if btn.get("data-lang") == lang:
            classes.append("active")
        if classes:
            btn["class"] = classes
        elif "class" in btn.attrs:
            del btn["class"]

    # 更新主题切换按钮默认文案（默认浅色）
    theme_btn = soup.select_one("#themeToggle")
    if theme_btn is not None:
        theme_labels = {
            "zh": "🌓 切换深色",
            "tw": "🌓 切換深色",
            "en": "🌓 Dark Mode",
        }
        theme_btn.string = theme_labels[lang]

    # 在脚本初始化前注入默认语言（保留右上角按钮可继续切换）
    for script in soup.find_all("script"):
        if script.string and "updateThemeLabel();" in script.string:
            script.string = script.string.replace(
                "updateThemeLabel();",
                f"currentLang = '{lang}';\n    updateThemeLabel();",
                1,
            )
            break

    return str(soup)


def main():
    parser = argparse.ArgumentParser(description="从多语言 index.html 生成 CN/EN/HK 三个静态目录")
    parser.add_argument("--input", "-i", default="index.html", help="输入 HTML 文件路径（默认：index.html）")
    parser.add_argument("--output", "-o", default=".", help="输出根目录（默认：当前目录）")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"找不到输入文件: {input_path.resolve()}")

    raw_html = input_path.read_text(encoding="utf-8")

    dicts = {
        "zh": extract_js_object(raw_html, "I18N_ZH"),
        "en": extract_js_object(raw_html, "I18N_EN"),
        "tw": extract_js_object(raw_html, "I18N_TW"),
    }

    out_root = Path(args.output)
    for lang, folder in OUT_DIRS.items():
        target_dir = out_root / folder
        target_dir.mkdir(parents=True, exist_ok=True)
        out_file = target_dir / "index.html"
        result = build_variant(raw_html, lang, dicts)
        out_file.write_text(result, encoding="utf-8")
        print(f"已生成: {out_file} ({len(result.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
