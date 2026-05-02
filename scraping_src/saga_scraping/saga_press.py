"""
Script to scrape press release articles from Saga Prefecture's official website.

The Saga Prefecture (佐賀県) website maintains a section for press releases (記者発表)
under the path ``/list00693.html``.  Each listing page displays a handful of
articles and a “もっと見る” (load more) link that triggers an AJAX request
against ``hpkijilistpagerhandler.ashx`` to fetch subsequent pages.  This script
fetches the initial page and subsequent paginated pages to extract article
metadata, then visits each article detail page to harvest structured
information such as the title, update date and body text.

Usage:

    python -m saga_scraping.saga_press --pages 5 --output saga_press.csv

Options:

    --pages N      Maximum number of paginated result pages to fetch.  The
                   initial page counts as page 1.  Defaults to 1 (only
                   fetches the initial page).  Set to ``0`` or omit the
                   argument to fetch all available pages until no more
                   articles are returned.
    --output PATH  Path to write the scraped data as CSV.  Defaults to
                   ``saga_press.csv`` in the current working directory.

The resulting CSV file contains the following columns:

    id            Article identifier extracted from the URL (e.g. ``118563``).
    url           Full URL to the article detail page.
    title         Article title.
    update_date   ISO‑formatted update date (YYYY‑MM‑DD) parsed from the
                  “最終更新日” field.
    publish_date  Date (in Japanese era or Gregorian) found at the top of the
                  article body (if available).  Not all articles include this
                  field, so the value may be empty.
    contact       Text block listing the responsible department, contact
                  persons and phone number.  Parsed from the table at the
                  beginning of the article body.
    body          The main article text, with HTML tags stripped and
                  paragraphs preserved.

Note: This script uses the ``requests`` and ``beautifulsoup4`` libraries.
Install them via ``pip install requests beautifulsoup4`` if necessary.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.paths import data_dir
from saga_scraping.script import find_department_and_person, generate_person_id


SCRAPING_DATA_DIR = data_dir()


# AJAX endpoint used for pagination.  Additional pages can be retrieved by
# specifying appropriate query parameters.  See comments in ``fetch_page``.
PAGER_URL = (
    "https://www.pref.saga.lg.jp/dynamic/hpkiji/pub/"
    "hpkijilistpagerhandler.ashx"
)

# HTTP headers to simulate a standard browser.  Without a realistic User‑Agent
# some web servers may reject requests or return simplified pages.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/95.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.7,en;q=0.3",
}


@dataclass
class ArticleMeta:
    """Container for basic metadata extracted from listing pages."""

    title: str
    url: str
    update_date_text: Optional[str] = None

    def __str__(self) -> str:
        return f"{self.update_date_text or ''} – {self.title} ({self.url})"


def get_current_month_url(main_url: str) -> Tuple[str, int]:
    """Find the link to the current month's press releases and its class_id."""
    current_month = datetime.datetime.now().month
    expected_text = f"{current_month}月"
    
    try:
        response = requests.get(main_url, headers=HEADERS)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
        soup = BeautifulSoup(response.text, "html.parser")
        
        for a in soup.find_all("a", href=True):
            if a.get_text(strip=True) == expected_text:
                href = a["href"]
                url = requests.compat.urljoin(main_url, href)
                # Parse class_id, e.g. list06570.html -> 6570
                m = re.search(r"list0*(\d+)\.html", href)
                class_id = int(m.group(1)) if m else 693
                return url, class_id
    except Exception as exc:
        sys.stderr.write(f"Warning: Could not fetch current month URL: {exc}\n")
        
    return main_url, 693


def fetch_listing_page(base_url: str, class_id: int, page: int = 1) -> str:
    """Fetch the HTML for a given listing page.

    The first page of the press release listings is served at
    ``base_url``.  Subsequent pages are loaded dynamically via
    ``PAGER_URL`` with several query parameters:

        c_id        Category identifier; 3 corresponds to the prefecture site.
        class_id    Section identifier; e.g. 693 for general, 6570 for March 2026.
        class_set_id
                    Always ``1`` for this site (part of the CMS).  The value
                    seems to tie groups of categories together.
        pg          Page number, starting at 2 for the second page.
        kbn         Always ``kijilist`` for article lists.
        top_id      When viewing related categories from other pages this
                    parameter may be set; for a standalone listing it is
                    ``0``.

    Args:
        base_url: The target URL for the first page.
        class_id: The category numeric ID used in the pager.
        page: 1‑based page index.  ``1`` returns the initial page; any value
            greater than 1 triggers a request against ``PAGER_URL``.

    Returns:
        Raw HTML string of the requested page.
    """
    if page == 1:
        response = requests.get(base_url, headers=HEADERS)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
        return response.text

    params = {
        "c_id": 3,
        "class_id": class_id,
        "class_set_id": 1,
        "pg": page,
        "kbn": "kijilist",
        "top_id": 0,
    }
    response = requests.get(PAGER_URL, params=params, headers=HEADERS)
    response.raise_for_status()
    response.encoding = response.apparent_encoding
    return response.text


def parse_listing(html: str, base_url: str) -> List[ArticleMeta]:
    """Parse a listing page and return metadata for each article.

    The listing pages (both initial and paginated) contain repeated blocks
    where each block shows a “YYYY年MM月DD日更新” line followed by an
    ``<a>`` element linking to the article.  This function locates all
    matching links and pairs them with the preceding date text when present.

    Args:
        html: Raw HTML of a listing page.

    Returns:
        List of ``ArticleMeta`` objects for the articles found on the page.
    """
    soup = BeautifulSoup(html, "html.parser")
    articles: List[ArticleMeta] = []

    # Restrict search to avoid picking up sidebar and footer links.
    # The first page has items inside `<div class="kijilist">`.
    # Paginated pages return raw `<li>` elements directly without a wrapping container.
    list_container = soup.find("div", class_="kijilist")
    if list_container:
        candidate_anchors = list_container.find_all("a", href=True)
    else:
        candidate_anchors = soup.find_all("a", href=True)

    for anchor in candidate_anchors:
        href: str = anchor["href"]
        if "kiji003" not in href:
            continue
        
        # Build full URL from relative link
        url = requests.compat.urljoin(base_url, href)
        title = anchor.get_text(strip=True)
        update_text: Optional[str] = None
        
        # The update date typically sits in a <span class="upddate"> in the paginated response,
        # or in a previous sibling containing the characters “更新”.
        date_span = anchor.find_previous("span", class_="upddate")
        if date_span and "更新" in date_span.get_text(strip=True):
            update_text = date_span.get_text(strip=True)
        else:
            # Fallback for page 1 format or other variations:
            # Walk backwards through siblings until such text is found or until no siblings remain.
            for sib in anchor.parent.previous_siblings:
                if isinstance(sib, str):
                    text = sib.strip()
                else:
                    text = sib.get_text(strip=True) if hasattr(sib, "get_text") else ""
                if "更新" in text:
                    update_text = text
                    break
                    
        articles.append(ArticleMeta(title=title, url=url, update_date_text=update_text))
    return articles


def parse_update_date(update_text: Optional[str]) -> Optional[str]:
    """Convert a Japanese update date string into ISO format.

    The update strings extracted from the listing look like ``2026年3月16日更新``.
    This function removes the trailing “更新” and converts the Japanese
    ``YYYY年M月D日`` into a ``YYYY‑MM‑DD`` string.  If parsing fails or
    ``update_text`` is ``None``, ``None`` is returned.
    """
    if not update_text:
        return None
    # Remove trailing “更新” and surrounding whitespace
    update_text = update_text.replace("更新", "").strip()
    m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", update_text)
    if not m:
        return None
    year, month, day = m.groups()
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def parse_article_detail(url: str) -> dict:
    """Retrieve and parse detailed information from a single article page.

    Args:
        url: Full URL to the article detail page.

    Returns:
        Dictionary containing parsed fields.  Keys include ``id``, ``url``,
        ``title``, ``update_date`` (ISO), ``publish_date`` (Japanese/ISO),
        ``contact`` and ``body``.  Missing fields may be ``None`` or empty
        strings.
    """
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, "html.parser")
    data: dict = {"url": url}

    # Extract the article identifier from the URL (kiji003NNNNNN)
    m_id = re.search(r"kiji003(\d+)", url)
    data["id"] = m_id.group(1) if m_id else ""

    # Title is within <h1 class="title"> on the detail page
    title_tag = soup.find("h1", class_="title")
    data["title"] = title_tag.get_text(strip=True) if title_tag else ""

    # Update date is stored in <div class="updDate"><time datetime="...">
    upd_div = soup.find("div", class_="updDate")
    update_iso: Optional[str] = None
    if upd_div:
        time_elem = upd_div.find("time")
        if time_elem and time_elem.has_attr("datetime"):
            # datetime attribute contains ISO date/time (YYYY‑MM‑DDTHH:MM:SS+09:00)
            update_iso = time_elem["datetime"][:10]
        else:
            # Fallback: parse visible text
            update_iso = parse_update_date(upd_div.get_text(strip=True))
    data["update_date"] = update_iso

    # The first “danraku” block contains contact info and publish date
    body_section = soup.find("div", class_="danraku")
    publish_date: Optional[str] = None
    contact_info: str = ""
    main_text: str = ""
    if body_section:
        # Extract publish date and contact from the first <table> if present
        table = body_section.find("table")
        if table:
            contact_text = table.get_text(separator="\n", strip=True)
            contact_info = re.sub(r"\s+", " ", contact_text).strip()
            # Attempt to pull the first date (Japanese era or Gregorian) from the table text
            date_match = re.search(
                r"(\d{4}年\d{1,2}月\d{1,2}日|令和\d+年\d+月\d+日)",
                contact_text,
            )
            if date_match:
                publish_date = date_match.group(1)
        # Extract paragraphs of the article body.  Remove tables and other
        # non‑paragraph elements to avoid duplication.  Replace <br> tags
        # with newlines.
        for table in body_section.find_all("table"):
            table.decompose()
        # Replace <br> with newline so that get_text() preserves line breaks
        for br in body_section.find_all("br"):
            br.replace_with("\n")
        
        # Safely remove a footer that sometimes is injected or trailing elements like "ページの先頭へ"
        for footer_elem in body_section.find_all(string=re.compile(r"ページの先頭へ|各委員会事務局等|議会事務局")):
            parent = footer_elem.parent
            if parent:
                parent.decompose()
                
        main_text = body_section.get_text(separator="\n", strip=True)
        # Clean up whitespace
        main_text = re.sub(r"\n{2,}", "\n\n", main_text).strip()
        
        # Some fallback pages end up with just the footer even after previous deletion
        if "ページの先頭へ" in main_text:
            main_text = main_text.split("ページの先頭へ")[0].strip()
    data["publish_date"] = publish_date
    data["contact"] = contact_info
    data["body"] = main_text
    
    full_text = contact_info + "\n" + main_text
    dept, person = find_department_and_person(full_text)
    data["department"] = dept
    data["person"] = person
    data["person_id"] = generate_person_id(person) if person != "不明" else ""
    return data


def scrape_articles(base_url: str, class_id: int, max_pages: Optional[int]) -> Iterable[dict]:
    """Iterate through listing pages and yield parsed article details.

    Args:
        max_pages: Maximum number of pages to scan.  ``None`` fetches pages
            until an empty page is returned.  ``1`` retrieves only the
            initial listing page.

    Yields:
        Dictionary for each article as returned by ``parse_article_detail``.
    """
    page = 1
    while True:
        if max_pages is not None and page > max_pages:
            break
        try:
            html = fetch_listing_page(base_url, class_id, page)
        except Exception as exc:
            sys.stderr.write(f"Failed to fetch page {page}: {exc}\n")
            break
        metas = parse_listing(html, base_url)
        if not metas:
            # No articles found on this page; assume no more pages exist
            break
        for meta in metas:
            try:
                details = parse_article_detail(meta.url)
            except Exception as exc:
                sys.stderr.write(f"Error parsing article {meta.url}: {exc}\n")
                continue
            # Overwrite update_date with value parsed from listing if detail page
            # lacks it; parse_update_date returns None on failure
            if not details.get("update_date") and meta.update_date_text:
                details["update_date"] = parse_update_date(meta.update_date_text)
            yield details
        page += 1


def append_csv(records: Iterable[dict], path: str) -> None:
    """Append an iterable of article records to a CSV file.

    Args:
        records: Iterable of dictionaries representing articles.
        path: Destination path for the CSV file.
    """
    fieldnames = ["id", "url", "title", "update_date", "publish_date", "contact", "body", "department", "person", "person_id"]
    file_exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists or os.path.getsize(path) == 0:
            writer.writeheader()
        for rec in records:
            writer.writerow({fn: rec.get(fn, "") for fn in fieldnames})


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape press release articles from Saga Prefecture's website."
    )
    default_dir = str(SCRAPING_DATA_DIR)
    os.makedirs(default_dir, exist_ok=True)
    parser.add_argument(
        "--output",
        default=os.path.join(default_dir, "saga_press.csv"),
        help="File path for the resulting CSV (default: saga_press.csv)",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        help="Maximum number of paginated result pages to fetch."
    )
    args = parser.parse_args()

    main_url = "https://www.pref.saga.lg.jp/list00693.html"
    base_url, class_id = get_current_month_url(main_url)
    print(f"Targeting list: {base_url} (class_id: {class_id})")

    max_pages: Optional[int] = None if args.pages and args.pages <= 0 else args.pages
    records = list(scrape_articles(base_url, class_id, max_pages))
    
    # Check existing IDs to avoid duplicates
    existing_ids = set()
    if os.path.exists(args.output):
        with open(args.output, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing_ids.add(row.get("id"))
                
    new_records = [r for r in records if r.get("id") not in existing_ids]

    if new_records:
        append_csv(new_records, args.output)
        print(f"Scraped {len(new_records)} NEW articles. Data written to {args.output}.")
    else:
        print("No new articles found.")

    webhook_url = normalize_webhook_url(
        os.getenv("PRESS_WEBHOOK_URL", os.getenv("DISCORD_WEBHOOK_URL", ""))
    )
    if new_records:
        if not webhook_url:
            print("Discord webhook URL が未設定です。通知をスキップします。")
            return
        if is_placeholder_webhook_url(webhook_url):
            print("Discord webhook URL がダミー値のため、通知をスキップします。")
            return
        print("Sending Discord notifications...")

        FOCUS_DEPARTMENTS = [
            "さが創生推進課", "さが 創生推進課", "SAGAスポーツピラミッド推進チーム",
            "文化課", "観光課", "まちづくり課", "県土企画課", "産業人材課",
            "ものづくり産業課", "産業DX・スタートアップ推進グループ", "人事課", "佐賀県人事委員会事務局"
        ]

        for rec in new_records:
            title = rec.get("title", "Unknown")
            url = rec.get("url", "")
            date = rec.get("update_date", "")
            dept = rec.get("department", "不明")
            person = rec.get("person", "不明")
            pid = rec.get("person_id", "")

            is_focus = any(fd in dept for fd in FOCUS_DEPARTMENTS)

            header = "【佐賀県プレスリリース新着】"
            if is_focus:
                header = "🚨 **【注目部署の特命案件！！】** 🚨\n(佐賀県プレスリリース)"

            msg = f"{header}\n**タイトル**: {title}\n**担当部署**: {dept}\n**担当者名**: {person} (ID: {pid})\n**更新日**: {date}\n**URL**: {url}"
            try:
                requests.post(webhook_url, json={"content": msg}, timeout=10)
                time.sleep(1)
            except Exception as e:
                sys.stderr.write(f"Failed to send Discord notification: {e}\n")


if __name__ == "__main__":
    main()
