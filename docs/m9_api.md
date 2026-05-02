# M9 API 動作確認

## 前提

```bash
cp .env.example .env
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
docker compose up --build
```

M2〜M8 の sample を先に投入しておく:

```bash
curl -X POST http://localhost:8000/api/v1/competitions/import \
  -H "Content-Type: application/json" \
  --data @docs/samples/competitions_manual_import.json

curl -X POST http://localhost:8000/api/v1/members/sync \
  -H "Content-Type: application/json" \
  --data @docs/samples/member_sync_inline.json

curl -X POST http://localhost:8000/api/v1/competitions/<COMPETITION_ID>/documents \
  -H "Content-Type: application/json" \
  --data @docs/samples/competition_document_import.json

curl -X POST http://localhost:8000/api/v1/evaluations/<COMPETITION_ID> \
  -H "Content-Type: application/json" \
  --data @docs/samples/evaluation_request.json

curl "http://localhost:8000/api/v1/suggestions/<COMPETITION_ID>?actor_id=local-planner&access_scope=community"

curl -X POST http://localhost:8000/api/v1/sessions \
  -H "Content-Type: application/json" \
  --data @docs/samples/session_create.json
```

## 1. 提案書ドラフトを生成

```bash
curl -X POST http://localhost:8000/api/v1/proposals/<COMPETITION_ID> \
  -H "Content-Type: application/json" \
  --data @docs/samples/proposal_generate_request.json
```

想定レスポンス例:

- [docs/samples/proposal_generate_response_example.json](/Users/harrn/コンペ/docs/samples/proposal_generate_response_example.json)
- [docs/samples/proposal_generated_sample.md](/Users/harrn/コンペ/docs/samples/proposal_generated_sample.md)

## 2. 保存されるファイル構成

```text
backend/storage/proposals/<SESSION_ID>/v001/
  proposal.md
  section_sources.json
  input_snapshot.json
```

- `proposal.md`: 編集用の本体 Markdown
- `section_sources.json`: 各章がどの入力から組まれたかの要約
- `input_snapshot.json`: session / evaluation / suggestion / citations の参照情報

## 3. 各章の入力元を見るポイント

- `sections[].input_summary`: 章ごとの入力要約
- `sections[].citations`: 章で参照した文書根拠
- `supporting_files`: 保存先の実ファイル

## fallback 動作

### 1. evaluation がまだない

- 提案書生成は継続
- 強い断定を避けた目的・リスク記述になる
- `input_snapshot.json` では `evaluation_id` が `null`

### 2. team suggestion が保存されていない

- 生成時に一時的な team suggestion を組み立てる
- `実施体制` は出すが、保存済み suggestion ID がない場合は `team_suggestion_id` が `null`

### 3. 根拠文書が弱い

- 背景やリスクで「暫定整理」として表現する
- `fallback_used=true` なら提出前の再確認前提で扱う

### 4. 個人情報が含まれる

- member 名は `コミュニティメンバーA` 形式で自動マスク
- email / phone は `[masked-email]` / `[masked-phone]` に置換
