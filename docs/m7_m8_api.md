# M7-M8 API 動作確認

## 前提

```bash
cp .env.example .env
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
docker compose up --build
```

M2〜M6 の sample を先に投入しておく:

```bash
curl -X POST http://localhost:8000/api/v1/competitions/import \
  -H "Content-Type: application/json" \
  --data @docs/samples/competitions_manual_import.json

curl -X POST http://localhost:8000/api/v1/members/sync \
  -H "Content-Type: application/json" \
  --data @docs/samples/member_sync_inline.json
```

## 1. 必要なら相性スコアの seed を投入

`member_collaboration_notes` を使いたい場合は [docs/samples/member_collaboration_notes.sql](/Users/harrn/コンペ/docs/samples/member_collaboration_notes.sql) を参考に投入する。

入っていない場合の fallback:

- 相性スコアは中立値 `0.5`
- 提案自体は継続
- risk に「人間レビュー前提」が残る

## 2. 候補チームを取得

```bash
curl "http://localhost:8000/api/v1/suggestions/<COMPETITION_ID>?actor_id=local-planner&access_scope=community"
```

想定レスポンス例:

- [docs/samples/team_suggestion_response_example.json](/Users/harrn/コンペ/docs/samples/team_suggestion_response_example.json)

見るポイント:

- `required_roles`: 案件から抽出した必要役割
- `variants`: 複数案
- `warnings`: 候補不足や哲学 warning
- `risk_comments`: 稼働・相性・兼務の注意点

## 3. セッションを作成

```bash
curl -X POST http://localhost:8000/api/v1/sessions \
  -H "Content-Type: application/json" \
  --data @docs/samples/session_create.json
```

## 4. セッションに対話を送る

```bash
curl -X POST http://localhost:8000/api/v1/sessions/<SESSION_ID>/chat \
  -H "Content-Type: application/json" \
  --data @docs/samples/session_chat_request.json
```

想定レスポンス例:

- [docs/samples/session_chat_response_example.json](/Users/harrn/コンペ/docs/samples/session_chat_response_example.json)

## 5. セッション履歴を取得

```bash
curl "http://localhost:8000/api/v1/sessions/<SESSION_ID>"
```

## 対話の fallback 動作

### 1. 企画情報が不足している

- AI は方向性を固定せず、まず質問を返す
- `questions` に不足情報が出る
- `current_stage` は `discovery` か `concept` に留まりやすい

### 2. 文書根拠が弱い

- assistant message 内で断定を避ける
- citations が少ない場合は「要件とのズレを埋める質問を優先」と返す

### 3. チーム候補が足りない

- `variants[].missing_roles` に不足役割を返す
- `warnings` と `risk_comments` で兼務や候補不足を明示する

