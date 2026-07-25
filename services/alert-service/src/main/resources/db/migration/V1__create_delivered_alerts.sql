-- Delivery ledger for job alerts.
--
-- The unique constraint on (recipient, job_key) is the idempotency guarantee:
-- the upstream pipeline can resubmit a batch and the recipient still receives
-- each posting at most once.

CREATE TABLE delivered_alerts (
    id           BIGSERIAL PRIMARY KEY,
    recipient    VARCHAR(320)  NOT NULL,
    job_key      VARCHAR(512)  NOT NULL,
    company      VARCHAR(255)  NOT NULL,
    title        VARCHAR(512)  NOT NULL,
    url          VARCHAR(1024) NOT NULL,
    delivered_at TIMESTAMP     NOT NULL,

    CONSTRAINT uq_delivered_alerts_recipient_job UNIQUE (recipient, job_key)
);

-- Retention purge deletes by age.
CREATE INDEX ix_delivered_alerts_delivered_at ON delivered_alerts (delivered_at);
