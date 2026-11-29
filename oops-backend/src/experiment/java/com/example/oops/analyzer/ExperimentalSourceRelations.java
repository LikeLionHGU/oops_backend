package com.example.oops.analyzer;

import java.util.*;
import static com.example.oops.analyzer.CandidateReviewEngine.*;

/** Historical source-role experiment; absent from the server artifact and Spring wiring. */
final class ExperimentalSourceRelations implements ProposalContract {
    static final ExperimentalSourceRelations INSTANCE = new ExperimentalSourceRelations();
    static final String REVISION = "2026-11-05-source-relations-reading-page-52-generic-policy";
    private ExperimentalSourceRelations() {}
    @Override public String revision() { return REVISION; }
    @Override public String discoverySystem() { return SourceRelationPrompts.DISCOVERY; }
    @Override public String modeFailure(Proposal p, boolean visual) {
        if (p == null) return null;
        return visual ? ProposalContract.BASELINE.modeFailure(p, true)
                : p.sourceRelations() == null || p.reason() != null ? "PROPOSAL_RELATION_MODE" : null;
    }
    @Override public String reasonFailure(Proposal p) {
        return p.sourceRelations() == null ? ProposalContract.BASELINE.reasonFailure(p)
                : p.reason() != null ? "PROPOSAL_RELATION_MODE" : null;
    }
    @Override public String evidenceFailure(Proposal p) {
        return p.sourceRelations() == null ? null
                : failure(p.sourceRelations(), p.anchorId(), p.evidence().stream().map(Quote::segmentId).toList());
    }
    @Override public List<Quote> selectedEvidence(Proposal p, Map<String, ReviewInput.Segment> raw) {
        List<Quote> selected = new ArrayList<>(p.evidence());
        if (p.sourceRelations() != null && failure(p.sourceRelations(), p.anchorId(), raw.keySet()) == null) {
            Set<String> present = new HashSet<>();
            selected.stream().filter(Objects::nonNull).forEach(q -> present.add(q.segmentId()));
            for (String id : selectedIds(p.sourceRelations()))
                if (present.add(id)) selected.add(new Quote(id, null));
        }
        return selected;
    }
    @Override public String fingerprintSuffix(Proposal p) {
        return p.sourceRelations() == null ? "" : "|" + ReviewGuidelineLibrary.JSON.writeValueAsString(p.sourceRelations());
    }
    @Override public String verificationSystem(Candidate c, int limit) {
        return c.proposal().sourceRelations() == null ? verificationPrompt(limit) : SourceRelationPrompts.verification(limit);
    }
    @Override public Map<String, Object> verificationCandidate(Candidate c) {
        return Map.of("candidateId", c.candidateId(), "anchorId", c.proposal().anchorId(),
                "axis", c.proposal().axis(), "sourceRelations", c.proposal().sourceRelations(),
                "proposedEvidence", c.proposal().evidence(), "contextExpanded", c.contextExpanded(),
                "contextLimited", c.contextLimited(), "segmentIds", c.raw().stream().map(ReviewInput.Segment::id).toList());
    }
    @Override public ContextRelationRetrieval.Query retrievalQuery(Candidate c) { return from(c); }

    static String failure(SourceRelations r, String anchor, Collection<String> evidenceIds) {
        List<List<String>> roles = Arrays.asList(r.situationIds(), r.subjectIds(), r.actionIds(), r.evaluationIds(), r.referentIds());
        if (roles.stream().anyMatch(Objects::isNull)) return "PROPOSAL_RELATION_FIELDS";
        for (var ids : roles) if (ids.size() > 8 || ids.stream().anyMatch(id -> id == null || id.isBlank())
                || new HashSet<>(ids).size() != ids.size()) return "PROPOSAL_RELATION_IDS";
        if (r.evaluationIds().isEmpty() || !selectedIds(r).contains(anchor)) return "PROPOSAL_RELATION_ANCHOR";
        if (!evidenceIds.containsAll(selectedIds(r))) return "PROPOSAL_RELATION_NOT_IN_EVIDENCE";
        return null;
    }
    static List<String> selectedIds(SourceRelations r) {
        return java.util.stream.Stream.of(r.situationIds(), r.subjectIds(), r.actionIds(), r.evaluationIds(), r.referentIds())
                .flatMap(Collection::stream).distinct().toList();
    }
    static ContextRelationRetrieval.Query from(Candidate c) {
        var r = c.proposal().sourceRelations();
        if (r == null || failure(r, c.proposal().anchorId(), c.raw().stream().map(ReviewInput.Segment::id).toList()) != null)
            return ContextRelationRetrieval.Query.empty();
        Set<String> targets = new HashSet<>(r.subjectIds()); targets.addAll(r.referentIds());
        return new ContextRelationRetrieval.Query(lines(c.raw(), r.situationIds()), lines(c.raw(), targets),
                lines(c.raw(), r.evaluationIds()), lines(c.raw(), selectedIds(r)));
    }
    private static List<ReviewInput.Segment> lines(List<ReviewInput.Segment> raw, Collection<String> ids) {
        return raw.stream().filter(s -> ids.contains(s.id())).sorted(Comparator.comparingLong(ReviewInput.Segment::startMs)
                .thenComparing(ReviewInput.Segment::id)).toList();
    }
}
