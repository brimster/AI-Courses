#!/usr/bin/env python3
"""Convert the AI Coding Crash Course HTML files to Markdown."""
import glob
import os
import re

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

INLINE_ESCAPE = re.compile(r"([\\`*_<>])")
WS = re.compile(r"\s+")


def escape_text(s):
    return INLINE_ESCAPE.sub(r"\\\1", s)


def norm(s):
    return WS.sub(" ", s)


class Converter:
    def __init__(self):
        self.seen = set()

    def convert(self, soup):
        title_el = soup.find("title")
        title = title_el.get_text().strip() if title_el else "Untitled"
        main = soup.find("main")
        root = main if main is not None else soup.body
        body = self.children_block(root)
        parts = ["# " + title]
        parts.extend(body)
        return "\n\n".join(parts).strip() + "\n"

    # ── Block level ────────────────────────────────────────────────
    def children_block(self, el):
        blocks = []
        for child in el.children:
            out = self.block(child)
            if out:
                blocks.append(out.strip())
        return blocks

    def block(self, el):
        if isinstance(el, Comment):
            return None
        if isinstance(el, NavigableString):
            t = el.strip()
            return t if t else None
        name = el.name

        if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = min(6, int(name[1]) + 1)  # demote by one (doc title is H1)
            return "#" * level + " " + self.inline(el).strip()
        if name == "p":
            text = self.inline(el).strip()
            cls = el.get("class") or []
            if "img-caption" in cls:
                return "*" + text + "*"
            return text
        if name in ("ul", "ol"):
            return self.list_block(el)
        if name == "pre":
            return self.pre_block(el)
        if name == "table":
            return self.table_block(el)
        if name == "blockquote":
            return self.blockquote_block(el)
        if name == "hr":
            return "---"
        if name == "img":
            return self.img_block(el)
        if name == "div":
            return self.div_block(el)
        if name in ("section", "article", "main", "body"):
            return "\n\n".join(self.children_block(el))
        # generic container
        return "\n\n".join(self.children_block(el))

    def img_block(self, el):
        alt = el.get("alt") or ""
        src = el.get("src") or ""
        return "![" + alt + "](" + src + ")"

    def pre_block(self, el):
        text = el.get_text()
        lines = text.split("\n")
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop(-1)
        text = "\n".join(lines)
        runs = re.findall(r"`+", text)
        max_run = max((len(r) for r in runs), default=0)
        fence = "`" * max(3, max_run + 1)
        return fence + "\n" + text + "\n" + fence

    def table_block(self, el):
        out = []
        first = True
        for tr in el.find_all("tr"):
            cells = tr.find_all(["th", "td"], recursive=False)
            vals = []
            for c in cells:
                v = self.inline(c).strip()
                v = v.replace("|", "\\|").replace("\n", " ")
                vals.append(v)
            out.append("| " + " | ".join(vals) + " |")
            if first:
                out.append("| " + " | ".join("---" for _ in vals) + " |")
                first = False
        return "\n".join(out)

    def blockquote_block(self, el):
        content = self.inline(el).strip()
        lines = content.split("\n")
        return "\n".join(("> " + l).rstrip() for l in lines)

    def list_block(self, el):
        cls = el.get("class") or []
        is_task = el.name == "ul" and "checklist" in cls
        is_ordered = el.name == "ol"
        start = 1
        if is_ordered and el.get("start") and str(el.get("start")).isdigit():
            start = int(el.get("start"))
        lines = []
        for i, li in enumerate(el.find_all("li", recursive=False)):
            idx = start + i if is_ordered else None
            lines.append(self.list_item(li, is_task, is_ordered, idx))
        return "\n".join(lines)

    def list_item(self, li, is_task, is_ordered, index):
        if is_task:
            marker = "- [ ] "
        elif is_ordered:
            marker = "%d. " % index
        else:
            marker = "- "
        inline_parts = []
        nested = []
        for child in li.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                nested.append(child)
            else:
                inline_parts.append(self.inline(child))
        first = marker + "".join(inline_parts).strip()
        lines = [first]
        for n in nested:
            sub = self.list_block(n)
            for sline in sub.split("\n"):
                lines.append("    " + sline)
        return "\n".join(lines)

    def div_block(self, el):
        cls = el.get("class") or []
        if "commit-map" in cls:
            return self.commit_map(el)
        if "quiz-block" in cls:
            return self.quiz_block(el)
        if "callout" in cls:
            return self.callout(el)
        if "prompt-block" in cls:
            return self.prompt_block(el)
        return "\n\n".join(self.children_block(el))

    def commit_map(self, el):
        title_el = el.find(class_="commit-map-title")
        title = title_el.get_text().strip() if title_el else "Commit Map"
        lines = ["> **" + title + "**", ">"]
        for item in el.find_all(class_="commit-map-item"):
            cid = item.find(class_="commit-id")
            cid_text = cid.get_text().strip() if cid else ""
            desc = ""
            for s in item.find_all("span", recursive=False):
                if "commit-id" in (s.get("class") or []):
                    continue
                desc = self.inline(s).strip()
                break
            lines.append("> - `" + cid_text + "` — " + desc)
        return "\n".join(lines)

    def quiz_block(self, el):
        parts = []
        title_el = el.find(class_="quiz-block-title")
        if title_el:
            parts.append("**" + title_el.get_text().strip() + "**")
        for q in el.find_all(class_="quiz-question"):
            qtext = q.find(class_="quiz-q-text")
            if qtext:
                parts.append("**" + self.inline(qtext).strip() + "**")
            choices = q.find(class_="quiz-choices")
            if choices:
                for li in choices.find_all("li", recursive=False):
                    is_correct = "correct" in (li.get("class") or [])
                    prefix = "✅ " if is_correct else ""
                    parts.append("- " + prefix + self.inline(li).strip())
            answer = q.find(class_="quiz-answer")
            if answer:
                label = answer.find(class_="quiz-answer-label")
                label_text = label.get_text().strip() if label else "Answer"
                if label:
                    label.extract()
                explanation = self.inline(answer).strip()
                parts.append("> **" + label_text + ":** " + explanation)
        return "\n\n".join(parts)

    def callout(self, el):
        content = self.inline(el).strip()
        return "> " + content

    def prompt_block(self, el):
        content = self.inline(el).strip()
        # Put numbered steps on their own lines inside the blockquote.
        content = re.sub(r"\*\*(\d+\.)", r"\n**\1", content)
        lines = content.split("\n")
        return "\n".join(("> " + l.strip()).rstrip() for l in lines)

    # ── Inline level ───────────────────────────────────────────────
    def inline(self, el):
        if isinstance(el, Comment):
            return ""
        if isinstance(el, NavigableString):
            return escape_text(norm(str(el)))
        name = el.name
        if name in ("strong", "b"):
            return "**" + self.inline_children(el) + "**"
        if name in ("em", "i"):
            return "*" + self.inline_children(el) + "*"
        if name == "code":
            return self.inline_code(el.get_text())
        if name == "a":
            href = el.get("href") or ""
            text = self.inline_children(el).strip()
            if href:
                return "[" + text + "](" + href + ")"
            return text
        if name == "img":
            alt = el.get("alt") or ""
            src = el.get("src") or ""
            return "![" + alt + "](" + src + ")"
        if name == "br":
            return "  \n"
        if name == "span":
            return self.inline_children(el)
        return self.inline_children(el)

    def inline_children(self, el):
        return "".join(self.inline(c) for c in el.children)

    def inline_code(self, text):
        text = norm(text).strip()
        runs = re.findall(r"`+", text)
        max_run = max((len(r) for r in runs), default=0)
        delim = "`" * (max_run + 1)
        if max_run > 0:
            text = " " + text + " "
        return delim + text + delim


def main():
    src_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "AI Coding Crash Course HTML")
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "AI Coding Crash Course Markdown")
    os.makedirs(out_dir, exist_ok=True)
    for path in sorted(glob.glob(os.path.join(src_dir, "*.html"))):
        soup = BeautifulSoup(open(path, encoding="utf-8"), "html.parser")
        md = Converter().convert(soup)
        out_path = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + ".md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md)
        print("wrote", out_path)


if __name__ == "__main__":
    main()
