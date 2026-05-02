from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_ryofubase_site


def main() -> None:
    run_site_scraper(
        site_name="Ryo-fuBase",
        csv_name="site_ryofubase.csv",
        webhook_env="RYOFUBASE_WEBHOOK_URL",
        fetcher=scrape_ryofubase_site,
    )


if __name__ == "__main__":
    main()
