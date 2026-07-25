package com.jobmonitor.alert.repository;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.jobmonitor.alert.domain.DeliveredAlert;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * Runs the real Flyway migrations against a throwaway Postgres container and
 * verifies the resulting schema — including behavior H2 cannot faithfully
 * reproduce, such as the Postgres unique constraint backing deduplication.
 *
 * <p>Skipped automatically on machines without Docker; CI always runs it.
 */
@DataJpaTest(
        properties = {
            "spring.flyway.enabled=true",
            "spring.jpa.hibernate.ddl-auto=validate",
        })
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers(disabledWithoutDocker = true)
class PostgresMigrationIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16-alpine");

    @Autowired private DeliveredAlertRepository repository;
    @Autowired private JdbcTemplate jdbcTemplate;

    private static DeliveredAlert record(String recipient, String jobKey) {
        return new DeliveredAlert(
                recipient, jobKey, "Acme", "Java Developer", "https://acme.test", Instant.now());
    }

    @Test
    void flywayAppliedTheBaselineMigration() {
        List<String> applied =
                jdbcTemplate.queryForList(
                        "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank",
                        String.class);

        assertThat(applied).contains("1");
    }

    @Test
    void hibernateMappingMatchesTheMigratedSchema() {
        // ddl-auto=validate already checked the mapping at startup; a round-trip
        // proves column types and the identity column work on real Postgres.
        DeliveredAlert saved = repository.saveAndFlush(record("a@example.com", "j1"));

        assertThat(saved.getId()).isNotNull();
        assertThat(repository.findDeliveredJobKeys("a@example.com", List.of("j1", "j2")))
                .containsExactly("j1");
    }

    @Test
    void postgresEnforcesTheDeduplicationConstraint() {
        repository.saveAndFlush(record("b@example.com", "dup"));

        assertThatThrownBy(() -> repository.saveAndFlush(record("b@example.com", "dup")))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void retentionIndexExistsForThePurgeQuery() {
        Integer count =
                jdbcTemplate.queryForObject(
                        "SELECT count(*) FROM pg_indexes "
                                + "WHERE tablename = 'delivered_alerts' "
                                + "AND indexname = 'ix_delivered_alerts_delivered_at'",
                        Integer.class);

        assertThat(count).isEqualTo(1);
    }
}
