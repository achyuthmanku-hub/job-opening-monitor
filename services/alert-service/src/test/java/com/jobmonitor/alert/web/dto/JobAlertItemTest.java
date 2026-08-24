package com.jobmonitor.alert.web.dto;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class JobAlertItemTest {

    @Test
    void emailSafeUrlEncodesWorkdayDoubleHyphens() {
        JobAlertItem job =
                new JobAlertItem(
                        "wd:geico:1",
                        "GEICO",
                        "Senior Software Engineer",
                        "https://geico.wd1.myworkdayjobs.com/External/job/Richardson-TX/"
                                + "Senior-Software-Engineer---Underwriting-Engineering--Hybrid-_R0065369",
                        "Richardson, TX",
                        "workday");

        String href = job.emailSafeUrl();

        assertThat(href).doesNotContain("--");
        assertThat(href).contains("%2D%2D%2D");
        assertThat(href).startsWith("https://geico.wd1.myworkdayjobs.com/External/job/");
    }
}
