package com.jobmonitor.alert.service;

import com.jobmonitor.alert.config.AlertProperties;
import com.jobmonitor.alert.domain.DeliveredAlert;
import com.jobmonitor.alert.repository.DeliveredAlertRepository;
import com.jobmonitor.alert.web.dto.AlertDispatchRequest;
import com.jobmonitor.alert.web.dto.AlertDispatchResponse;
import com.jobmonitor.alert.web.dto.JobAlertItem;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Dispatches job alerts exactly once per recipient.
 *
 * <p>The upstream Python pipeline re-scans the same boards daily and has no reliable
 * memory of what was already emailed, so it can resubmit postings it has already
 * sent. This service is the deduplication boundary.
 */
@Service
public class AlertDispatchService {

    private static final Logger log = LoggerFactory.getLogger(AlertDispatchService.class);

    private final DeliveredAlertRepository repository;
    private final EmailSender emailSender;
    private final AlertProperties properties;
    private final Clock clock;
    private final Counter sentCounter;
    private final Counter suppressedCounter;

    public AlertDispatchService(
            DeliveredAlertRepository repository,
            EmailSender emailSender,
            AlertProperties properties,
            Clock clock,
            MeterRegistry meterRegistry) {
        this.repository = repository;
        this.emailSender = emailSender;
        this.properties = properties;
        this.clock = clock;
        this.sentCounter =
                Counter.builder("alerts.postings.sent")
                        .description("Job postings emailed to recipients")
                        .register(meterRegistry);
        this.suppressedCounter =
                Counter.builder("alerts.postings.suppressed")
                        .description("Job postings suppressed as duplicates")
                        .register(meterRegistry);
    }

    @Transactional
    public AlertDispatchResponse dispatch(AlertDispatchRequest request) {
        String recipient = request.recipient().trim().toLowerCase();
        Map<String, JobAlertItem> unique = deduplicateWithinBatch(request.jobs());

        Set<String> alreadySent = repository.findDeliveredJobKeys(recipient, unique.keySet());

        List<JobAlertItem> toSend = new ArrayList<>();
        List<String> suppressed = new ArrayList<>();
        unique.forEach(
                (jobKey, job) -> {
                    if (alreadySent.contains(jobKey)) {
                        suppressed.add(jobKey);
                    } else {
                        toSend.add(job);
                    }
                });

        int duplicatesInBatch = request.jobs().size() - unique.size();
        if (toSend.isEmpty()) {
            log.info("Nothing new for {}; suppressed {} posting(s)", recipient, suppressed.size());
            suppressedCounter.increment(suppressed.size() + duplicatesInBatch);
            return new AlertDispatchResponse(
                    request.jobs().size(), 0, suppressed.size() + duplicatesInBatch, request.dryRun(), suppressed);
        }

        if (request.dryRun()) {
            log.info("Dry run: would send {} posting(s) to {}", toSend.size(), recipient);
            return new AlertDispatchResponse(
                    request.jobs().size(),
                    toSend.size(),
                    suppressed.size() + duplicatesInBatch,
                    true,
                    suppressed);
        }

        // Record only after the transport accepts the message, so a delivery
        // failure does not permanently suppress these postings.
        emailSender.sendJobAlert(recipient, toSend);
        recordDelivery(recipient, toSend);
        sentCounter.increment(toSend.size());
        suppressedCounter.increment(suppressed.size() + duplicatesInBatch);

        return new AlertDispatchResponse(
                request.jobs().size(),
                toSend.size(),
                suppressed.size() + duplicatesInBatch,
                false,
                suppressed);
    }

    /** Keeps insertion order and the first occurrence when a batch repeats a job key. */
    private Map<String, JobAlertItem> deduplicateWithinBatch(List<JobAlertItem> jobs) {
        Map<String, JobAlertItem> unique = new LinkedHashMap<>();
        for (JobAlertItem job : jobs) {
            unique.putIfAbsent(job.jobKey(), job);
        }
        return unique;
    }

    private void recordDelivery(String recipient, List<JobAlertItem> jobs) {
        Instant now = clock.instant();
        List<DeliveredAlert> records =
                jobs.stream()
                        .map(
                                job ->
                                        new DeliveredAlert(
                                                recipient, job.jobKey(), job.company(), job.title(), job.url(), now))
                        .toList();
        repository.saveAll(records);
    }

    /** Drops delivery records past the retention window so the table does not grow forever. */
    @Transactional
    public long purgeExpiredRecords() {
        Instant cutoff = clock.instant().minus(properties.retentionDays(), ChronoUnit.DAYS);
        long removed = repository.deleteByDeliveredAtBefore(cutoff);
        log.info("Purged {} delivery record(s) older than {}", removed, cutoff);
        return removed;
    }
}
