import argparse
import hashlib
import json
import re
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assess(manifest, roots):
    expected_ids = [f"V{index}" for index in range(7)]
    require(manifest["denominator_ids"] == expected_ids, "changed report denominator")
    require([row["id"] for row in manifest["classes"]] == expected_ids, "missing or duplicate class")
    for path, expected in manifest["evidence_sha256"].items():
        require(digest(roots["core"] / path) == expected, f"changed evidence: {path}")
    for repository, files in manifest["sources"].items():
        for path, expected in files.items():
            require(digest(roots[repository] / path) == expected, f"changed source: {repository}/{path}")

    inventories = {}
    verified = {}
    for test in manifest["tests"]:
        require(test["id"] not in verified, f"duplicate test id: {test['id']}")
        path = roots[test["repository"]] / test["file"]
        require(digest(path) == test["source_sha256"], f"changed test source: {path}")
        symbol = test["case"].split("::")[-1]
        line = path.read_text().splitlines()[test["line"] - 1]
        require(re.search(r"\bfn\s+" + re.escape(symbol) + r"\s*\(", line), f"wrong test anchor: {symbol}")
        inventory_path = test["inventory"]
        if inventory_path not in inventories:
            inventory = json.loads((roots["core"] / inventory_path).read_text())
            if isinstance(inventory, dict):
                inventory = [
                    {"target": target["target"], **case}
                    for target in inventory["runtime"]["targets"]
                    for case in target.get("test_cases", [])
                ]
            inventories[inventory_path] = inventory
        matches = [
            case for case in inventories[inventory_path]
            if case["target"] == test["target"] and case["name"] == test["case"]
        ]
        require(len(matches) == 1, f"missing or ambiguous result: {test['case']}")
        require(matches[0]["status"] == "ok", f"test not passed: {test['case']}")
        verified[test["id"]] = test["case"]

    rows = []
    required_fields = [
        "negative_scenario", "detector_oracle", "positive_control",
        "independent_expectations", "boundary"
    ]
    for row in manifest["classes"]:
        require(row["test_ids"], f"no controls: {row['id']}")
        require(all(test_id in verified for test_id in row["test_ids"]), f"unknown control: {row['id']}")
        require(all(row.get(field) for field in required_fields), f"incomplete assessment: {row['id']}")
        covered = row["semantic_mapping_reviewed"] is True
        rows.append({"id": row["id"], "covered_by_controls": covered, "qualification": row["qualification"]})
    numerator = sum(row["covered_by_controls"] for row in rows)
    return {
        "evidence_valid": True,
        "metric": manifest["metric"],
        "numerator": numerator,
        "denominator": len(rows),
        "percent": 100 * numerator / len(rows),
        "unique_saved_test_cases_verified": len(verified),
        "source_fingerprints_verified": sum(len(files) for files in manifest["sources"].values()),
        "evidence_fingerprints_verified": len(manifest["evidence_sha256"]),
        "classes": rows,
        "semantic_review": "manual source review recorded in the manifest; this script checks its evidence and computes the declared metric",
        "new_rust_test_executions": 0,
        "not_claimed": manifest["not_claimed"]
    }


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="validate saved class-coverage evidence without running or changing the protocol")
    parser.add_argument("--core", type=Path, default=here.parents[1])
    parser.add_argument("--plonky3", type=Path)
    parser.add_argument("--manifest", type=Path, default=here / "class_coverage.json")
    args = parser.parse_args()
    roots = {
        "core": args.core.resolve(),
        "plonky3": (args.plonky3 or args.core.parent / "plonky3-fs-inspection").resolve()
    }
    try:
        manifest = json.loads(args.manifest.read_text())
        result = assess(manifest, roots)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        parser.exit(1, f"class coverage evidence is invalid: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
