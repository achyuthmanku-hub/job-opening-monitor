package com.jobmonitor.alert.web.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * A single posting to alert on.
 *
 * @param jobKey stable identifier from the upstream pipeline; the deduplication key
 */
public record JobAlertItem(
        @NotBlank @Size(max = 512) String jobKey,
        @NotBlank @Size(max = 255) String company,
        @NotBlank @Size(max = 512) String title,
        @NotBlank @Size(max = 1024) String url,
        @Size(max = 512) String location,
        @Size(max = 128) String source) {

    public String locationOrEmpty() {
        return location == null ? "" : location;
    }

    public String sourceOrEmpty() {
        return source == null ? "" : source;
    }
}
