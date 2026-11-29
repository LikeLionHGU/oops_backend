package com.example.oops.analyzer;

import static com.example.oops.analyzer.CandidateReviewEngine.*;

/** Shared verification seam. Spring always uses BASELINE; experiment implementations are not packaged. */
interface VerificationContract {
    VerificationContract BASELINE = new VerificationContract() {
        @Override public boolean isBaseline() { return true; }
        @Override public Validation validate(Candidate candidate, Verification response, ReviewInput input, int limit) {
            if (response == null) return new Validation(null, "MISSING_CANDIDATE");
            if (!candidate.candidateId().equals(response.candidateId()))
                return new Validation(null, "UNEXPECTED_CANDIDATE_RESPONSE");
            // Keep historical DTOs readable, but never accept unsolicited experiment fields as evidence.
            if (response.sourceUnderstanding() != null) return new Validation(null, "UNEXPECTED_SOURCE_UNDERSTANDING");
            if (response.reviewBasis() != null) return new Validation(null, "UNEXPECTED_REVIEW_BASIS");
            return CandidateReviewEngine.validate(candidate, response.assessment(), input, limit);
        }
    };

    default boolean isBaseline() { return false; }
    default String revisionSuffix() { return ""; }
    default String requestVersion() { return null; }
    default String system(String baseline) { return baseline; }
    Validation validate(Candidate candidate, Verification response, ReviewInput input, int limit);
    default CandidateReviewDiagnostics.ReviewBasisTrace basisTrace(Candidate candidate, ReviewBasis basis, String failure) {
        return null;
    }
    default CandidateReviewDiagnostics.SourceUnderstandingTrace understandingTrace(Candidate candidate, SourceUnderstanding reading) {
        return null;
    }
}
