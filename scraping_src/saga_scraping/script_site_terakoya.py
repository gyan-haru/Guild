from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_terakoya_site


def main() -> None:
    run_site_scraper(
        site_name="スマートTerakoya",
        csv_name="site_terakoya.csv",
        webhook_env="TERAKOYA_WEBHOOK_URL",
        fetcher=scrape_terakoya_site,
    )


if __name__ == "__main__":
    main()
