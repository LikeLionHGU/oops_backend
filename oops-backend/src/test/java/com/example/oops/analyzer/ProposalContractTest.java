package com.example.oops.analyzer;

import java.util.*;
import org.junit.jupiter.api.Test;
import static com.example.oops.analyzer.CandidateReviewEngine.*;
import static org.assertj.core.api.Assertions.*;

/** Offline compatibility and isolation, not measurements of model judgments. */
class ProposalContractTest {
    private static final tools.jackson.databind.json.JsonMapper JSON = tools.jackson.databind.json.JsonMapper.builder().build();

    private Candidate historicalCandidate() {
        var fixture = new CandidateReviewFixture();
        var raw = speechInput(fixture.context("상황 원문", "평가 원문")).segments();
        var roles = new SourceRelations(List.of("stt-index-0"), List.of(), List.of(), List.of("stt-index-1"), List.of());
        return new Candidate("candidate-1", new Proposal("stt-index-1", "TARGET_TREATMENT", null,
                raw.stream().map(s -> new Quote(s.id(), s.text())).toList(), roles), raw, false, false);
    }

    @Test void storedRolesRoundTripButCannotSelectExperimentalVerifierOrRetrieval() {
        var c = historicalCandidate();
        var restored = JSON.readValue(JSON.writeValueAsString(c.proposal()), Proposal.class);
        assertThat(restored).isEqualTo(c.proposal());
        assertThat(ProposalContract.BASELINE.modeFailure(restored, false)).isEqualTo("PROPOSAL_RELATION_MODE");
        assertThat(ProposalContract.BASELINE.retrievalQuery(c).present()).isFalse();
        assertThatThrownBy(() -> CandidateReviewRequestFactory.verificationSystem(c, 0, "", VerificationContract.BASELINE))
                .isInstanceOf(IllegalArgumentException.class).hasMessageContaining("explicit experimental");
        assertThatThrownBy(() -> CandidateReviewRequestFactory.verification(List.of(c), null, null, null))
                .isInstanceOf(IllegalArgumentException.class).hasMessageContaining("explicit experimental");
    }

    @Test void explicitResearchAdapterPreservesHistoricalRequestShapeAndRoleQuery() {
        var c = historicalCandidate();
        var experiment = ExperimentalSourceRelations.INSTANCE;
        var input = JSON.readTree(CandidateReviewRequestFactory.verification(List.of(c), null, null, null, null, experiment));
        assertThat(input.path("promptRevision").asText()).isEqualTo(ExperimentalSourceRelations.REVISION);
        assertThat(input.path("candidates").get(0)).isEqualTo(JSON.valueToTree(Map.of(
                "candidateId", c.candidateId(), "anchorId", c.proposal().anchorId(), "axis", c.proposal().axis(),
                "sourceRelations", c.proposal().sourceRelations(), "proposedEvidence", c.proposal().evidence(),
                "contextExpanded", false, "contextLimited", false,
                "segmentIds", c.raw().stream().map(ReviewInput.Segment::id).toList())));
        assertThat(CandidateReviewRequestFactory.verificationSystem(c, 0, "\nreference", VerificationContract.BASELINE, null, experiment))
                .isEqualTo(SourceRelationPrompts.verification(0) + "\nreference");
        assertThat(experiment.retrievalQuery(c).present()).isTrue();
        assertThat(experiment.retrievalQuery(c).linkage()).isEqualTo(c.raw());
    }

    @Test void baselineReasonChecksKeepPreviousUtf16LengthBoundaryAndDoNotAddEvidence() {
        for (String reason : Arrays.asList(null, "", "  ", "valid", "가".repeat(300), "가".repeat(301), "😀".repeat(151))) {
            var p = new Proposal("s", "TARGET_TREATMENT", reason, List.of(new Quote("s", null)));
            String previous = reason != null && !reason.isBlank() && reason.length() <= 300 ? null : "PROPOSAL_REASON";
            assertThat(ProposalContract.BASELINE.reasonFailure(p)).isEqualTo(previous);
            assertThat(ProposalContract.BASELINE.selectedEvidence(p, Map.of())).isSameAs(p.evidence());
            assertThat(ProposalContract.BASELINE.fingerprintSuffix(p)).isEmpty();
        }
    }

    @Test void baselineVerifierInputRemainsExactlyThePreviousAssembly() {
        var f = new CandidateReviewFixture();
        var raw = speechInput(f.context("원문", "앞뒤 문맥")).segments();
        var c = new Candidate("candidate-1", f.proposal("stt-index-0", "원문"), raw, false, false);
        Map<String, Object> old = new LinkedHashMap<>();
        old.put("promptRevision", REVISION);
        old.put("raw", compact(raw));
        old.put("candidates", List.of(Map.of("candidateId", c.candidateId(), "anchorId", c.proposal().anchorId(),
                "axis", c.proposal().axis(), "hypothesisNotEvidence", c.proposal().reason(),
                "proposedEvidence", c.proposal().evidence(), "contextExpanded", false,
                "contextLimited", false, "segmentIds", raw.stream().map(ReviewInput.Segment::id).toList())));
        assertThat(CandidateReviewRequestFactory.verification(List.of(c), null, null, null))
                .isEqualTo(JSON.writeValueAsString(old));
    }
}
