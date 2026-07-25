package com.jobmonitor.alert.repository;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.jobmonitor.alert.domain.DeliveredAlert;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.context.ActiveProfiles;

@DataJpaTest
@ActiveProfiles("test")
class DeliveredAlertRepositoryTest {

    private static final Instant NOW = Instant.parse("2026-07-25T09:00:00Z");

    @Autowired private DeliveredAlertRepository repository;

    private DeliveredAlert record(String recipient, String jobKey, Instant at) {
        return new DeliveredAlert(recipient, jobKey, "Acme", "Java Developer", "https://acme.test", at);
    }

    @Test
    void findsOnlyTheKeysAlreadyDeliveredToThatRecipient() {
        repository.saveAll(
                List.of(record("a@example.com", "j1", NOW), record("b@example.com", "j2", NOW)));

        Set<String> delivered =
                repository.findDeliveredJobKeys("a@example.com", List.of("j1", "j2", "j3"));

        assertThat(delivered).containsExactly("j1");
    }

    @Test
    void allowsTheSameJobForDifferentRecipients() {
        repository.saveAll(
                List.of(record("a@example.com", "j1", NOW), record("b@example.com", "j1", NOW)));

        assertThat(repository.findAll()).hasSize(2);
    }

    @Test
    void rejectsDuplicateJobForTheSameRecipient() {
        repository.saveAndFlush(record("a@example.com", "j1", NOW));

        assertThatThrownBy(() -> repository.saveAndFlush(record("a@example.com", "j1", NOW)))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void purgesOnlyRecordsOlderThanTheCutoff() {
        repository.saveAll(
                List.of(
                        record("a@example.com", "old", NOW.minus(120, ChronoUnit.DAYS)),
                        record("a@example.com", "recent", NOW.minus(5, ChronoUnit.DAYS))));

        long removed = repository.deleteByDeliveredAtBefore(NOW.minus(90, ChronoUnit.DAYS));

        assertThat(removed).isEqualTo(1);
        assertThat(repository.findAll()).extracting(DeliveredAlert::getJobKey).containsExactly("recent");
    }
}
