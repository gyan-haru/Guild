from saga_scraping.municipal_topic_scrape_utils import TOPIC_CONFIGS, run_topic_city_scraper


def main() -> None:
    run_topic_city_scraper(TOPIC_CONFIGS["sagacity"])


if __name__ == "__main__":
    main()
