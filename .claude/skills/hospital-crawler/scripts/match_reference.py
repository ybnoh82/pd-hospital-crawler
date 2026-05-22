#!/usr/bin/env python3
"""제품·장비 raw_name 을 reference 의 표준명으로 매칭하는 헬퍼.

사용법:
    python match_reference.py "써마지 FLX"
    python match_reference.py --batch raw_names.txt
    python match_reference.py --type equipment "Thermage"

매칭 결과:
    {"raw_name": "...", "type": "equipment|product|null",
     "matched_name_kr": "...|null", "matched_name_en": "...|null",
     "matched_via": "canonical|alias|null"}

스킬 본 워크플로는 에이전트가 reference 를 직접 읽고 매칭하는 것이
원칙. 이 스크립트는 검증·일괄 처리·매칭 실패 항목 추출에 사용.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def find_reference_dir(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()

    skill_data = Path(__file__).resolve().parent.parent / "data"
    if (skill_data / "products.json").exists() and (
        skill_data / "equipment.json"
    ).exists():
        return skill_data

    raise FileNotFoundError(
        f"data 디렉토리에 products.json/equipment.json 이 없습니다: {skill_data}. "
        "--reference-dir 인자로 다른 경로를 지정할 수 있습니다."
    )


def normalize(s: str) -> str:
    if not s:
        return ""
    s = s.strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def build_indexes(ref_dir: Path) -> dict:
    products = json.loads((ref_dir / "products.json").read_text(encoding="utf-8"))
    equipment = json.loads((ref_dir / "equipment.json").read_text(encoding="utf-8"))
    aliases_data = json.loads((ref_dir / "aliases.json").read_text(encoding="utf-8"))

    prod_by_kr = {}
    for p in products:
        kr = p.get("product_kr")
        if kr:
            prod_by_kr[normalize(kr)] = p

    equip_by_kr = {}
    for e in equipment:
        kr = e.get("name_kr")
        if kr:
            equip_by_kr[normalize(kr)] = e

    alias_to_canonical_equip = {}
    for entry in aliases_data.get("equipment", []) or []:
        canonical = entry.get("canonical_name")
        for a in entry.get("aliases", []) or []:
            alias_to_canonical_equip[normalize(a)] = canonical
        if canonical:
            alias_to_canonical_equip.setdefault(normalize(canonical), canonical)

    alias_to_canonical_prod = {}
    for entry in aliases_data.get("product", []) or []:
        canonical = entry.get("canonical_name")
        for a in entry.get("aliases", []) or []:
            alias_to_canonical_prod[normalize(a)] = canonical
        if canonical:
            alias_to_canonical_prod.setdefault(normalize(canonical), canonical)

    return {
        "prod_by_kr": prod_by_kr,
        "equip_by_kr": equip_by_kr,
        "alias_prod": alias_to_canonical_prod,
        "alias_equip": alias_to_canonical_equip,
    }


def match(raw_name: str, idx: dict, prefer_type: str | None = None) -> dict:
    norm = normalize(raw_name)
    result = {
        "raw_name": raw_name,
        "type": None,
        "matched_name_kr": None,
        "matched_name_en": None,
        "category": None,
        "matched_via": None,
    }

    def fill_product(p: dict, via: str) -> dict:
        return {
            "raw_name": raw_name,
            "type": "product",
            "matched_name_kr": p.get("product_kr"),
            "matched_name_en": p.get("product_en"),
            "category": p.get("category"),
            "matched_via": via,
        }

    def fill_equipment(e: dict, via: str) -> dict:
        return {
            "raw_name": raw_name,
            "type": "equipment",
            "matched_name_kr": e.get("name_kr"),
            "matched_name_en": e.get("name_en"),
            "category": e.get("category"),
            "matched_via": via,
        }

    if prefer_type in (None, "equipment"):
        e = idx["equip_by_kr"].get(norm)
        if e:
            return fill_equipment(e, "canonical")

    if prefer_type in (None, "product"):
        p = idx["prod_by_kr"].get(norm)
        if p:
            return fill_product(p, "canonical")

    if prefer_type in (None, "equipment"):
        canonical = idx["alias_equip"].get(norm)
        if canonical:
            e = idx["equip_by_kr"].get(normalize(canonical))
            if e:
                return fill_equipment(e, "alias")
            result["type"] = "equipment"
            result["matched_name_kr"] = canonical
            result["matched_via"] = "alias-no-base"
            return result

    if prefer_type in (None, "product"):
        canonical = idx["alias_prod"].get(norm)
        if canonical:
            p = idx["prod_by_kr"].get(normalize(canonical))
            if p:
                return fill_product(p, "alias")
            result["type"] = "product"
            result["matched_name_kr"] = canonical
            result["matched_via"] = "alias-no-base"
            return result

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_name", nargs="?", help="매칭할 raw_name")
    parser.add_argument("--batch", help="raw_name 한 줄씩 적힌 텍스트 파일")
    parser.add_argument(
        "--type", choices=["equipment", "product"], help="우선 매칭 타입"
    )
    parser.add_argument("--reference-dir", help="reference 디렉토리 경로")
    parser.add_argument(
        "--unmatched-only",
        action="store_true",
        help="매칭 실패 항목만 출력 (batch 모드)",
    )
    args = parser.parse_args()

    try:
        ref_dir = find_reference_dir(args.reference_dir)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    idx = build_indexes(ref_dir)

    if args.batch:
        names = [
            line.strip()
            for line in Path(args.batch).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        results = [match(name, idx, args.type) for name in names]
        if args.unmatched_only:
            results = [r for r in results if r["matched_name_kr"] is None]
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if not args.raw_name:
        parser.print_help()
        return 1

    result = match(args.raw_name, idx, args.type)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
