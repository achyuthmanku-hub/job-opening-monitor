package com.jobmonitor.alert.config;

import java.net.URI;
import java.util.HashMap;
import java.util.Map;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.env.EnvironmentPostProcessor;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

/**
 * Normalizes a Heroku/Render/Railway-style {@code DATABASE_URL}
 * ({@code postgresql://user:pass@host:5432/db}) into the JDBC url plus separate
 * credentials that Spring's datasource expects, so managed-Postgres connection
 * strings work without manual rewriting.
 *
 * <p>Values already in {@code jdbc:} form pass through untouched.
 */
public class DatabaseUrlEnvironmentPostProcessor implements EnvironmentPostProcessor {

    @Override
    public void postProcessEnvironment(
            ConfigurableEnvironment environment, SpringApplication application) {
        String raw = environment.getProperty("DATABASE_URL");
        if (raw == null || raw.isBlank() || raw.startsWith("jdbc:")) {
            return;
        }

        URI uri = URI.create(raw);
        String scheme = uri.getScheme();
        if (scheme == null || !scheme.startsWith("postgres")) {
            return;
        }

        int port = uri.getPort() == -1 ? 5432 : uri.getPort();
        StringBuilder jdbc =
                new StringBuilder("jdbc:postgresql://")
                        .append(uri.getHost())
                        .append(':')
                        .append(port)
                        .append(uri.getPath());
        if (uri.getQuery() != null) {
            jdbc.append('?').append(uri.getQuery());
        }

        Map<String, Object> properties = new HashMap<>();
        properties.put("spring.datasource.url", jdbc.toString());

        String userInfo = uri.getUserInfo();
        if (userInfo != null) {
            int colon = userInfo.indexOf(':');
            if (colon >= 0) {
                properties.put("spring.datasource.username", userInfo.substring(0, colon));
                properties.put("spring.datasource.password", userInfo.substring(colon + 1));
            } else {
                properties.put("spring.datasource.username", userInfo);
            }
        }

        environment
                .getPropertySources()
                .addFirst(new MapPropertySource("normalizedDatabaseUrl", properties));
    }
}
