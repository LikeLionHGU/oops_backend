package com.example.oops.analyzer;

import java.util.Objects;
import java.util.Set;
import static com.example.oops.analyzer.CandidateReviewEngine.*;

/** Historical opt-in contracts, available to explicit experiment/test callers only. No Spring bean. */
record ExperimentalVerificationFeatures(boolean finalBasis, boolean situationFirst, boolean sourceUnderstanding,
        SourceUnderstandingContract.Version understandingVersion) implements VerificationContract {
    ExperimentalVerificationFeatures { Objects.requireNonNull(understandingVersion); }
    ExperimentalVerificationFeatures(boolean basis, boolean situation, boolean understanding) {
        this(basis, situation, understanding, SourceUnderstandingContract.Version.ACTS_V1);
    }
    @Override public boolean isBaseline() { return !finalBasis && !situationFirst && !sourceUnderstanding; }
    @Override public String revisionSuffix() {
        return (finalBasis ? "+" + FinalReviewBasisContract.VERSION : "")
                + (sourceUnderstanding ? "+" + SourceUnderstandingContract.version(understandingVersion)
                : situationFirst ? "+" + SituationFirstVerification.VERSION : "");
    }
    @Override public String requestVersion() { return finalBasis ? FinalReviewBasisContract.VERSION : null; }
    @Override public String system(String baseline) {
        String system = finalBasis ? FinalReviewBasisContract.prompt(baseline) : baseline;
        return sourceUnderstanding ? SourceUnderstandingContract.prompt(system, understandingVersion)
                : situationFirst ? SituationFirstVerification.prompt(system) : system;
    }
    @Override public Validation validate(Candidate candidate, Verification response, ReviewInput input, int limit) {
        return SourceUnderstandingContract.validate(candidate, response, input, limit,
                finalBasis, sourceUnderstanding, understandingVersion);
    }
    @Override public CandidateReviewDiagnostics.ReviewBasisTrace basisTrace(Candidate candidate, ReviewBasis basis, String failure) {
        String axis = basis == null ? null : basis.axis();
        if (!Set.of("TARGET_TREATMENT", "EXPRESSION_CONTENT").contains(axis == null ? "" : axis)) axis = null;
        return finalBasis ? new CandidateReviewDiagnostics.ReviewBasisTrace(candidate.proposal().axis(), axis,
                basis != null, basis == null || basis.evidenceIds() == null ? null : basis.evidenceIds().size(), failure == null) : null;
    }
    @Override public CandidateReviewDiagnostics.SourceUnderstandingTrace understandingTrace(Candidate candidate, SourceUnderstanding reading) {
        String failure = SourceUnderstandingContract.failure(candidate, reading, sourceUnderstanding, understandingVersion);
        return sourceUnderstanding ? new CandidateReviewDiagnostics.SourceUnderstandingTrace(
                reading != null, failure, failure == null ? reading : null) : null;
    }
}
