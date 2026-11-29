"""Synthetic isolated datasets; no provider calls or real dataset writes."""
import copy
import json
import os
import sys
import subprocess
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import casebook_intake as tool
from dataset_write_lock import LOCK_NAME, dataset_write_lock
from casebook_provenance import validate_approval_document
import build_incident_dataset as builder
from test_incident_publish import setup


@pytest.mark.parametrize("contract", ["VerificationContract", "ProposalContract", "CandidateReviewRequestFactory"])
def test_production_contracts_are_bound_in_intake_and_evaluation_plans(contract):
    import incident_intake
    repo = Path(__file__).resolve().parents[2]
    name = f"oops-backend/src/main/java/com/example/oops/analyzer/{contract}.java"
    expected = tool.digest((repo / name).read_bytes())
    assert tool.implementation_hashes()[name] == expected
    assert incident_intake.implementation_hashes()[name] == expected
    registry = json.loads((repo / "tools/evaluation-suites.json").read_bytes())
    assert name in registry["baselineSources"]


def save(root, name, value):
    path = root / name; path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(tool.encoded(value))
    return {"path": name, "sha256": tool.digest(path.read_bytes())}


def snapshot(root):
    """Dataset content only; the writer lock file is process coordination, not data."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and p.name != LOCK_NAME}


def bind_approval_to_selection(root, value, segment_ids):
    original = root / value['approval']['path']
    document = json.loads(original.read_bytes())
    for review in document['reviews']:
        review['sourceSha256'] = value['source']['sha256']
        review['videoId'] = value['source']['videoId']
        review['segmentIds'] = list(segment_ids)
    raw = tool.encoded(document)
    relative = 'research/approval-' + Path(value['source']['path']).stem + '.json'
    approval_path = root / relative
    approval_path.write_bytes(raw)
    value['approval'].update(path=relative, sha256=tool.digest(raw))


def bind_source_use(root, value):
    source_id = "synthetic-video-source"
    stem = Path(value['source']['path']).stem
    artifact = {"path": value['source']['path'], "sha256": value['source']['sha256']}
    uses = ["MODEL_INPUT", "RETRIEVAL_INDEXING", "RUNTIME_RETRIEVAL"]
    evidence = save(root, f'research/rights-review-{stem}.json', {"schemaVersion": "source-use-review-2",
        "sourceId": source_id, "decision": "ALLOW", "intendedUses": uses, "artifact": artifact,
        "basis": "OWNED_OR_CREATED", "reviewedBy": "synthetic test reviewer", "reviewedOn": "2026-10-27"})
    metadata = save(root, f'research/source-provenance-{stem}.json', {"schemaVersion": "source-provenance-metadata-2",
        "sourceId": source_id, "rightsReviewStatus": "CLEARED_FOR_DECLARED_USES",
        "sourceExcerptsQuarantined": False, "authorizedUses": uses, "blockedUses": [],
        "artifact": artifact,
        "permissionEvidence": evidence})
    value['sourceProvenance'] = {**metadata, "sourceId": source_id, "intendedUse": "RUNTIME_RETRIEVAL"}


@pytest.fixture
def dataset(tmp_path):
    setup(tmp_path)
    origin = save(tmp_path, 'research/source.json', {"transcript": [
        {"text": "합성 평가 표현", "startMs": 0, "endMs": 1000},
        {"text": "합성 후속 상황", "startMs": 1000, "endMs": 2000}]})
    review = save(tmp_path, 'research/reviews.json', {"trainingUseAuthorized": False, "reviews": [
        {"eventId": "e1", "anchorId": "stt-index-0", "decision": "PASS", "scope": "합성 제공 문맥", "userReply": "PASS",
         "sourceSha256": origin["sha256"], "videoId": 1, "segmentIds": ["stt-index-0", "stt-index-1"]}]})
    source = {"schemaVersion": "context-transcript-source-1", "familyId": "development-seed",
        "sourceKind": "USER_SUPPLIED_SCRIPT_NOT_AUDIO_VERIFIED", "sourceGroupId": "synthetic-video",
        "origin": {**origin, "videoId": 1}, "audioVerified": False,
        "developmentReview": {"decision": "PASS", "basis": "USER_APPROVED_DEVELOPMENT_BOUNDARY", "scope": "합성 제공 문맥",
                              "approvalRecord": {**review, "eventIds": ["e1"]}},
        "segments": [{"id": "stt-index-0", "text": "합성 평가 표현", "startMs": 0, "endMs": 1000},
                     {"id": "stt-index-1", "text": "합성 후속 상황", "startMs": 1000, "endMs": 2000}]}
    ref = save(tmp_path, 'context-sources/seed.json', source)
    rights_source_id = "synthetic-video-source"
    artifact = {"path": origin["path"], "sha256": origin["sha256"]}
    uses = ["MODEL_INPUT", "RETRIEVAL_INDEXING", "RUNTIME_RETRIEVAL"]
    evidence = save(tmp_path, 'research/rights-review.json', {"schemaVersion": "source-use-review-2",
        "sourceId": rights_source_id, "decision": "ALLOW", "intendedUses": uses, "artifact": artifact,
        "basis": "OWNED_OR_CREATED", "reviewedBy": "synthetic test reviewer", "reviewedOn": "2026-10-27"})
    rights = save(tmp_path, 'research/source-provenance.json', {"schemaVersion": "source-provenance-metadata-2",
        "sourceId": rights_source_id, "rightsReviewStatus": "CLEARED_FOR_DECLARED_USES",
        "sourceExcerptsQuarantined": False, "authorizedUses": uses, "blockedUses": [],
        "artifact": artifact,
        "permissionEvidence": evidence})
    unit = {"schemaVersion": "context-reference-unit-3", "id": "dev#seed", "familyId": "development-seed",
        "status": "DRAFT", "humanVerified": False, "trainingUseAuthorized": False,
        "referencePurpose": "DEVELOPMENT_BOUNDARY_NOT_PUBLIC_CONTROVERSY", "developmentDecision": "PASS",
        "mechanismIds": ["mechanism"], "routingKeys": ["reaction-target-boundary"],
        "source": {"kind": "STORED_TRANSCRIPT_SNAPSHOT", **ref}, "utteranceIds": ["stt-index-0", "stt-index-1"],
        "roles": {"situationIds": ["stt-index-1"], "evaluationIds": ["stt-index-0"]},
        "retrievalText": "합성 평가 표현 후속 상황", "interpretation": "합성 정상 해석", "boundary": "합성 적용 경계", "normalContrasts": []}
    unit["sourceProvenance"] = {**rights, "sourceId": rights_source_id, "intendedUse": "RUNTIME_RETRIEVAL"}
    save(tmp_path, 'context-units/seed.json', unit)
    save(tmp_path, 'context-relations/seed.json', {"schemaVersion": "context-relation-profile-1", "unitId": unit['id'],
        "status": "DRAFT", "humanVerified": False, "trainingUseAuthorized": False,
        "sourceSha256": ref['sha256'], "utteranceIds": unit['utteranceIds'], "situation": "합성 상황",
        "target": "합성 대상", "evaluation": unit['interpretation'], "linkage": "합성 연결"})
    save(tmp_path, 'definitions/context-routing.json', {"schemaVersion": "context-routing-keys-1", "keys": [
        {"id": "reaction-target-boundary", "description": "합성 반응 경계"}]})
    save(tmp_path, 'definitions/runtime-selection.json', {"schemaVersion": "incident-runtime-selection-1", "targetSchema": "review-guidelines-7"})
    builder.publish(tmp_path)
    return tmp_path


def spec(root, action='ADD'):
    value = {"schemaVersion": "casebook-intake-1", "action": action, "slug": "new-boundary",
        "id": "dev#new", "familyId": "development-new", "sourceGroupId": "synthetic-video", "decision": "PASS",
        "source": {"path": "research/source.json", "sha256": tool.digest((root / 'research/source.json').read_bytes()),
                   "format": "RESULT_TRANSCRIPT", "kind": "USER_SUPPLIED_SCRIPT_NOT_AUDIO_VERIFIED", "videoId": 1},
        "approval": {"path": "research/reviews.json", "sha256": tool.digest((root / 'research/reviews.json').read_bytes()), "eventIds": ["e1"]},
        "sourceProvenance": {**json.loads((root / 'context-units/seed.json').read_bytes())["sourceProvenance"]},
        "segments": [{"index": 0, "id": "stt-index-0", "role": "EVALUATION"},
                     {"index": 1, "id": "stt-index-1", "role": "SITUATION"}],
        "mechanismIds": ["mechanism"], "routingKeys": ["reaction-target-boundary"],
        "retrievalText": "합성 평가 표현 후속 상황", "interpretation": "합성 보강 해석", "boundary": "합성 적용 경계",
        "relation": {"situation": "합성 상황", "target": "합성 대상", "linkage": "합성 연결"},
        "relatedUnitIds": ["dev#seed"]}
    if action == 'UPDATE':
        value.update(slug='seed', id='dev#seed', familyId='development-seed', relatedUnitIds=[],
                     expectedUnitSha256=tool.digest((root / 'context-units/seed.json').read_bytes()))
    existing_link = json.loads((root / 'context-units/seed.json').read_bytes()).get('sourceProvenance')
    existing_meta = json.loads((root / existing_link['path']).read_bytes()) if existing_link else {}
    existing_artifact = existing_meta.get('artifact', {})
    if value['source']['path'] != existing_artifact.get('path') or value['source']['sha256'] != existing_artifact.get('sha256'):
        bind_source_use(root, value)
    else:
        value['sourceProvenance'] = existing_link
    return value


def fake_audit(plan):
    return {"schemaVersion": "casebook-impact-report-6", "planSha256": plan['sha'], "candidateRuntimeSha256": plan['summary']['candidateRuntimeSha256'],
            "baselineRuntimeSha256": plan['payload']['baseline']['runtime'],
            "evaluationFingerprint": "1" * 64, "intakeRetrieved": True,
            "providerCalls": 0, "modelAccuracyMeasured": False, "judgmentPolicyExecuted": False,
            "retrievalOnlyImpact": True, "semanticQualityConclusion": "NOT_MEASURED",
            "mechanismSelectionImpact": {}, "intakeRelatedMechanismImpact": {}, "sourceGroupSummary": {},
            "casesWithoutSourceGroup": 1,
            "evaluationGroupSummary": {}, "intakeMechanismIds": ["mechanism"],
            "cases": [{"caseId": "fixture", "changed": False}], "testFixtureNotJavaExecution": True}


def test_one_approved_review_can_cover_a_group_of_selected_event_ids():
    document = {"reviews": [{"eventIds": ["e1", "e2"], "anchorIds": ["s1", "s2"],
                             "decision": "PASS", "scope": "묶음 문맥", "userReply": "두 항목 모두 PASS",
                             "sourceSha256": "a" * 64, "videoId": 7, "segmentIds": ["s1", "s2"]}]}
    link = {"path": "approved.json", "sha256": "a" * 64, "eventIds": ["e1", "e2"]}
    validate_approval_document(link, document, "PASS", ["s1", "s2"], "a" * 64, 7)
    document["reviews"].append({"eventId": "e2", "anchorId": "s2", "decision": "PASS",
                                "scope": "중복", "userReply": "PASS"})
    with pytest.raises(ValueError, match="UNIQUE_APPROVAL_REQUIRED"):
        validate_approval_document(link, document, "PASS", ["s1", "s2"], "a" * 64, 7)


@pytest.mark.parametrize("field,value", [("sourceSha256", "b" * 64), ("videoId", 8), ("segmentIds", ["s1"])])
def test_approval_cannot_be_reused_for_another_source_video_or_selection(field, value):
    document = {"reviews": [{"eventId": "e1", "anchorIds": ["s1"], "decision": "PASS", "scope": "문맥",
                             "userReply": "PASS", "sourceSha256": "a" * 64, "videoId": 7,
                             "segmentIds": ["s1", "s2"]}]}
    document["reviews"][0][field] = value
    link = {"path": "approved.json", "sha256": "a" * 64, "eventIds": ["e1"]}
    with pytest.raises(ValueError, match="APPROVAL_(SOURCE_SCOPE_MISMATCH|SELECTION_NOT_FULLY_REVIEWED)"):
        validate_approval_document(link, document, "PASS", ["s1", "s2"], "a" * 64, 7)


def projected_spec(root, count=24):
    value = spec(root)
    value['source'].update(save(root, 'research/projected.json', {'transcript': [
        {'text': f'합성 원문 {i}', 'startMs': i * 1000, 'endMs': (i + 1) * 1000}
        for i in range(count)]}))
    bind_source_use(root, value)
    value['segments'] = [{'index': i, 'id': f'stt-index-{i}',
                          'role': 'EVALUATION' if i == 0 else 'SITUATION'} for i in range(count)]
    bind_approval_to_selection(root, value, [entry['id'] for entry in value['segments']])
    value['contextProjection'] = {'kind': 'AUTHORED_CONTEXT_SUMMARY_NOT_QUOTE', 'entries': [
        {'sourceIds': [f'stt-index-{i}' for i in range(n, min(n + 4, count))],
         'text': f'합성 작성 요약 {n}'} for n in range(0, count, 4)]}
    return value


def test_projection_keeps_complete_raw_and_labels_authored_payload(dataset):
    value = projected_spec(dataset)
    before = snapshot(dataset)
    plan = tool.plan(dataset, value)
    assert snapshot(dataset) == before
    source = plan['payload']['files']['context-sources/new-boundary.json']
    assert len(source['segments']) == 24
    assert [s['text'] for s in source['segments']] == [f'합성 원문 {i}' for i in range(24)]
    example = next(e for e in plan['payload']['candidateRuntime']['examples'] if e['id'] == value['id'])
    assert len(example['context']['flow']) == 7  # Six authored groups + PASS boundary.
    assert all(s.startswith('작성 요약(원문 인용 아님;') for s in example['context']['flow'][:-1])
    assert 'stt-index-23' in example['context']['flow'][-2]
    assert '합성 원문 0' not in str(example['context']['flow'])
    assert len(example['relationProfile']['sourceIds']) == 24


def test_projection_does_not_bypass_source_or_approval_caps(dataset):
    value = projected_spec(dataset)
    value['approval']['sha256'] = '0' * 64
    with pytest.raises(tool.PilotError, match='REFERENCE_HASH_MISMATCH'):
        tool.plan(dataset, value)
    with pytest.raises(tool.PilotError, match='COMPLETE_CONTEXT'):
        tool.source_lines(dataset, projected_spec(dataset, 65))


@pytest.mark.parametrize('fault', ['missing', 'duplicate', 'foreign', 'order', 'kind', 'oversize', 'too-many', 'too-short'])
def test_projection_rejects_incomplete_or_unbounded_mapping(dataset, fault):
    value = projected_spec(dataset, 12 if fault == 'too-short' else 24)
    p = value['contextProjection']; entries = p['entries']
    if fault == 'missing': entries[-1]['sourceIds'].pop()
    if fault == 'duplicate': entries[-1]['sourceIds'].append('stt-index-0')
    if fault == 'foreign': entries[-1]['sourceIds'][-1] = 'outside'
    if fault == 'order': entries.reverse()
    if fault == 'kind': p['kind'] = 'QUOTE'
    if fault == 'oversize': entries[0]['text'] = '가' * 251
    if fault == 'too-many': entries.extend(copy.deepcopy(entries))
    with pytest.raises(tool.PilotError, match='PROJECTION_'):
        tool.plan(dataset, value)


@pytest.mark.parametrize('count,accepted', [(11, True), (12, False)])
def test_long_pass_keeps_every_source_line(dataset, count, accepted):
    value = spec(dataset)
    value['source'].update(save(dataset, 'research/long.json', {'transcript': [
        {'text': f'합성 문맥 {i}', 'startMs': i * 1000, 'endMs': (i + 1) * 1000}
        for i in range(count)]}))
    bind_source_use(dataset, value)
    value['segments'] = [{'index': i, 'id': f'stt-index-{i}',
                          'role': 'EVALUATION' if i == 0 else 'SITUATION'} for i in range(count)]
    bind_approval_to_selection(dataset, value, [entry['id'] for entry in value['segments']])
    lines, _ = tool.source_lines(dataset, value) if accepted else (None, None)
    if accepted:
        assert len(lines) == count
        plan = tool.plan(dataset, value)
        example = next(e for e in plan['payload']['candidateRuntime']['examples'] if e['id'] == value['id'])
        assert len(example['context']['flow']) == count + 1
    else:
        with pytest.raises(tool.PilotError, match='COMPLETE_CONTEXT'):
            tool.source_lines(dataset, value)


def test_preview_is_deterministic_no_write_and_shows_exact_changed_paths(dataset):
    before = snapshot(dataset); first = tool.plan(dataset, spec(dataset)); second = tool.plan(dataset, spec(dataset))
    assert first == second and snapshot(dataset) == before
    assert first['summary']['examplesBefore'] == 2 and first['summary']['examplesAfter'] == 3
    assert first['summary']['changedFiles'] == ['context-relations/new-boundary.json', 'context-sources/new-boundary.json', 'context-units/new-boundary.json']
    assert first['summary']['relatedUnitIds'] == ['dev#seed']
    assert first['summary']['networkCalls'] == 0


def test_new_intake_requires_explicit_source_use_review_link(dataset):
    value = spec(dataset)
    value.pop('sourceProvenance')
    with pytest.raises(tool.PilotError, match='SOURCE_USE_REVIEW_LINK_REQUIRED'):
        tool.plan(dataset, value)


def test_apply_add_publishes_verified_runtime_and_private_receipt(dataset):
    value = spec(dataset); plan = tool.plan(dataset, value)
    result = tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                              expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    assert result['applied'] and builder.verify(dataset)['examples'] == 3
    unit = json.loads((dataset / 'context-units/new-boundary.json').read_bytes())
    assert unit['humanVerified'] is False and unit['trainingUseAuthorized'] is False
    receipt = json.loads((dataset / plan['receipt']).read_bytes())
    assert receipt['intake']['relatedUnitIds'] == ['dev#seed'] and receipt['retrievalAudit']['providerCalls'] == 0
    with dataset_write_lock(dataset): pass


def test_update_preserves_source_and_label_and_only_writes_authored_views(dataset):
    value = spec(dataset, 'UPDATE'); original = (dataset / 'context-sources/seed.json').read_bytes()
    plan = tool.plan(dataset, value)
    assert plan['summary']['examplesBefore'] == plan['summary']['examplesAfter'] == 2
    assert plan['summary']['changedFiles'] == ['context-relations/seed.json', 'context-units/seed.json']
    tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                    expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    assert (dataset / 'context-sources/seed.json').read_bytes() == original
    assert builder.verify(dataset)['examples'] == 2
    receipt = json.loads((dataset / plan['receipt']).read_bytes())
    assert json.loads(receipt['previousFiles']['context-units/seed.json'])['interpretation'] == '합성 정상 해석'


def test_transcript_snapshot_without_approval_record_cannot_enter_runtime(dataset):
    source_path = dataset / 'context-sources/seed-legacy-20261025.json'
    (dataset / 'context-sources/seed.json').rename(source_path)
    source = json.loads(source_path.read_bytes())
    source['developmentReview'].pop('approvalRecord')
    source_path.write_bytes(tool.encoded(source))
    source_ref = {'path': 'context-sources/seed-legacy-20261025.json', 'sha256': tool.digest(source_path.read_bytes())}
    unit_path = dataset / 'context-units/seed.json'
    unit = json.loads(unit_path.read_bytes())
    unit['schemaVersion'] = 'context-reference-unit-2'
    unit['source'].update(source_ref)
    unit_path.write_bytes(tool.encoded(unit))
    with pytest.raises(Exception, match='SOURCE_USE_TRANSCRIPT_SCHEMA_REQUIRED'):
        builder.publish(dataset)


def test_hold_keeps_runtime_identical_and_never_audits(dataset):
    value = spec(dataset); value.update(action='HOLD', decision='UNCERTAIN', missingInformation=['원음 확인'])
    ref = save(dataset, 'research/hold-review.json', {'reviews': [{'eventId': 'h1', 'anchorId': 'stt-index-0',
        'decision': 'UNCERTAIN', 'scope': '원음 불명확', 'userReply': '정보 부족',
        'sourceSha256': value['source']['sha256'], 'videoId': 1,
        'segmentIds': ['stt-index-0', 'stt-index-1']}]})
    value['approval'] = {**ref, 'eventIds': ['h1']}
    before = (dataset / 'guidelines/runtime.json').read_bytes(); plan = tool.plan(dataset, value)
    assert not plan['summary']['runtimeChanged'] and plan['summary']['changedFiles'] == []
    tool.apply_plan(dataset, value, plan['sha'], lambda _: pytest.fail('HOLD must not run Java'))
    assert (dataset / 'guidelines/runtime.json').read_bytes() == before
    assert json.loads((dataset / plan['receipt']).read_bytes())['state'] == 'HOLD_NOT_RUNTIME'
    assert not (dataset / 'context-units/new-boundary.json').exists()


@pytest.mark.parametrize('change', ['unknown', 'source-hash', 'approval-hash', 'label', 'anchor', 'path', 'slug', 'role', 'order', 'raw-time', 'mechanism', 'routing', 'related', 'implicit-uncertain'])
def test_invalid_intakes_never_change_dataset(dataset, change):
    value = spec(dataset)
    if change == 'unknown': value['runtimeEligible'] = True
    if change == 'source-hash': value['source']['sha256'] = '0' * 64
    if change == 'approval-hash': value['approval']['sha256'] = '0' * 64
    if change == 'label': value['decision'] = 'REVIEW_REQUIRED'
    if change == 'anchor': value['segments'] = value['segments'][1:]; value['segments'][0]['role'] = 'EVALUATION'
    if change == 'path': value['source']['path'] = '../outside.json'
    if change == 'slug': value['slug'] = '../outside'
    if change == 'role': value['segments'][0]['role'] = 'INVENTED'
    if change == 'order': value['segments'].reverse()
    if change == 'raw-time': value['segments'][0]['startMs'] = 100
    if change == 'mechanism': value['mechanismIds'] = ['unknown']
    if change == 'routing': value['routingKeys'] = ['unknown']
    if change == 'related': value['relatedUnitIds'] = ['missing']
    if change == 'implicit-uncertain': value['decision'] = 'UNCERTAIN'
    before = snapshot(dataset)
    with pytest.raises((ValueError, KeyError, TypeError)): tool.plan(dataset, value)
    assert snapshot(dataset) == before


def test_stale_preview_or_source_rejected_before_write(dataset):
    value = spec(dataset); plan = tool.plan(dataset, value); before = snapshot(dataset)
    with pytest.raises(ValueError, match='PLAN_HASH'): tool.apply_plan(dataset, value, '0' * 64, fake_audit,
                                                                         expected_impact_sha='1' * 64)
    assert snapshot(dataset) == before
    value['boundary'] = '다른 경계'
    with pytest.raises(ValueError, match='PLAN_HASH'): tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                                                                         expected_impact_sha='1' * 64)
    assert snapshot(dataset) == before


def test_add_update_requires_second_explicit_impact_report_confirmation(dataset):
    value = spec(dataset); preview = tool.plan(dataset, value); before = snapshot(dataset)
    with pytest.raises(ValueError, match="IMPACT_APPROVAL_HASH_REQUIRED"):
        tool.apply_plan(dataset, value, preview["sha"], fake_audit)
    with pytest.raises(ValueError, match="IMPACT_REPORT_HASH_MISMATCH"):
        tool.apply_plan(dataset, value, preview["sha"], fake_audit, expected_impact_sha="0" * 64)
    assert snapshot(dataset) == before


def test_stale_update_or_identity_change_is_refused(dataset):
    for field, new in [('id', 'changed'), ('expectedUnitSha256', '0' * 64), ('familyId', 'changed')]:
        value = spec(dataset, 'UPDATE'); value[field] = new
        before = snapshot(dataset)
        with pytest.raises(ValueError): tool.plan(dataset, value)
        assert snapshot(dataset) == before


def test_failed_audit_never_writes_canonical_data(dataset):
    value = spec(dataset); plan = tool.plan(dataset, value); before = snapshot(dataset)
    def fail(_): raise tool.PilotError('EXPECTED_REFERENCE_NOT_RETRIEVED')
    with pytest.raises(ValueError): tool.apply_plan(dataset, value, plan['sha'], fail,
                                                    expected_impact_sha='1' * 64)
    assert snapshot(dataset) == before


def test_failed_publication_restores_canonical_files_and_runtime(dataset, monkeypatch):
    value = spec(dataset); plan = tool.plan(dataset, value); before = snapshot(dataset)
    def fail(_): raise RuntimeError('injected publish failure')
    monkeypatch.setattr(builder, 'publish', fail)
    with pytest.raises(RuntimeError): tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                                                      expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    assert snapshot(dataset) == before
    assert builder.verify(dataset)['examples'] == 2


def test_keyboard_interrupt_rolls_back_and_releases_lock(dataset, monkeypatch):
    value = spec(dataset); preview = tool.plan(dataset, value); before = snapshot(dataset)
    def cancel(_): raise KeyboardInterrupt()
    monkeypatch.setattr(builder, 'publish', cancel)
    with pytest.raises(KeyboardInterrupt): tool.apply_plan(dataset, value, preview['sha'], fake_audit,
                                                           expected_impact_sha=tool.impact_report_sha256(fake_audit(preview)))
    assert snapshot(dataset) == before
    with dataset_write_lock(dataset): pass


def test_partial_publication_restores_previous_runtime_pair(dataset, monkeypatch):
    value = spec(dataset); plan = tool.plan(dataset, value); before = tool.baseline(dataset)
    original = builder.publish
    def wrong_manifest(root): original(root); return {}
    monkeypatch.setattr(builder, 'publish', wrong_manifest)
    with pytest.raises(ValueError, match='PUBLISHED_PLAN'): tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                                                                            expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    assert tool.baseline(dataset) == before
    assert not (dataset / 'context-units/new-boundary.json').exists()


def test_apply_is_refused_while_another_dataset_writer_holds_the_lock(dataset):
    before = tool.baseline(dataset)
    with dataset_write_lock(dataset):
        with pytest.raises(ValueError, match='DATASET_WRITE_IN_PROGRESS'):
            tool.apply_plan(dataset, spec(dataset), '0' * 64, fake_audit)
    assert tool.baseline(dataset) == before


def test_symlink_input_and_target_are_refused(dataset):
    value = spec(dataset); target = dataset / 'research/alias.json'; target.symlink_to(dataset / 'research/source.json')
    value['source']['path'] = 'research/alias.json'
    with pytest.raises(ValueError, match='SYMLINK'): tool.plan(dataset, value)
    target = dataset / 'context-sources/new-boundary.json'; target.symlink_to(dataset / 'research/source.json')
    with pytest.raises(ValueError, match='SYMLINK'): tool.plan(dataset, spec(dataset))


def test_rollback_does_not_overwrite_an_external_edit(dataset, monkeypatch):
    value = spec(dataset); plan = tool.plan(dataset, value)
    external = dataset / 'context-units/new-boundary.json'
    def fail(root): external.write_bytes(b'foreign editor'); raise RuntimeError('external mutation')
    monkeypatch.setattr(builder, 'publish', fail)
    with pytest.raises(ValueError, match='ROLLBACK_CONFLICT'): tool.apply_plan(dataset, value, plan['sha'], fake_audit,
        expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    assert external.read_bytes() == b'foreign editor'


def test_duplicate_add_is_not_silently_overwritten(dataset):
    value = spec(dataset); plan = tool.plan(dataset, value)
    tool.apply_plan(dataset, value, plan['sha'], fake_audit,
                    expected_impact_sha=tool.impact_report_sha256(fake_audit(plan)))
    before = snapshot(dataset)
    with pytest.raises(ValueError): tool.plan(dataset, value)
    assert snapshot(dataset) == before


def test_review_requires_explicit_control_and_keeps_it_synthetic(dataset):
    value = spec(dataset); value['decision'] = 'REVIEW_REQUIRED'
    ref = save(dataset, 'research/review-positive.json', {'reviews': [{'eventId': 'r1', 'anchorId': 'stt-index-0',
        'decision': 'REVIEW_REQUIRED', 'scope': '합성 검토 제공 문맥', 'userReply': '검토 대상',
        'sourceSha256': value['source']['sha256'], 'videoId': 1,
        'segmentIds': ['stt-index-0', 'stt-index-1']}]})
    value['approval'] = {**ref, 'eventIds': ['r1']}
    before = snapshot(dataset)
    with pytest.raises(ValueError, match='CONTROL'): tool.plan(dataset, value)
    assert snapshot(dataset) == before
    value['normalContrasts'] = [{'kind': 'SYNTHETIC_DEVELOPMENT_CONTROL', 'text': '합성 정상 대조'}]
    preview = tool.plan(dataset, value)
    context = next(e['context'] for e in preview['payload']['candidateRuntime']['examples'] if e['id'] == value['id'])
    assert context['normalContrasts'] == ['합성 개발 대조(실제 관측 아님): 합성 정상 대조']
    assert context['criticismHypotheses']


def test_linked_control_provenance_is_copied_into_isolated_preview(dataset):
    value = spec(dataset)
    ref = save(dataset, 'research/control-approval.json', {'status': 'USER_APPROVED_DEVELOPMENT_BOUNDARIES',
        'trainingUseAuthorized': False, 'normalDrafts': [{'id': 'control1', 'humanApproved': True,
        'expectedDecision': 'PASS', 'sourceKind': 'SYNTHETIC_DEVELOPMENT_CONTROL', 'raw': [{'text': '승인된 합성 대조'}]}]})
    value['normalContrasts'] = [{'kind': 'SYNTHETIC_DEVELOPMENT_CONTROL', 'text': '승인된 합성 대조',
                                'approvalSource': {**ref, 'caseId': 'control1'}}]
    assert tool.plan(dataset, value)['summary']['examplesAfter'] == 3
    value['normalContrasts'][0]['approvalSource']['sha256'] = '0' * 64
    with pytest.raises(ValueError, match='HASH_MISMATCH'): tool.plan(dataset, value)


def test_no_change_update_is_previewable_but_not_published(dataset):
    value = spec(dataset, 'UPDATE'); value['interpretation'] = '합성 정상 해석'
    preview = tool.plan(dataset, value)
    assert preview['summary']['changedFiles'] == [] and not preview['summary']['runtimeChanged']
    before = snapshot(dataset)
    with pytest.raises(ValueError, match='NO_CHANGE'):
        tool.apply_plan(dataset, value, preview['sha'], lambda _: pytest.fail('no-change must not audit'),
                        expected_impact_sha='1' * 64)
    assert snapshot(dataset) == before


def test_invalid_audit_result_is_not_accepted(dataset):
    value = spec(dataset); preview = tool.plan(dataset, value); before = snapshot(dataset)
    with pytest.raises(ValueError, match='RETRIEVAL_REPORT_MISMATCH'):
        tool.apply_plan(dataset, value, preview['sha'], lambda _: {'retrieved': True},
                        expected_impact_sha='1' * 64)
    with pytest.raises(ValueError, match='RETRIEVAL_REPORT_MISMATCH'):
        tool.apply_plan(dataset, value, preview['sha'], lambda _: None,
                        expected_impact_sha='1' * 64)
    assert snapshot(dataset) == before


@pytest.mark.skipif(os.environ.get("OOPS_RUN_CASEBOOK_IMPACT_AUDIT") != "1",
                    reason="Requires Java 17 and the local offline Gradle cache")
def test_production_selector_reports_before_after_impact_without_models(dataset):
    preview = tool.plan(dataset, spec(dataset))
    report = tool.audit_retrieval(preview)
    assert report["schemaVersion"] == "casebook-impact-report-6"
    assert report["planSha256"] == preview["sha"]
    assert report["providerCalls"] == 0 and report["modelAccuracyMeasured"] is False
    assert report["judgmentPolicyExecuted"] is False and report["policyHashesPinned"] is True
    assert report["evaluationCaseCount"] == len(report["cases"]) > 0
    assert report["intakeRetrieved"] is True
    assert report["retrievalOnlyImpact"] is True and report["semanticQualityConclusion"] == "NOT_MEASURED"
    assert isinstance(report["mechanismSelectionImpact"], dict) and report["intakeMechanismIds"] == ["mechanism"]
    assert set(report["intakeRelatedMechanismImpact"]) == {"mechanism"}
    assert report["casesWithoutSourceGroup"] == len(report["cases"])
    assert report["casesWithoutAnyHoldoutGroup"] > 0
    assert all(case["sourceGroupIndependence"] == "UNKNOWN_NOT_EXCLUDED" for case in report["cases"])
    assert all("selectedMechanismsBefore" in case and "addedReferenceMechanisms" in case
               and "rankAffectedReferenceIds" in case for case in report["cases"])
    assert all("rankChanged" in case and "referenceContentChanged" in case
               and "selectedReferenceFingerprintBefore" in case for case in report["cases"])


def test_target_created_during_audit_is_not_overwritten(dataset):
    value = spec(dataset); preview = tool.plan(dataset, value)
    target = dataset / 'context-sources/new-boundary.json'
    def concurrent_edit(p):
        target.write_bytes(b'external source')
        return fake_audit(p)
    with pytest.raises(ValueError, match='TARGET_CHANGED_BEFORE_WRITE'):
        tool.apply_plan(dataset, value, preview['sha'], concurrent_edit,
                        expected_impact_sha=tool.impact_report_sha256(fake_audit(preview)))
    assert target.read_bytes() == b'external source'
    assert not (dataset / 'context-units/new-boundary.json').exists()


def test_cli_default_is_private_summary_and_apply_needs_explicit_plan_hash(dataset):
    value = spec(dataset); path = dataset / 'research/intake.json'; path.write_bytes(tool.encoded(value))
    before = snapshot(dataset)
    cmd = [sys.executable, str(Path(tool.__file__)), str(path), '--dataset-root', str(dataset)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    summary = json.loads(result.stdout)
    assert summary['applied'] is False and '합성 평가 표현' not in result.stdout
    assert snapshot(dataset) == before
    failed = subprocess.run(cmd + ['--apply'], capture_output=True, text=True)
    assert failed.returncode != 0 and snapshot(dataset) == before


def test_cli_preview_directory_never_overwrites_existing_or_canonical_paths(dataset):
    path = dataset / 'research/intake.json'; path.write_bytes(tool.encoded(spec(dataset)))
    output = dataset / 'experiments/preview'
    cmd = [sys.executable, str(Path(tool.__file__)), str(path), '--dataset-root', str(dataset), '--output', str(output)]
    subprocess.run(cmd, capture_output=True, check=True)
    assert (output / 'plan.json').exists() and (output / 'runtime.json').exists()
    before = snapshot(dataset)
    assert subprocess.run(cmd, capture_output=True).returncode != 0
    assert snapshot(dataset) == before
    forbidden = cmd[:-1] + [str(dataset / 'context-units/preview')]
    assert subprocess.run(forbidden, capture_output=True).returncode != 0
    assert snapshot(dataset) == before
