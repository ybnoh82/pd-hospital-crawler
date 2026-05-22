#!/usr/bin/env python3
"""hospital-crawler 의 출력 JSON 을 output_schema.json 으로 검증.

사용법:
    python validate_output.py <output.json> [--schema <schema.json>]
    cat output.json | python validate_output.py -

종료 코드:
    0 - 유효
    1 - 유효하지 않음 (또는 파일/스키마 로드 실패)

스키마 경로:
    1. --schema 인자가 있으면 그 경로
    2. 없으면 스킬 내부 data/output-schema/output_schema.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def find_schema(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()

    skill_data = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "output-schema"
        / "output_schema.json"
    )
    if skill_data.exists():
        return skill_data

    raise FileNotFoundError(
        f"output_schema.json 을 찾을 수 없음: {skill_data}. "
        "--schema 인자로 경로를 지정하세요."
    )


def load_input(path: str) -> dict:
    if path == "-":
        return json.load(sys.stdin)
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate(data: dict, schema: dict) -> list[str]:
    """jsonschema 가 있으면 사용, 없으면 가벼운 자체 검증."""
    try:
        import jsonschema  # type: ignore

        validator = jsonschema.Draft202012Validator(schema)
        return [
            f"{'/'.join(str(p) for p in err.absolute_path) or '<root>'}: {err.message}"
            for err in validator.iter_errors(data)
        ]
    except ImportError:
        return _fallback_validate(data, schema)


def _fallback_validate(data: dict, schema: dict) -> list[str]:
    """jsonschema 미설치 환경용 최소 검증.

    required 키 + 최상위 enum 정도만 확인. 정밀 검증이 필요하면
    `pip install jsonschema` 또는 `uv pip install jsonschema`.
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["<root>: object 가 아님"]

    for key in schema.get("required", []):
        if key not in data:
            errors.append(f"<root>: required '{key}' 누락")

    hospital = data.get("hospital", {})
    if not isinstance(hospital, dict):
        errors.append("hospital: object 가 아님")
    else:
        for key in ["identifier", "name", "address"]:
            if key not in hospital:
                errors.append(f"hospital: required '{key}' 누락")
        ident = hospital.get("identifier", {})
        if not isinstance(ident, dict) or not ident.get("hospital_id_external"):
            errors.append("hospital.identifier.hospital_id_external: 누락 또는 빈 값")

    channel_type_enum = {
        "naver_place",
        "homepage",
        "instagram",
        "blog_naver",
        "kakao_channel",
        "youtube",
        "gangnamunni",
        "babitalk",
        "yeoshin",
        "sungyesa",
        "other",
    }
    category_enum = {"own", "sns", "advertising"}
    vs_enum = {"verified", "unverified", "inferred"}

    for i, ch in enumerate(data.get("channels", []) or []):
        if not isinstance(ch, dict):
            errors.append(f"channels[{i}]: object 가 아님")
            continue
        ct = ch.get("channel_type")
        if ct not in channel_type_enum:
            errors.append(f"channels[{i}].channel_type: '{ct}' 는 enum 에 없음")
        cat = ch.get("category")
        if cat not in category_enum:
            errors.append(f"channels[{i}].category: '{cat}' 는 enum 에 없음")
        vs = ch.get("verification_status")
        if vs not in vs_enum:
            errors.append(f"channels[{i}].verification_status: '{vs}' 는 enum 에 없음")

    for key in ("products", "equipment"):
        for i, item in enumerate(data.get(key, []) or []):
            if not isinstance(item, dict):
                errors.append(f"{key}[{i}]: object 가 아님")
                continue
            if not item.get("raw_name"):
                errors.append(f"{key}[{i}].raw_name: 누락 또는 빈 값")
            vs = item.get("verification_status")
            if vs not in vs_enum:
                errors.append(f"{key}[{i}].verification_status: '{vs}' 는 enum 에 없음")

    for i, doc in enumerate(data.get("doctors", []) or []):
        if not isinstance(doc, dict):
            errors.append(f"doctors[{i}]: object 가 아님")
            continue
        if not doc.get("name"):
            errors.append(f"doctors[{i}].name: 누락")
        vs = doc.get("verification_status")
        if vs not in vs_enum:
            errors.append(f"doctors[{i}].verification_status: '{vs}' 는 enum 에 없음")

    for i, tr in enumerate(data.get("treatments", []) or []):
        if not isinstance(tr, dict):
            errors.append(f"treatments[{i}]: object 가 아님")
            continue
        if not tr.get("treatment_name"):
            errors.append(f"treatments[{i}].treatment_name: 누락")

    cm = data.get("crawl_meta", {})
    if isinstance(cm, dict):
        status = cm.get("status")
        if status not in {"success", "partial", "failed"}:
            errors.append(f"crawl_meta.status: '{status}' 는 enum 에 없음")
        if not isinstance(cm.get("sources_used"), list):
            errors.append("crawl_meta.sources_used: array 가 아님")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="검증할 JSON 파일 경로 또는 '-' (stdin)")
    parser.add_argument("--schema", help="output_schema.json 경로 (옵션)")
    parser.add_argument("--quiet", action="store_true", help="유효할 때 출력 없음")
    args = parser.parse_args()

    try:
        schema_path = find_schema(args.schema)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    try:
        data = load_input(args.input)
    except Exception as e:
        print(f"ERROR: 입력 파일 로드 실패: {e}", file=sys.stderr)
        return 1

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = validate(data, schema)

    if errors:
        print(f"FAIL: {len(errors)} 개 오류 (스키마: {schema_path})")
        for e in errors:
            print(f"  - {e}")
        return 1

    if not args.quiet:
        print(f"OK: 스키마 검증 통과 (스키마: {schema_path})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
