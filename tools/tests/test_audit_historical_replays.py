"""Small synthetic fixtures; no private sources, Java runs or model requests."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_historical_replays as audit


@pytest.fixture
def data(tmp_path):
    source = tmp_path / "oops-backend/src/test/java/com/example/oops/analyzer/ExampleTest.java"
    source.parent.mkdir(parents=True)
    source.write_text("class ExampleTest { void frozen() {} }")
    asset = tmp_path / "datasets/controversy/legacy/sample.json"
    asset.parent.mkdir(parents=True)
    asset.write_text('{"text":"private-synthetic-content"}')
    results = tmp_path / "results"
    results.mkdir()
    registry = {"schemaVersion": "historical-replay-lifecycle-1", "expectedTests": 1,
                "policy": dict.fromkeys(("runtimeMutation", "renewExpiry", "rewriteApprovals", "providerCalls", "deleteArtifacts", "classificationIsTestPass"), False),
                "artifacts": {"sample": "legacy/sample.json"}, "pinnedArtifacts": {"sample": audit.digest(asset)},
                "groups": [{"id": "fixture", "lifecycle": "RESTORE_REPLAY", "reason": "frozen test",
                            "observedStatus": "FAILED", "messageContains": "EXPIRED", "tests": ["ExampleTest#frozen"],
                            "artifacts": ["sample"], "restoration": "isolated restore only"}]}
    save_result(results)
    return tmp_path, registry, results, asset


def save_result(results, status="failure", method="frozen", message="EXPIRED private-message-secret"):
    suite = ET.Element("testsuite", tests="1", failures=str(int(status == "failure")),
                       errors="0", skipped=str(int(status == "skipped")))
    case = ET.SubElement(suite, "testcase", classname=audit.PREFIX + "ExampleTest", name=method + "()")
    if status:
        ET.SubElement(case, status, message=message)
    ET.ElementTree(suite).write(results / "TEST-example.xml")


def test_classification_is_not_test_pass_and_does_not_mutate_or_copy_private_text(data):
    root, registry, results, asset = data
    before = asset.read_bytes()
    report = audit.audit(root, registry, results)
    assert report["inventoryComplete"] is True
    assert report["historicalTestsAllPassed"] is False
    assert report["observedCounts"] == {"FAILED": 1, "PASSED": 0, "SKIPPED": 0}
    assert report["providerCalls"] == report["datasetWrites"] == 0
    assert asset.read_bytes() == before
    assert "private-synthetic-content" not in json.dumps(report)
    assert "private-message-secret" not in json.dumps(report)
    assert report["artifacts"]["sample"]["sha256"] == hashlib.sha256(before).hexdigest()


@pytest.mark.parametrize("status", [None, "skipped"])
def test_changed_status_requires_review_instead_of_silent_reclassification(data, status):
    root, registry, results, _ = data
    save_result(results, status=status)
    report = audit.audit(root, registry, results)
    assert not report["inventoryComplete"]
    assert "OBSERVATION_CHANGED:ExampleTest#frozen" in report["issues"]


def test_missing_and_unexpected_tests_are_not_dropped(data):
    root, registry, results, _ = data
    save_result(results, method="another")
    report = audit.audit(root, registry, results)
    assert report["missingTests"] == ["ExampleTest#frozen"]
    assert report["unexpectedTests"] == ["ExampleTest#another"]
    assert not report["inventoryComplete"]


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_missing_or_modified_pinned_artifact_is_not_restored_automatically(data, change):
    root, registry, results, asset = data
    if change == "missing":
        asset.unlink()
    else:
        asset.write_text("changed")
    report = audit.audit(root, registry, results)
    assert not report["inventoryComplete"]
    assert report["artifacts"]["sample"]["state"] == ("MISSING" if change == "missing" else "HASH_MISMATCH")


def test_duplicate_tests_and_unsafe_policy_are_rejected(data):
    _, registry, _, _ = data
    bad = copy.deepcopy(registry)
    bad["groups"][0]["tests"].append("ExampleTest#frozen")
    with pytest.raises(ValueError, match="DUPLICATE_TEST"):
        audit.validate_registry(bad)
    bad = copy.deepcopy(registry)
    bad["policy"]["renewExpiry"] = True
    with pytest.raises(ValueError, match="UNSAFE_POLICY"):
        audit.validate_registry(bad)


def test_missing_source_method_is_not_a_complete_inventory(data):
    root, registry, results, _ = data
    (root / "oops-backend/src/test/java/com/example/oops/analyzer/ExampleTest.java").write_text("class ExampleTest {}")
    with pytest.raises(ValueError, match="TEST_SOURCE_MISSING"):
        audit.audit(root, registry, results)


def test_duplicate_xml_and_inconsistent_counts_are_rejected(data):
    _, _, results, _ = data
    xml = (results / "TEST-example.xml").read_bytes()
    duplicate = results / "TEST-duplicate.xml"
    duplicate.write_bytes(xml)
    with pytest.raises(ValueError, match="DUPLICATE_JUNIT_TEST"):
        audit.read_results(results)
    duplicate.unlink()
    (results / "TEST-example.xml").write_bytes(xml.replace(b'failures="1"', b'failures="0"'))
    with pytest.raises(ValueError, match="JUNIT_COUNT_MISMATCH"):
        audit.read_results(results)


def test_entity_xml_and_symlink_or_traversal_are_rejected(data):
    root, _, results, asset = data
    (results / "TEST-example.xml").write_text('<!DOCTYPE x [<!ENTITY x "no">]><testsuite tests="0"/>')
    with pytest.raises(ValueError, match="UNSAFE_XML"):
        audit.read_results(results)
    with pytest.raises(ValueError, match="INVALID_PATH"):
        audit.local(root, "../escape")
    (root / "link").symlink_to(asset)
    with pytest.raises(ValueError, match="SYMLINK_REFUSED"):
        audit.local(root, "link")


def test_checked_in_registry_covers_seventeen_methods_and_keeps_both_lifecycles():
    repo = Path(__file__).resolve().parents[2]
    registry = json.loads((repo / "tools/historical-replays.json").read_bytes())
    tests = audit.validate_registry(registry)
    assert len(tests) == 17
    assert sum(g["lifecycle"] == "RESTORE_REPLAY" for g in tests.values()) == 7
    assert sum(g["lifecycle"] == "ARCHIVE_ONLY" for g in tests.values()) == 10
    for key in tests:
        cls, method = key.split("#")
        source = (repo / f"oops-backend/src/test/java/com/example/oops/analyzer/{cls}.java").read_text()
        assert "historical-dataset" in source
        assert "void " + method + "(" in source


def test_cli_writes_only_new_build_report_and_preserves_existing_files(data, monkeypatch):
    root, registry, _, asset = data
    (root / "tools").mkdir()
    (root / "tools/historical-replays.json").write_text(json.dumps(registry))
    monkeypatch.setattr(audit, "__file__", str(root / "tools/audit_historical_replays.py"))
    destination = "oops-backend/build/reports/report.json"
    monkeypatch.setattr(sys, "argv", ["audit", "--results", "results", "--output", destination])
    assert audit.main() == 0
    saved = (root / destination).read_bytes()
    with pytest.raises(FileExistsError):
        audit.main()
    assert (root / destination).read_bytes() == saved
    before = asset.read_bytes()
    monkeypatch.setattr(sys, "argv", ["audit", "--results", "results", "--output", "datasets/controversy/legacy/sample.json"])
    with pytest.raises(ValueError, match="OUTPUT_MUST_BE_BUILD_REPORT"):
        audit.main()
    assert asset.read_bytes() == before
