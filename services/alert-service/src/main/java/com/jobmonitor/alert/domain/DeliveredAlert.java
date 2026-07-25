package com.jobmonitor.alert.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import java.time.Instant;

/**
 * Record of a job alert that was successfully emailed.
 *
 * <p>The unique constraint on {@code (recipient, job_key)} is what makes delivery
 * idempotent: the upstream pipeline can retry a batch without the recipient
 * receiving the same posting twice.
 */
@Entity
@Table(
        name = "delivered_alerts",
        uniqueConstraints =
                @UniqueConstraint(
                        name = "uq_delivered_alerts_recipient_job",
                        columnNames = {"recipient", "job_key"}),
        indexes = @Index(name = "ix_delivered_alerts_delivered_at", columnList = "delivered_at"))
public class DeliveredAlert {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 320)
    private String recipient;

    @Column(name = "job_key", nullable = false, length = 512)
    private String jobKey;

    @Column(nullable = false, length = 255)
    private String company;

    @Column(nullable = false, length = 512)
    private String title;

    @Column(nullable = false, length = 1024)
    private String url;

    @Column(name = "delivered_at", nullable = false)
    private Instant deliveredAt;

    protected DeliveredAlert() {
        // Required by JPA.
    }

    public DeliveredAlert(
            String recipient, String jobKey, String company, String title, String url, Instant deliveredAt) {
        this.recipient = recipient;
        this.jobKey = jobKey;
        this.company = company;
        this.title = title;
        this.url = url;
        this.deliveredAt = deliveredAt;
    }

    public Long getId() {
        return id;
    }

    public String getRecipient() {
        return recipient;
    }

    public String getJobKey() {
        return jobKey;
    }

    public String getCompany() {
        return company;
    }

    public String getTitle() {
        return title;
    }

    public String getUrl() {
        return url;
    }

    public Instant getDeliveredAt() {
        return deliveredAt;
    }
}
