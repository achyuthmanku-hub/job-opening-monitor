package com.jobmonitor.alert.web.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.regex.Pattern;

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

    private static final Pattern DOUBLE_HYPHEN = Pattern.compile("-{2,}");

    public String locationOrEmpty() {
        return location == null ? "" : location;
    }

    public String sourceOrEmpty() {
        return source == null ? "" : source;
    }

    /**
     * Workday slugs use {@code --} for punctuation. Mail clients often truncate
     * auto-links there; encoding the dashes keeps the href intact. Workday still
     * resolves {@code %2D%2D} to the same job page.
     */
    public String emailSafeUrl() {
        if (url == null || url.isBlank()) {
            return "";
        }
        return DOUBLE_HYPHEN.matcher(url).replaceAll(match -> "%2D".repeat(match.group().length()));
    }
}
