"""Check rendered course links and saved chapter errors before publishing."""
import json
import os
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.targets = set()
        self.links = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.targets.add(values["id"])
        if tag == "img":
            self.links.append(values.get("src") or "undefined")
        elif tag == "a" and values.get("href"):
            self.links.append(values["href"])


def check_site(root, base):
    for path in root.rglob("*"):
        if "answer-key" in path.name.lower().replace("_", "-"):
            raise SystemExit(f"Refusing to publish an instructor file: {path}")
    pages = {path: Page(path) for path in root.rglob("index.html")}
    if root / "index.html" not in pages:
        raise SystemExit("Missing book index")
    issues = []
    for path, page in pages.items():
        current = base + "/" + path.relative_to(root).as_posix()
        for link in page.links:
            url = urlsplit(urljoin(current, link))
            if url.scheme or url.netloc:
                continue
            target = root / unquote(url.path).removeprefix(base + "/").lstrip("/")
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or target.name == "undefined":
                issues.append(f"{path}: missing {link}")
            elif target in pages and url.fragment and unquote(url.fragment) not in pages[target].targets:
                issues.append(f"{path}: missing anchor {link}")
    print(f"Checked {len(pages)} pages and {sum(len(p.links) for p in pages.values())} links and images")
    return issues


def check_chapters():
    issues = []
    for path in Path("chapters").glob("*/*.ipynb"):
        cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
        for index, cell in enumerate(cells, 1):
            tags = cell["metadata"].get("tags", [])
            if "raises-exception" in tags or "skip-execution" in tags:
                continue
            for output in cell.get("outputs", []):
                if output["output_type"] == "error":
                    issues.append(f"{path} cell {index}: {output['ename']}")
    return issues


if __name__ == "__main__":
    errors = check_chapters() + check_site(Path("_build/html"), os.getenv("BASE_URL", "").rstrip("/"))
    if errors:
        raise SystemExit("\n".join(errors))
