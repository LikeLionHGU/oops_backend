"""Read-only lifecycle inventory of historical JUnit results, not a test-pass gate.

No Gradle/provider execution, dataset writes, expiry renewal or approval changes.
Only paths/digests/statuses leave this tool; raw XML messages and source text do not.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET

PREFIX = "com.example.oops.analyzer."
LIFECYCLES = {"RESTORE_REPLAY", "ARCHIVE_ONLY"}
STATUSES = {"PASSED", "FAILED", "SKIPPED"}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def local(root, name):
    require(isinstance(name, str) and "\\" not in name, "INVALID_PATH")
    parts = PurePosixPath(name)
    require(not parts.is_absolute() and ".." not in parts.parts and parts.as_posix() == name, "INVALID_PATH")
    path = root
    for part in parts.parts:
        path = path / part
        require(not path.is_symlink(), "SYMLINK_REFUSED")
    require(path.resolve().is_relative_to(root.resolve()), "PATH_OUTSIDE_ROOT")
    return path


def digest(path, limit=64 * 1024 * 1024):
    require(path.is_file(), "MISSING_FILE")
    require(path.stat().st_size <= limit, "FILE_TOO_LARGE")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_registry(registry):
    require(registry.get("schemaVersion") == "historical-replay-lifecycle-1", "REGISTRY_VERSION")
    require(registry.get("policy") == dict.fromkeys(("runtimeMutation", "renewExpiry", "rewriteApprovals",
            "providerCalls", "deleteArtifacts", "classificationIsTestPass"), False), "UNSAFE_POLICY")
    artifacts = registry["artifacts"]
    require(set(registry["pinnedArtifacts"]) <= set(artifacts), "UNKNOWN_PIN")
    for sha in registry["pinnedArtifacts"].values():
        require(re.fullmatch(r"[0-9a-f]{64}", sha) is not None, "INVALID_PIN")
    tests, group_ids = {}, set()
    for group in registry["groups"]:
        require(group["id"] not in group_ids, "DUPLICATE_GROUP")
        group_ids.add(group["id"])
        require(group["lifecycle"] in LIFECYCLES, "INVALID_LIFECYCLE")
        require(group["observedStatus"] in STATUSES, "INVALID_STATUS")
        require(group.get("reason") and group.get("restoration") and group["tests"], "RESTORATION_REQUIRED")
        require(set(group["artifacts"]) <= set(artifacts), "UNKNOWN_ARTIFACT")
        require(group.get("messageContains") is None or isinstance(group["messageContains"], str), "INVALID_MESSAGE")
        for test in group["tests"]:
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*Test#[A-Za-z][A-Za-z0-9]*", test) is not None, "INVALID_TEST_ID")
            require(test not in tests, "DUPLICATE_TEST")
            tests[test] = group
    require(len(tests) == registry["expectedTests"], "REGISTRY_COUNT_MISMATCH")
    return tests


def read_results(results):
    rows, evidence = {}, []
    require(results.is_dir() and not results.is_symlink(), "RESULT_DIRECTORY_REQUIRED")
    files = sorted(results.glob("TEST-*.xml"))
    require(files, "NO_JUNIT_RESULTS")
    for file in files:
        require(not file.is_symlink(), "SYMLINK_REFUSED")
        sha = digest(file, 8 * 1024 * 1024)
        raw = file.read_bytes()
        require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(), "UNSAFE_XML")
        suite = ET.fromstring(raw)
        require(suite.tag == "testsuite", "JUNIT_SUITE_REQUIRED")
        cases = suite.findall("testcase")
        require(len(cases) == int(suite.get("tests", "-1")), "JUNIT_COUNT_MISMATCH")
        for attr, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
            require(sum(c.find(tag) is not None for c in cases) == int(suite.get(attr, "-1")), "JUNIT_COUNT_MISMATCH")
        evidence.append({"file": file.name, "sha256": sha, "timestamp": suite.get("timestamp")})
        for case in cases:
            cls, name = case.get("classname", ""), case.get("name", "")
            require(cls.startswith(PREFIX), "UNEXPECTED_TEST_CLASS")
            test_id = cls.removeprefix(PREFIX) + "#" + name.split("(")[0]
            require(test_id not in rows, "DUPLICATE_JUNIT_TEST")
            problems = [case.find(tag) for tag in ("failure", "error", "skipped") if case.find(tag) is not None]
            require(len(problems) <= 1, "AMBIGUOUS_JUNIT_STATUS")
            issue = problems[0] if problems else None
            status = "PASSED" if issue is None else "SKIPPED" if issue.tag == "skipped" else "FAILED"
            rows[test_id] = (status, "" if issue is None else issue.get("message", ""))
    return rows, evidence


def audit(repo, registry, results):
    expected = validate_registry(registry)
    observed, evidence = read_results(results)
    issues = []
    missing, extra = sorted(set(expected) - set(observed)), sorted(set(observed) - set(expected))
    if missing or extra:
        issues.append("TEST_INVENTORY_MISMATCH")
    assets = {}
    for key, name in registry["artifacts"].items():
        path = local(repo, "datasets/controversy/" + name)
        sha = digest(path) if path.is_file() else None
        pinned = registry["pinnedArtifacts"].get(key)
        state = "MISSING" if sha is None else "HASH_MISMATCH" if pinned and pinned != sha else "PRESENT"
        if state != "PRESENT":
            issues.append("ARTIFACT_" + state + ":" + key)
        assets[key] = {"path": "datasets/controversy/" + name, "sha256": sha, "pinnedSha256": pinned, "state": state}
    sources, records = {}, []
    for test_id, group in expected.items():
        cls, method = test_id.split("#")
        name = "oops-backend/src/test/java/com/example/oops/analyzer/" + cls + ".java"
        path = local(repo, name)
        source_sha = digest(path, 1024 * 1024) if path.is_file() else None
        source = path.read_text() if source_sha else ""
        require(re.search(r"\bvoid\s+" + re.escape(method) + r"\s*\(", source) is not None, "TEST_SOURCE_MISSING:" + test_id)
        sources[name] = source_sha
        status, message = observed.get(test_id, ("NOT_REPORTED", ""))
        marker = group.get("messageContains")
        matches = status == group["observedStatus"] and (marker is None or marker in message)
        if status != "NOT_REPORTED" and not matches:
            issues.append("OBSERVATION_CHANGED:" + test_id)
        records.append({"testId": test_id, "group": group["id"], "lifecycle": group["lifecycle"],
                        "status": status, "matchesRecordedObservation": matches})
    counts = Counter(status for status, _ in observed.values())
    return {"schemaVersion": "historical-replay-audit-1", "scope": "INVENTORY_NOT_RUNTIME_OR_MODEL_QUALITY",
            "inventoryComplete": not issues, "providerCalls": 0, "datasetWrites": 0,
            "historicalTestsAllPassed": not missing and not extra and all(s == "PASSED" for s, _ in observed.values()),
            "observedCounts": {key: counts[key] for key in sorted(STATUSES)},
            "lifecycleCounts": dict(Counter(row["lifecycle"] for row in records)),
            "missingTests": missing, "unexpectedTests": extra, "issues": issues, "tests": records,
            "testSourceSha256": sources, "artifacts": assets, "junitEvidence": evidence,
            "limits": ["Classification success is not test success", "XML is prior execution evidence, not a fresh run",
                       "Only the first blocking assertion is observed; later prerequisites may also fail",
                       "Code restoration and paid trials are not executed", "File presence is not approval for reuse"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default="tools/historical-replays.json")
    parser.add_argument("--results", default="oops-backend/build/test-results/historicalDatasetTest")
    parser.add_argument("--output", help="New JSON report under oops-backend/build/reports only")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    registry_path = local(repo, args.registry)
    report = audit(repo, json.loads(registry_path.read_bytes()), local(repo, args.results))
    report["registrySha256"] = digest(registry_path)
    if args.output:
        out = local(repo, args.output)
        require(out.is_relative_to(repo / "oops-backend/build/reports"), "OUTPUT_MUST_BE_BUILD_REPORT")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps({k: report[k] for k in ("inventoryComplete", "historicalTestsAllPassed", "observedCounts", "lifecycleCounts", "issues")}, ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["inventoryComplete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
