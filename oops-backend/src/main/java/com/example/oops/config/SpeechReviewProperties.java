package com.example.oops.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/** Existing analysis keys; only speech-review wiring is owned here. */
@ConfigurationProperties(prefix = "oops.analysis")
public record SpeechReviewProperties(
        // Migration guard only: false must fail instead of silently changing an old deployment's algorithm.
        @DefaultValue("true") boolean candidateReviewEnabled,
        @DefaultValue("24") int candidateReviewMaxCandidates,
        @DefaultValue("0") int candidateReviewEvidenceLimit,
        // Retired production flags: retained only to reject old properties/environment aliases explicitly.
        @DefaultValue("false") boolean candidateSourceRelationsEnabled,
        @DefaultValue("false") boolean finalReviewBasisEnabled,
        @DefaultValue("false") boolean situationFirstVerificationEnabled,
        @DefaultValue("false") boolean sourceUnderstandingEnabled,
        @DefaultValue("acts-v1") String sourceUnderstandingContract,
        @DefaultValue("false") boolean ruleCandidateUnionEnabled) {
    public SpeechReviewProperties {
        if (!candidateReviewEnabled)
            throw new IllegalArgumentException("candidate-review-enabled=false is no longer supported; legacy speech review was removed");
        if (candidateReviewMaxCandidates < 1 || candidateReviewMaxCandidates > 200)
            throw new IllegalArgumentException("Candidate budget must be 1..200");
        if (candidateReviewEvidenceLimit < 0)
            throw new IllegalArgumentException("Evidence limit must be nonnegative");
        if (candidateSourceRelationsEnabled)
            throw new IllegalArgumentException("candidate-source-relations-enabled=true is experiment-only; disable it for the server");
        if (finalReviewBasisEnabled)
            throw new IllegalArgumentException("final-review-basis-enabled=true is experiment-only; disable it for the server");
        if (situationFirstVerificationEnabled)
            throw new IllegalArgumentException("situation-first-verification-enabled=true is experiment-only; disable it for the server");
        if (sourceUnderstandingEnabled)
            throw new IllegalArgumentException("source-understanding-enabled=true is experiment-only; disable it for the server");
        if (sourceUnderstandingContract == null || !java.util.Set.of("acts-v1", "relations-v2", "relations-v3").contains(sourceUnderstandingContract))
            throw new IllegalArgumentException("Source understanding contract must be acts-v1, relations-v2 or relations-v3");
    }
}
