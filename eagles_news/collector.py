from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "sources.json"
DATA_DIR = ROOT / "data"
DAILY_DIR = DATA_DIR / "daily"
NEWS_JSON = DATA_DIR / "news.json"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0 Safari/537.36"
)

MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

CATEGORY_RULES = {
    "schedule": ("schedule", "thanksgiving", "london", "prime-time", "primetime", "week "),
    "roster": ("sign", "waive", "roster", "depth chart", "contract", "extension"),
    "draft": ("draft", "rookie", "pick", "udfa", "undrafted"),
    "trade": ("trade", "acquire", "acquisition"),
    "injury": ("injury", "injured", "rehab", "questionable"),
    "community": ("autism", "foundation", "community", "challenge"),
    "analysis": ("film review", "prediction", "breakdown", "analysis"),
}


@dataclass(frozen=True)
class Source:
    name: str
    type: str
    url: str
    base_url: str | None = None
    include_url_contains: tuple[str, ...] = ()
    filter_keywords: bool = False
    max_items: int = 20


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_sources(config: dict[str, Any]) -> list[Source]:
    sources = []
    for raw in config["sources"]:
        sources.append(
            Source(
                name=raw["name"],
                type=raw["type"],
                url=raw["url"],
                base_url=raw.get("base_url"),
                include_url_contains=tuple(raw.get("include_url_contains", [])),
                filter_keywords=bool(raw.get("filter_keywords", False)),
                max_items=int(raw.get("max_items", 20)),
            )
        )
    return sources


def fetch_text(url: str, timeout: int = 20) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urlopen(req, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def strip_tags(value: str) -> str:
    value = re.sub(r"<script\b.*?</script>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<style\b.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        dt = None
    if dt:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")

    month_re = "|".join(MONTHS)
    match = re.search(rf"\b({month_re})\.?\s+(\d{{1,2}}),\s+(\d{{4}})\b", value)
    if match:
        month = MONTHS.index(match.group(1)[:3]) + 1
        day = int(match.group(2))
        year = int(match.group(3))
        return datetime(year, month, day, tzinfo=timezone.utc).isoformat(timespec="seconds")
    return None


def categorize(title: str, summary: str = "") -> list[str]:
    text = f"{title} {summary}".lower()
    categories = []
    for category, needles in CATEGORY_RULES.items():
        if any(needle in text for needle in needles):
            categories.append(category)
    return categories or ["news"]


def normalize_google_news_url(url: str) -> str:
    return url.replace("&amp;", "&")


def parse_rss(xml_text: str, source: Source, fetched_at: str) -> list[dict[str, Any]]:
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return []

    items = root.findall(".//item")
    records = []
    for item in items[: source.max_items]:
        title = (item.findtext("title") or "").strip()
        link = normalize_google_news_url((item.findtext("link") or "").strip())
        pub_date = item.findtext("pubDate") or item.findtext("published")
        summary = strip_tags(item.findtext("description") or "")
        if not title or not link:
            continue
        records.append(
            {
                "title": html.unescape(title),
                "url": link,
                "source": source.name,
                "summary": summary,
                "published_at": parse_date(pub_date),
                "fetched_at": fetched_at,
                "categories": categorize(title, summary),
            }
        )
    return records


def good_html_title(title: str) -> bool:
    lowered = title.lower()
    if len(title) < 18:
        return False
    blocked = (
        "all news",
        "privacy policy",
        "terms of service",
        "account manager",
        "pro shop",
        "tickets",
        "subscribe",
        "download on",
        "follow the",
        "club links",
        "advertising",
        "free agency",
        "insider-dave",
        "where are they now",
    )
    return not any(term in lowered for term in blocked)


def parse_html_links(html_text: str, source: Source, fetched_at: str) -> list[dict[str, Any]]:
    anchors = re.findall(
        r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
        html_text,
        flags=re.I | re.S,
    )
    records = []
    seen_urls = set()
    for href, raw_title in anchors:
        url = urljoin(source.base_url or source.url, html.unescape(href))
        if source.include_url_contains and not any(part in url for part in source.include_url_contains):
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)

        title = strip_tags(raw_title)
        title = re.sub(r"^(news|video|gallery|photos?)\s+", "", title, flags=re.I).strip()
        if not good_html_title(title):
            continue

        published_at = parse_date(title)
        clean_title = re.sub(rf"\b({'|'.join(MONTHS)})\.?\s+\d{{1,2}},\s+\d{{4}}\b", "", title).strip()
        clean_title = re.sub(r"\s+", " ", clean_title)
        records.append(
            {
                "title": clean_title,
                "url": url,
                "source": source.name,
                "summary": "",
                "published_at": published_at,
                "fetched_at": fetched_at,
                "categories": categorize(clean_title),
            }
        )
        if len(records) >= source.max_items:
            break
    return records


def matches_keywords(record: dict[str, Any], keywords: list[str]) -> bool:
    text = f"{record['title']} {record.get('summary', '')}".lower()
    return any(keyword.lower() in text for keyword in keywords)


def load_existing() -> list[dict[str, Any]]:
    if not NEWS_JSON.exists():
        return []
    try:
        with NEWS_JSON.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    return data if isinstance(data, list) else []


def dedupe(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped = []
    seen = set()
    for record in records:
        if not valid_record(record):
            continue
        key = record.get("url") or record["title"].lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(record)
    return deduped


def valid_record(record: dict[str, Any]) -> bool:
    title = str(record.get("title", "")).strip()
    if not title:
        return False
    if record.get("source", "").startswith("Eagles") and not good_html_title(title):
        return False
    return True


def sort_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(record: dict[str, Any]) -> str:
        return record.get("published_at") or record.get("fetched_at") or ""

    return sorted(records, key=key, reverse=True)


def write_outputs(records: list[dict[str, Any]], fetched_at: str) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DAILY_DIR.mkdir(parents=True, exist_ok=True)

    existing = load_existing()
    merged = sort_records(dedupe(records + existing))[:250]
    with NEWS_JSON.open("w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    local_day = datetime.now().strftime("%Y-%m-%d")
    daily_path = DAILY_DIR / f"{local_day}.md"
    lines = [
        f"# Philadelphia Eagles News - {local_day}",
        "",
        f"Collected at: {fetched_at}",
        "",
    ]
    fresh = sort_records(dedupe(records))
    if not fresh:
        lines.append("No new items were collected.")
    for index, record in enumerate(fresh, start=1):
        published = record.get("published_at") or "date unknown"
        categories = ", ".join(record.get("categories", ["news"]))
        lines.extend(
            [
                f"## {index}. {record['title']}",
                "",
                f"- Source: {record['source']}",
                f"- Published: {published}",
                f"- Categories: {categories}",
                f"- URL: {record['url']}",
                "",
            ]
        )
        if record.get("summary"):
            lines.extend([record["summary"], ""])
    daily_path.write_text("\n".join(lines), encoding="utf-8")
    return daily_path


def collect() -> tuple[list[dict[str, Any]], list[str], Path]:
    config = load_config()
    keywords = config.get("keywords", [])
    fetched_at = utc_now()
    records: list[dict[str, Any]] = []
    errors: list[str] = []

    for source in load_sources(config):
        try:
            text = fetch_text(source.url)
            if source.type == "rss":
                parsed = parse_rss(text, source, fetched_at)
            elif source.type == "html":
                parsed = parse_html_links(text, source, fetched_at)
            else:
                errors.append(f"{source.name}: unsupported source type {source.type}")
                continue
            if source.filter_keywords:
                parsed = [record for record in parsed if matches_keywords(record, keywords)]
            records.extend(parsed)
        except Exception as exc:  # Keep one broken source from stopping the daily job.
            errors.append(f"{source.name}: {exc}")

    fresh = sort_records(dedupe(records))
    daily_path = write_outputs(fresh, fetched_at)
    return fresh, errors, daily_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect Philadelphia Eagles news.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    args = parser.parse_args(argv)

    records, errors, daily_path = collect()
    if args.json:
        print(json.dumps({"count": len(records), "errors": errors, "daily_path": str(daily_path)}, ensure_ascii=False))
    else:
        print(f"Collected {len(records)} items.")
        print(f"Daily digest: {daily_path}")
        if errors:
            print("Source warnings:")
            for error in errors:
                print(f"- {error}")
    return 0 if records else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
