from __future__ import annotations

import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT / "public"
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def main() -> None:
    PUBLIC_DIR.mkdir(exist_ok=True)
    copy_tree(STATIC_DIR, PUBLIC_DIR / "static")
    (PUBLIC_DIR / "data").mkdir(exist_ok=True)

    shutil.copy2(STATIC_DIR / "index.html", PUBLIC_DIR / "index.html")
    news_path = DATA_DIR / "news.json"
    if news_path.exists():
        shutil.copy2(news_path, PUBLIC_DIR / "data" / "news.json")
    else:
        (PUBLIC_DIR / "data" / "news.json").write_text("[]\n", encoding="utf-8")

    metadata = {
        "generated_from": "Philadelphia Eagles News Collector",
        "items": len(json.loads((PUBLIC_DIR / "data" / "news.json").read_text(encoding="utf-8"))),
    }
    (PUBLIC_DIR / "data" / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Built static site in {PUBLIC_DIR}")


if __name__ == "__main__":
    main()
