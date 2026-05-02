# Guild OS Local Deploy

Dockerを使わず、実機でAPIとDiscord Botを動かすための最小手順です。

## 1. 前提

- Python 3.11以上
- PostgreSQL
- Node.js 20以上
- Discord Bot token

PostgreSQLには `.env.example` の `DATABASE_URL` に対応するDBとユーザーを用意してください。

## 2. 初期セットアップ

```bash
scripts/guild_os_setup.sh
```

`.env` がなければ `.env.example` から作成されます。最低限、以下を設定します。

```bash
DATABASE_URL=postgresql+psycopg://agent:agent@localhost:5432/agent_system
GUILD_OS_API_BASE_URL=http://localhost:8000/api/v1
GUILD_OS_API_KEY=
DISCORD_BOT_TOKEN=
DISCORD_GUILD_ID=
```

`GUILD_OS_API_KEY` を設定した場合、外部登録APIとBot API clientの両方で同じ値を使います。

## 3. Migration

```bash
scripts/guild_os_migrate.sh
```

## 4. API起動

```bash
scripts/guild_os_api.sh
```

開発中にreloadしたい場合:

```bash
GUILD_OS_RELOAD=1 scripts/guild_os_api.sh
```

## 5. 疎通確認

別ターミナルで実行します。

```bash
scripts/guild_os_smoke.py
```

DB接続まで確認したい場合:

```bash
scripts/guild_os_smoke.py --deep
```

## 6. Discord Bot起動

APIが起動している状態で、別ターミナルから実行します。

```bash
scripts/guild_os_bot.sh
```

Discordでの基本フロー:

1. `/opportunity_add` で機会情報を登録する。
2. 返却された `opportunity_id` を使って、検討スレッドで `/project_create` を実行する。
3. 同じスレッドで `/idea`, `/team`, `/summary`, `/meeting`, `/schedule`, `/deck`, `/archive` を使う。

## 7. Frontend起動

```bash
scripts/guild_os_frontend.sh
```

## 8. Scraping連携

初回だけscraper依存を入れます。

```bash
scripts/guild_os_setup.sh
```

既存scraperを実行して、生成CSVをGuild OSへ投入します。

```bash
scripts/guild_os_scrape_import.sh
```

CSVだけを再投入する場合:

```bash
scripts/guild_os_import_scraping_csv.sh
```

事前確認:

```bash
scripts/guild_os_import_scraping_csv.sh --dry-run --limit 3
```

Desktop/scraping の既存出力をまとめて投入する場合:

```bash
EXTERNAL_SCRAPING_DIR=/Users/harrn/Desktop/scraping scripts/guild_os_import_desktop_scraping.sh --dry-run --limit 10
EXTERNAL_SCRAPING_DIR=/Users/harrn/Desktop/scraping scripts/guild_os_import_desktop_scraping.sh
```

対象は `saga_proposals.csv`、`press_*.csv`、`*_procurement.csv`、`*_iju_akiya.csv`、`scraping_data/saga_events.csv`、`scraping_data/site_*.csv`、`content_catalog.csv` などです。既存scraperは実行せず、CSVをGuild OS APIへ投入します。

Desktop/scraping の `.py` 実装もGuild OS側へコピーする場合:

```bash
scripts/sync_desktop_scraping_py.sh
```

コピー先は `scraping_src/` です。秘密値が入りやすい `config/runtime_env.local.sh` はコピーしません。
Guild OS本体の `Dockerfile` / `docker-compose.yml` / `.env.example` は上書きせず、scraper由来の同名ファイルは `scraping_src/` 内に隔離して保存します。

## 9. 運用メモ

- AIの座組提案や提案書生成は意思決定支援です。声がけ、採用、契約、外部提出は人間レビュー後に行ってください。
- `deck` の生成物は `review_status=needs_review` で作られます。外部共有前に個人情報と哲学違反を確認してください。
- Docker導入後は、この手順をsystemdやcomposeに置き換えられます。
