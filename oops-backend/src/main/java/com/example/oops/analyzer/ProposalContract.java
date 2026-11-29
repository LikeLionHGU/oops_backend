package com.example.oops.analyzer;

import java.util.*;
import static com.example.oops.analyzer.CandidateReviewEngine.*;

/** Explicit discovery strategy. Stored DTO fields must never select a runtime experiment. */
interface ProposalContract {
    ProposalContract BASELINE = new ProposalContract() {
        @Override public boolean isBaseline() { return true; }
    };

    default boolean isBaseline() { return false; }
    default String revision() { return REVISION; }
    default String discoverySystem() { return DISCOVERY_PROMPT; }
    default String modeFailure(Proposal p, boolean visual) {
        return p != null && p.sourceRelations() != null ? "PROPOSAL_RELATION_MODE" : null;
    }
    default String reasonFailure(Proposal p) {
        if (p.sourceRelations() != null) return "PROPOSAL_RELATION_MODE";
        return p.reason() == null || p.reason().isBlank() || p.reason().length() > 300
                ? "PROPOSAL_REASON" : null;
    }
    default String evidenceFailure(Proposal p) { return null; }
    default List<Quote> selectedEvidence(Proposal p, Map<String, ReviewInput.Segment> raw) { return p.evidence(); }
    default String fingerprintSuffix(Proposal p) { return ""; }
    default String verificationSystem(Candidate c, int limit) {
        requireBaseline(c);
        return verificationPrompt(limit);
    }
    default Map<String, Object> verificationCandidate(Candidate c) {
        requireBaseline(c);
        return Map.of("candidateId", c.candidateId(), "anchorId", c.proposal().anchorId(),
                "axis", c.proposal().axis(), "hypothesisNotEvidence", c.proposal().reason(),
                "proposedEvidence", c.proposal().evidence(), "contextExpanded", c.contextExpanded(),
                "contextLimited", c.contextLimited(), "segmentIds", c.raw().stream().map(ReviewInput.Segment::id).toList());
    }
    default ContextRelationRetrieval.Query retrievalQuery(Candidate c) { return ContextRelationRetrieval.Query.empty(); }

    private static void requireBaseline(Candidate c) {
        if (c.proposal().sourceRelations() != null)
            throw new IllegalArgumentException("Source relations require an explicit experimental proposal contract");
    }
}
