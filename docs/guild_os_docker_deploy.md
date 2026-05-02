# Guild OS Docker Deploy

Docker ComposeでPostgreSQL、migration、API、frontend、Discord Botを起動する手順です。

## 1. 前提

- Docker Desktop または Docker Engine + Docker Compose v2
- Discord Bot token

## 2. 初期設定

```bash
cp .env.example .env
```

最低限、以下を確認します。

```bash
POSTGRES_DB=agent_system
POSTGRES_USER=agent
POSTGRES_PASSWORD=agent
BACKEND_PORT=8000
FRONTEND_PORT=3000
GUILD_OS_API_KEY=
DISCORD_BOT_TOKEN=
DISCORD_GUILD_ID=
```

Docker内のBotは `GUILD_OS_DOCKER_API_BASE_URL=http://backend:8000/api/v1` を使います。
ブラウザや手元のsmoke checkは `GUILD_OS_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1` を使います。

## 3. API / Frontend 起動

```bash
scripts/guild_os_docker_up.sh
```

このコマンドは以下を起動します。

- `postgres`
- `migrate`
- `backend`
- `frontend`

`migrate` は `alembic upgrade head` を実行して終了します。

## 4. 疎通確認

```bash
scripts/guild_os_docker_smoke.sh
```

DB接続まで確認する場合:

```bash
scripts/guild_os_docker_smoke.sh --deep
```

## 5. Discord Bot 起動

`.env` に `DISCORD_BOT_TOKEN` を設定してから実行します。

```bash
scripts/guild_os_docker_bot.sh
```

または直接:

```bash
docker compose --profile discord up --build -d bot
```

## 6. 基本操作

1. Discordで `/opportunity_add` を実行する。
2. 返却された `opportunity_id` を使い、案件スレッドで `/project_create` を実行する。
3. 同じスレッドで `/idea`, `/team`, `/summary`, `/meeting`, `/schedule`, `/deck`, `/archive` を使う。

## 7. Scraping連携

既存の `script.py` を実行し、生成された `saga_proposals.csv` をGuild OSの `/opportunities` へ投入します。

```bash
scripts/guild_os_docker_scrape_import.sh
```

CSVだけを再投入する場合は、ホスト側で以下を実行します。

```bash
scripts/guild_os_import_scraping_csv.sh
```

事前確認だけ行う場合:

```bash
scripts/guild_os_import_scraping_csv.sh --dry-run --limit 3
```

既存のDiscord webhook通知は `PROPOSAL_WEBHOOK_URL` または `DISCORD_WEBHOOK_URL` が設定されている場合だけ送信されます。

### Desktop/scraping の統合取り込み

`/Users/harrn/Desktop/scraping` にある既存scraperの出力CSVを、Docker上のGuild OS APIへまとめて投入できます。
コンペ、各市町の新着、イベント、支援拠点サイトのCSVを `opportunities` として保存します。

`.env` で必要に応じてパスを変更します。

```bash
EXTERNAL_SCRAPING_DIR=/Users/harrn/Desktop/scraping
SCRAPING_IMPORT_SOURCE_NAME=saga_scraper_csv
SCRAPING_IMPORT_BATCH_SIZE=100
```

まずdry-runで件数と分類を確認します。

```bash
scripts/guild_os_docker_import_desktop_scraping.sh --dry-run --limit 10
```

問題なければ投入します。

```bash
scripts/guild_os_docker_import_desktop_scraping.sh
```

このコマンドは `Desktop/scraping` を読み取り専用でDockerにマウントします。既存scraper自体は実行せず、生成済みCSVだけをGuild OSに保管します。

### Desktop/scraping のPython実装コピー

既存scraperの `.py` 実装をGuild OSリポジトリ内にコピーする場合:

```bash
scripts/sync_desktop_scraping_py.sh
```

コピー先は `scraping_src/` です。`saga_scraping/*.py`、`tests/*.py`、`requirements.txt`、`run.sh`、`run_test.sh`、`README.md`、`.env.example`、`.dockerignore`、`.gitattributes`、`Dockerfile`、`docker-compose.yml`、公開設定の `config/runtime_env.sh` / `config/scrape_jobs.sh` / `lib/run_helpers.sh` をコピーします。秘密値が入りやすい `.env`、`.env.local`、`config/runtime_env.local.sh` はコピーしません。

Dockerの `scraper` profile は `SCRAPING_RUNNER=copied` のとき、`scraping_src` にコピーされたPython実装を実行してから、生成CSVをGuild OSへ投入します。
scraper実行をスキップしてCSV投入だけ確認する場合は `RUN_SCRAPING=0` を付けます。

既存scraperのDiscord通知も実行してからDockerへ保管する場合:

```bash
scripts/guild_os_run_desktop_scraping_then_import.sh
```

通知を送らず、取り込み部分だけ同じ導線で確認する場合:

```bash
RUN_DESKTOP_SCRAPING=0 scripts/guild_os_run_desktop_scraping_then_import.sh --dry-run --limit 10
```

## 8. 運用コマンド

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f bot
docker compose --profile scraper run --rm scraper
docker compose down
docker compose down -v
```

`down -v` はDB volumeも削除します。実データがある環境では注意してください。

## 9. ガードレール

- 座組提案は `human_review_required=true` 前提です。声がけ、採用、契約は自動化しません。
- 提案資料やdeckは外部共有前に人間レビューしてください。
- `GUILD_OS_API_KEY` を設定した場合、外部登録APIとBot containerの両方に同じ値が渡ります。
