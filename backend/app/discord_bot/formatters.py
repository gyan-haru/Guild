from __future__ import annotations

from typing import Any


def _short(text: Any, max_chars: int = 160) -> str:
    value = str(text or "").strip()
    if len(value) <= max_chars:
        return value
    return value[: max_chars - 1].rstrip() + "…"


def format_opportunity_response(data: dict[str, Any]) -> str:
    created = data.get("created", 0)
    updated = data.get("updated", 0)
    unchanged = data.get("unchanged", 0)
    results = data.get("results", [])[:3]
    ids = "\n".join(
        f"- {item.get('opportunity_id') or item.get('competition_id')} ({item.get('action', 'saved')})"
        for item in results
    )
    suffix = f"\nproject作成に使うID:\n{ids}" if ids else ""
    return f"機会情報を登録しました。新規 {created} / 更新 {updated} / 変更なし {unchanged}{suffix}"


def format_project_response(data: dict[str, Any]) -> str:
    next_actions = "\n".join(f"- {item}" for item in data.get("next_actions", [])[:4])
    return (
        "プロジェクトを作成しました。\n"
        f"ID: {data.get('id')}\n"
        f"タイトル: {_short(data.get('title'))}\n"
        f"ステータス: {data.get('status')}\n"
        f"次のアクション:\n{next_actions or '- 未設定'}"
    )


def format_idea_response(data: dict[str, Any]) -> str:
    questions = "\n".join(f"- {item}" for item in data.get("next_questions", [])[:3])
    return f"企画カードを作成しました。\n芯: {_short(data.get('core_concept'))}\n要約: {_short(data.get('summary_text'))}\n次の問い:\n{questions}"


def format_team_response(data: dict[str, Any]) -> str:
    variants = data.get("variants", [])
    lines = [
        f"{index + 1}. {variant.get('title')} score={variant.get('team_score')}"
        for index, variant in enumerate(variants[:3])
    ]
    return "座組候補を生成しました。声がけ前に人間レビューが必要です。\n" + "\n".join(lines)


def format_meeting_response(data: dict[str, Any]) -> str:
    decisions = "\n".join(f"- {item}" for item in data.get("decisions", [])[:4])
    actions = "\n".join(f"- {item.get('title')}" for item in data.get("action_items", [])[:4])
    return f"会議メモを整理しました。\n決定事項:\n{decisions or '- 未抽出'}\n次アクション:\n{actions or '- 未抽出'}"


def format_schedule_response(data: dict[str, Any]) -> str:
    lines = [
        f"- {item.get('title')}: {item.get('start_date')} - {item.get('end_date')}"
        for item in data.get("schedule", [])[:8]
    ]
    return "逆算スケジュールを作成しました。\n" + "\n".join(lines)


def format_deck_response(data: dict[str, Any]) -> str:
    return f"デッキを生成しました。レビュー後に共有してください。\n{data.get('download_url')}"


def format_archive_response(data: dict[str, Any]) -> str:
    return f"プロジェクトをアーカイブしました。knowledge index: {data.get('knowledge_index_status')}"
