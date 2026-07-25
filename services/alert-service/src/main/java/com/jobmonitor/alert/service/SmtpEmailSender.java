package com.jobmonitor.alert.service;

import com.jobmonitor.alert.config.AlertProperties;
import com.jobmonitor.alert.web.dto.JobAlertItem;
import jakarta.mail.internet.MimeMessage;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.mail.MailException;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.MimeMessageHelper;
import org.springframework.stereotype.Component;
import org.thymeleaf.TemplateEngine;
import org.thymeleaf.context.Context;

@Component
public class SmtpEmailSender implements EmailSender {

    private static final Logger log = LoggerFactory.getLogger(SmtpEmailSender.class);

    private final JavaMailSender mailSender;
    private final TemplateEngine templateEngine;
    private final AlertProperties properties;

    public SmtpEmailSender(
            JavaMailSender mailSender, TemplateEngine templateEngine, AlertProperties properties) {
        this.mailSender = mailSender;
        this.templateEngine = templateEngine;
        this.properties = properties;
    }

    @Override
    public void sendJobAlert(String recipient, List<JobAlertItem> jobs) {
        Context context = new Context();
        context.setVariable("jobs", jobs);
        context.setVariable("count", jobs.size());

        try {
            MimeMessage message = mailSender.createMimeMessage();
            MimeMessageHelper helper = new MimeMessageHelper(message, "UTF-8");
            helper.setFrom(properties.from());
            helper.setTo(recipient);
            helper.setSubject(subjectFor(jobs));
            helper.setText(templateEngine.process("job-alert", context), true);
            mailSender.send(message);
            log.info("Delivered {} job alert(s) to {}", jobs.size(), recipient);
        } catch (MailException | jakarta.mail.MessagingException exc) {
            throw new AlertDeliveryException("Failed to send job alert email", exc);
        }
    }

    private String subjectFor(List<JobAlertItem> jobs) {
        if (jobs.size() == 1) {
            JobAlertItem only = jobs.getFirst();
            return "New role: %s at %s".formatted(only.title(), only.company());
        }
        return "%d new job openings".formatted(jobs.size());
    }
}
