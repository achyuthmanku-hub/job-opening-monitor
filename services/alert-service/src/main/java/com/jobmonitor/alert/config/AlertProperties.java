package com.jobmonitor.alert.config;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Positive;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Alert delivery settings.
 *
 * @param from address used as the email sender
 * @param retentionDays how long delivery records are kept for deduplication
 * @param apiKey shared secret callers must present in {@code X-API-Key}; blank
 *     rejects every API request (fail closed) rather than allowing anonymous use
 */
@Validated
@ConfigurationProperties(prefix = "alert")
public record AlertProperties(
        @NotBlank @Email String from, @Positive int retentionDays, String apiKey) {

    public AlertProperties {
        if (retentionDays == 0) {
            retentionDays = 90;
        }
        if (apiKey == null) {
            apiKey = "";
        }
    }
}
