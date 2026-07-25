package com.jobmonitor.alert.config;

import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;

@Configuration
@EnableWebSecurity
public class SecurityConfiguration {

    private static final Logger log = LoggerFactory.getLogger(SecurityConfiguration.class);

    private final AlertProperties properties;

    public SecurityConfiguration(AlertProperties properties) {
        this.properties = properties;
    }

    @PostConstruct
    void warnIfKeyMissing() {
        if (properties.apiKey().isBlank()) {
            log.warn(
                    "ALERT_API_KEY is not set — every /api request will be rejected. "
                            + "Set it and use the same value in the pipeline's X-API-Key header.");
        }
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        return http
                // Stateless API authenticated per-request by a header, so CSRF
                // tokens and sessions have nothing to protect.
                .csrf(csrf -> csrf.disable())
                .sessionManagement(
                        session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(
                        auth ->
                                auth.requestMatchers(
                                                "/actuator/health", "/actuator/info", "/actuator/prometheus")
                                        .permitAll()
                                        .anyRequest()
                                        .authenticated())
                .addFilterBefore(
                        new ApiKeyAuthFilter(properties.apiKey()),
                        UsernamePasswordAuthenticationFilter.class)
                .exceptionHandling(
                        handling ->
                                handling.authenticationEntryPoint(
                                        (request, response, exc) ->
                                                response.sendError(
                                                        HttpStatus.UNAUTHORIZED.value(),
                                                        "Missing or invalid X-API-Key header")))
                .build();
    }
}
