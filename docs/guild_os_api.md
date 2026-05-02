# Guild OS API

## Opportunities

`POST /api/v1/opportunities` は、外部スクレイピングツールや手動入力から届く機会情報を受け取る。
Phase 1では既存の `competitions` import APIへのadapterとして動作する。

`GUILD_OS_API_KEY` が設定されている環境では、`X-API-Key` headerが必須。
未設定のローカル開発環境では認証をスキップする。

### Request

```json
{
  "source_name": "existing_scraper",
  "notify_discord": false,
  "actor_id": "discord:user-id",
  "items": [
    {
      "external_id": "saga-2026-001",
      "type": "competition",
      "title": "地域回遊企画プロポーザル",
      "host": "佐賀県",
      "category": "community",
      "status": "discovered",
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

### Response

```json
{
  "created": 1,
  "updated": 0,
  "unchanged": 0,
  "source_name": "existing_scraper",
  "results": [
    {
      "opportunity_id": "00000000-0000-0000-0000-000000000000",
      "competition_id": "00000000-0000-0000-0000-000000000000",
      "source_url": "https://example.com/opportunities/001",
      "action": "created"
    }
  ],
  "warnings": [
    "budget_amount is stored in requirements_text until a dedicated budget column is added"
  ]
}
```

### Notes

- `opportunity_id` はPhase 1では `competition_id` と同一。
- `budget_amount` と `attachments` は専用カラム追加まで `requirements_text` に追記する。
- `notify_discord=true` は受け付けるが、Phase 1では既存外部通知ツールに任せる。

## Opportunity List

`GET /api/v1/opportunities` は既存 `competitions` 一覧のGuild OS adapter。

### Query

- `q`
- `status`
- `host`
- `limit`
- `offset`

## Projects

`POST /api/v1/projects` は、opportunityをGuild OS上の作業単位に変換する。
Phase 1では `opportunity_id` は既存 `competitions.id` と同一。

### Request

```json
{
  "opportunity_id": "00000000-0000-0000-0000-000000000000",
  "title": "地域回遊企画プロジェクト",
  "concept_text": "商店街を遊び場化する企画を検討したい",
  "discord_guild_id": "123",
  "discord_channel_id": "456",
  "discord_thread_id": "789",
  "created_by": "discord:user-id",
  "metadata": {}
}
```

### Response

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "opportunity_id": "00000000-0000-0000-0000-000000000000",
  "title": "地域回遊企画プロジェクト",
  "status": "intake",
  "concept_text": "商店街を遊び場化する企画を検討したい",
  "summary_text": null,
  "schedule_json": {},
  "metadata_json": {},
  "discord_guild_id": "123",
  "discord_channel_id": "456",
  "discord_thread_id": "789",
  "created_by": "discord:user-id",
  "created_at": "2026-04-27T19:30:00+09:00",
  "updated_at": "2026-04-27T19:30:00+09:00",
  "human_review_required": false,
  "next_actions": [
    "座組候補を生成する",
    "企画の種を登録する"
  ]
}
```

### Notes

- 同一 `discord_thread_id` にactive projectがある場合は作成を拒否する。
- `title` 未指定時はopportunityのtitleを使う。
- `GET /api/v1/projects/{project_id}` はopportunity、latest evaluation、latest team suggestion、ideas、meetings、presentationsを集約して返す。

## Project Resolve

`GET /api/v1/projects/resolve` は、Discordのスレッドまたはチャンネルからactive projectを逆引きする。
Discord Botでは、紐づいたスレッド/チャンネル内であれば `project_id` を省略できる。
`/project_create` は現在のDiscord guild/channel/thread IDを保存し、この自動解決の入口になる。

### Discord flow

1. `/opportunity_add` または外部スクレイパーで機会情報を登録する。
2. 返却された `opportunity_id` を使って、検討スレッド内で `/project_create` を実行する。
3. 同じスレッド内では `/idea`, `/team`, `/summary`, `/meeting`, `/schedule`, `/deck`, `/archive` の `project_id` を省略できる。

### Query

- `discord_thread_id`
- `discord_channel_id`

### Notes

- `discord_thread_id` がある場合はスレッドを優先する。
- `submitted`, `archived`, `declined` のprojectは解決対象にしない。
- チャンネルに複数のactive projectがある場合は自動選択せず、明示的な `project_id` を求める。
- 該当projectがない場合は404を返す。

## Project Team Suggestions

`POST /api/v1/projects/{project_id}/team_suggestions` は、projectに紐づくopportunityを使って座組候補を生成する。
既存のチーム提案エンジンを利用し、生成結果は `team_suggestions.project_id` に紐付ける。

### Request

```json
{
  "actor_id": "discord:user-id",
  "access_scope": "community",
  "strategy": "balanced",
  "max_variants": 3,
  "include_contact_text": false
}
```

### Response

```json
{
  "project_id": "00000000-0000-0000-0000-000000000000",
  "opportunity_id": "00000000-0000-0000-0000-000000000000",
  "suggestion_id": "00000000-0000-0000-0000-000000000000",
  "evaluation_id": null,
  "version_no": 1,
  "generated_at": "2026-04-27T19:30:00+09:00",
  "required_roles": ["企画責任者", "PM / ディレクター"],
  "variants": [],
  "citations": [],
  "recommended_outreach_order": ["企画責任者", "PM / ディレクター"],
  "risks": [],
  "warnings": [],
  "human_review_required": true
}
```

### Notes

- `human_review_required` は常に `true`。声がけや参加決定は自動化しない。
- メンバー連絡先は返さない。
- projectが `intake` の場合、生成後に `team_review` へ進める。
- `strategy` はPhase 1では予約フィールド。既存エンジンの複数案を返す。

## Ideas

`POST /api/v1/projects/{project_id}/ideas` はDiscord `/idea` の受け口。
原文を保存し、企画カードとして要約、期待価値、次の問いを返す。

最小Request:

```json
{
  "raw_text": "空き店舗を使って親子が回遊する企画をやりたい",
  "source": "discord:/idea",
  "discord_message_id": "123",
  "created_by": "discord:user-id"
}
```

## Meetings

`POST /api/v1/projects/{project_id}/meetings` は会議予定と議事録要約を扱う。

会議予定は `mode=schedule`、議事録要約は `mode=summary` を使う。
`summary` では決定事項、未決事項、action_itemsをルールベースで抽出する。

## Schedule

`POST /api/v1/projects/{project_id}/schedule` は締切から逆算した日程表を生成し、`projects.schedule_json` に保存する。
Phase 1では土日祝は考慮せず、Asia/Tokyo基準の日数計算を行う。

## Deck

`POST /api/v1/projects/{project_id}/deck` はPowerPointドラフトを生成する。
生成ファイルは `backend/storage/guild_os/projects/<project_id>/decks/` に保存される。
返却される `review_status` は初期値 `needs_review` で、外部共有前の人間レビューを必須にする。

## Archive

`POST /api/v1/projects/{project_id}/archive` は最終サマリ、結果、成果物IDを保存する。
Phase 1では `backend/storage/guild_os/projects/<project_id>/archives/archive.json` に保存し、RAG再インデックスは `pending` として返す。
