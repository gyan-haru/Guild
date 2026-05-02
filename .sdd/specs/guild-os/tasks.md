# guild-os tasks

## 方針

- 既存 `backend/` のFastAPI構成に追加する。
- `guild_os/mvp.py` が未配置のため、既存service層を優先して利用する。
- Discord Botは最後に厚くせず、まずREST APIを固める。
- 人間レビューが必要な操作は自動決定しない。

## 実装対象ファイル

### Backend models / migrations

- `backend/app/models/core.py`
- `backend/alembic/versions/<revision>_add_guild_os_tables.py`

### Backend schemas

- `backend/app/schemas/opportunity.py`
- `backend/app/schemas/project.py`
- `backend/app/schemas/guild_idea.py`
- `backend/app/schemas/guild_meeting.py`
- `backend/app/schemas/guild_schedule.py`
- `backend/app/schemas/guild_deck.py`
- `backend/app/schemas/guild_archive.py`

### Backend services

- `backend/app/services/opportunities.py`
- `backend/app/services/projects.py`
- `backend/app/services/guild_teams.py`
- `backend/app/services/guild_ideas.py`
- `backend/app/services/guild_meetings.py`
- `backend/app/services/guild_schedule.py`
- `backend/app/services/guild_decks.py`
- `backend/app/services/guild_archive.py`

### Backend routes

- `backend/app/api/routes/opportunities.py`
- `backend/app/api/routes/projects.py`

### Discord adapter

- `backend/app/discord_bot/__init__.py`
- `backend/app/discord_bot/client.py`
- `backend/app/discord_bot/commands.py`
- `backend/app/discord_bot/api_client.py`
- `backend/app/discord_bot/formatters.py`
- `backend/app/discord_bot/settings.py`

### Tests / docs

- `backend/tests/test_opportunities.py`
- `backend/tests/test_projects.py`
- `backend/tests/test_guild_ideas.py`
- `backend/tests/test_guild_meetings.py`
- `backend/tests/test_guild_schedule.py`
- `backend/tests/test_guild_decks.py`
- `backend/tests/test_discord_bot_handlers.py`
- `docs/guild_os_api.md`

## 依存順

1. DB migration
2. schema
3. service
4. route
5. API test
6. Discord adapter
7. Discord handler test
8. docs

P0では 1〜5 までを優先し、Discord adapterはP2で厚くする。

## M0. 仕様整合

- [x] 0.1 `guild_os/mvp.py` を待たず、既存service層を正とする
  - refs: GFR-04, GFR-05, GFR-06, GFR-07, GFR-08

- [x] 0.2 Phase 1では `opportunities` を `competitions` のadapterとして扱う
  - refs: GFR-01

- [x] 0.3 Discord Botは薄いAPI clientとし、既存外部通知ツールを置き換えない
  - refs: GFR-02

## M1. DB基盤

- [x] 1.1 `projects` テーブルを作成する
  - refs: GFR-03

- [x] 1.2 `ideas` テーブルを作成する
  - refs: GFR-05

- [x] 1.3 `meetings` テーブルを作成する
  - refs: GFR-06

- [x] 1.4 `presentations` テーブルを作成する
  - refs: GFR-08

- [x] 1.5 既存 `team_suggestions` に project連携またはadapterを追加する
  - refs: GFR-04

## M2. Opportunities API

- [x] 2.1 `POST /opportunities` schemaを作成する
  - refs: GFR-01

- [x] 2.2 `GET /opportunities` schemaを作成する
  - refs: GFR-01

- [x] 2.3 既存 `competitions` import/listへのadapterを実装する
  - refs: GFR-01

- [x] 2.4 外部登録用API key認証を追加する
  - refs: GFR-01, NFR-security

## M3. Projects API

- [x] 3.1 `POST /projects` を実装する
  - refs: GFR-03

- [x] 3.2 `GET /projects/{project_id}` を実装する
  - refs: GFR-03

- [x] 3.3 Discord guild/channel/thread IDを保存する
  - refs: GFR-03

## M4. Team Suggestions

- [x] 4.1 `POST /projects/{project_id}/team_suggestions` を実装する
  - refs: GFR-04

- [x] 4.2 既存チーム提案結果へ声がけ順とリスクを追加する
  - refs: GFR-04

- [x] 4.3 human_review_required を必須にする
  - refs: GFR-04

## M5. Ideas / Wallrun

- [x] 5.1 `POST /projects/{project_id}/ideas` を実装する
  - refs: GFR-05

- [x] 5.2 summarize_idea相当のserviceを実装または既存sessions serviceへadapterする
  - refs: GFR-05

- [x] 5.3 企画カードresponseを実装する
  - refs: GFR-05

## M6. Meetings

- [x] 6.1 `POST /projects/{project_id}/meetings` を実装する
  - refs: GFR-06

- [x] 6.2 summarize_meeting相当のserviceを実装する
  - refs: GFR-06

- [x] 6.3 action_itemsを保存する
  - refs: GFR-06

## M7. Schedule

- [x] 7.1 `POST /projects/{project_id}/schedule` を実装する
  - refs: GFR-07

- [x] 7.2 Asia/Tokyo基準の逆算スケジュールを実装する
  - refs: GFR-07

## M8. Deck

- [x] 8.1 `python-pptx` をbackend requirementsへ追加する
  - refs: GFR-08

- [x] 8.2 `POST /projects/{project_id}/deck` を実装する
  - refs: GFR-08

- [x] 8.3 pptxをstorageへ保存し、download URLを返す
  - refs: GFR-08

- [x] 8.4 PII scan / review_status を保存する
  - refs: GFR-08

## M9. Archive

- [x] 9.1 `POST /projects/{project_id}/archive` を実装する
  - refs: GFR-09

- [x] 9.2 アイデアの種と完成版の差分を保存する
  - refs: GFR-09

- [x] 9.3 RAG/ナレッジ検索への登録導線を作る
  - refs: GFR-09

## M10. Discord Bot

- [x] 10.1 Discordライブラリを選定する
  - refs: GFR-02

- [x] 10.2 Bot設定と `.env.example` を更新する
  - refs: GFR-02

- [x] 10.3 `/opportunity_add` を実装する
  - refs: GFR-01

- [x] 10.4 `/idea` を実装する
  - refs: GFR-05

- [x] 10.5 `/team` を実装する
  - refs: GFR-04

- [x] 10.6 `/meeting` と `/summary` を実装する
  - refs: GFR-06

- [x] 10.7 `/schedule` を実装する
  - refs: GFR-07

- [x] 10.8 `/deck` を実装する
  - refs: GFR-08

- [x] 10.9 `/archive` を実装する
  - refs: GFR-09

- [x] 10.10 `/project_create` を実装する
  - refs: GFR-03

- [x] 10.11 Discord thread/channelからactive projectを解決する
  - refs: GFR-03, GFR-05, GFR-06, GFR-07

## M11. テスト

- [x] 11.1 opportunities adapter API test
- [x] 11.2 projects API test
- [x] 11.3 team suggestions project API test
- [x] 11.4 ideas / meetings service test
- [ ] 11.5 schedule service test
- [ ] 11.6 deck generation test
- [x] 11.7 Discord handler unit test
- [ ] 11.8 opportunity -> project -> team -> idea -> deck 統合テスト

## M12. 実機導入準備

- [x] 12.1 Dockerなしのbackend setup scriptを作成する
  - refs: NFR-maintainability

- [x] 12.2 Alembic migration実行scriptを作成する
  - refs: NFR-maintainability

- [x] 12.3 API / Discord Bot / Frontend の起動scriptを作成する
  - refs: GFR-02, GFR-03

- [x] 12.4 Guild OS smoke checkを作成する
  - refs: NFR-reliability

- [x] 12.5 実機導入手順docsを作成する
  - refs: NFR-maintainability

- [x] 12.6 Docker Composeにmigration / healthcheck / Discord Bot profileを追加する
  - refs: NFR-reliability, GFR-02

- [x] 12.7 Docker導入scriptとdocsを作成する
  - refs: NFR-maintainability

- [x] 12.8 既存scraping CSVをGuild OS opportunitiesへ取り込むadapterを作成する
  - refs: GFR-01

- [x] 12.9 Docker profileでscraping実行からGuild OS投入まで接続する
  - refs: GFR-01, NFR-maintainability

- [x] 12.10 Desktop/scraping のコンペ・市町新着・イベントCSVをDocker上のGuild OSへ取り込む導線を作成する
  - refs: GFR-01, GFR-02, NFR-maintainability

- [x] 12.11 Desktop/scraping の既存Discord通知実行後にGuild OSへ保管する連携scriptを作成する
  - refs: GFR-01, GFR-02, NFR-maintainability

- [x] 12.12 Desktop/scraping のPython実装を `scraping_src/` へコピーし、Docker scraper imageへ同梱する
  - refs: GFR-01, GFR-02, NFR-maintainability

- [x] 12.13 Desktop/scraping の運用ファイルを `scraping_src/` へ隔離コピーし、Guild OS本体ファイルと衝突しない同期導線にする
  - refs: GFR-01, GFR-02, NFR-maintainability

## 優先順位

### P0
- M0
- M1
- M2
- M3

### P1
- M4
- M5
- M6
- M7
- M8

### P2
- M9
- M10
- M11

## 今すぐ着手すべき最小ステップ

1. `guild_os/mvp.py` 不在を前提に、既存service層を使う方針で確定する。
2. `projects / ideas / meetings / presentations` migrationを作る。
3. `POST /opportunities` を既存 `competitions/import` のadapterとして実装する。
4. `POST /projects` と `GET /projects/{id}` を実装する。
5. `POST /projects/{id}/team_suggestions` で既存team suggestion serviceへ接続する。
