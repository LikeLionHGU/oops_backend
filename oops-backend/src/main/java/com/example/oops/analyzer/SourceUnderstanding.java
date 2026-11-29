package com.example.oops.analyzer;

import java.util.*;

/** Historical response/diagnostic DTO only; interpretation and validation live in experiments. */
public record SourceUnderstanding(
        @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
        List<ActReading> acts,
        @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
        List<RelationReading> relations) {
    public SourceUnderstanding { acts = copy(acts); relations = copy(relations); }
    public SourceUnderstanding(List<ActReading> acts) { this(acts,null); }
    public record ActReading(String segmentId, String actType, List<String> contextIds) {
        public ActReading { contextIds = copy(contextIds); }
    }
    public record RelationReading(String segmentId,String actType,String relation,String respondsToId,String about,
                                  List<String> aboutIds,String actionOwner,List<String> ownerIds) {
        public RelationReading { aboutIds=copy(aboutIds); ownerIds=copy(ownerIds); }
    }
    private static <T> List<T> copy(List<T> values) {
        return values == null ? null : Collections.unmodifiableList(new ArrayList<>(values));
    }
}
