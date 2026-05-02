import os
import sys
import csv
import json
import time
import requests
import urllib.parse
from bs4 import BeautifulSoup
from datetime import datetime

from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.paths import data_dir

SCRAPING_DATA_DIR = str(data_dir())

# URL settings for J-Net21 (category=2 is Subsidy, prefecture[]=41 is Saga Prefecture)
JNET21_URL = "https://j-net21.smrj.go.jp/snavi2/results.php?search_exec=1&category=2&prefecture%5B%5D=41"

def fetch_subsidies():
    """Fetches and parses subsidies from J-Net21 for Saga Prefecture."""
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "ja,en-US;q=0.7,en;q=0.3"
    }

    try:
        response = requests.get(JNET21_URL, headers=headers, timeout=15)
        response.raise_for_status()
    except Exception as e:
        sys.stderr.write(f"Failed to fetch J-Net21: {e}\n")
        return []

    soup = BeautifulSoup(response.content, "html.parser")
    articles = soup.select("ul.snavi-result-list > li")
    
    results = []
    
    for item in articles:
        a_tag = item.find('a')
        if not a_tag:
            continue
            
        title = a_tag.get_text(strip=True)
        link = urllib.parse.urljoin("https://j-net21.smrj.go.jp", a_tag['href'])
        
        info_tags = item.select(".snavi-result-list__info-item")
        info = " | ".join([info.get_text(strip=True) for info in info_tags])
        
        results.append({
            "title": title,
            "url": link,
            "info": info,
            "scrape_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        
    return results

def get_existing_urls(csv_path):
    """Reads existing scraped URLs from the CSV file to prevent duplicate notifications."""
    existing_urls = set()
    if os.path.exists(csv_path):
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            # Skip header
            try:
                next(reader)
            except StopIteration:
                pass
            for row in reader:
                if len(row) >= 2:
                    existing_urls.add(row[1])
    return existing_urls

def append_to_csv(csv_path, new_records):
    """Appends newly scraped records to the CSV file."""
    file_exists = os.path.exists(csv_path)
    
    with open(csv_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Title", "URL", "Info", "ScrapeDate"])
            
        for rec in new_records:
            writer.writerow([
                rec["title"],
                rec["url"],
                rec["info"],
                rec["scrape_date"]
            ])

def notify_discord(msg, webhook_url):
    """Sends a notification payload to Discord."""
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url or is_placeholder_webhook_url(webhook_url):
        return
    payload = {"content": msg}
    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
    except Exception as e:
        sys.stderr.write(f"Failed to send Discord notification: {e}\n")

def main():
    default_dir = SCRAPING_DATA_DIR
    os.makedirs(default_dir, exist_ok=True)
    csv_path = os.path.join(default_dir, "subsidy.csv")
    
    # Environment variable for webhook (fallback to default webhook if empty)
    webhook_url = normalize_webhook_url(
        os.getenv("SUBSIDY_WEBHOOK_URL", os.getenv("DISCORD_WEBHOOK_URL", ""))
    )
    
    print(f"Targeting J-Net21 for Saga prefecture subsidies...")
    scraped_data = fetch_subsidies()
    
    if not scraped_data:
        print("No subsidies retrieved. Exiting.")
        return

    existing_urls = get_existing_urls(csv_path)
    new_records = []
    
    for item in scraped_data:
        if item["url"] not in existing_urls:
            new_records.append(item)
            
    print(f"Total entries found: {len(scraped_data)}")
    print(f"New entries: {len(new_records)}")
    
    if new_records:
        append_to_csv(csv_path, new_records)
        print(f"Scraped {len(new_records)} NEW subsidies. Data written to {csv_path}.")
        
        if not webhook_url:
            print("Discord webhook URL が未設定です。通知をスキップします。")
            return
        if is_placeholder_webhook_url(webhook_url):
            print("Discord webhook URL がダミー値のため、通知をスキップします。")
            return
            
        print("Sending Discord notifications...")
        for rec in new_records:
            title = rec.get("title", "Unknown")
            url = rec.get("url", "")
            info = rec.get("info", "")
            msg = f"💰 **【補助金・助成金 新着情報】**\n**タイトル**: {title}\n**情報**: {info}\n**URL**: {url}"
            notify_discord(msg, webhook_url)
            time.sleep(1) # Sleep to avoid rate limits
    else:
        print("No new subsidies found.")

if __name__ == "__main__":
    main()
