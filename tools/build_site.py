#!/usr/bin/env python3
"""Build docs/index.html from AGENTS.md (single source of truth)."""

from pathlib import Path
import re

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SOURCE = ROOT / "AGENTS.md"
TEMPLATE = ROOT / "tools" / "site_template.html"


def main() -> None:
    md = SOURCE.read_text(encoding="utf-8")
    # The page hero already carries the title; drop the markdown H1.
    md = re.sub(
        r"^# AGENTS\.md[^\n]*\n\n?",
        "",
        md,
        count=1,
        flags=re.IGNORECASE | re.MULTILINE,
    )

    body = markdown.markdown(
        "[TOC]\n\n" + md,
        extensions=["tables", "fenced_code", "sane_lists", "toc"],
        extension_configs={"toc": {"toc_depth": "2"}},
    )
    body = re.sub(
        r'<div class="toc">',
        '<div class="toc" id="toc">',
        body,
        count=1,
    )

    template = TEMPLATE.read_text(encoding="utf-8")
    output = template.replace("{{body}}", body)
    (DOCS / "index.html").write_text(output, encoding="utf-8")
    print(f"Wrote {DOCS / 'index.html'} ({len(output):,} bytes)")


if __name__ == "__main__":
    main()