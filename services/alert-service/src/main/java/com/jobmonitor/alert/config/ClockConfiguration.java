package com.jobmonitor.alert.config;

import java.time.Clock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class ClockConfiguration {

    /** Injected rather than using Instant.now() so retention logic is testable. */
    @Bean
    public Clock clock() {
        return Clock.systemUTC();
    }
}
