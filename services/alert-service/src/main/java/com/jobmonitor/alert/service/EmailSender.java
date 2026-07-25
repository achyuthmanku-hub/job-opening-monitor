package com.jobmonitor.alert.service;

import com.jobmonitor.alert.web.dto.JobAlertItem;
import java.util.List;

/** Delivery transport, kept behind an interface so dispatch logic is testable without SMTP. */
public interface EmailSender {

    void sendJobAlert(String recipient, List<JobAlertItem> jobs);
}
