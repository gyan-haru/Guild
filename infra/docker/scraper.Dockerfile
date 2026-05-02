FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV SCRAPING_DATA_DIR=/app/scraping_data
ENV SCRAPING_URL_LOG_PATH=/app/scraping_data/crawled_urls.txt
ENV PYTHONPATH=/app/scraping_src:/app

WORKDIR /app

COPY requirements-scraper.txt .
RUN pip install --no-cache-dir -r requirements-scraper.txt

COPY script.py content_taxonomy.py ecosystem_site_utils.py ./
COPY scraping_src ./scraping_src
COPY scripts/import_scraping_csv_to_guild_os.py scripts/guild_os_import_scraping_csv.sh scripts/guild_os_scrape_import.sh scripts/guild_os_run_scraping_src.sh ./scripts/
RUN chmod +x scripts/import_scraping_csv_to_guild_os.py scripts/guild_os_import_scraping_csv.sh scripts/guild_os_scrape_import.sh scripts/guild_os_run_scraping_src.sh

CMD ["bash", "scripts/guild_os_scrape_import.sh"]
