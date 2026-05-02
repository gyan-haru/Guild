# Windows PC への移行手順

この手順は、いまのMacで動いている企画ギルドOSを、別のWindows PCへ移すための初心者向けガイドです。

## まず理解すること

Docker移行で大事なのは、次の3つを分けて考えることです。

| 種類 | 中身 | 移行で必要なもの |
| --- | --- | --- |
| プロジェクト一式 | `backend/`、`frontend/`、`scraping_src/`、`docker-compose.yml` など | フォルダごとコピー、またはGitで取得 |
| 設定ファイル | `.env` に入っているDiscord Token、Webhook、DB設定など | 安全な方法で別途コピー |
| DBデータ | Docker volume内のPostgreSQLデータ | `pg_dump` でバックアップして復元 |

Docker imageだけを別PCへ移しても、DBの中身は復元されません。DBデータはimageではなくvolumeに入っているため、必ずDBバックアップを取ります。

おすすめは「imageをコピーする」のではなく、Windows側で `docker compose build` してimageを作り直し、DBだけバックアップから復元する方法です。

## 全体の流れ

1. MacでDBバックアップを作る
2. プロジェクトフォルダ一式をWindowsへ移す
3. `.env` をWindowsへ移す
4. WindowsでDocker Desktopを起動する
5. WindowsでDocker imageを作り直して起動する
6. DBバックアップを復元する
7. 動作確認する

## 1. Mac側でDBを書き出す

Macで、このプロジェクトフォルダに移動します。

```bash
cd /Users/harrn/コンペ
```

Dockerが動いているか確認します。

```bash
docker compose ps
```

DBバックアップを作ります。

```bash
docker compose exec -T postgres pg_dump -U agent -d agent_system -Fc > guild_os_backup.dump
```

`guild_os_backup.dump` ができていればOKです。

```bash
ls -lh guild_os_backup.dump
```

## 2. Windowsへ移すもの

Windows PCへ、次の3つを移します。

```text
1. /Users/harrn/コンペ フォルダ一式
2. /Users/harrn/コンペ/.env
3. /Users/harrn/コンペ/guild_os_backup.dump
```

移し方は、USB、クラウドストレージ、GitHub、zipなどで大丈夫です。

ただし `.env` には秘密情報が入るため、公開リポジトリや共有リンクには置かないでください。

## 3. Windows側の準備

Windows PCに以下を入れます。

- Docker Desktop
- Git for Windows
- WSL2

Docker Desktopを起動して、左下や画面上でDockerがRunningになっていることを確認します。

## 4. Windowsにプロジェクトを置く

例として、以下に置くとします。

```text
C:\Users\<あなたの名前>\Documents\compe-guild-os
```

PowerShellを開いて移動します。

```powershell
cd C:\Users\<あなたの名前>\Documents\compe-guild-os
```

中に以下が見えればOKです。

```powershell
dir
```

最低限、次があるはずです。

```text
docker-compose.yml
backend
frontend
scraping_src
scripts
.env
guild_os_backup.dump
```

## 5. WindowsでDockerを起動する

まずDocker imageを作って起動します。

```powershell
docker compose up -d --build postgres backend frontend
```

起動確認します。

```powershell
docker compose ps
```

`postgres` が healthy、`backend` が healthy になっていればOKです。

## 6. DBを復元する

バックアップファイルをPostgreSQLコンテナへコピーします。

```powershell
docker compose cp .\guild_os_backup.dump postgres:/tmp/guild_os_backup.dump
```

DBを復元します。

```powershell
docker compose exec -T postgres pg_restore -U agent -d agent_system --clean --if-exists /tmp/guild_os_backup.dump
```

件数を確認します。

```powershell
docker compose exec -T postgres psql -U agent -d agent_system -c "select count(*) from competitions;"
```

Mac側と同じような件数が出れば成功です。

## 7. 動作確認

Backendのhealth checkを確認します。

```powershell
curl http://localhost:8000/api/v1/healthz
```

Frontendをブラウザで開きます。

```text
http://localhost:3000
```

APIで機会情報を確認します。

```powershell
curl http://localhost:8000/api/v1/opportunities?limit=3
```

## 8. Discord Botを起動する場合

`.env` に `DISCORD_BOT_TOKEN` と `DISCORD_GUILD_ID` が入っていることを確認します。

```powershell
docker compose --profile discord up -d --build bot
```

ログを確認します。

```powershell
docker compose logs -f bot
```

## 9. Scraperを起動する場合

まずは実スクレイピングを走らせず、CSV取り込みだけ確認します。

```powershell
$env:RUN_SCRAPING="0"
.\scripts\guild_os_docker_scrape_import.sh --dry-run --limit 3
```

Windows PowerShellで `.sh` が動かない場合は、Git BashまたはWSLのターミナルで実行してください。

実スクレイピングまで動かす場合は、Webhook設定を確認してから実行します。

```bash
SCRAPING_RUNNER=copied scripts/guild_os_docker_scrape_import.sh
```

## 10. よくあるトラブル

### `docker` コマンドが見つからない

Docker Desktopが起動していないか、インストールされていません。

### `backend` が healthy にならない

まずログを見ます。

```powershell
docker compose logs backend
```

DB接続エラーなら `.env` の `POSTGRES_DB`、`POSTGRES_USER`、`POSTGRES_PASSWORD` を確認します。

### DB復元でエラーが出る

PostgreSQLが起動しているか確認します。

```powershell
docker compose ps
```

それでもだめな場合は、DB volumeを初期化してからやり直します。

注意: これはWindows側のDBデータを消します。

```powershell
docker compose down -v
docker compose up -d --build postgres backend frontend
docker compose cp .\guild_os_backup.dump postgres:/tmp/guild_os_backup.dump
docker compose exec -T postgres pg_restore -U agent -d agent_system --clean --if-exists /tmp/guild_os_backup.dump
```

### 日本語パスでうまく動かない

Windowsでは、まず英数字のパスに置くのがおすすめです。

```text
C:\work\compe-guild-os
```

## 11. 移行チェックリスト

- [ ] WindowsにDocker Desktopを入れた
- [ ] プロジェクトフォルダ一式を移した
- [ ] `.env` を移した
- [ ] `guild_os_backup.dump` を移した
- [ ] `docker compose up -d --build postgres backend frontend` が通った
- [ ] `pg_restore` が通った
- [ ] `http://localhost:8000/api/v1/healthz` が見える
- [ ] `http://localhost:3000` が見える
- [ ] 必要ならDiscord Botを起動した

