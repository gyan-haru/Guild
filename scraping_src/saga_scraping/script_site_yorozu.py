from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_yorozu_site


def main() -> None:
    run_site_scraper(
        site_name="佐賀県よろず支援",
        csv_name="site_yorozu.csv",
        webhook_env="YOROZU_WEBHOOK_URL",
        fetcher=scrape_yorozu_site,
    )


if __name__ == "__main__":
    main()
