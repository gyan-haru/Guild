
# agent-system design

## 1. 設計方針

本システムは、以下の原則で設計する。

- 人間が最終判断する
- 情報は必ず根拠付きで返す
- データ収集と意思決定支援を分離する
- コミュニティ哲学を制約条件として扱う
- 機能ごとに疎結合にする
- 将来的なSaaS化に耐える構成にする
- 認証・認可・監査を全APIの共通前提にする
- AI出力は判断材料であり、応募・声がけ・提出の自動決裁に使わない
- actor_id / access_scope はクライアント自己申告ではなくサーバー側の認証情報から決定する

### 1.1 設計再評価サマリ

2026-04-25時点の再評価では、9機能の骨格は妥当である。
一方で、運用投入前にはAI機能の精度改善より先に、セキュリティ、権限分離、監査、
個人情報保護を共通基盤として前倒しする必要がある。

| 機能 | 評価 | 設計アップデート |
| --- | --- | --- |
| コンペ情報の受け入れ・保存 | 収集とDiscord通知は既存外部ツールで担当する。本システムは受け口と下流活用に集中する | upstream import contract, budget, purpose, source snapshot, import history を必須設計に含める |
| メンバー情報の同期 | CSV最小実装は有効。外部ドライブ本接続では認証情報と一括無効化事故がリスク | drive adapter, dry-run, disable threshold, sync history, rollback を追加 |
| コミュニティ哲学の管理 | CRUDだけでは提案抑止として弱い | critical rule は warning ではなく review_required / blocked として扱う |
| 応募可否評価 | score と explanation は有効。誤判定防止には confidence と人間レビュー条件が必要 | priority, confidence, review_required, governance_flags を出力に含める |
| チーム提案機能 | 複数案提示は妥当。個人情報と高インパクト判断がリスク | 手動調整履歴、本人同意状態、声がけ前レビューを必須にする |
| 0→1案ブラッシュアップ | 対話保存とRAG参照は妥当。方向性固定と根拠不足がリスク | options-first、質問優先、引用弱い場合の断定禁止を明文化する |
| 提案書生成 | Markdown初稿は妥当。提出物としてはDOCXとPII検査が必要 | Markdown + DOCX、section trace、PII scan、final approval gate を追加 |
| ナレッジ検索 | RAG設計は妥当。権限外検索が最大リスク | user claim 由来の document scope と query audit を必須にする |
| ログと説明責任 | event log は必要。現状粒度では説明責任に足りない | request_id, actor, input refs, output refs, model/version, decision metadata を保存する |

## 2. 論理アーキテクチャ

```text
[外部ソース]
  ├─ 自治体/企業の公募ページ
  ├─ PDF/HTML/RSS
  └─ 外部ドライブ上のメンバー情報

        ↓

[既存コンペ収集/Discord通知ツール]
  └─ 本リポジトリ外で巡回・通知を担当

        ↓

[共通ガードレール]
  ├─ Authentication / Authorization
  ├─ Access Scope Resolver
  ├─ Privacy / PII Filter
  ├─ Philosophy Policy Check
  └─ Audit Middleware

        ↓

[収集・同期レイヤ]
  ├─ Competition Intake API
  ├─ Document Parser
  ├─ Member Sync Service
  └─ Philosophy Admin

        ↓

[データ基盤レイヤ]
  ├─ PostgreSQL
  │   ├─ competitions
  │   ├─ members
  │   ├─ philosophy
  │   ├─ evaluations
  │   ├─ proposal_sessions
  │   ├─ users
  │   ├─ review_decisions
  │   ├─ ai_decision_logs
  │   └─ audit_logs
  ├─ Object Storage
  │   └─ raw documents / generated files
  └─ Vector DB
      └─ chunks / embeddings / metadata

        ↓

[アプリケーションレイヤ]
  ├─ Evaluation Engine
  ├─ Team Suggestion Engine
  ├─ RAG Search Service
  ├─ Chat Orchestrator
  ├─ Proposal Generator
  └─ Notification / Export Service

        ↓

[UIレイヤ]
  ├─ Dashboard
  ├─ Competition Detail
  ├─ Chat Workspace
  ├─ Team Proposal View
  └─ Proposal Editor
```

## 3. 主要コンポーネント

### 3.1 Competition Intake API

#### 責務
- 既存スクレイピングツールまたは外部APIから正規化済み案件を受け取る
- 手動投入用JSONを受け取る
- 更新差分を検知する
- 元ソースを保存する
- タイトル、主催者、締切、目的、応募要件の必須項目を検証する
- 取り込み前後の差分を import history として保存する
- Discord通知は行わない

#### 入力
- upstream source name
- normalized competition JSON
- source URL
- source snapshot / attachment metadata

#### 出力
- competition records
- source files
- import logs
- validation errors
- import history

#### 対象外
- 対象サイトの巡回
- Discord通知
- 通知文面生成
- 上流スクレイピング設定の管理

### 3.2 Document Parser

#### 責務
- HTML / PDF / text を正規化する
- 必要フィールドを抽出する
- RAG用のテキストを生成する

#### 抽出対象
- タイトル
- 主催者
- 締切
- 予算
- 応募条件
- 評価観点
- 本文
- 添付資料URL

### 3.3 Member Sync Service

#### 責務
- 外部ドライブからファイルを取得する
- メンバー情報を正規化する
- 差分更新する
- 履歴を保存する
- dry-run で更新差分を事前確認する
- 一括無効化が閾値を超える場合は人間承認を要求する
- 外部ドライブ認証情報をアプリ設定から分離して保護する

#### 想定フィールド
- 名前
- 区分
- 所属
- 連絡先
- スキル
- 関心分野
- 稼働状況
- 実績
- 協働メモ
- 相性メモ
- 同意範囲
- 表示スコープ

### 3.4 Philosophy Service

#### 責務
- コミュニティ哲学を保存する
- 禁止事項を管理する
- 評価・提案ロジックで参照できるようにする
- ルール重要度に応じて warning / review_required / blocked を返す
- critical ルール違反は提案・提出フローを停止する
- 変更履歴とロールバック単位を保存する

### 3.5 RAG Search Service

#### 責務
- 文書をチャンク化する
- 埋め込みを生成する
- ベクトル検索を行う
- 引用付き回答を返す
- 認証済みユーザーの権限スコープで検索対象を制限する
- 検索クエリ、参照文書、引用箇所を監査ログに残す

#### インデクシング戦略
- 文書単位で保存
- ページ/見出し単位でチャンク化
- メタデータを付与

#### 推奨メタデータ
- source_type
- source_id
- source_url
- title
- updated_at
- access_scope
- tags
- page_no

### 3.6 Evaluation Engine

#### 責務
- 案件の応募適合度を算出する
- 評価理由を説明可能な形で出力する

#### スコア例
```text
total_score =
  0.30 * skill_match +
  0.20 * track_record_match +
  0.15 * capacity_fit +
  0.10 * deadline_feasibility +
  0.15 * philosophy_alignment +
  0.10 * strategic_fit
```

#### 出力
- total_score
- status
- explanation
- blockers
- recommended_next_action
- priority
- confidence
- review_required
- governance_flags

#### status
- applicable
- discuss
- not_recommended

### 3.7 Team Suggestion Engine

#### 責務
- 必要役割を推定する
- 候補メンバーを抽出する
- 稼働・相性・哲学整合を加味してチーム案を作る

#### 必要役割の例
- 企画責任者
- PM / ディレクター
- デザイン
- 広報 / PR
- リサーチ
- ファシリテーション
- 映像 / 撮影
- 実行オペレーション

#### 制約条件
- 稼働オーバーのメンバーは除外
- 哲学違反メンバーは除外
- 必須役割が埋まらない場合は警告
- 同一人物への過度な集中を回避
- 本人同意範囲と表示スコープを超えた情報は使わない
- チーム提案は声がけ・参加決定ではなく、人間レビュー前の候補抽出に限定する
- ユーザーによる手動調整と採用/不採用理由を履歴に残す

### 3.8 Chat Orchestrator

#### 責務
- 対話コンテキストを保持する
- RAG検索を呼び出す
- 改善案を生成する
- 会話セッションを保存する
- 根拠が弱い場合は断定せず、不足情報の質問を優先する
- 方向性を固定しないよう複数選択肢を提示する
- ユーザーが採用しなかった提案も履歴として保存する

#### セッションの流れ
1. 案件選択
2. 初期案入力
3. 不足情報の質問
4. 要件との整合チェック
5. 強み・弱み整理
6. 改善案提示
7. チーム案提示
8. 企画確定
9. 提案書ドラフト生成

### 3.9 Proposal Generator

#### 責務
- 企画内容を提案書テンプレートに整形する
- 体制・スケジュール・KPIを埋める
- 編集可能形式で出力する
- Markdown と DOCX を編集可能な正式出力形式として扱う
- 各章がどの入力・評価・RAG引用から生成されたか追跡する
- 外部共有前に個人情報スキャンと人間承認を必須にする

#### 提案書テンプレートの章立て
1. 表紙
2. 背景と課題認識
3. 提案の目的
4. 実施内容
5. 実施体制
6. スケジュール
7. KPI / 効果測定
8. リスク管理
9. 類似実績
10. 予算骨子

### 3.10 Dashboard UI

#### 主画面
- 新着案件一覧
- 優先度順案件
- 最近の提案セッション
- 同期エラー
- 要レビュー項目

#### 案件詳細画面
- 元ソース
- 要件要約
- 評価結果
- 候補チーム
- 対話開始ボタン

#### 提案ワークスペース
- チャット
- 参照文書
- 企画サマリ
- チーム案
- 提案書ドラフト

## 4. データモデル

### 4.1 competitions

```text
id: UUID
external_id: string | null
title: string
host: string
category: string
status: string
deadline_at: datetime
budget_min: int | null
budget_max: int | null
summary: text
purpose_text: text | null
requirements_text: text
source_url: string
source_hash: string
source_snapshot_path: string | null
created_at: datetime
updated_at: datetime
```

### 4.2 competition_documents

```text
id: UUID
competition_id: UUID
file_name: string
file_type: string
storage_path: string
source_url: string | null
content_hash: string
access_scope: string
page_count: int | null
parsed_text: text | null
metadata_json: jsonb
created_at: datetime
```

### 4.3 members

```text
id: UUID
external_key: string | null
name: string
member_type: string
organization: string | null
skills_json: jsonb
interests_json: jsonb
availability_json: jsonb
experience_text: text
consent_scope_json: jsonb
visibility_scope: string
is_active: boolean
created_at: datetime
updated_at: datetime
```

### 4.4 member_collaboration_notes

```text
id: UUID
member_id: UUID
partner_member_id: UUID | null
note_type: string
score: numeric | null
note_text: text
created_at: datetime
```

### 4.5 philosophy_rules

```text
id: UUID
name: string
description: text
rule_type: string
severity: string
is_active: boolean
created_at: datetime
updated_at: datetime
```

### 4.6 evaluations

```text
id: UUID
competition_id: UUID
score: numeric
status: string
score_breakdown_json: jsonb
summary: text
blockers_json: jsonb
citations_json: jsonb
confidence: numeric
priority: string
review_required: boolean
governance_flags_json: jsonb
created_by: string
created_at: datetime
```

### 4.7 team_suggestions

```text
id: UUID
competition_id: UUID
evaluation_id: UUID
version_no: int
suggestion_json: jsonb
summary: text
manual_adjustments_json: jsonb
review_status: string
created_at: datetime
```

### 4.8 proposal_sessions

```text
id: UUID
competition_id: UUID
title: string
current_stage: string
concept_text: text
direction_notes: text
status: string
created_by: string
created_at: datetime
updated_at: datetime
```

### 4.9 chat_messages

```text
id: UUID
session_id: UUID
role: string
message_text: text
citations_json: jsonb
created_at: datetime
```

### 4.10 proposal_documents

```text
id: UUID
session_id: UUID
version_no: int
format: string
storage_path: string
summary: text
section_sources_json: jsonb
input_snapshot_json: jsonb
pii_scan_json: jsonb
review_status: string
created_at: datetime
```

### 4.11 users

```text
id: UUID
email: string
display_name: string
role: string
is_active: boolean
created_at: datetime
updated_at: datetime
```

### 4.12 review_decisions

```text
id: UUID
entity_type: string
entity_id: UUID
decision_type: string
decision_status: string
reason_text: text
decided_by: UUID
created_at: datetime
```

### 4.13 ai_decision_logs

```text
id: UUID
request_id: string
entity_type: string
entity_id: UUID | null
model_name: string | null
model_version: string | null
prompt_version: string | null
input_refs_json: jsonb
output_refs_json: jsonb
decision_metadata_json: jsonb
created_at: datetime
```

### 4.14 audit_logs

```text
id: UUID
event_type: string
actor_id: string | null
entity_type: string
entity_id: string | null
request_id: string
result: string
status_code: int | null
payload_json: jsonb
created_at: datetime
```

## 5. RAG設計

### 5.1 対象文書
- 公募本文
- 公募添付PDF
- 過去提案書
- 実績資料
- 哲学資料
- 会議メモ
- 提案レビューコメント

### 5.2 チャンク設計
- 原則 500〜1000 tokens
- 見出し境界を優先
- PDFはページ情報を保持
- 要件書は章ごとに分割
- 過去提案書は章単位 + サマリ単位も作る

### 5.3 Retrieval方針
- ベクトル検索 + キーワード検索のハイブリッド
- 上位数件を再ランク
- 認証済みユーザーの権限スコープでフィルタ
- 引用箇所を必ず保持
- query, retrieved chunk, citation, access_scope を監査ログに残す
- 権限外文書、非公開メンバー情報、提出前の機密提案書は検索対象から除外する

### 5.4 回答方針
- 根拠不足なら断定しない
- 引用できる範囲で回答
- 不明点は追加質問する
- 案件評価と提案生成を分離する
- 検索結果がない場合は fallback_used を true にし、推測ではなく不足情報として返す

## 6. 評価エンジン設計

### 6.1 入力
- competition
- members
- philosophy_rules
- past proposal references

### 6.2 出力
- score
- status
- fit_summary
- blockers
- suggested_roles
- confidence
- priority
- review_required
- citations
- fallback_used
- governance_flags

### 6.3 評価観点詳細
- skill_match: 必要スキルの一致度
- track_record_match: 類似実績の近さ
- capacity_fit: 稼働可能性
- deadline_feasibility: 締切対応可能性
- philosophy_alignment: 哲学整合性
- strategic_fit: コミュニティ方針との一致

### 6.4 人間レビュー必須ポイント
- status が applicable の案件
- score が閾値付近の案件
- 哲学ルールに触れた案件
- 高予算または高難度案件
- confidence が低い案件
- fallback_used が true の案件

## 7. チーム提案設計

### 7.1 処理手順
1. 案件から必要役割を抽出
2. 各役割候補を抽出
3. 稼働制約を反映
4. 相性スコアを反映
5. 哲学制約を反映
6. チーム候補を上位3案作成
7. 提案理由を文章化

### 7.2 出力例
- Team A: 安定実行型
- Team B: 企画先行型
- Team C: 最小構成型

## 8. 対話ワークフロー設計

### ステージ
- discovery
- concept
- refine
- teaming
- draft
- review
- finalize

### 各ステージの目的
- discovery: 要件理解
- concept: 0→1案整理
- refine: 差別化・整合改善
- teaming: チーム確定
- draft: 提案書初稿化
- review: 人間レビュー
- finalize: 出力確定

## 9. 認証・認可設計

### ロール
- admin
- operator
- planner
- reviewer
- viewer

### 権限例
- admin: 全機能
- operator: 同期・設定変更
- planner: 評価・提案作成
- reviewer: 閲覧・レビュー
- viewer: 閲覧のみ

### アクセス制御
- ドキュメント単位スコープ
- メンバー情報の表示制限
- 提案書の版管理アクセス制御
- actor_id と access_scope は JWT / セッションからサーバー側で解決する
- クライアントから渡された actor_id / role / scope は監査用メタデータとしても信用しない
- admin / operator 以外は同期設定と外部ドライブ認証情報を変更できない
- planner は提案作成可能だが、外部提出・メンバー声がけ・応募確定はできない
- viewer は個人連絡先、相性メモ、非公開資料を閲覧できない

## 10. ログ・監視設計

### 保存するログ
- scrape.start / scrape.finish
- sync.start / sync.finish
- evaluation.created
- suggestion.created
- chat.generated
- proposal.generated
- export.downloaded
- auth.failed
- system.error

#### 必須ログ項目
- request_id
- actor_id
- actor_role
- event_type
- entity_type / entity_id
- input_refs
- output_refs
- access_scope
- model_name / model_version
- prompt_version
- result
- error_code

### 監視対象
- 同期失敗率
- 埋め込み失敗率
- RAG回答時間
- 提案書生成時間
- エラー率

## 11. エラーハンドリング

### パターン
- 収集失敗
- PDF解析失敗
- メンバー同期失敗
- 埋め込み失敗
- 権限不足
- LLM応答失敗
- 根拠不足
- 出力不整合

### 方針
- 再試行可能なものは再試行
- 致命的エラーはログ記録 + 通知
- ユーザーには理解しやすい文言で返す
- 部分成功を許容する
- レスポンスには内部パス、認証情報、スタックトレース、権限外文書名を含めない
- APIエラーは error_code と request_id を返し、詳細は監査ログに保存する
- 監査ログ保存に失敗した重要操作は安全側に倒して処理を中断する
- AI出力が不整合な場合は fallback response として「判断不能」「人間レビュー必須」を返す

## 12. 運用ガードレール

### 12.1 人間承認ゲート
- 応募判断
- メンバーへの声がけ
- チーム確定
- 提案書の外部共有
- 個人情報を含む可能性がある出力
- 哲学違反時の例外判断

### 12.2 AI誤判定対策
- confidence と review_required を全AI判断に持たせる
- critical philosophy rule は blocked とし、通常フローで上書きしない
- applicable / not_recommended の境界付近は discuss に倒す
- model_name、prompt_version、評価重み、参照文書を ai_decision_logs に保存する

### 12.3 プライバシー対策
- 外部提出物では氏名、連絡先、所属、自由記述内の個人特定情報をマスクする
- members.consent_scope_json と visibility_scope をメンバー検索・チーム提案・提案書生成で必ず参照する
- ローカルファイルパスをAPI入力に直接受けず、アップロード済みファイルIDまたは許可済みストレージキーを使う
- 保存期間、削除依頼、再インデックス時の削除反映を運用ルール化する

## 13. 技術スタック

### Backend
- Python
- FastAPI
- SQLAlchemy
- Alembic
- Celery / RQ
- PostgreSQL

### AI / Search
- OpenAI API
- Embeddings API
- pgvector or Chroma
- Optional reranker

### Frontend
- Next.js
- React
- TypeScript
- Tailwind CSS

### Storage
- Object Storage
- Local dev storage

### Infra
- Docker
- GitHub Actions
- Optional Kubernetes

## 14. 人間中心の意思決定ポイント

以下は必ず人間が判断する。

- 応募するかどうか
- 誰に声をかけるか
- 企画の方向性変更
- 提案書最終版
- 外部共有範囲
- 哲学違反時の例外判断

## 15. 未解決事項

- 外部ドライブの同期方式をどこまで自動化するか
- 相性スコアの初期データをどう作るか
- Proposalのテンプレートを1種類にするか複数にするか
- RAGの再インデックス頻度
- 通知手段の優先順位
- DOCX生成を python-docx / pandoc / 外部変換サービスのどれで実装するか
- PIIスキャンを辞書ルール、正規表現、LLM補助のどこまで広げるか
- AIガバナンス責任者、レビューSLA、例外承認フローを誰が持つか
