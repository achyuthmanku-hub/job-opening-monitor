package com.jobmonitor.alert.config;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Authenticates requests by comparing the {@code X-API-Key} header against the
 * configured shared secret.
 *
 * <p>Fails closed: with no key configured, nothing authenticates. The comparison
 * is constant-time so the key cannot be recovered byte-by-byte from timing.
 */
public class ApiKeyAuthFilter extends OncePerRequestFilter {

    public static final String HEADER = "X-API-Key";

    private static final Logger log = LoggerFactory.getLogger(ApiKeyAuthFilter.class);

    private final String expectedKey;

    public ApiKeyAuthFilter(String expectedKey) {
        this.expectedKey = expectedKey == null ? "" : expectedKey.trim();
    }

    @Override
    protected void doFilterInternal(
            HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {
        String provided = request.getHeader(HEADER);
        if (!expectedKey.isEmpty() && provided != null && matches(provided.trim())) {
            var authentication =
                    new UsernamePasswordAuthenticationToken(
                            "pipeline", null, List.of(new SimpleGrantedAuthority("ROLE_PIPELINE")));
            SecurityContextHolder.getContext().setAuthentication(authentication);
        } else if (provided != null) {
            log.warn("Rejected request to {} with invalid API key", request.getRequestURI());
        }
        filterChain.doFilter(request, response);
    }

    private boolean matches(String provided) {
        return MessageDigest.isEqual(
                expectedKey.getBytes(StandardCharsets.UTF_8),
                provided.getBytes(StandardCharsets.UTF_8));
    }
}
