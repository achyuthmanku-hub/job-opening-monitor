package com.jobmonitor.alert.repository;

import com.jobmonitor.alert.domain.DeliveredAlert;
import java.time.Instant;
import java.util.Collection;
import java.util.List;
import java.util.Set;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface DeliveredAlertRepository extends JpaRepository<DeliveredAlert, Long> {

    /**
     * Returns the subset of {@code jobKeys} already delivered to this recipient.
     *
     * <p>Projecting to keys in a single {@code IN} query keeps deduplication at one
     * round trip per batch rather than one per posting.
     */
    @Query(
            "select a.jobKey from DeliveredAlert a "
                    + "where a.recipient = :recipient and a.jobKey in :jobKeys")
    Set<String> findDeliveredJobKeys(
            @Param("recipient") String recipient, @Param("jobKeys") Collection<String> jobKeys);

    List<DeliveredAlert> findByRecipientOrderByDeliveredAtDesc(String recipient);

    long deleteByDeliveredAtBefore(Instant cutoff);
}
