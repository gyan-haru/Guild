# agent-system

M0 / M1 の初期実装として、以下を追加しています。

- FastAPI の最小 backend
- Next.js の最小 frontend
- Alembic migration 基盤
- `competitions` `members` `philosophy_rules` `evaluations` `audit_logs` の初期スキーマ
- Docker / docker-compose による最小起動構成

## ディレクトリ

```text
backend/
frontend/
infra/
docs/
.sdd/
```

## 起動手順

1. 環境変数を作成します。

```bash
cp .env.example .env
```

2. backend の migration を適用します。

```bash
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
```

3. アプリケーションを起動します。

```bash
docker compose up --build
```

4. 起動確認を行います。

```bash
curl http://localhost:8000/api/v1/healthz
open http://localhost:3000
```

## ローカル開発

backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

frontend:

```bash
cd frontend
npm install
npm run dev
```

## Guild OS 実機導入 Dockerなし

Discord連携を含むGuild OSを実機で試す場合は、以下を使います。

```bash
scripts/guild_os_setup.sh
scripts/guild_os_migrate.sh
scripts/guild_os_api.sh
scripts/guild_os_smoke.py
scripts/guild_os_bot.sh
```

詳細は [docs/guild_os_local_deploy.md](/Users/harrn/コンペ/docs/guild_os_local_deploy.md) を参照してください。

## Guild OS Docker導入

Docker Composeで起動する場合は、以下を使います。

```bash
scripts/guild_os_docker_up.sh
scripts/guild_os_docker_smoke.sh
scripts/guild_os_docker_bot.sh
```

詳細は [docs/guild_os_docker_deploy.md](/Users/harrn/コンペ/docs/guild_os_docker_deploy.md) を参照してください。

別のWindows PCへ移行する場合は [docs/windows_migration_guide.md](/Users/harrn/コンペ/docs/windows_migration_guide.md) を参照してください。

scraping連携:

```bash
scripts/guild_os_docker_scrape_import.sh
```

Desktop/scraping の既存CSVをDocker上のGuild OSへ取り込む場合:

```bash
scripts/guild_os_docker_import_desktop_scraping.sh --dry-run --limit 10
scripts/guild_os_docker_import_desktop_scraping.sh
```

Desktop/scraping の `.py` 実装をGuild OS側へコピーする場合:

```bash
scripts/sync_desktop_scraping_py.sh
```

コピー先は `scraping_src/` です。scraper由来の `Dockerfile` / `docker-compose.yml` / `.env.example` もこの中に隔離され、Guild OS本体の同名ファイルは上書きしません。

Desktop/scraping の通知実行後に、その出力をDocker上のGuild OSへ保管する場合:

```bash
scripts/guild_os_run_desktop_scraping_then_import.sh
```

## M2-M4 で追加したもの

- `POST /api/v1/competitions/import`
- `GET /api/v1/competitions`
- `POST /api/v1/members/sync`
- `GET /api/v1/members`
- `POST /api/v1/philosophy-rules`
- `GET /api/v1/philosophy-rules`
- `GET /api/v1/philosophy-rules/{rule_id}`
- `PATCH /api/v1/philosophy-rules/{rule_id}`
- `DELETE /api/v1/philosophy-rules/{rule_id}`
- `backend/config/scrape_targets/local_demo_site.json`
- `docs/samples/` のサンプル投入データ

## API 確認手順

- [docs/m2_m4_api.md](/Users/harrn/コンペ/docs/m2_m4_api.md)
- [docs/m5_m6_api.md](/Users/harrn/コンペ/docs/m5_m6_api.md)
- [docs/m7_m8_api.md](/Users/harrn/コンペ/docs/m7_m8_api.md)
- [docs/m9_api.md](/Users/harrn/コンペ/docs/m9_api.md)

## M5-M6 で追加したもの

- `POST /api/v1/competitions/{competition_id}/documents`
- `GET /api/v1/search`
- `POST /api/v1/evaluations/{competition_id}`
- `GET /api/v1/evaluations`
- `competition_documents` / `document_chunks` テーブル
- `evaluations.confidence` / `evaluations.citations_json` / `evaluations.recommended_next_action`
- ローカル保存ストレージ `backend/storage/`
- RAG / 評価 API 用のサンプル JSON

## M7-M8 で追加したもの

- `GET /api/v1/suggestions/{competition_id}`
- `POST /api/v1/sessions`
- `POST /api/v1/sessions/{session_id}/chat`
- `GET /api/v1/sessions/{session_id}`
- `member_collaboration_notes` / `team_suggestions` / `proposal_sessions` / `chat_messages` テーブル
- チーム提案 / 対話用の sample JSON と sample SQL

## M9 で追加したもの

- `POST /api/v1/proposals/{competition_id}`
- `proposal_documents` テーブル
- `backend/storage/proposals/<session_id>/vNNN/` の保存構成
- `proposal.md` / `section_sources.json` / `input_snapshot.json`
- 提案書生成用の sample JSON / sample Markdown

## 今回の対象外

- 外部ドライブの本接続
- 自動 scraper の本実装
- OpenAI embeddings の本接続確認
- 高精度 reranker / pgvector 本接続
- 認証・認可
- UI の業務画面
