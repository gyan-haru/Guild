# M5-M6 API 動作確認

## 前提

```bash
cp .env.example .env
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
docker compose up --build
```

## 1. サンプル案件を投入

```bash
curl -X POST http://localhost:8000/api/v1/competitions/import \
  -H "Content-Type: application/json" \
  --data @docs/samples/competitions_manual_import.json
```

## 2. 取り込んだ案件 ID を確認

```bash
curl "http://localhost:8000/api/v1/competitions?limit=10&offset=0"
```

以降では `<COMPETITION_ID>` を上記の ID に置き換える。

## 3. 添付文書を登録

```bash
curl -X POST "http://localhost:8000/api/v1/competitions/<COMPETITION_ID>/documents" \
  -H "Content-Type: application/json" \
  --data @docs/samples/competition_document_import.json
```

## 4. 文書検索

```bash
curl "http://localhost:8000/api/v1/search?competition_id=<COMPETITION_ID>&query=%E5%9C%B0%E5%9F%9F%E9%80%A3%E6%90%BA%E5%AE%9F%E7%B8%BE%E3%81%A8%E5%BA%83%E5%A0%B1%E8%A8%AD%E8%A8%88&access_scope=community&top_k=3"
```

想定の返り値例:

- [docs/samples/search_response_example.json](/Users/harrn/コンペ/docs/samples/search_response_example.json)

## 5. 案件評価

```bash
curl -X POST "http://localhost:8000/api/v1/evaluations/<COMPETITION_ID>" \
  -H "Content-Type: application/json" \
  --data @docs/samples/evaluation_request.json
```

想定の返り値例:

- [docs/samples/evaluation_response_example.json](/Users/harrn/コンペ/docs/samples/evaluation_response_example.json)

## 根拠表示の見方

- `citations_json[].file_name`: どの文書を使ったか
- `citations_json[].snippet`: どの箇所を根拠にしたか
- `citations_json[].score`: 検索一致度
- `score_breakdown_json`: 評価の各観点
- `confidence`: 根拠量とデータ充足度を踏まえた確信度

## fallback 動作

### 1. embedding provider が使えない

- `EMBEDDING_PROVIDER=openai` でも API 接続に失敗した場合、`local_hash` embedding に自動 fallback する
- この場合、`/search` の `fallback_used` が `true` になる
- `/evaluations/{competition_id}` は検索結果を使い続けるが、`confidence` を少し下げる

### 2. 添付文書がない

- `/search` は `competitions` テーブルの本文相当フィールドを仮想文書として検索する
- `/evaluations/{competition_id}` も案件本文だけで初期評価を返す
- ただし explanation に「断定を避けるべき」と入る

### 3. 根拠が見つからない

- `/search` は「関連文書が未登録か、根拠として十分な一致が見つからない」と返す
- `/evaluations/{competition_id}` は `status=discuss` か `not_recommended` に寄せやすくなる

