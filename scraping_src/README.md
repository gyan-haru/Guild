# 佐賀県 コンペ・プレスリリース収集 / コミュニティ分析ツール

このワークスペースは、佐賀県庁や県内市町のコンペ・プレスリリース・補助金情報を自動で収集し、Discord通知とコミュニティ向けの分析レポート作成まで行うツール群です。

主な役割は以下です。

- `saga_scraping/script.py`: 佐賀県庁のプロポーザル / 企画競争 / 入札情報を収集。固定カテゴリに加えて、佐賀県サイトの「組織(部署)から探す」から各部・課の一覧ページも自動で巡回します。
- `saga_scraping/saga_press.py`: 佐賀県庁のプレスリリースを収集
- `saga_scraping/script_press_*.py`: 各市町の新着情報 / プレスリリースを収集
- `saga_scraping/script_events.py`: 佐賀県内のイベント情報を公式イベントサイトとインターネット検索から収集
- `saga_scraping/script_site_*.py`: 佐賀県内の支援拠点・メディアサイトを個別に収集し、サイト別Discordチャネルへ通知
- `saga_scraping/script_subsidy.py`: 佐賀県関連の補助金・助成金情報を収集
- `saga_scraping/script_content_catalog.py`: 収集済みデータを横断し、`AI` `観光` `教育` などの検索トピックと通知区分に加え、コンペ系は `IT・DX` `広報・PR` などのジャンルも付けたカタログを生成
- `saga_scraping/saga_community_report.py`: 収集済みCSVを横断して「今の動き」「提案チャンス」「コミュニティで話す論点」を要約

## 1. スクリプトの実行方法（自動セットアップ付き）

本ツールは、初めて起動する際に **自動的** にPythonの「仮想環境」を構築し、PDF解析用パッケージ（`PyMuPDF`）やHTML解析用パッケージ（`beautifulsoup4`）をインストールします。そのため、事前の手動インストール作業は**不要**です。

ターミナルを開き、以下のコマンドを順番に実行するだけでスクレイピングが始まります。

```bash
# スクリプトがあるフォルダに移動します
cd /Users/harrn/Desktop/scraping/

# 必要なら .env.example を .env にコピーして Webhook を設定します

# 自動ツールを実行します
./run.sh
```

※ 2回目以降の実行時は、`requirements.txt` に変更がなければインストール処理をスキップします。

手動で `./run.sh` を実行した場合、リアクション済みコンペの再通知（日報・Discordスケジュール・Codex確認依頼）は送信されません。自動実行で再通知まで流す場合は、オートメーション側で次のように実行してください。

```bash
./run.sh --automation
```

## 2. ファイル構成

- `run.sh`
  全体の実行オーケストレーターです。ジョブ一覧を順番に呼び出します。
- `saga_scraping/`
  Pythonコード本体です。`python -m saga_scraping.script_events` のようにモジュールとして実行できます。
- `tests/`
  単体テストです。
- `config/runtime_env.sh`
  共有用の既定値を持つ設定ファイルです。ローカル設定を自動で読み込みます。
- `.env`
  ローカル専用の設定ファイルです。Webhook URL や API キーはここに置き、Git には含めません。
- `.env.local`
  ローカル上書き用の設定ファイルです。こちらも Git には含めません。
- `.env.example`
  ローカル設定を作るためのダミー値入りテンプレートです。
  `ENABLE_PROPOSAL_LLM_ENRICHMENT=1` にすると、OpenAI API は `saga_scraping/script.py` の佐賀県コンペ取得時だけ補完用途で使います。
- `config/runtime_env.local.sh.example`
  旧方式から `.env` へ移行するための案内ファイルです。
- `config/scrape_jobs.sh`
  `run.sh` から実行するスクリプト一覧をカテゴリごとに定義しています。
- `lib/run_helpers.sh`
  仮想環境準備・依存関係インストール・ジョブ実行の共通処理です。
- `scraping_data/`
  収集CSV、カタログ、コミュニティレポートなどの既定出力先です。
- `Dockerfile` / `docker-compose.yml`
  Windows / Docker Desktop で同じLinux実行環境を使うための設定です。

## 3. 生成される出力ファイル

実行が完了すると、主に `/Users/harrn/Desktop/scraping/scraping_data/` に以下のファイルが生成・更新されます。`crawled_urls.txt` や一部のBot状態ファイルはプロジェクト直下に保存されます。

- **`saga_proposals.csv`**
  抽出されたプロポーザルの表データです。ExcelやNumbersなどで開くことができます。
  - **含まれるデータ:** タイトル、URL、事業の趣旨、委託上限額、参加申込締切、企画提案書等提出締切、担当部署、担当者名、取得日時
  - ※ 2回目以降の実行では、過去に取得済みのURLはスキップされ、**新しい情報だけがこのファイルに追記**されます。

- **`saga_press.csv` / `sagacity_press.csv` / `press_*.csv`**
  県・市町のプレスリリースや新着情報を保存するCSVです。
  - 市町プレスは `search_topics` `action_type` を持ち、`質問回答` `差し替え・更新` `結果公表` などで通知先を分けられます。

- **`*_procurement.csv` / `*_iju_akiya.csv`**
  市町ごとの `調達/プロポーザル` と `移住/空き家` のテーマ別収集CSVです。
  - 現在は十市十町の全20自治体を対象にできます。

- **`saga_events.csv`**
  佐賀県内イベントの一覧です。`市町` `イベント名` `期間` `場所` `リンク` `情報元` `要約` `取得日時` を保存します。

- **`site_*.csv`**
  外部サイト別の収集結果です。`サイト名` `種別` `公開日` `タイトル` `リンク` `要約` `取得日時` を保存します。
  - 対象: `site_saga_smart.csv` `site_terakoya.csv` `site_ryofubase.csv` `site_startup_ecosystem.csv` `site_yorozu.csv` `site_sagajikan.csv` `site_saga_shimbun.csv`

- **`subsidy.csv`**
  J-Net21 から取得した佐賀県関連の補助金・助成金情報です。

- **`crawled_urls.txt`**
  直近の実行で発見・処理対象となったURLの一覧が記録されるログファイルです。

- **`community_report.md`**
  直近の動き、注目テーマ、提案チャンス、コミュニティで話すべき問いをまとめたレポートです。
  - `*_iju_akiya.csv` の内容も横断集計に含まれます。

- **`community_report.json`**
  上記レポートをJSON化したもので、後から可視化や別システム連携に使えます。

- **`content_catalog.csv` / `content_catalog.json`**
  全ソース横断の検索用カタログです。
  - `source_type` `region` `action_type` `primary_theme` `search_topics` を持ち、`AI` `観光` `教育` などの話題で引けます。

## 4. コミュニティ通知について

`run.sh` の最後で `saga_scraping.saga_community_report` が実行されます。  
`.env` の `COMMUNITY_WEBHOOK_URL` を設定しておくと、Discordに以下の要約を通知できます。

- 直近何日でどれだけ動きがあったか
- 注目テーマ / 動きの多い自治体
- いま提案しやすい案件
- コミュニティで議論すると良い論点

この集計には、県・市町・イベント・補助金に加えて `site_*.csv` の支援拠点 / メディア情報も含まれます。

PR TIMES 由来のノイズは、デフォルトでは分析レポートから除外しています。

`saga_scraping.script_events` は `.env` の `EVENT_WEBHOOK_URL` を設定しておくと、新規に見つかったイベントをDiscordへ通知できます。

外部サイト通知は、それぞれ別のWebhook環境変数を設定すると個別チャネルに流せます。

- `SAGA_SMART_WEBHOOK_URL`: 佐賀県スマート化センター
- `TERAKOYA_WEBHOOK_URL`: スマートTerakoya
- `RYOFUBASE_WEBHOOK_URL`: Ryo-fuBase
- `STARTUP_ECOSYSTEM_WEBHOOK_URL`: Startup Ecosystem SAGA
- `YOROZU_WEBHOOK_URL`: 佐賀県よろず支援
- `SAGAJIKAN_WEBHOOK_URL`: サガジカン
- `SAGA_SHIMBUN_WEBHOOK_URL`: 佐賀新聞

内容別の振り分けWebhookも任意で設定できます。設定したものが優先され、未設定なら従来の自治体別 / 既定Webhookへ流れます。

- `PRESS_PROPOSAL_WEBHOOK_URL`
- `PRESS_QUESTION_ANSWER_WEBHOOK_URL`
- `PRESS_REVISION_WEBHOOK_URL`
- `PRESS_RESULT_WEBHOOK_URL`
- `PROPOSAL_QUESTION_ANSWER_WEBHOOK_URL`
- `PROPOSAL_REVISION_WEBHOOK_URL`
- `PROPOSAL_RESULT_WEBHOOK_URL`

`run_test.sh` は簡易単体実行用で、たとえば `./run_test.sh script_press_imari.py` または `./run_test.sh saga_scraping.script_press_imari` のように対象を指定できます。

初回のローカル設定を作るときは、以下のようにテンプレートを複製して使えます。

```bash
cp /Users/harrn/Desktop/scraping/.env.example /Users/harrn/Desktop/scraping/.env
```

## 5. Discord Botで企画リアクションを集計する

Webhook通知とは別に、`saga_scraping.script_discord_reaction_bot` を起動すると、サーバー内の企画メッセージに付いたリアクションを毎日まとめて投稿できます。

想定フローは以下です。

- 企画をDiscordに投稿する
- メンバーが `👍` `❤️` `🔥` などで反応する
- Botが追跡対象メッセージを覚える
- 毎日指定時刻に、支持者数とリアクション数のサマリを別チャンネルへ投稿する

### 5-1. 事前準備

Discord Developer Portal でBotを作成し、以下を有効にしてください。

- `MESSAGE CONTENT INTENT`
- `SERVER MEMBERS INTENT`

Bot招待時は少なくとも以下の権限が必要です。

- `View Channels`
- `Send Messages`
- `Read Message History`
- `Use Application Commands`

`.env` には最低限以下を設定します。

```dotenv
DISCORD_BOT_TOKEN=xxxxxxxx
DISCORD_GUILD_ID=123456789012345678
DISCORD_DAILY_SUMMARY_CHANNEL_ID=123456789012345678
DISCORD_DAILY_SUMMARY_HOUR=9
DISCORD_DAILY_SUMMARY_MINUTE=0
DISCORD_DAILY_SUMMARY_TIMEZONE=Asia/Tokyo
DISCORD_REACTION_EMOJIS=👍,❤️,🔥,✅,👀
```

### 5-2. 起動方法

初回は `discord.py` を含む依存関係を入れます。

```bash
cd /Users/harrn/Desktop/scraping
./.venv/bin/pip install -r /Users/harrn/Desktop/scraping/requirements.txt
```

Botは常駐プロセスとして別ターミナルで起動してください。

```bash
cd /Users/harrn/Desktop/scraping
source /Users/harrn/Desktop/scraping/config/runtime_env.sh
./.venv/bin/python -m saga_scraping.script_discord_reaction_bot
```

### 5-3. 主なスラッシュコマンド

- `/track_idea`
  追跡したい企画メッセージを登録します。メッセージIDでもURLでも指定できます。
- `/idea_summary`
  追跡中の企画リアクションを、その場でプレビューします。
- `/post_daily_summary`
  毎日の投稿を待たずに、今すぐ日次サマリを流します。
- `/untrack_idea`
  追跡対象から外します。
- `/list_tracked_ideas`
  現在登録されている企画一覧を確認します。

`DISCORD_GUILD_ID` を設定しておくと、スラッシュコマンドの反映が速くなります。

Botのローカル状態はデフォルトで `/Users/harrn/Desktop/scraping/discord_reaction_bot_state.json` に保存されます。

### 5-4. 常駐なしで `run.sh` の日次実行だけで回す

常駐Botを動かさなくても、`run.sh` の最後に `saga_scraping.script_discord_reaction_digest` が実行されるようにしてあります。

この日次ジョブは次の流れで動きます。

- `DISCORD_REACTION_SOURCE_CHANNEL_IDS` に指定したチャンネルの過去投稿をBotトークンで読む
- `👍` などの対象リアクションが付いた投稿だけを見る
- 投稿本文のURLをCSVと照合し、まだ追える案件かを判定する
- 締切を過ぎていない案件を `DISCORD_DAILY_SUMMARY_CHANNEL_ID` に日報として送る
- 必要なら、リアクションしたメンバーを `@メンション` し、元投稿の引用付きでリマインドする
- リアクション済みコンペだけを `DISCORD_SCHEDULE_CHANNEL_ID` にスケジュール一覧として送る
- 日程詳細が取れない案件は `Codex確認依頼` として別途Discordへ送る

そのため、`saga_scraping.script_discord_reaction_bot` をPCで常時起動していなくても、日次リマインドだけなら運用できます。

追加で `.env` に以下を設定してください。

```dotenv
DISCORD_REACTION_SOURCE_CHANNEL_IDS=123456789012345678,234567890123456789
DISCORD_REACTION_LOOKBACK_DAYS=180
DISCORD_REACTION_MAX_MESSAGES_PER_CHANNEL=400
DISCORD_REACTION_REMINDER_MENTION_USERS=1
DISCORD_REACTION_REMINDER_MAX_USERS=20
DISCORD_REACTION_REMINDER_ROLE_IDS=123456789012345678
DISCORD_GOOGLE_CALENDAR_ROLE_IDS=234567890123456789
DISCORD_REACTION_QUOTE_LENGTH=280
DISCORD_REACTION_DIGEST_NOTIFY_MODE=automation
DISCORD_SCHEDULE_ENABLED=1
DISCORD_SCHEDULE_REPLACE_GOOGLE=0
DISCORD_SCHEDULE_CHANNEL_ID=1492534654832480286
DISCORD_SCHEDULE_ROLE_IDS=123456789012345678
DISCORD_SCHEDULE_LIMIT=10
DISCORD_CODEX_REVIEW_ENABLED=1
DISCORD_CODEX_REVIEW_CHANNEL_ID=1492534654832480286
DISCORD_CODEX_REVIEW_ROLE_IDS=123456789012345678
DISCORD_CODEX_REVIEW_MAX_ITEMS=8
GOOGLE_CALENDAR_ENABLED=1
GOOGLE_CALENDAR_SYNC_METHOD=apps_script
GOOGLE_CALENDAR_ID=your-shared-calendar-id@group.calendar.google.com
GOOGLE_CALENDAR_APPS_SCRIPT_URL=https://script.google.com/macros/s/.../exec
GOOGLE_CALENDAR_APPS_SCRIPT_SECRET=change-this-secret
GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE=service-account.json
GOOGLE_CALENDAR_TIMEZONE=Asia/Tokyo
GOOGLE_CALENDAR_MAX_MILESTONES_PER_KIND=3
```

`DISCORD_REACTION_SOURCE_CHANNEL_IDS` は、コンペ通知が流れる元チャンネルのIDです。複数ある場合はカンマ区切りで指定できます。

`DISCORD_REACTION_REMINDER_MENTION_USERS=1` にすると、リアクションしたメンバーへ `@メンション` を付けて通知します。
`DISCORD_REACTION_QUOTE_LENGTH` は、元投稿をどこまで引用するかの上限文字数です。
`DISCORD_REACTION_DIGEST_NOTIFY_MODE=automation` の場合、手動の `./run.sh` では再通知を送らず、`./run.sh --automation` または `SCRAPING_RUN_CONTEXT=automation ./run.sh` のときだけ送信します。手動でも送る必要がある場合だけ `always` に変更してください。
`DISCORD_REACTION_REMINDER_ROLE_IDS` を入れると、リマインドチャンネルではそのロール自体を `@ロール` で通知します。空ならリアクションしたメンバーを個別に `@メンション` します。
`DISCORD_SCHEDULE_ENABLED=1` にすると、リアクション済みコンペだけをDiscord内のスケジュール一覧として投稿します。
`DISCORD_SCHEDULE_CHANNEL_ID` は、スケジュール一覧の送信先チャンネルIDです。空なら `DISCORD_DAILY_SUMMARY_CHANNEL_ID` を使います。
`DISCORD_SCHEDULE_ROLE_IDS` は、スケジュール一覧で通知するロールIDです。空なら `DISCORD_REACTION_REMINDER_ROLE_IDS` を使います。
`DISCORD_SCHEDULE_REPLACE_GOOGLE=0` のときは、Discord内スケジュール投稿とGoogle Calendar同期を両方実行します。
`DISCORD_CODEX_REVIEW_ENABLED=1` にすると、日程詳細が取れない案件を `Codex確認依頼` としてDiscordへ送ります。
`DISCORD_CODEX_REVIEW_CHANNEL_ID` は、確認依頼の送信先チャンネルIDです。空ならスケジュールチャンネルを使います。
`DISCORD_CODEX_REVIEW_ROLE_IDS` は、確認依頼で通知するロールIDです。空ならスケジュール通知ロールを使います。
`GOOGLE_CALENDAR_SYNC_METHOD=apps_script` にすると、サービスアカウントJSONを使わず、Google Apps ScriptのWebhookで予定を作成・更新します。
`GOOGLE_CALENDAR_APPS_SCRIPT_URL` は、`google_calendar_apps_script_webhook.gs` をGoogle Apps Scriptへ貼り付けてWebアプリとしてデプロイしたURLです。
`GOOGLE_CALENDAR_APPS_SCRIPT_SECRET` は、Apps Scriptのスクリプトプロパティ `WEBHOOK_SECRET` と同じ値にします。
`GOOGLE_CALENDAR_MAX_MILESTONES_PER_KIND` は、`説明会` `資料提出締切` `プレゼンテーション/審査` などをカテゴリごとに何件まで予定化するかの上限です。既定値は `3` です。

Discord内スケジュールに載る予定は、取得できた範囲で `参加申込締切` `資料提出締切` `質問締切` `説明会` `プレゼンテーション/審査` です。説明会やプレゼンが複数ある場合も、カテゴリごとに複数件を投稿します。予定が締切だけ、または日程未取得の場合は `Codex確認依頼` に回します。

Google Apps Script側では、[google_calendar_apps_script_webhook.gs](/Users/harrn/Desktop/scraping/google_calendar_apps_script_webhook.gs) を貼り付け、スクリプトプロパティに `WEBHOOK_SECRET` と、必要なら `CALENDAR_ID` を設定します。`GOOGLE_CALENDAR_ID` を `.env` に設定する場合は、Apps Script側の `CALENDAR_ID` は省略できます。

Googleカレンダー同期を完全に止めたい場合だけ、`GOOGLE_CALENDAR_ENABLED=0` または `DISCORD_SCHEDULE_REPLACE_GOOGLE=1` を使います。

この日次ジョブは、過去にリアクションされた投稿でも、案件の締切が過ぎていなければ毎日リマインド対象に残します。

## 6. PR TIMES とイベント検索の既定動作

- 各市町スクリプトの `PR TIMES` は、デフォルトで取得します。
- 誤取得を減らすため、自治体名の厳密一致と本文確認を通った記事だけを採用します。
- `ENABLE_MUNICIPAL_PRTIMES=0` を設定すると PR TIMES を無効化できます。
- イベント収集は、公式イベントサイトとインターネット検索を標準で有効化しています。
- SNS検索はノイズが出やすいため、`ENABLE_EVENT_SNS_SEARCH=1` を設定したときだけ有効になります。
- `ENABLE_CONTENT_LLM_ENRICHMENT=1` を設定すると、`saga_scraping.script_content_catalog` が `saga_scraping.llm_enrichment` を使ってタグや要約を補強します。

## 7. スクリプトの動作概要

1. 佐賀県庁の入札・プロポーザル一覧ページにアクセスします。
2. 佐賀県庁の「組織(部署)から探す」から各部・課の一覧ページを発見し、固定カテゴリとあわせて巡回します。
3. 「プロポーザル」「企画競争」「コンペ」「企画提案」「入札」のいずれかのキーワードを含む記事を見つけ出します。
4. 各ページに添付されている **PDFファイル** や **ZIPファイル（中のPDF）** を一時的に自動ダウンロードします。
5. それらを解析し、「上限額」や「締切日（令和◯年◯月◯日）」といった情報を探し出してCSVに記録します。
6. すでに締切が過ぎている古い案件は自動的にスキップされます。
7. 各市町のプレスは、公式サイトに加えて PR TIMES も補完取得します。
8. イベント情報は、Walkerplus / あそぼーさが / 佐賀新聞とインターネット検索から収集します。
9. 外部サイトは、RSS / Atom / HTML / 公開API相当の構造を使い分けて収集し、サイト別CSVと個別Discordチャネルへ通知します。
10. 収集済みCSVを横断して、検索用コンテンツカタログとコミュニティ向け分析レポートを生成します。

## 8. DockerでWindowsから実行する

Windowsでは Docker Desktop を起動し、PowerShellでこのフォルダへ移動してから実行します。

```powershell
cd path\to\scraping
copy .env.example .env
docker compose build
docker compose run --rm scraper
```

`.env` には本番用のWebhook URLやAPIキーを入れてください。Dockerイメージには `.env` や秘密鍵ファイルを含めない設定にしてありますが、`docker compose` 実行時は作業フォルダを `/app` にマウントするため、コンテナ内の `config/runtime_env.sh` が `/app/.env` を読み込みます。

自動実行モードで日次リマインドまで送る場合は次を使います。

```powershell
docker compose --profile automation run --rm scraper-automation
```

Discord Botを常駐させる場合は次を使います。

```powershell
docker compose --profile bot up -d discord-bot
docker compose --profile bot logs -f discord-bot
```

停止する場合は次を実行します。

```powershell
docker compose --profile bot down
```

出力CSVは主にWindows側の `scraping_data` フォルダに残ります。`crawled_urls.txt` や一部の状態ファイルは従来どおりプロジェクト直下に作成されます。

単発で特定スクリプトだけ確認したい場合は、次のように `run_test.sh` をコンテナ内で呼び出せます。

```powershell
docker compose run --rm scraper bash run_test.sh script_press_imari.py
```
