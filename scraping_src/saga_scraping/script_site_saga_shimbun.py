from saga_scraping.ecosystem_site_utils import run_site_scraper, scrape_saga_shimbun_site


def main() -> None:
    run_site_scraper(
        site_name="佐賀新聞",
        csv_name="site_saga_shimbun.csv",
        webhook_env="SAGA_SHIMBUN_WEBHOOK_URL",
        fetcher=scrape_saga_shimbun_site,
    )


if __name__ == "__main__":
    main()
