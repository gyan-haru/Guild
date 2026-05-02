from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_startup_ecosystem_site


def main() -> None:
    run_site_scraper(
        site_name="Startup Ecosystem SAGA",
        csv_name="site_startup_ecosystem.csv",
        webhook_env="STARTUP_ECOSYSTEM_WEBHOOK_URL",
        fetcher=scrape_startup_ecosystem_site,
    )


if __name__ == "__main__":
    main()
