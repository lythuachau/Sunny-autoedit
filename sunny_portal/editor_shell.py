from __future__ import annotations

import argparse
import html
import re
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from .content_proxy import InlineSources
else:
    from content_proxy import InlineSources

FRAME_ORIGIN = "http://127.0.0.1:8782"
LAUNCHER_ORIGIN = "http://127.0.0.1:8784"
EVENT_ATTRIBUTE = re.compile(
    r"\s+on[\w-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE
)


class EditorShell(HTMLParser):
    def __init__(self, ui: Path, output: Path):
        super().__init__(convert_charrefs=False)
        self.ui = ui.resolve(strict=True)
        self.output = output
        self.parts: list[str] = []
        self.script = False
        self.files: set[str] = set()

    def asset(self, name: str) -> str:
        source = (self.ui / name).resolve(strict=True)
        if not source.is_relative_to(self.ui) or source.suffix not in {
            ".css",
            ".png",
            ".svg",
            ".woff",
            ".woff2",
            ".ttf",
        }:
            raise ValueError("Unexpected Editor UI asset.")
        target = self.output / "editor-assets" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if source.suffix == ".css":
            text = data.decode("utf-8")
            text = re.sub(
                r"/ui/(assets/[A-Za-z0-9_./-]+)",
                lambda match: self.asset(match[1]),
                text,
            )
            data = text.encode("utf-8")
        target.write_bytes(data)
        self.files.add(name)
        return "/editor-assets/" + name

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.script = True
            return
        if self.script:
            return
        values = dict(attrs)
        raw = EVENT_ATTRIBUTE.sub("", self.get_starttag_text())
        if tag == "link" and values.get("rel") == "stylesheet":
            href = values.get("href", "")
            if href.startswith("/ui/"):
                raw = raw.replace(href, self.asset(href.removeprefix("/ui/")))
            else:
                return
        if tag == "img" and values.get("src") == "/sunny_gems_logo.png":
            raw = raw.replace("/sunny_gems_logo.png", self.asset("sunny_gems_logo.png"))
        if tag == "body":
            raw = raw[:-1] + ' data-web-editor-shell="true">'
            raw += '<div id="sunnyEditorShell">'
        if (
            tag in {"button", "input", "select", "textarea"}
            and values.get("id") not in {"atelierEnvironmentToggle", "wsPrimary"}
            and "disabled" not in values
        ):
            raw = (
                raw.removesuffix(">").removesuffix("/")
                + ' disabled aria-disabled="true">'
            )
        self.parts.append(raw)

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = False
            return
        if self.script:
            return
        if tag == "head":
            self.parts.append(
                '<link rel="stylesheet" href="/sunnytool/editor_web.css"><link rel="stylesheet" href="/sunnytool/studio_neko.css">'
            )
        if tag == "body":
            self.parts.append(
                '</div><script src="/sunnytool/editor_web.js" defer></script><script src="/sunnytool/neko.js" defer></script><script src="/sunnytool/studio_neko.js" defer></script>'
            )
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.script:
            self.parts.append(data)

    def handle_entityref(self, name):
        if not self.script:
            self.parts.append(f"&{name};")

    def handle_charref(self, name):
        if not self.script:
            self.parts.append(f"&#{name};")

    def handle_decl(self, decl):
        self.parts.append(f"<!{decl}>")


def build(ui: Path, output: Path) -> dict:
    parser = EditorShell(ui, output)
    parser.feed((ui / "editor_3d_studio.html").read_text(encoding="utf-8"))
    document = "".join(parser.parts)
    if '<script src="/ui/' in document or "fetch(" in document:
        raise ValueError("The web shell must not initialize native Editor APIs.")
    (output / "editor.html").write_text(document, encoding="utf-8", newline="\n")
    return {"assets": sorted(parser.files), "html_bytes": len(document.encode())}


def policy(document: str) -> str:
    document = document.replace("\r\n", "\n").replace("\r", "\n")
    sources = InlineSources()
    sources.feed(document)
    return (
        "default-src 'none'; script-src 'self'; script-src-attr 'none'; style-src 'self' "
        + " ".join(sorted(sources.styles))
        + "; style-src-attr 'unsafe-hashes' "
        + " ".join(sorted(sources.attributes))
        + "; img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob:; "
        + f"connect-src 'self' {LAUNCHER_ORIGIN}; frame-src {FRAME_ORIGIN}; "
        + f"form-action {FRAME_ORIGIN}/editor/embed; base-uri 'none'; frame-ancestors 'none'; object-src 'none'"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ui", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(html.escape(str(build(args.ui, args.output))))
