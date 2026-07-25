package com.jobmonitor.alert.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.jobmonitor.alert.config.AlertProperties;
import com.jobmonitor.alert.domain.DeliveredAlert;
import com.jobmonitor.alert.repository.DeliveredAlertRepository;
import com.jobmonitor.alert.web.dto.AlertDispatchRequest;
import com.jobmonitor.alert.web.dto.AlertDispatchResponse;
import com.jobmonitor.alert.web.dto.JobAlertItem;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Captor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class AlertDispatchServiceTest {

    private static final Instant NOW = Instant.parse("2026-07-25T09:00:00Z");
    private static final String RECIPIENT = "dev@example.com";

    @Mock private DeliveredAlertRepository repository;
    @Mock private EmailSender emailSender;

    @Captor private ArgumentCaptor<List<JobAlertItem>> sentJobs;

    private AlertDispatchService service;
    private SimpleMeterRegistry meterRegistry;

    @BeforeEach
    void setUp() {
        meterRegistry = new SimpleMeterRegistry();
        service =
                new AlertDispatchService(
                        repository,
                        emailSender,
                        new AlertProperties("alerts@example.com", 90, "test-key"),
                        Clock.fixed(NOW, ZoneOffset.UTC),
                        meterRegistry);
    }

    private static JobAlertItem job(String key) {
        return new JobAlertItem(
                key, "Acme", "Java Developer", "https://acme.test/jobs/" + key, "Austin, TX", "greenhouse");
    }

    @Nested
    @DisplayName("first-time delivery")
    class FirstTimeDelivery {

        @Test
        void sendsAllPostingsWhenNoneWereDeliveredBefore() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());

            AlertDispatchResponse response =
                    service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("b")), false));

            assertThat(response.received()).isEqualTo(2);
            assertThat(response.sent()).isEqualTo(2);
            assertThat(response.suppressed()).isZero();
            verify(emailSender).sendJobAlert(eq(RECIPIENT), sentJobs.capture());
            assertThat(sentJobs.getValue()).extracting(JobAlertItem::jobKey).containsExactly("a", "b");
        }

        @Test
        void recordsSentAndSuppressedMetrics() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of("a"));

            service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("b")), false));

            assertThat(meterRegistry.counter("alerts.postings.sent").count()).isEqualTo(1.0);
            assertThat(meterRegistry.counter("alerts.postings.suppressed").count()).isEqualTo(1.0);
        }

        @Test
        void persistsOneRecordPerDeliveredPosting() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());

            service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("b")), false));

            ArgumentCaptor<List<DeliveredAlert>> saved = ArgumentCaptor.captor();
            verify(repository).saveAll(saved.capture());
            assertThat(saved.getValue())
                    .hasSize(2)
                    .allSatisfy(record -> assertThat(record.getDeliveredAt()).isEqualTo(NOW));
        }
    }

    @Nested
    @DisplayName("deduplication")
    class Deduplication {

        @Test
        void suppressesPostingsAlreadyDeliveredToThisRecipient() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of("a"));

            AlertDispatchResponse response =
                    service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("b")), false));

            assertThat(response.sent()).isEqualTo(1);
            assertThat(response.suppressed()).isEqualTo(1);
            assertThat(response.suppressedJobKeys()).containsExactly("a");
            verify(emailSender).sendJobAlert(eq(RECIPIENT), sentJobs.capture());
            assertThat(sentJobs.getValue()).extracting(JobAlertItem::jobKey).containsExactly("b");
        }

        @Test
        void collapsesDuplicateKeysWithinASingleBatch() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());

            AlertDispatchResponse response =
                    service.dispatch(
                            new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("a"), job("b")), false));

            assertThat(response.received()).isEqualTo(3);
            assertThat(response.sent()).isEqualTo(2);
            assertThat(response.suppressed()).isEqualTo(1);
        }

        @Test
        void sendsNoEmailWhenEverythingWasAlreadyDelivered() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of("a", "b"));

            AlertDispatchResponse response =
                    service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a"), job("b")), false));

            assertThat(response.sent()).isZero();
            assertThat(response.suppressed()).isEqualTo(2);
            verifyNoInteractions(emailSender);
            verify(repository, never()).saveAll(any());
        }

        @Test
        void treatsRecipientAddressCaseInsensitively() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());

            service.dispatch(new AlertDispatchRequest("Dev@Example.COM", List.of(job("a")), false));

            verify(repository).findDeliveredJobKeys(RECIPIENT, Set.of("a"));
            verify(emailSender).sendJobAlert(RECIPIENT, List.of(job("a")));
        }
    }

    @Nested
    @DisplayName("dry run")
    class DryRun {

        @Test
        void reportsWhatWouldBeSentWithoutSendingOrRecording() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());

            AlertDispatchResponse response =
                    service.dispatch(new AlertDispatchRequest(RECIPIENT, List.of(job("a")), true));

            assertThat(response.dryRun()).isTrue();
            assertThat(response.sent()).isEqualTo(1);
            verifyNoInteractions(emailSender);
            verify(repository, never()).saveAll(any());
        }
    }

    @Nested
    @DisplayName("delivery failure")
    class DeliveryFailure {

        @Test
        void doesNotRecordDeliveryWhenTheTransportFails() {
            when(repository.findDeliveredJobKeys(anyString(), any())).thenReturn(Set.of());
            doThrow(new AlertDeliveryException("smtp down", new RuntimeException()))
                    .when(emailSender)
                    .sendJobAlert(anyString(), any());

            assertThatThrownBy(
                            () ->
                                    service.dispatch(
                                            new AlertDispatchRequest(RECIPIENT, List.of(job("a")), false)))
                    .isInstanceOf(AlertDeliveryException.class);

            // Critical: recording here would permanently suppress a posting that was never sent.
            verify(repository, never()).saveAll(any());
        }
    }
}
