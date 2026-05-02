# guild-os design

## 1. 設計決定

### 1.1 基本方針

- 既存 `backend/` のFastAPIアプリを拡張し、`guild_os/` 配下に別サーバーを二重構築しない。
- 仕様書にある `guild_os/mvp.py` は現リポジトリに存在しないため、Phase 1では既存 `backend/app/services/` を正とする。
- もし後で `guild_os/mvp.py` を復元する場合も、API層から直接呼ばず `backend/app/services/guild_*` のfacadeで包む。
- `opportunities` はGuild OS上の用語、`competitions` は既存DB/API上の実装用語として扱う。
- Discord Botは薄いadapterにし、ドメイン判断、DB更新、生成処理はREST APIとservice層へ寄せる。
- AI出力は候補・要約・ドラフトに限定し、応募判断、メンバー声がけ、提出、契約は人間レビューを必須にする。

### 1.2 Phase 1で固定する判断

| 論点 | 判断 |
| --- | --- |
| `guild_os/mvp.py` | 復元待ちにせず、既存service層を正式採用 |
| `opportunities` | 新規テーブルは作らず、既存 `competitions` のadapterとして開始 |
| `projects` | 新規テーブルを作る。Discord workspace と企画状態を持つ中心エンティティ |
| Discord Bot | 初期はAPI client。Bot単体に業務ロジックを持たせない |
| Deck生成 | `python-pptx` を追加し、storageへ保存。外部共有前にPII scanとreview statusを持つ |
| Archive | 初期はproject成果物の保存。RAG再学習・pgvector本接続は後続 |

## 2. 全体アーキテクチャ

```text
[外部取得済み案件/プレスリリース]
  ├─ 既存スクレイピングプロジェクト
  ├─ 手動登録
  └─ CLI/Webhook
        ↓
[FastAPI API Layer]
  ├─ /opportunities adapter
  ├─ /projects
  ├─ /projects/{id}/team_suggestions
  ├─ /projects/{id}/ideas
  ├─ /projects/{id}/meetings
  ├─ /projects/{id}/schedule
  ├─ /projects/{id}/deck
  └─ /projects/{id}/archive
        ↓
[Domain Service Layer]
  ├─ OpportunityService
  ├─ ProjectService
  ├─ GuildTeamService
  ├─ IdeaService
  ├─ MeetingService
  ├─ ScheduleService
  ├─ DeckService
  ├─ ArchiveService
  └─ DiscordNotificationService
        ↓
[Data / Storage Layer]
  ├─ PostgreSQL
  ├─ Local/Object Storage
  ├─ Existing RAG document store
  └─ Future pgvector
        ↑
[Discord Bot Adapter]
  ├─ slash commands
  ├─ buttons / select menus
  ├─ thread/channel mapping
  └─ short Japanese responses
```

## 3. 既存機能との接続

| Guild OS機能 | 既存実装 | 接続方法 |
| --- | --- | --- |
| Opportunities | `Competition`, `import_competitions`, `list_competitions` | `/opportunities` が既存schemaへ変換して呼ぶ |
| Team suggestion | `generate_team_suggestions` | projectの `opportunity_id` からcompetitionを引いて呼ぶ |
| Idea wallrun | `ProposalSession`, `chat_with_session` | Phase 1は別 `ideas` に保存し、必要に応じてsessionを作る |
| Meeting summary | なし | 新規 `MeetingService` でルールベース要約から開始 |
| Schedule | proposal生成内のschedule section | 新規 `ScheduleService` と `project_schedules` JSONで開始 |
| Proposal/deck | `generate_proposal_document` | Markdown提案書とは別にpptx生成serviceを追加 |
| RAG/archive | `competition_documents`, `document_chunks`, `search_knowledge` | archive成果物を後続でRAG ingestionへ接続 |
| Audit | `AuditLog`, `enqueue_audit_log` | 全Guild OS APIでevent_typeを統一して記録 |

## 4. ドメインモデル

### 4.1 中心概念

- Opportunity: 外部から届いた機会情報。実装上は当面 `competitions`。
- Project: 機会情報をもとに「検討する」と決めた作業単位。Discord thread/channelと結びつく。
- Team Suggestion: Projectに対する座組候補。既存 `team_suggestions` を利用し、project視点のmetadataを追加する。
- Idea: 企画の種、壁打ち途中の案、採用/不採用の履歴。
- Meeting: 会議予定、議事録、決定事項、未決事項、action item。
- Schedule: Projectの締切から逆算した作業日程。Phase 1では `projects.schedule_json` に保持してもよい。
- Presentation: Deck生成物。pptxファイルと生成根拠を持つ。
- Archive: 完了成果物、採択結果、学び。将来RAGへ接続する。

### 4.2 Project status

```text
intake
  ↓
screening
  ↓
ideation
  ↓
team_review
  ↓
planning
  ↓
drafting
  ↓
human_review
  ↓
submitted | archived | declined
```

状態の意味:

- `intake`: 機会情報からプロジェクト化した直後。
- `screening`: 応募可否・面白さ・実行可能性を確認中。
- `ideation`: 企画の種を壁打ち中。
- `team_review`: 座組候補を人間が確認中。
- `planning`: 会議・タスク・スケジュールを整理中。
- `drafting`: 提案書・deckを作成中。
- `human_review`: 外部共有前のレビュー待ち。
- `submitted`: 人間が提出済みとして記録。
- `archived`: 結果や学びを保存済み。
- `declined`: 見送り。

### 4.3 Human review gates

以下はAPI上でも `human_review_required=true` を返す。

- `applicable` または高スコア案件を応募候補にする時。
- メンバー名を含む座組案をDiscordに投稿する時。
- 声がけ文を生成・送信する時。
- 外部提出用deckまたは提案書を生成した時。
- `blocked` 相当の哲学ルールに触れた時。
- PII scanで個人情報候補が検出された時。

## 5. データモデル詳細

### 5.1 Phase 1追加テーブル

#### projects

```text
id: UUID primary key
opportunity_id: UUID not null references competitions(id)
title: string not null
status: string not null default 'intake'
concept_text: text null
summary_text: text null
schedule_json: jsonb not null default '{}'
metadata_json: jsonb not null default '{}'
discord_guild_id: string null
discord_channel_id: string null
discord_thread_id: string null
created_by: string null
created_at: datetime not null
updated_at: datetime not null
```

Indexes:

- `ix_projects_opportunity_id`
- `ix_projects_status`
- `ix_projects_discord_thread_id`

#### ideas

```text
id: UUID primary key
project_id: UUID not null references projects(id)
raw_text: text not null
summary_text: text not null
core_concept: text null
expected_value: text null
related_links_json: jsonb not null default '[]'
next_questions_json: jsonb not null default '[]'
source: string not null default 'api'
discord_message_id: string null
created_by: string null
created_at: datetime not null
```

Indexes:

- `ix_ideas_project_id`
- `ix_ideas_created_at`

#### meetings

```text
id: UUID primary key
project_id: UUID not null references projects(id)
title: string not null
purpose_text: text null
scheduled_at: datetime null
duration_minutes: int null
participants_json: jsonb not null default '[]'
raw_notes: text null
summary_text: text null
decisions_json: jsonb not null default '[]'
open_questions_json: jsonb not null default '[]'
action_items_json: jsonb not null default '[]'
discord_message_id: string null
created_at: datetime not null
updated_at: datetime not null
```

Indexes:

- `ix_meetings_project_id`
- `ix_meetings_scheduled_at`

#### presentations

```text
id: UUID primary key
project_id: UUID not null references projects(id)
file_name: string not null
storage_path: string not null
download_url: string null
source_snapshot_json: jsonb not null default '{}'
pii_scan_json: jsonb not null default '{}'
review_status: string not null default 'needs_review'
created_by: string null
created_at: datetime not null
```

Indexes:

- `ix_presentations_project_id`
- `ix_presentations_review_status`

### 5.2 後続候補テーブル

Phase 1では追加しないが、拡張時に検討する。

- `opportunities`: press releaseなどcompetition以外も同列に扱う時に追加。
- `project_archives`: archiveの粒度が増えた時に追加。
- `discord_interactions`: interaction replayや署名検証の監査が必要になった時に追加。
- `project_reviews`: レビュー承認フローが複雑になった時に追加。

## 6. API詳細設計

### 6.1 共通仕様

Headers:

- `X-API-Key`: 外部ツールからの登録APIで必須。
- `X-Actor-Id`: 認証導入までの暫定actor。後続でJWTから解決する。
- `X-Request-Id`: 任意。未指定ならサーバー生成。

共通エラー:

```json
{
  "error_code": "project_not_found",
  "message": "プロジェクトが見つかりません。",
  "request_id": "req_xxx"
}
```

内部パス、トークン、スタックトレース、権限外文書名は返さない。

### 6.2 `POST /api/v1/opportunities`

目的:

- 外部取得済み案件・プレスリリースを受け取る。
- 初期実装では既存 `POST /competitions/import` のadapter。

Request:

```json
{
  "source_name": "existing_scraper",
  "notify_discord": false,
  "items": [
    {
      "external_id": "saga-2026-001",
      "type": "competition",
      "title": "地域回遊企画プロポーザル",
      "host": "佐賀県",
      "category": "community",
      "deadline_at": "2026-05-31T17:00:00+09:00",
      "budget_amount": 3000000,
      "summary": "地域回遊を促す企画募集",
      "requirements_text": "協働体制、KPI、広報設計が必要",
      "source_url": "https://example.com/opportunities/001",
      "attachments": [
        {
          "file_name": "requirements.pdf",
          "source_url": "https://example.com/requirements.pdf"
        }
      ]
    }
  ]
}
```

Response:

```json
{
  "created": 1,
  "updated": 0,
  "unchanged": 0,
  "results": [
    {
      "opportunity_id": "uuid",
      "competition_id": "uuid",
      "action": "created",
      "source_url": "https://example.com/opportunities/001"
    }
  ],
  "warnings": []
}
```

Validation:

- `title`, `host`, `source_url` は必須。
- `deadline_at` がない場合は登録可だが `warnings` に入れる。
- 同一 `external_id` または `source_url` は更新扱い。
- `notify_discord=true` の場合も、既存外部通知済みキーがあれば二重通知しない。

### 6.3 `GET /api/v1/opportunities`

Query:

- `q`
- `status`
- `host`
- `deadline_from`
- `deadline_to`
- `limit`
- `offset`

Responseは既存 `CompetitionListResponse` をGuild OS用にwrapする。

### 6.4 `POST /api/v1/projects`

Request:

```json
{
  "opportunity_id": "uuid",
  "title": "地域回遊企画プロジェクト",
  "concept_text": "商店街を遊び場化する企画を検討したい",
  "discord_guild_id": "123",
  "discord_channel_id": "456",
  "discord_thread_id": "789",
  "created_by": "discord:user-id"
}
```

Response:

```json
{
  "id": "uuid",
  "opportunity_id": "uuid",
  "title": "地域回遊企画プロジェクト",
  "status": "intake",
  "human_review_required": false,
  "next_actions": [
    "座組候補を生成する",
    "企画の種を登録する"
  ]
}
```

Rules:

- 1 opportunityに複数projectを許容する。
- 同一Discord threadには原則1 active project。
- `concept_text` が空でも作成可。

### 6.5 `GET /api/v1/projects/{project_id}`

返却内容:

- project
- opportunity
- latest_evaluation
- latest_team_suggestion
- ideas
- meetings
- schedule
- presentations
- review_flags

### 6.6 `POST /api/v1/projects/{project_id}/team_suggestions`

Request:

```json
{
  "strategy": "balanced",
  "max_variants": 3,
  "include_contact_text": false,
  "created_by": "discord:user-id"
}
```

Response:

```json
{
  "project_id": "uuid",
  "opportunity_id": "uuid",
  "human_review_required": true,
  "variants": [
    {
      "name": "安定実行型",
      "score": 0.78,
      "roles": [
        {
          "role": "企画責任",
          "member_id": "uuid",
          "member_label": "Member A",
          "reason": "類似実績と企画経験がある"
        }
      ],
      "risks": [
        "撮影/編集の候補が薄い"
      ],
      "recommended_outreach_order": [
        "企画責任",
        "実施主体",
        "撮影/編集"
      ]
    }
  ],
  "warnings": []
}
```

Rules:

- メンバー連絡先は返さない。
- `include_contact_text=true` はreview済みユーザーのみ許可。
- 哲学違反または稼働不足は `warnings` と `risks` に出す。
- 声がけ文は生成しても送信しない。

### 6.7 `POST /api/v1/projects/{project_id}/ideas`

Request:

```json
{
  "raw_text": "空き店舗を使って、子どもと大人が一緒に回遊する実験をしたい",
  "source": "discord:/idea",
  "discord_message_id": "123",
  "created_by": "discord:user-id"
}
```

Response:

```json
{
  "idea_id": "uuid",
  "project_id": "uuid",
  "core_concept": "空き店舗を遊びと回遊の拠点にする",
  "summary_text": "商店街の空き店舗を活用し、親子参加型の回遊体験を作る企画。",
  "expected_value": "地域滞在時間と参加者同士の交流を増やす。",
  "related_links": [],
  "next_questions": [
    "主な参加者は親子、学生、観光客のどれを想定しますか？",
    "実施主体として巻き込みたい店舗はありますか？"
  ],
  "warnings": []
}
```

要約方針:

- 企画の方向を固定しすぎない。
- 不足情報がある時は改善案より質問を優先する。
- コンペ要件とズレる場合はwarningを返す。

### 6.8 `POST /api/v1/projects/{project_id}/meetings`

2用途を1endpointで扱う。

会議予定Request:

```json
{
  "mode": "schedule",
  "title": "初回企画会議",
  "purpose_text": "応募可否と初期座組を決める",
  "duration_minutes": 60,
  "participants": ["discord:user-a", "discord:user-b"]
}
```

議事録Request:

```json
{
  "mode": "summary",
  "title": "初回企画会議",
  "raw_notes": "A: 商店街案がよさそう。B: 店舗調整が必要...",
  "participants": ["discord:user-a", "discord:user-b"]
}
```

Response:

```json
{
  "meeting_id": "uuid",
  "summary_text": "商店街活用案を中心に検討し、店舗調整を先に進める方針。",
  "decisions": ["商店街案を第一候補にする"],
  "open_questions": ["協力店舗の候補"],
  "action_items": [
    {
      "title": "協力店舗候補を3件洗い出す",
      "owner_candidate": "discord:user-a",
      "due_at": null,
      "status": "candidate"
    }
  ],
  "human_review_required": true
}
```

### 6.9 `POST /api/v1/projects/{project_id}/schedule`

Request:

```json
{
  "deadline_at": "2026-05-31T17:00:00+09:00",
  "tasks": [
    {
      "title": "初期企画整理",
      "duration_days": 2
    },
    {
      "title": "座組レビュー",
      "duration_days": 2
    },
    {
      "title": "提案書初稿",
      "duration_days": 4
    }
  ],
  "buffer_days": 2
}
```

Response:

```json
{
  "project_id": "uuid",
  "timezone": "Asia/Tokyo",
  "schedule": [
    {
      "title": "初期企画整理",
      "start_date": "2026-05-21",
      "end_date": "2026-05-22"
    }
  ],
  "warnings": []
}
```

Rules:

- 締切から逆算する。
- `buffer_days` を最後に確保する。
- 過去日になる場合はwarningを返す。
- 担当者確定はしない。

### 6.10 `POST /api/v1/projects/{project_id}/deck`

Request:

```json
{
  "title": "地域回遊企画 提案デッキ",
  "include_team": true,
  "include_schedule": true,
  "format": "pptx",
  "created_by": "discord:user-id"
}
```

Response:

```json
{
  "presentation_id": "uuid",
  "project_id": "uuid",
  "file_name": "project_uuid_deck_v001.pptx",
  "download_url": "/storage/presentations/project_uuid/project_uuid_deck_v001.pptx",
  "review_status": "needs_review",
  "pii_scan": {
    "has_findings": true,
    "findings": ["member_name"]
  },
  "human_review_required": true
}
```

Deck章立て:

1. 表紙
2. 背景と機会
3. 企画コンセプト
4. 期待価値
5. 実施内容
6. 座組案
7. スケジュール
8. リスクと未決事項
9. 次のアクション

### 6.11 `POST /api/v1/projects/{project_id}/archive`

Request:

```json
{
  "result_status": "submitted",
  "final_summary": "商店街回遊企画として提出",
  "outcome_notes": "採択結果待ち",
  "linked_file_ids": ["presentation_uuid"],
  "created_by": "discord:user-id"
}
```

Response:

```json
{
  "project_id": "uuid",
  "archive_status": "stored",
  "knowledge_index_status": "pending",
  "next_actions": ["採択結果が出たら outcome を更新する"]
}
```

## 7. Discord Bot詳細設計

### 7.1 採用候補ライブラリ

Phase 1推奨:

- `discord.py` 2.x

理由:

- slash command, button, select menuを扱える。
- 利用者が多く、保守情報が多い。
- BotをAPI clientとして薄く作る方針に合う。

`discord-py-interactions` は候補に残すが、Phase 1の第一候補にはしない。

### 7.2 Bot package構成

```text
backend/app/discord_bot/
  __init__.py
  client.py
  commands.py
  api_client.py
  formatters.py
  settings.py
```

責務:

- `client.py`: Bot起動とcommand登録。
- `commands.py`: slash command handler。
- `api_client.py`: FastAPIへのHTTP呼び出し。
- `formatters.py`: API responseをDiscord向け日本語文面へ変換。
- `settings.py`: token, guild id, API base URL。

### 7.3 Slash commands

#### `/opportunity_add`

- 入力: title, host, source_url, deadline, summary
- API: `POST /opportunities`
- 返答: 登録結果と「プロジェクト化する？」ボタン。

#### `/idea`

- 入力: project_idまたは現在thread紐付け、idea_text
- API: `POST /projects/{id}/ideas`
- 返答: 企画カード、次の問い。

#### `/team`

- 入力: project_idまたは現在thread紐付け
- API: `POST /projects/{id}/team_suggestions`
- 返答: 上位3案、warning、人間レビューが必要な旨。
- Button: `この案を候補にする`, `別案を見る`, `声がけ文を下書き`

#### `/meeting`

- 入力: purpose, duration, participants
- API: `POST /projects/{id}/meetings` mode=`schedule`
- 返答: 会議目的、候補メンバー、日程調整リアクション案。

#### `/summary`

- 入力: raw_notes
- API: `POST /projects/{id}/meetings` mode=`summary`
- 返答: 決定事項、未決事項、次アクション。

#### `/schedule`

- 入力: deadline, task text
- API: `POST /projects/{id}/schedule`
- 返答: 日程表。

#### `/deck`

- 入力: title, include_team, include_schedule
- API: `POST /projects/{id}/deck`
- 返答: download link、review warning。

#### `/archive`

- 入力: result_status, notes
- API: `POST /projects/{id}/archive`
- 返答: 保存結果と次回更新項目。

### 7.4 Discord thread mapping

優先順:

1. `discord_thread_id` が一致するactive project。
2. `discord_channel_id` が一致するactive project。
3. command引数の `project_id`。
4. 見つからない場合は、プロジェクト作成を促す。

## 8. Service設計

### 8.1 OpportunityService

責務:

- Guild OS requestを既存 `CompetitionImportRequest` へ変換。
- 予算やpress release固有項目は `requirements_text` または `metadata_json` に退避。
- 重複判定は既存 `source_url` / `external_id` を利用。
- 登録結果をGuild OSの `opportunity_id` として返す。

### 8.2 ProjectService

責務:

- project作成、取得、状態遷移。
- Discord workspace IDの保存。
- project詳細の集約レスポンス作成。
- 不正な状態遷移を防止。

### 8.3 GuildTeamService

責務:

- projectからcompetitionを取得。
- 既存 `generate_team_suggestions` を呼び出す。
- `recommended_outreach_order`, `risks`, `human_review_required` を付与。
- メンバー名や連絡先の表示を権限で制御。

### 8.4 IdeaService

責務:

- idea原文保存。
- ルールベース要約から開始し、後続でLLM/RAGに差し替え可能にする。
- 企画カード生成。
- 次の問いを生成。

### 8.5 MeetingService

責務:

- 会議予定と議事録を同じmeeting entityで扱う。
- 決定事項、未決事項、action itemを抽出。
- action itemのownerは候補として扱い、確定はしない。

### 8.6 ScheduleService

責務:

- Asia/Tokyo基準で締切から逆算。
- buffer確保。
- 土日祝考慮はPhase 2。Phase 1は日数ベース。
- project.schedule_jsonへ保存。

### 8.7 DeckService

責務:

- project, opportunity, latest team suggestion, schedule, ideasを入力にpptx生成。
- storageへ保存。
- PII scan結果とreview_statusを保存。
- `python-pptx` が未導入なら依存追加する。

### 8.8 ArchiveService

責務:

- project結果と成果物を保存。
- idea rawとfinal summaryの差分を保存。
- RAG ingestionはPhase 2で非同期化。

## 9. 権限とセキュリティ

### 9.1 Roles

- `admin`: 全操作。
- `operator`: opportunities登録、project管理、Bot設定。
- `planner`: project作成、idea、meeting、schedule、deckドラフト。
- `reviewer`: team/deck/archiveレビュー。
- `viewer`: 閲覧のみ。個人情報や相性メモは非表示。

### 9.2 認証フェーズ

Phase 1:

- 外部 `/opportunities` は `X-API-Key` 必須。
- Discord BotからのAPI呼び出しは内部API keyを使う。
- `created_by` はDiscord user IDを保存。

Phase 2:

- JWTまたはsessionでactorを解決。
- Discord user IDとapp userを紐付け。
- endpoint単位のrole checkを実装。

### 9.3 PII保護

- Discord公開返信ではメンバー氏名を必要最小限にする。
- deckでは氏名、連絡先、所属、自由記述内の個人特定情報をscanする。
- `review_status=approved` でない外部共有リンクは警告付きにする。
- 非公開文書や相性メモをviewerに返さない。

## 10. 監査ログ

### 10.1 event_type

- `guild.opportunity.imported`
- `guild.project.created`
- `guild.project.status_changed`
- `guild.team_suggestion.created`
- `guild.idea.created`
- `guild.meeting.created`
- `guild.meeting.summarized`
- `guild.schedule.generated`
- `guild.deck.generated`
- `guild.archive.created`
- `guild.discord.command_received`
- `guild.discord.command_failed`
- `guild.security.denied`

### 10.2 payload標準

```json
{
  "request_id": "req_xxx",
  "actor_id": "discord:user-id",
  "discord_guild_id": "guild-id",
  "discord_channel_id": "channel-id",
  "project_id": "uuid",
  "opportunity_id": "uuid",
  "result": "success",
  "warnings": []
}
```

## 11. エラーハンドリング

### 11.1 API

- validation errorは400。
- 認証失敗は401。
- 権限不足は403。
- entityなしは404。
- deck生成失敗など再試行可能な処理は500 + request_id。

### 11.2 Discord

Discordへの返答方針:

- 失敗理由を短く日本語で返す。
- ユーザーが直せる入力不足は例を出す。
- 内部エラーは `request_id` のみ出す。
- 3秒を超えそうな処理はdefer responseにする。

## 12. Storage設計

```text
backend/storage/
  competitions/
  proposals/
  guild_os/
    projects/
      <project_id>/
        decks/
          v001.pptx
        archives/
          archive.json
        snapshots/
          source_snapshot.json
```

保存パスはDBに `storage_path` として持つ。
外部公開URLはPhase 1ではローカルダウンロード相当、Phase 2で署名付きURL化する。

## 13. テスト設計

### 13.1 Unit tests

- OpportunityServiceのschema変換。
- ProjectServiceの状態遷移。
- IdeaServiceの要約と質問生成。
- MeetingServiceのaction item抽出。
- ScheduleServiceの逆算ロジック。
- DeckServiceのpptx保存。

### 13.2 API tests

- `POST /opportunities`
- `GET /opportunities`
- `POST /projects`
- `GET /projects/{id}`
- `POST /projects/{id}/team_suggestions`
- `POST /projects/{id}/ideas`
- `POST /projects/{id}/meetings`
- `POST /projects/{id}/schedule`
- `POST /projects/{id}/deck`
- `POST /projects/{id}/archive`

### 13.3 Discord handler tests

- command inputをAPI requestへ変換できる。
- API errorを日本語メッセージへ変換できる。
- thread mappingが正しくprojectを解決する。

### 13.4 Integration test

1. opportunityを登録する。
2. projectを作成する。
3. team suggestionを生成する。
4. ideaを登録する。
5. meeting summaryを保存する。
6. scheduleを生成する。
7. deckを生成する。
8. archiveする。

## 14. 実装フェーズ

### Phase 1: REST API中心

- `projects / ideas / meetings / presentations` migration。
- `POST/GET /opportunities` adapter。
- `POST/GET /projects`。
- project経由のteam suggestion。
- ideas, meetings, schedule, deck API。
- 最小テスト。

### Phase 2: Discord Bot

- Bot package追加。
- `/idea`, `/team`, `/summary`, `/schedule`, `/deck` から開始。
- thread mapping。
- Discord向けformatter。

### Phase 3: Governance hardening

- JWT/role check。
- Discord user mapping。
- review approval API。
- PII scan強化。
- signed download URL。

### Phase 4: Knowledge loop

- archiveからRAG ingestion。
- 採択結果の保存。
- 類似案件・類似企画検索。
- メンバー適性学習の入口。

## 15. 未解決事項

- `opportunities` をいつ専用テーブルへ分離するか。
- Discord Botを常駐processにするか、別workerにするか。
- MESSAGE_CONTENT intentが必要な機能範囲。
- 祝日を考慮したschedule生成をいつ入れるか。
- PII scanをルールベースだけで始めるか、LLM補助を使うか。
- PowerPointのデザインテンプレートをどこに置くか。
