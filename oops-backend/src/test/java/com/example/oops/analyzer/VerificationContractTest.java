package com.example.oops.analyzer;

import org.junit.jupiter.api.Test;
import java.util.*;
import static com.example.oops.analyzer.CandidateReviewEngine.*;
import static com.example.oops.analyzer.ReviewGuidelineLibrary.JSON;
import static org.assertj.core.api.Assertions.assertThat;

/** Compatibility of the production boundary, not model quality or historical-label approval. */
class VerificationContractTest {
    private final CandidateReviewFixture fixture = new CandidateReviewFixture();
    private final AnalysisContext context = fixture.context("그 집 이용자는 수준이 낮아");
    private final Candidate candidate = new Candidate("candidate-1", fixture.proposal("stt-index-0", "그 집"),
            context.reviewInput().segments(), false, false);

    @Test void baselineMatchesTheFormerDisabledValidatorIncludingFailurePrecedence() {
        var basis = new ReviewBasis("TARGET_TREATMENT", "저장된 실험 근거", List.of("stt-index-0"));
        var reading = new SourceUnderstanding(List.of());
        for (String decision : List.of("PASS", "REVIEW_REQUIRED", "UNCERTAIN")) {
            var assessment = fixture.assessment("stt-index-0", decision, "그 집");
            List<Verification> responses = Arrays.asList(null, new Verification("wrong", assessment),
                    new Verification("candidate-1", assessment), new Verification("candidate-1", null),
                    new Verification("candidate-1", assessment, basis),
                    new Verification("candidate-1", assessment, null, reading),
                    new Verification("candidate-1", assessment, basis, reading));
            for (var response : responses) {
                var before = SourceUnderstandingContract.validate(candidate, response, context.reviewInput(), 0,
                        false, false, SourceUnderstandingContract.Version.ACTS_V1);
                var after = VerificationContract.BASELINE.validate(candidate, response, context.reviewInput(), 0);
                assertThat(after.failureCode()).isEqualTo(before.failureCode());
                assertThat(JSON.writeValueAsString(after.observation())).isEqualTo(JSON.writeValueAsString(before.observation()));
            }
        }
    }

    @Test void historicalActRelationAndBasisDtosRoundTripWithoutBecomingProductionEvidence() {
        var act = new SourceUnderstanding.ActReading("stt-index-0", "TERM_EXPLANATION", List.of());
        var relation = new SourceUnderstanding.RelationReading("stt-index-0", "TERM_EXPLANATION", "NONE", null,
                "EXPRESSION_MEANING", List.of(), "NOT_APPLICABLE", List.of());
        for (var reading : List.of(new SourceUnderstanding(List.of(act)),
                new SourceUnderstanding(List.of(act), List.of(relation)), new SourceUnderstanding(null, List.of(relation)))) {
            var response = new Verification("candidate-1", fixture.assessment("stt-index-0", "PASS", "그 집"),
                    new ReviewBasis("TARGET_TREATMENT", "역사 응답", List.of("stt-index-0")), reading);
            var parsed = JSON.readValue(JSON.writeValueAsString(response), Verification.class);
            assertThat(parsed).isEqualTo(response);
            assertThat(VerificationContract.BASELINE.validate(candidate, parsed, context.reviewInput(), 0).failureCode())
                    .isEqualTo("UNEXPECTED_SOURCE_UNDERSTANDING");
            var trace = new CandidateReviewDiagnostics.SourceUnderstandingTrace(true, null, reading);
            assertThat(JSON.readValue(JSON.writeValueAsString(trace), CandidateReviewDiagnostics.SourceUnderstandingTrace.class))
                    .isEqualTo(trace);
        }
    }

    @Test void baselineHasNoExperimentalPromptVersionOrTraceFields() {
        var baseline = VerificationContract.BASELINE;
        assertThat(baseline.isBaseline()).isTrue();
        assertThat(baseline.system("unchanged system and reference")).isEqualTo("unchanged system and reference");
        assertThat(baseline.revisionSuffix()).isEmpty();
        assertThat(baseline.requestVersion()).isNull();
        assertThat(baseline.basisTrace(candidate, new ReviewBasis("X", null, null), "failure")).isNull();
        assertThat(baseline.understandingTrace(candidate, new SourceUnderstanding(null))).isNull();
    }

    @Test void unsolicitedExperimentalFieldCannotEmitAFindingThroughProductionAnalyzer() {
        fixture.discovery(List.of("stt-index-0"), fixture.proposal("stt-index-0", "그 집"));
        fixture.verification(new Verification("candidate-1", fixture.assessment("stt-index-0", "REVIEW_REQUIRED", "그 집"),
                new ReviewBasis("TARGET_TREATMENT", "요청하지 않은 근거", List.of("stt-index-0"))));
        var analyzer = new SpeechReviewAnalyzer(fixture.client);
        assertThat(analyzer.analyze(context)).isEmpty();
        var result = analyzer.consumeReviewResult(context).orElseThrow();
        assertThat(result.status()).isEqualTo(com.example.oops.domain.AnalyzerStatus.PARTIAL);
        assertThat(result.diagnostics().candidatePipeline().candidates()).singleElement()
                .extracting(CandidateReviewDiagnostics.Trace::failureCode).isEqualTo("UNEXPECTED_REVIEW_BASIS");
        assertThat(analyzer.consumeReviewResult(context)).isEmpty();
    }
}
