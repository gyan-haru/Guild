from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple


ALLOWED_CONTENT_TYPES = {
    "press_release",
    "event",
    "subsidy",
    "proposal",
    "support_program",
    "news",
    "other",
}

EXAMPLE_INPUT = {
    "site_name": "press_imari",
    "source_url": "https://example.invalid/news/123",
    "title": "高校生向け企業訪問ツアーの参加事業者を募集",
    "published_date": "2026-04-05",
    "clean_text": "伊万里市は県内就職促進のため、高校生向け企業訪問ツアーを企画運営する事業者を募集します。参加申込期限は令和8年4月20日です。",
}

EXTRACTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "keep",
        "site_name",
        "source_url",
        "content_type",
        "title",
        "short_summary_ja",
        "tags",
        "confidence",
        "evidence_sentences",
        "missing_fields",
        "needs_review",
    ],
    "properties": {
        "keep": {"type": "boolean"},
        "site_name": {"type": "string"},
        "source_url": {"type": "string"},
        "content_type": {
            "type": "string",
            "enum": sorted(ALLOWED_CONTENT_TYPES),
        },
        "municipality": {"type": ["string", "null"]},
        "published_date": {"type": ["string", "null"]},
        "title": {"type": "string"},
        "short_summary_ja": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "evidence_sentences": {"type": "array", "items": {"type": "string"}},
        "missing_fields": {"type": "array", "items": {"type": "string"}},
        "needs_review": {"type": "boolean"},
    },
}

REVIEW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["approve", "should_escalate", "issues", "suggested_patch"],
    "properties": {
        "approve": {"type": "boolean"},
        "should_escalate": {"type": "boolean"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["code", "severity", "message"],
                "properties": {
                    "code": {
                        "type": "string",
                        "enum": [
                            "missing_required_field",
                            "weak_evidence",
                            "wrong_type",
                            "summary_too_vague",
                            "low_confidence",
                            "possible_hallucination",
                            "date_suspect",
                        ],
                    },
                    "severity": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                    },
                    "field": {"type": ["string", "null"]},
                    "message": {"type": "string"},
                },
            },
        },
        "suggested_patch": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "content_type": {
                    "type": "string",
                    "enum": sorted(ALLOWED_CONTENT_TYPES),
                },
                "municipality": {"type": ["string", "null"]},
                "published_date": {"type": ["string", "null"]},
                "short_summary_ja": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "evidence_sentences": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "missing_fields": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "needs_review": {"type": "boolean"},
            },
        },
    },
}

PROPOSAL_ENRICHMENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "purpose_summary",
        "budget",
        "application_deadline",
        "submission_deadline",
        "department",
        "contact_person",
        "confidence",
        "needs_review",
        "evidence_sentences",
    ],
    "properties": {
        "purpose_summary": {"type": ["string", "null"]},
        "budget": {"type": ["string", "null"]},
        "application_deadline": {"type": ["string", "null"]},
        "submission_deadline": {"type": ["string", "null"]},
        "department": {"type": ["string", "null"]},
        "contact_person": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "needs_review": {"type": "boolean"},
        "evidence_sentences": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}

EXTRACTION_PROMPT = """\
あなたは自治体・地域情報スクレイピングの抽出器です。
目的は、スクレイピング済みテキストを CSV と Discord 用に安定した構造化データへ変換することです。

ルール:
- 原文にない事実を追加しない
- 情報不足なら推測せず null または missing_fields を使う
- short_summary_ja は80文字以内、日本語1文、誇張禁止
- evidence_sentences は入力文面から短い根拠文を1〜3個返す
- confidence は0〜1
- 不確実なら needs_review=true にする
- 明らかに地域情報として不適切・薄すぎる・一覧ページ要約しかない場合は keep=false
- content_type は press_release, event, subsidy, proposal, support_program, news, other のどれか
- JSON 以外のテキストを返さない

次の JSON Schema に従ってください:
"""

REVIEW_PROMPT = """\
あなたは抽出結果の監査役です。
入力は raw input と extracted JSON です。

確認項目:
- 原文にない内容が混ざっていないか
- content_type が妥当か
- short_summary_ja が短く具体的か
- municipality や published_date の欠落が妥当か
- confidence が過大でないか
- evidence_sentences が十分か

出力ルール:
- approve=true は、そのまま通してよい場合だけ
- suggested_patch には確信を持って直せる項目だけ入れる
- high severity か、安全に直せない場合は should_escalate=true
- JSON 以外のテキストを返さない

次の JSON Schema に従ってください:
"""

PROPOSAL_ENRICHMENT_PROMPT = """\
あなたは佐賀県のコンペ・プロポーザル案件ページから不足情報だけを補完する抽出器です。
既存の正規表現抽出結果が与えられます。既存値をむやみに上書きせず、本文やPDFテキストに明示されている不足情報だけを返してください。

ルール:
- 原文にない内容は追加しない
- 情報が確認できない項目は null
- purpose_summary は120文字以内、日本語1文、案件の趣旨だけを簡潔に述べる
- budget は原文に忠実な短い表記にする
- department と contact_person はラベルを外した値だけ返す
- 日付は原文に忠実に返す
- evidence_sentences は短い根拠文を1〜3個返す
- JSON 以外のテキストを返さない

次の JSON Schema に従ってください:
"""


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Trial LLM enrichment for scraped municipal/site articles."
    )
    parser.add_argument(
        "--input-file",
        help="Path to a JSON file containing site_name, source_url, title, published_date, clean_text.",
    )
    parser.add_argument(
        "--print-example",
        action="store_true",
        help="Print an example input JSON and exit.",
    )
    parser.add_argument(
        "--skip-review",
        action="store_true",
        help="Skip the second-pass review step.",
    )
    parser.add_argument(
        "--model",
        help="Override the fast model used for extraction.",
    )
    parser.add_argument(
        "--strong-model",
        help="Override the stronger fallback model.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        help="Override OPENAI_REVIEW_THRESHOLD.",
    )
    return parser.parse_args(argv)


def compact_text(text: str, limit: int = 1800) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


def missing_required_env(names: Sequence[str]) -> List[str]:
    return [name for name in names if not os.getenv(name)]


def build_client():
    from openai import OpenAI

    return OpenAI(api_key=os.environ["OPENAI_API_KEY"])


def load_input_payload(path: Optional[str]) -> Dict[str, Any]:
    if path:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    else:
        raw = sys.stdin.read().strip()
        if not raw:
            raise ValueError("No input provided. Pass --input-file or pipe JSON via stdin.")
        data = json.loads(raw)

    required_keys = ["site_name", "source_url", "title", "clean_text"]
    missing = [key for key in required_keys if not str(data.get(key, "")).strip()]
    if missing:
        raise ValueError("Input JSON is missing required keys: " + ", ".join(missing))

    payload = {
        "site_name": str(data["site_name"]).strip(),
        "source_url": str(data["source_url"]).strip(),
        "title": str(data["title"]).strip(),
        "published_date": str(data["published_date"]).strip()
        if data.get("published_date")
        else None,
        "clean_text": compact_text(str(data["clean_text"])),
    }

    if len(payload["clean_text"]) < 40:
        raise ValueError("clean_text is too short for reliable enrichment.")

    return payload


def strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        stripped = stripped[3:-3].strip()
        if stripped.startswith("json"):
            stripped = stripped[4:].strip()
    return stripped


def parse_model_json(text: str) -> Dict[str, Any]:
    stripped = strip_code_fences(text)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Model output did not contain a JSON object.")
    return json.loads(stripped[start : end + 1])


def validate_string_list(values: Any, field_name: str) -> List[str]:
    if values is None:
        return []
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise ValueError(field_name + " must be a list of strings.")
    return [item.strip() for item in values if item.strip()]


def normalize_extraction_result(candidate: Dict[str, Any], raw_payload: Dict[str, Any]) -> Dict[str, Any]:
    required = EXTRACTION_SCHEMA["required"]
    missing = [key for key in required if key not in candidate]
    if missing:
        raise ValueError("Extraction JSON is missing keys: " + ", ".join(missing))

    content_type = candidate.get("content_type")
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValueError("content_type is invalid.")

    keep = bool(candidate.get("keep"))
    short_summary = str(candidate.get("short_summary_ja", "")).strip()
    confidence = float(candidate.get("confidence"))
    evidence_sentences = validate_string_list(candidate.get("evidence_sentences"), "evidence_sentences")
    tags = validate_string_list(candidate.get("tags"), "tags")
    missing_fields = validate_string_list(candidate.get("missing_fields"), "missing_fields")
    municipality = candidate.get("municipality")
    published_date = candidate.get("published_date")

    normalized = {
        "keep": keep,
        "site_name": raw_payload["site_name"],
        "source_url": raw_payload["source_url"],
        "content_type": content_type,
        "municipality": municipality if municipality else None,
        "published_date": published_date if published_date else raw_payload.get("published_date"),
        "title": raw_payload["title"],
        "short_summary_ja": short_summary,
        "tags": tags,
        "confidence": confidence,
        "evidence_sentences": evidence_sentences,
        "missing_fields": missing_fields,
        "needs_review": bool(candidate.get("needs_review")),
    }

    if normalized["confidence"] < 0 or normalized["confidence"] > 1:
        raise ValueError("confidence must be between 0 and 1.")

    return normalized


def normalize_review_result(candidate: Dict[str, Any]) -> Dict[str, Any]:
    for key in REVIEW_SCHEMA["required"]:
        if key not in candidate:
            raise ValueError("Review JSON is missing keys: " + key)

    issues = candidate.get("issues")
    if not isinstance(issues, list):
        raise ValueError("issues must be a list.")

    suggested_patch = candidate.get("suggested_patch")
    if not isinstance(suggested_patch, dict):
        raise ValueError("suggested_patch must be an object.")

    if "content_type" in suggested_patch and suggested_patch["content_type"] not in ALLOWED_CONTENT_TYPES:
        raise ValueError("suggested_patch.content_type is invalid.")

    if "tags" in suggested_patch:
        suggested_patch["tags"] = validate_string_list(suggested_patch["tags"], "tags")
    if "evidence_sentences" in suggested_patch:
        suggested_patch["evidence_sentences"] = validate_string_list(
            suggested_patch["evidence_sentences"],
            "evidence_sentences",
        )
    if "missing_fields" in suggested_patch:
        suggested_patch["missing_fields"] = validate_string_list(
            suggested_patch["missing_fields"],
            "missing_fields",
        )

    return {
        "approve": bool(candidate.get("approve")),
        "should_escalate": bool(candidate.get("should_escalate")),
        "issues": issues,
        "suggested_patch": suggested_patch,
    }


def local_violations(item: Dict[str, Any], threshold: float) -> List[str]:
    violations: List[str] = []

    if item["keep"] and not item["short_summary_ja"]:
        violations.append("empty_summary")
    if item["keep"] and len(item["short_summary_ja"]) > 80:
        violations.append("summary_too_long")
    if item["keep"] and item["short_summary_ja"] == item["title"]:
        violations.append("summary_same_as_title")
    if item["keep"] and len(item["evidence_sentences"]) == 0:
        violations.append("evidence_missing")
    if item["keep"] and len(item["evidence_sentences"]) > 3:
        violations.append("too_many_evidence_sentences")
    if item["keep"] and item["confidence"] < threshold:
        violations.append("low_confidence")
    if item["keep"] and item["content_type"] == "other":
        violations.append("generic_type")
    if item["keep"] and item["site_name"].startswith("press_") and not item.get("municipality"):
        violations.append("municipality_missing")

    return violations


def normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def normalize_proposal_enrichment_result(candidate: Dict[str, Any]) -> Dict[str, Any]:
    for key in PROPOSAL_ENRICHMENT_SCHEMA["required"]:
        if key not in candidate:
            raise ValueError("Proposal enrichment JSON is missing keys: " + key)

    normalized = {
        "purpose_summary": normalize_optional_text(candidate.get("purpose_summary")),
        "budget": normalize_optional_text(candidate.get("budget")),
        "application_deadline": normalize_optional_text(candidate.get("application_deadline")),
        "submission_deadline": normalize_optional_text(candidate.get("submission_deadline")),
        "department": normalize_optional_text(candidate.get("department")),
        "contact_person": normalize_optional_text(candidate.get("contact_person")),
        "confidence": float(candidate.get("confidence")),
        "needs_review": bool(candidate.get("needs_review")),
        "evidence_sentences": validate_string_list(candidate.get("evidence_sentences"), "evidence_sentences"),
    }

    if normalized["confidence"] < 0 or normalized["confidence"] > 1:
        raise ValueError("confidence must be between 0 and 1.")

    return normalized


def call_model_json(client, model: str, prompt: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    response = client.responses.create(
        model=model,
        reasoning={"effort": "low"},
        input=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
    )
    return parse_model_json(response.output_text)


def extract_once(client, payload: Dict[str, Any], model: str) -> Dict[str, Any]:
    prompt = EXTRACTION_PROMPT + "\n" + json.dumps(EXTRACTION_SCHEMA, ensure_ascii=False)
    candidate = call_model_json(client, model, prompt, payload)
    return normalize_extraction_result(candidate, payload)


def review_once(client, raw_payload: Dict[str, Any], extracted: Dict[str, Any], model: str) -> Dict[str, Any]:
    prompt = REVIEW_PROMPT + "\n" + json.dumps(REVIEW_SCHEMA, ensure_ascii=False)
    candidate = call_model_json(
        client,
        model,
        prompt,
        {"raw": raw_payload, "extracted": extracted},
    )
    return normalize_review_result(candidate)


def enrich_saga_proposal(
    payload: Dict[str, Any],
    model: Optional[str] = None,
) -> Dict[str, Any]:
    proposal_payload = {
        "title": str(payload.get("title", "")).strip(),
        "url": str(payload.get("url", "")).strip(),
        "heuristics": payload.get("heuristics", {}),
        "missing_fields": payload.get("missing_fields", []),
        "html_text": compact_text(str(payload.get("html_text", "")), 2500),
        "combined_text": compact_text(str(payload.get("combined_text", "")), 7000),
    }
    chosen_model = model or os.getenv("OPENAI_MODEL_FAST", "gpt-5.4-mini")
    prompt = PROPOSAL_ENRICHMENT_PROMPT + "\n" + json.dumps(
        PROPOSAL_ENRICHMENT_SCHEMA,
        ensure_ascii=False,
    )
    client = build_client()
    candidate = call_model_json(client, chosen_model, prompt, proposal_payload)
    return normalize_proposal_enrichment_result(candidate)


def apply_patch(item: Dict[str, Any], patch: Dict[str, Any], raw_payload: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(item)
    for key, value in patch.items():
        merged[key] = value
    return normalize_extraction_result(merged, raw_payload)


def process_payload(
    payload: Dict[str, Any],
    skip_review: bool = False,
    fast_model: Optional[str] = None,
    strong_model: Optional[str] = None,
    threshold: Optional[float] = None,
) -> Dict[str, Any]:
    model_fast = fast_model or os.getenv("OPENAI_MODEL_FAST", "gpt-5.4-mini")
    model_strong = strong_model or os.getenv("OPENAI_MODEL_STRONG", "gpt-5.4")
    review_threshold = threshold
    if review_threshold is None:
        review_threshold = float(os.getenv("OPENAI_REVIEW_THRESHOLD", "0.78"))

    client = build_client()

    first = extract_once(client, payload, model_fast)
    violations = local_violations(first, review_threshold)
    if not violations or skip_review:
        stage = "accepted_fast" if not violations else "accepted_without_review"
        return {"stage": stage, "result": first, "violations": violations}

    review = review_once(client, payload, first, model_fast)
    patched = apply_patch(first, review["suggested_patch"], payload)
    patched_violations = local_violations(patched, review_threshold)

    if review["approve"] and not patched_violations and not review["should_escalate"]:
        return {
            "stage": "accepted_after_review",
            "result": patched,
            "review": review,
            "violations": patched_violations,
        }

    strong = extract_once(client, payload, model_strong)
    strong_violations = local_violations(strong, review_threshold)

    if not strong_violations:
        return {
            "stage": "accepted_after_escalation",
            "result": strong,
            "review": review,
            "violations": strong_violations,
        }

    return {
        "stage": "manual_review",
        "result": strong,
        "review": review,
        "violations": strong_violations,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    if args.print_example:
        print(json.dumps(EXAMPLE_INPUT, ensure_ascii=False, indent=2))
        return 0

    missing_env = missing_required_env(["OPENAI_API_KEY"])
    if missing_env:
        print(
            "Missing required environment variables: " + ", ".join(missing_env),
            file=sys.stderr,
        )
        print(
            "Copy .env.example to .env and set the required values before running saga_scraping.llm_enrichment.",
            file=sys.stderr,
        )
        return 2

    try:
        payload = load_input_payload(args.input_file)
        result = process_payload(
            payload,
            skip_review=args.skip_review,
            fast_model=args.model,
            strong_model=args.strong_model,
            threshold=args.threshold,
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
