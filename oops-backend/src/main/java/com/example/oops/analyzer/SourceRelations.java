package com.example.oops.analyzer;

import java.util.*;

/** Historical raw-ID DTO only; experimental interpretation is not shipped in the server. */
record SourceRelations(List<String> situationIds, List<String> subjectIds, List<String> actionIds,
                       List<String> evaluationIds, List<String> referentIds) {
    SourceRelations {
        situationIds=copy(situationIds); subjectIds=copy(subjectIds); actionIds=copy(actionIds);
        evaluationIds=copy(evaluationIds); referentIds=copy(referentIds);
    }
    private static List<String> copy(List<String> ids) {
        return ids==null?null:Collections.unmodifiableList(new ArrayList<>(ids));
    }
}
