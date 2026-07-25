package com.jobmonitor.alert.config;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.core.env.MapPropertySource;
import org.springframework.mock.env.MockEnvironment;

class DatabaseUrlEnvironmentPostProcessorTest {

    private final DatabaseUrlEnvironmentPostProcessor processor =
            new DatabaseUrlEnvironmentPostProcessor();

    private MockEnvironment process(String databaseUrl) {
        MockEnvironment environment = new MockEnvironment();
        if (databaseUrl != null) {
            environment
                    .getPropertySources()
                    .addLast(
                            new MapPropertySource(
                                    "test", java.util.Map.of("DATABASE_URL", databaseUrl)));
        }
        processor.postProcessEnvironment(environment, null);
        return environment;
    }

    @Test
    void convertsManagedPostgresUrlToJdbcWithSeparateCredentials() {
        MockEnvironment env = process("postgresql://jobmonitor:s3cret@db.internal:6543/job_monitor");

        assertThat(env.getProperty("spring.datasource.url"))
                .isEqualTo("jdbc:postgresql://db.internal:6543/job_monitor");
        assertThat(env.getProperty("spring.datasource.username")).isEqualTo("jobmonitor");
        assertThat(env.getProperty("spring.datasource.password")).isEqualTo("s3cret");
    }

    @Test
    void defaultsThePortAndKeepsQueryParameters() {
        MockEnvironment env = process("postgres://u:p@host/db?sslmode=require");

        assertThat(env.getProperty("spring.datasource.url"))
                .isEqualTo("jdbc:postgresql://host:5432/db?sslmode=require");
    }

    @Test
    void leavesJdbcUrlsUntouched() {
        MockEnvironment env = process("jdbc:postgresql://host:5432/db");

        assertThat(env.getProperty("spring.datasource.url")).isNull();
    }

    @Test
    void ignoresMissingOrNonPostgresUrls() {
        assertThat(process(null).getProperty("spring.datasource.url")).isNull();
        assertThat(process("mysql://u:p@host/db").getProperty("spring.datasource.url")).isNull();
    }
}
