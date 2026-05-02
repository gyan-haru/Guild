#!/bin/bash

CORE_JOBS=(
  "佐賀県コンペ情報の取得|saga_scraping.script"
  "佐賀県プレスリリースの取得|saga_scraping.saga_press"
  "補助金・助成金情報の取得|saga_scraping.script_subsidy"
)

MUNICIPAL_PRESS_JOBS=(
  "佐賀市の新着情報取得|saga_scraping.script_press_sagacity"
  "唐津市の新着情報取得|saga_scraping.script_press_karatsu"
  "鳥栖市の新着情報取得|saga_scraping.script_press_tosu"
  "多久市の新着情報取得|saga_scraping.script_press_taku"
  "伊万里市の新着情報取得|saga_scraping.script_press_imari"
  "武雄市の新着情報取得|saga_scraping.script_press_takeo"
  "鹿島市の新着情報取得|saga_scraping.script_press_kashima"
  "小城市の新着情報取得|saga_scraping.script_press_ogi"
  "嬉野市の新着情報取得|saga_scraping.script_press_ureshino"
  "神埼市の新着情報取得|saga_scraping.script_press_kanzaki"
  "吉野ヶ里町の新着情報取得|saga_scraping.script_press_yoshinogari"
  "基山町の新着情報取得|saga_scraping.script_press_kiyama"
  "上峰町の新着情報取得|saga_scraping.script_press_kamimine"
  "みやき町の新着情報取得|saga_scraping.script_press_miyaki"
  "玄海町の新着情報取得|saga_scraping.script_press_genkai"
  "有田町の新着情報取得|saga_scraping.script_press_arita"
  "大町町の新着情報取得|saga_scraping.script_press_omachi"
  "江北町の新着情報取得|saga_scraping.script_press_kouhoku"
  "白石町の新着情報取得|saga_scraping.script_press_shiroishi"
  "太良町の新着情報取得|saga_scraping.script_press_tara"
)

MUNICIPAL_TOPIC_JOBS=(
  "佐賀市の調達/移住ソース取得|saga_scraping.script_topic_sagacity"
  "唐津市の調達/移住ソース取得|saga_scraping.script_topic_karatsu"
  "鳥栖市の調達/移住ソース取得|saga_scraping.script_topic_tosu"
  "多久市の調達/移住ソース取得|saga_scraping.script_topic_taku"
  "伊万里市の調達/移住ソース取得|saga_scraping.script_topic_imari"
  "武雄市の調達/移住ソース取得|saga_scraping.script_topic_takeo"
  "鹿島市の調達/移住ソース取得|saga_scraping.script_topic_kashima"
  "小城市の調達/移住ソース取得|saga_scraping.script_topic_ogi"
  "嬉野市の調達/移住ソース取得|saga_scraping.script_topic_ureshino"
  "神埼市の調達/移住ソース取得|saga_scraping.script_topic_kanzaki"
  "吉野ヶ里町の調達/移住ソース取得|saga_scraping.script_topic_yoshinogari"
  "基山町の調達/移住ソース取得|saga_scraping.script_topic_kiyama"
  "上峰町の調達/移住ソース取得|saga_scraping.script_topic_kamimine"
  "みやき町の調達/移住ソース取得|saga_scraping.script_topic_miyaki"
  "玄海町の調達/移住ソース取得|saga_scraping.script_topic_genkai"
  "有田町の調達/移住ソース取得|saga_scraping.script_topic_arita"
  "大町町の調達/移住ソース取得|saga_scraping.script_topic_omachi"
  "江北町の調達/移住ソース取得|saga_scraping.script_topic_kouhoku"
  "白石町の調達/移住ソース取得|saga_scraping.script_topic_shiroishi"
  "太良町の調達/移住ソース取得|saga_scraping.script_topic_tara"
)

EVENT_JOBS=(
  "佐賀県内イベント情報の取得|saga_scraping.script_events"
)

ECOSYSTEM_SITE_JOBS=(
  "佐賀県スマート化センター情報の取得|saga_scraping.script_site_saga_smart"
  "スマートTerakoya情報の取得|saga_scraping.script_site_terakoya"
  "Ryo-fuBase情報の取得|saga_scraping.script_site_ryofubase"
  "Startup Ecosystem SAGA情報の取得|saga_scraping.script_site_startup_ecosystem"
  "佐賀県よろず支援情報の取得|saga_scraping.script_site_yorozu"
  "サガジカン情報の取得|saga_scraping.script_site_sagajikan"
  "佐賀新聞情報の取得|saga_scraping.script_site_saga_shimbun"
)

REPORT_JOBS=(
  "佐賀コンテンツカタログの生成|saga_scraping.script_content_catalog"
  "佐賀コミュニティレポートの生成|saga_scraping.saga_community_report"
  "Discordリアクション日報の生成|saga_scraping.script_discord_reaction_digest"
)
