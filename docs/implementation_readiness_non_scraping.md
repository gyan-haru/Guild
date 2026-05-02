# 非スクレイピング機能 実装準備メモ

## 前提

- コンペ収集とDiscord通知は、既存の外部ツールが担当する。
- 本リポジトリは、外部ツールから渡されたコンペ情報を受け取り、評価・チーム提案・企画対話・提案書生成へつなぐ。
- 外部提出、応募判断、メンバー声がけ、チーム確定は人間レビューを必須にする。

## 今回の実装対象

- メンバー情報同期
- コミュニティ哲学管理
- 文書保存とRAG基盤
- 案件評価エンジン
- チーム提案エンジン
- 企画ブラッシュアップ対話
- 提案書生成
- 認証・認可・監査ログ
- 業務UI

## 対象外

- 対象サイトの巡回
- Discord通知
- Discord通知文面生成
- 上流スクレイピング設定の管理
- 外部サービスへの応募提出

## 上流コンペ import contract

既存ツールから本システムへ渡す最小項目:

```json
{
  "source_name": "existing_scraper",
  "competitions": [
    {
      "external_id": "optional-upstream-id",
      "title": "案件タイトル",
      "host": "主催者",
      "category": "任意カテゴリ",
      "status": "discovered",
      "deadline_at": "2026-05-31T23:59:00+09:00",
      "summary": "案件概要",
      "requirements_text": "応募要件・目的・評価観点",
      "source_url": "https://example.com/competition"
    }
  ]
}
```

不足しやすいが下流精度に効く項目:

- 予算
- 目的
- 添付資料URL
- 評価基準
- 応募資格
- 納品物
- 実施期間

## 実装前に固定する判断

- メンバーCSVの正式カラム
- `visibility_scope` と `consent_scope_json` の初期ルール
- 哲学ルールの `warning / review_required / blocked` 判定基準
- `applicable / discuss / not_recommended` の閾値
- 提案書の外部共有前レビュー手順
- 認証導入までの暫定 actor_id 扱い

## 推奨実装順

1. M11の最小認証・監査基盤を先に入れる。
2. M3のメンバー同期を `dry-run` 付きで固める。
3. M4の哲学ルールを `blocked` まで扱えるようにする。
4. M5のRAG検索で権限スコープと引用を固定する。
5. M6以降のAI判断は `confidence / review_required / citations` を必須出力にする。
6. M7/M8/M9は、人間レビュー前提のドラフト生成としてつなぐ。
7. M10のUIは最後に、レビュー待ち項目を中心に作る。

## 直近5ステップ

1. `users / review_decisions / ai_decision_logs` のmigrationを作る。
2. `audit_logs` に `request_id / result / status_code` を追加する。
3. member sync に `dry_run` と一括無効化閾値を追加する。
4. philosophy rule に `severity=blocked` の制御を追加する。
5. evaluation response に `review_required / governance_flags` を追加する。
