# agent-system tasks

## 方針

- タスクは小さく分ける
- 各タスクは1回のCodex実装で完了しやすい粒度にする
- 各タスクに対応する要件IDを付ける
- 先にデータ基盤、その後にAI機能、その後にUIを実装する

---

## M0. プロジェクト初期化

- [ ] 0.1 リポジトリ構成を作成する
  - backend/
  - frontend/
  - worker/
  - infra/
  - docs/
  - .sdd/
  - refs: FR-01〜FR-09

- [ ] 0.2 開発用 `.env.example` を作成する
  - DB接続
  - OpenAI設定
  - storage設定
  - refs: NFR-03, NFR-06

- [ ] 0.3 FastAPI の起動雛形を作成する
  - healthcheck endpoint
  - app settings
  - refs: NFR-08

- [ ] 0.4 Next.js の起動雛形を作成する
  - dashboard routing
  - refs: NFR-08

- [ ] 0.5 DB migration 基盤を導入する
  - Alembic初期化
  - refs: NFR-08

---

## M1. データベース基盤

- [ ] 1.1 `competitions` テーブルを作成する
  - refs: FR-01

- [ ] 1.2 `competition_documents` テーブルを作成する
  - refs: FR-01, FR-08

- [ ] 1.3 `members` テーブルを作成する
  - refs: FR-02

- [ ] 1.4 `member_collaboration_notes` テーブルを作成する
  - refs: FR-05

- [ ] 1.5 `philosophy_rules` テーブルを作成する
  - refs: FR-03

- [ ] 1.6 `evaluations` テーブルを作成する
  - refs: FR-04

- [ ] 1.7 `team_suggestions` テーブルを作成する
  - refs: FR-05

- [ ] 1.8 `proposal_sessions` と `chat_messages` を作成する
  - refs: FR-06

- [ ] 1.9 `proposal_documents` を作成する
  - refs: FR-07

- [ ] 1.10 `audit_logs` を作成する
  - refs: FR-09

- [ ] 1.11 `users` と role を作成する
  - refs: NFR-03

- [ ] 1.12 `review_decisions` を作成する
  - refs: FR-04, FR-05, FR-07, FR-09

- [ ] 1.13 `ai_decision_logs` を作成する
  - refs: FR-04, FR-06, FR-07, FR-09

---

## M2. コンペ受け入れ境界

- [ ] 2.1 上流スクレイピング/Discord通知ツールとの import contract を文書化する
  - 必須項目
  - 任意項目
  - エラー時の扱い
  - refs: FR-01

- [ ] 2.2 `POST /competitions/import` の request/response schema を固定する
  - refs: FR-01

- [ ] 2.3 `GET /competitions` の一覧・検索条件を固定する
  - refs: FR-01

- [ ] 2.4 外部ツールからの重複取り込み・差分更新の動作を確認する
  - refs: FR-01

- [ ] 2.5 添付文書または文書URLの取り込み導線を確認する
  - refs: FR-01

- [ ] 2.6 import validation error のレスポンス仕様を固定する
  - refs: FR-01

- [ ] 2.7 importログ保存を実装する
  - refs: FR-09

- [ ] 2.8 `POST /competitions/import` を外部ツール連携用に検証する
  - refs: FR-01

- [ ] 2.9 `GET /competitions` を下流機能の入力として検証する
  - refs: FR-01

- [ ] 2.10 上流ツール側の収集失敗を本システムの監査ログに受け取る方式を決める
  - refs: NFR-07

- [ ] 2.11 取り込み差分と validation error の履歴保存を実装する
  - refs: FR-01, FR-09

### M2 対象外
- 対象サイトの巡回実装
- Discord通知実装
- Discord通知文面生成
- 上流スクレイピング設定の管理

---

## M3. メンバー同期機能

- [ ] 3.1 メンバーCSVスキーマを定義する
  - refs: FR-02

- [ ] 3.2 CSVパーサーを実装する
  - refs: FR-02

- [ ] 3.3 差分更新ロジックを実装する
  - refs: FR-02

- [ ] 3.4 無効化フラグ処理を実装する
  - refs: FR-02

- [ ] 3.5 同期ログ記録を実装する
  - refs: FR-02, FR-09

- [ ] 3.6 `POST /members/sync` を実装する
  - refs: FR-02

- [ ] 3.7 `GET /members` を実装する
  - refs: FR-02

- [ ] 3.8 メンバー詳細取得APIを実装する
  - refs: FR-02, FR-05

- [ ] 3.9 外部ドライブ adapter のインターフェースを実装する
  - refs: FR-02, NFR-03

- [ ] 3.10 member sync dry-run と一括無効化閾値チェックを実装する
  - refs: FR-02, FR-09

- [ ] 3.11 member sync rollback / history を実装する
  - refs: FR-02, FR-09

---

## M4. コミュニティ哲学管理

- [ ] 4.1 哲学ルール入力モデルを作成する
  - refs: FR-03

- [ ] 4.2 哲学ルール CRUD API を実装する
  - refs: FR-03

- [ ] 4.3 ルール優先度処理を実装する
  - refs: FR-03

- [ ] 4.4 違反判定ユーティリティを実装する
  - refs: FR-03, FR-04, FR-05, FR-06

- [ ] 4.5 critical rule の blocked / review_required 制御を実装する
  - refs: FR-03, FR-09

---

## M5. 文書保存とRAG基盤

- [ ] 5.1 原文書保存ストレージを実装する
  - refs: FR-01, FR-08

- [ ] 5.2 文書チャンク化ロジックを実装する
  - refs: FR-08

- [ ] 5.3 埋め込み生成ジョブを実装する
  - refs: FR-08

- [ ] 5.4 ベクトルDB接続を実装する
  - refs: FR-08

- [ ] 5.5 メタデータ付きインデクシングを実装する
  - refs: FR-08, NFR-03

- [ ] 5.6 権限スコープ付き検索を実装する
  - refs: FR-08, NFR-03

- [ ] 5.7 ハイブリッド検索を実装する
  - refs: FR-08

- [ ] 5.8 `GET /search` を実装する
  - refs: FR-08

- [ ] 5.9 引用情報整形ロジックを実装する
  - refs: FR-08, FR-09

---

## M6. 案件評価エンジン

- [ ] 6.1 評価入力DTOを定義する
  - refs: FR-04

- [ ] 6.2 skill_match 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.3 track_record_match 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.4 capacity_fit 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.5 deadline_feasibility 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.6 philosophy_alignment 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.7 strategic_fit 算出ロジックを実装する
  - refs: FR-04

- [ ] 6.8 total score 計算を実装する
  - refs: FR-04

- [ ] 6.9 explanation 生成ロジックを実装する
  - refs: FR-04, FR-09

- [ ] 6.10 `POST /evaluations/{competition_id}` を実装する
  - refs: FR-04

- [ ] 6.11 `GET /evaluations` を実装する
  - refs: FR-04

- [ ] 6.12 confidence / review_required / governance_flags を保存する
  - refs: FR-04, FR-09

- [ ] 6.13 AI判断ログに model / prompt / input_refs / output_refs を保存する
  - refs: FR-04, FR-09

---

## M7. チーム提案エンジン

- [ ] 7.1 案件から必要役割を抽出するロジックを実装する
  - refs: FR-05

- [ ] 7.2 役割ごとの候補抽出を実装する
  - refs: FR-05

- [ ] 7.3 稼働制約フィルタを実装する
  - refs: FR-05

- [ ] 7.4 哲学制約フィルタを実装する
  - refs: FR-05

- [ ] 7.5 相性スコア加点ロジックを実装する
  - refs: FR-05

- [ ] 7.6 候補チーム組み立てロジックを実装する
  - refs: FR-05

- [ ] 7.7 チーム提案理由生成を実装する
  - refs: FR-05, FR-09

- [ ] 7.8 `GET /suggestions/{competition_id}` を実装する
  - refs: FR-05

- [ ] 7.9 手動チーム調整と review_status を保存する
  - refs: FR-05, FR-09

- [ ] 7.10 メンバー同意範囲と visibility_scope を候補抽出に反映する
  - refs: FR-05, NFR-04

---

## M8. 企画ブラッシュアップ対話

- [ ] 8.1 proposal session モデルを実装する
  - refs: FR-06

- [ ] 8.2 chat message 保存を実装する
  - refs: FR-06

- [ ] 8.3 会話ステージ管理を実装する
  - refs: FR-06

- [ ] 8.4 RAG検索 + LLM呼び出しのオーケストレーションを実装する
  - refs: FR-06, FR-08

- [ ] 8.5 企画改善プロンプトを実装する
  - refs: FR-06

- [ ] 8.6 哲学違反警告生成を実装する
  - refs: FR-03, FR-06

- [ ] 8.7 `POST /sessions/{id}/chat` を実装する
  - refs: FR-06

- [ ] 8.8 `GET /sessions/{id}` を実装する
  - refs: FR-06

- [ ] 8.9 根拠不足時の質問優先 fallback を実装する
  - refs: FR-06, FR-08

- [ ] 8.10 採用しなかった提案の履歴保存を実装する
  - refs: FR-06, FR-09

---

## M9. 提案書生成

- [ ] 9.1 提案書テンプレートを作成する
  - refs: FR-07

- [ ] 9.2 章立て生成ロジックを実装する
  - refs: FR-07

- [ ] 9.3 KPI / 体制 / リスク管理セクション生成を実装する
  - refs: FR-07

- [ ] 9.4 個人情報マスキング処理を実装する
  - refs: FR-07, NFR-04

- [ ] 9.5 Markdown出力を実装する
  - refs: FR-07

- [ ] 9.6 DOCX/PDF変換フックを実装する
  - refs: FR-07

- [ ] 9.7 proposal versioning を実装する
  - refs: FR-07, FR-09

- [ ] 9.8 `POST /proposals/{competition_id}` を実装する
  - refs: FR-07

- [ ] 9.9 DOCX出力を実装する
  - refs: FR-07

- [ ] 9.10 section_sources / input_snapshot の追跡を実装する
  - refs: FR-07, FR-09

- [ ] 9.11 PII scan と final approval gate を実装する
  - refs: FR-07, NFR-04

---

## M10. ダッシュボードUI

- [ ] 10.1 ログイン画面を作成する
  - refs: NFR-03

- [ ] 10.2 案件一覧画面を作成する
  - refs: FR-01, FR-04

- [ ] 10.3 案件詳細画面を作成する
  - refs: FR-04, FR-05, FR-08

- [ ] 10.4 メンバー一覧画面を作成する
  - refs: FR-02

- [ ] 10.5 哲学管理画面を作成する
  - refs: FR-03

- [ ] 10.6 チャットワークスペースを作成する
  - refs: FR-06

- [ ] 10.7 提案書編集画面を作成する
  - refs: FR-07

- [ ] 10.8 監査ログ閲覧画面を作成する
  - refs: FR-09

---

## M11. 認証・認可・監査

- [ ] 11.1 ユーザーモデルとロールを定義する
  - refs: NFR-03

- [ ] 11.2 JWT認証を実装する
  - refs: NFR-03

- [ ] 11.3 エンドポイント単位の権限チェックを実装する
  - refs: NFR-03

- [ ] 11.4 文書アクセススコープ制御を実装する
  - refs: NFR-03, FR-08

- [ ] 11.5 監査ログミドルウェアを実装する
  - refs: FR-09

- [ ] 11.6 actor_id / access_scope をJWTからサーバー側で解決する
  - refs: NFR-03, FR-09

- [ ] 11.7 文書・メンバー・提案書の server-side scope resolver を実装する
  - refs: NFR-03, NFR-04, FR-08

- [ ] 11.8 request_id / error_code 付き標準エラーレスポンスを実装する
  - refs: NFR-03, FR-09

- [ ] 11.9 rate limiting と brute-force 対策を実装する
  - refs: NFR-03

- [ ] 11.10 AI判断ログ middleware を実装する
  - refs: FR-04, FR-06, FR-07, FR-09

- [ ] 11.11 review_decisions API を実装する
  - refs: FR-04, FR-05, FR-07, FR-09

- [ ] 11.12 レスポンスから内部パス・認証情報・権限外文書名を除外する
  - refs: NFR-03, NFR-04

---

## M12. テスト

- [ ] 12.1 parser の単体テストを書く
  - refs: FR-01

- [ ] 12.2 member sync の単体テストを書く
  - refs: FR-02

- [ ] 12.3 evaluation engine の単体テストを書く
  - refs: FR-04

- [ ] 12.4 team suggestion の単体テストを書く
  - refs: FR-05

- [ ] 12.5 RAG検索の統合テストを書く
  - refs: FR-08

- [ ] 12.6 proposal generation の統合テストを書く
  - refs: FR-07

- [ ] 12.7 権限系の統合テストを書く
  - refs: NFR-03

- [ ] 12.8 E2Eテストを書く
  - refs: FR-01〜FR-09

- [ ] 12.9 権限外RAG検索と private document bypass のテストを書く
  - refs: FR-08, NFR-03

- [ ] 12.10 member sync の一括無効化事故防止テストを書く
  - refs: FR-02, FR-09

- [ ] 12.11 PII masking / philosophy violation / fallback のテストを書く
  - refs: FR-03, FR-07, NFR-04

---

## M13. 運用基盤

- [ ] 13.1 Dockerfile を整備する
  - refs: NFR-08

- [ ] 13.2 docker-compose を整備する
  - refs: NFR-08

- [ ] 13.3 GitHub Actions で CI を構築する
  - refs: NFR-08

- [ ] 13.4 バックアップ方針を実装する
  - refs: NFR-07

- [ ] 13.5 ジョブ監視を実装する
  - refs: NFR-07

- [ ] 13.6 ストレージ保存期間と削除反映ジョブを実装する
  - refs: NFR-04, NFR-07

- [ ] 13.7 監査ログ異常検知と通知を実装する
  - refs: FR-09, NFR-07

---

## M14. UAT

- [ ] 14.1 サンプル案件を3件投入する
  - refs: FR-01

- [ ] 14.2 サンプルメンバーを10名以上投入する
  - refs: FR-02

- [ ] 14.3 評価結果を企画責任者にレビューしてもらう
  - refs: FR-04

- [ ] 14.4 チーム提案を運営者にレビューしてもらう
  - refs: FR-05

- [ ] 14.5 企画ブラッシュアップ対話を実運用で試す
  - refs: FR-06

- [ ] 14.6 提案書初稿の品質レビューを行う
  - refs: FR-07

- [ ] 14.7 改善点を backlog に戻す
  - refs: FR-09

---

## 優先順位

### P0
- M0
- M1
- M2 のうち import contract / import API / list API / import log
- M3
- M4
- M5
- M11 のうち 11.1〜11.8

### P1
- M6
- M7
- M8
- M9
- M11 のうち 11.9〜11.12
- M12 のうち 12.7 / 12.9 / 12.11

### P2
- M10
- M12 の残り
- M13
- M14

---

## 完了条件

- P0 が完了している
- サンプル案件で評価が動く
- サンプル案件でチーム提案が出る
- サンプル案件で提案書初稿が出る
- 監査ログが見られる
- 人間レビューで運用可能判定が出る
