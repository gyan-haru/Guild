from saga_scraping.municipal_press_runner import PRESS_SITE_CONFIGS, run_municipal_press_scraper


if __name__ == "__main__":
    run_municipal_press_scraper(PRESS_SITE_CONFIGS["yoshinogari"])
