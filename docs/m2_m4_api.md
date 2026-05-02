# M2-M4 API 動作確認

## 前提

```bash
cp .env.example .env
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
docker compose up --build
```

## 1. healthcheck

```bash
curl http://localhost:8000/api/v1/healthz
```

## 2. competitions 手動 import

```bash
curl -X POST http://localhost:8000/api/v1/competitions/import \
  -H "Content-Type: application/json" \
  --data @docs/samples/competitions_manual_import.json
```

差分更新の確認:

```bash
curl -X POST http://localhost:8000/api/v1/competitions/import \
  -H "Content-Type: application/json" \
  --data @docs/samples/competitions_manual_import.json
```

同じデータを再投入すると `unchanged` が増える。

## 3. competitions 一覧取得

```bash
curl "http://localhost:8000/api/v1/competitions?limit=10&offset=0"
curl "http://localhost:8000/api/v1/competitions?q=観光"
```

## 4. members CSV 同期

ローカル開発で backend を `backend/` から起動している場合:

```bash
curl -X POST http://localhost:8000/api/v1/members/sync \
  -H "Content-Type: application/json" \
  --data '{"csv_path":"../docs/samples/members.csv","source_name":"sample_member_csv","actor_id":"local-operator","disable_missing":false}'
```

docker compose 起動時や path を渡したくない場合:

```bash
curl -X POST http://localhost:8000/api/v1/members/sync \
  -H "Content-Type: application/json" \
  --data @docs/samples/member_sync_inline.json
```

差分更新の確認:

```bash
curl -X POST http://localhost:8000/api/v1/members/sync \
  -H "Content-Type: application/json" \
  --data @docs/samples/member_sync_inline.json
```

## 5. members 一覧取得

```bash
curl "http://localhost:8000/api/v1/members?limit=10&offset=0"
curl "http://localhost:8000/api/v1/members?is_active=true&q=山田"
```

## 6. philosophy_rules CRUD

作成:

```bash
curl -X POST "http://localhost:8000/api/v1/philosophy-rules?actor_id=local-operator" \
  -H "Content-Type: application/json" \
  --data @docs/samples/philosophy_rule_create.json
```

一覧:

```bash
curl "http://localhost:8000/api/v1/philosophy-rules?include_inactive=true"
```

更新:

```bash
curl -X PATCH "http://localhost:8000/api/v1/philosophy-rules/<RULE_ID>?actor_id=local-operator" \
  -H "Content-Type: application/json" \
  --data '{"severity":"critical","is_active":true}'
```

削除:

```bash
curl -X DELETE "http://localhost:8000/api/v1/philosophy-rules/<RULE_ID>?actor_id=local-operator"
```

## 補足

- scrape target 雛形は [backend/config/scrape_targets/local_demo_site.json](/Users/harrn/コンペ/backend/config/scrape_targets/local_demo_site.json)
- 同期失敗時は `audit_logs` に `member.sync.failed` を記録する
- import 失敗時は `audit_logs` に `competition.import.failed` を記録する

