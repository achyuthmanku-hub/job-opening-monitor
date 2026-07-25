package com.jobmonitor.alert.web.dto;

import java.util.List;

/**
 * Outcome of a dispatch request.
 *
 * @param received total postings submitted
 * @param sent postings included in the email that was delivered
 * @param suppressed postings skipped because this recipient already received them
 * @param suppressedJobKeys the skipped keys, so the caller can reconcile
 */
public record AlertDispatchResponse(
        int received, int sent, int suppressed, boolean dryRun, List<String> suppressedJobKeys) {}
