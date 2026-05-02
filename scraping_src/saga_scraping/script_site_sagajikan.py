from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_sagajikan_site


def main() -> None:
    run_site_scraper(
        site_name="サガジカン",
        csv_name="site_sagajikan.csv",
        webhook_env="SAGAJIKAN_WEBHOOK_URL",
        fetcher=scrape_sagajikan_site,
    )


if __name__ == "__main__":
    main()
