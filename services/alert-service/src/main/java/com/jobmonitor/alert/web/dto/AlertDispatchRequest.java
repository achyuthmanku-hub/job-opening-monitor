package com.jobmonitor.alert.web.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import java.util.List;

public record AlertDispatchRequest(
        @NotBlank @Email @Size(max = 320) String recipient,
        @NotEmpty @Size(max = 500) @Valid List<JobAlertItem> jobs,
        boolean dryRun) {}
