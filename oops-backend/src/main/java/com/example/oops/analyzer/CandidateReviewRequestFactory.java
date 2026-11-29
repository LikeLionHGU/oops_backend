package com.example.oops.analyzer;

import java.util.*;
import tools.jackson.databind.json.JsonMapper;

/** Pure request/prompt assembly for candidate discovery and verification stages. */
final class CandidateReviewRequestFactory {
    private static final JsonMapper JSON = JsonMapper.builder().build();

    private CandidateReviewRequestFactory() {}

    record DiscoveryRequest(String system, String input) {}

    static DiscoveryRequest discovery(String revision, ProposalContract proposals, String guidelinePrompt,
                                      List<String> primaryIds, List<ReviewInput.Segment> raw,
                                      List<ReviewUnit> units, List<ReviewUnit> targetUnits,
                                      boolean contextLimited) {
        return discovery(revision, proposals, guidelinePrompt, primaryIds, raw, units, targetUnits,
                contextLimited, null);
    }

    static DiscoveryRequest discovery(String revision, ProposalContract proposals,
                                      String guidelinePrompt, List<String> primaryIds, List<ReviewInput.Segment> raw,
                                      List<ReviewUnit> units, List<ReviewUnit> targetUnits,
                                      boolean contextLimited, ExperimentalBatchRendering rendering) {
        String system = proposals.discoverySystem() + guidelinePrompt;
        // Keep the original map construction and insertion sequence byte-for-byte compatible
        // with CandidateReviewEngine before extraction; only ownership moves to this factory.
        Map<String, Object> request = new LinkedHashMap<>(Map.of(
                "promptRevision", revision, "primaryIds", primaryIds,
                "raw", CandidateReviewEngine.compact(raw), "windows", CandidateReviewEngine.compactWindows(units),
                "targetWindows", CandidateReviewEngine.compactWindows(targetUnits),
                "contextLimited", contextLimited));
        if (rendering == null) request.put("readingPage", DialogueReadingPage.metadata());
        else {
            request.put("raw", rendering.render(raw));
            request.put("experimentalBatch", ExperimentalBatchRendering.VERSION);
            system = rendering.system(system);
        }
        return new DiscoveryRequest(system, JSON.writeValueAsString(request));
    }

    static String verificationSystem(CandidateReviewEngine.Candidate candidate, int evidenceLimit,
                                     String reference, VerificationContract features) {
        return verificationSystem(candidate, evidenceLimit, reference, features, null, ProposalContract.BASELINE);
    }

    static String verificationSystem(CandidateReviewEngine.Candidate candidate, int evidenceLimit,
                                     String reference, VerificationContract features,
                                     ExperimentalBatchRendering rendering, ProposalContract proposals) {
        String system = proposals.verificationSystem(candidate, evidenceLimit);
        String built = CandidateReviewEngine.verificationSystem(system + reference, features);
        return rendering == null ? built : rendering.system(built);
    }

    static String verification(List<CandidateReviewEngine.Candidate> candidates, String failure,
                               String detail, String contractVersion) {
        return verification(candidates, failure, detail, contractVersion, null, ProposalContract.BASELINE);
    }

    static String verification(List<CandidateReviewEngine.Candidate> candidates, String failure,
                               String detail, String contractVersion, ExperimentalBatchRendering rendering,
                               ProposalContract proposals) {
        Map<String, ReviewInput.Segment> raw = new LinkedHashMap<>();
        candidates.forEach(candidate -> candidate.raw().forEach(segment -> raw.put(segment.id(), segment)));
        Map<String, Object> request = new LinkedHashMap<>();
        request.put("promptRevision", proposals.revision());
        if (contractVersion != null) request.put("verificationContract", contractVersion);
        var orderedRaw = raw.values().stream()
                .sorted(Comparator.comparingLong(ReviewInput.Segment::startMs).thenComparing(ReviewInput.Segment::id)).toList();
        request.put("raw", rendering == null ? CandidateReviewEngine.compact(orderedRaw) : rendering.render(orderedRaw));
        if (rendering != null) request.put("experimentalBatch", ExperimentalBatchRendering.VERSION);
        request.put("candidates", candidates.stream().map(proposals::verificationCandidate).toList());
        if (failure != null) {
            Map<String, Object> repair = new LinkedHashMap<>(Map.of("attempt", 1, "failureCode", failure));
            if (detail != null) repair.put("failureDetail", detail);
            request.put("repair", repair);
        }
        return JSON.writeValueAsString(request);
    }
}
