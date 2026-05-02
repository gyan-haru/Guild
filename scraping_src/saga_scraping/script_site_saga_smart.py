from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_saga_smart_site


def main() -> None:
    run_site_scraper(
        site_name="佐賀県スマート化センター",
        csv_name="site_saga_smart.csv",
        webhook_env="SAGA_SMART_WEBHOOK_URL",
        fetcher=scrape_saga_smart_site,
    )


if __name__ == "__main__":
    main()
