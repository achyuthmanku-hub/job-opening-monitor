package com.jobmonitor.alert.web;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.jobmonitor.alert.config.AlertProperties;
import com.jobmonitor.alert.config.ApiKeyAuthFilter;
import com.jobmonitor.alert.config.SecurityConfiguration;
import com.jobmonitor.alert.service.AlertDeliveryException;
import com.jobmonitor.alert.service.AlertDispatchService;
import com.jobmonitor.alert.web.dto.AlertDispatchRequest;
import com.jobmonitor.alert.web.dto.AlertDispatchResponse;
import com.jobmonitor.alert.web.dto.JobAlertItem;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AlertController.class)
@Import(SecurityConfiguration.class)
@EnableConfigurationProperties(AlertProperties.class)
@ActiveProfiles("test")
class AlertControllerTest {

    private static final String API_KEY = "test-key";

    @Autowired private MockMvc mockMvc;
    @Autowired private ObjectMapper objectMapper;

    @MockitoBean private AlertDispatchService dispatchService;

    private static JobAlertItem validJob() {
        return new JobAlertItem(
                "gh:acme:1", "Acme", "Java Developer", "https://acme.test/1", "Austin, TX", "greenhouse");
    }

    private String json(Object body) throws Exception {
        return objectMapper.writeValueAsString(body);
    }

    @Test
    void rejectsRequestsWithoutAnApiKey() throws Exception {
        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(validJob()), false))))
                .andExpect(status().isUnauthorized());

        verifyNoInteractions(dispatchService);
    }

    @Test
    void rejectsRequestsWithAWrongApiKey() throws Exception {
        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, "wrong-key")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(validJob()), false))))
                .andExpect(status().isUnauthorized());

        verifyNoInteractions(dispatchService);
    }

    @Test
    void returns201WhenAnAlertIsSent() throws Exception {
        when(dispatchService.dispatch(any()))
                .thenReturn(new AlertDispatchResponse(1, 1, 0, false, List.of()));

        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(validJob()), false))))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.sent").value(1))
                .andExpect(jsonPath("$.suppressed").value(0));
    }

    @Test
    void returns200WhenEverythingWasSuppressed() throws Exception {
        when(dispatchService.dispatch(any()))
                .thenReturn(new AlertDispatchResponse(1, 0, 1, false, List.of("gh:acme:1")));

        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(validJob()), false))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.sent").value(0))
                .andExpect(jsonPath("$.suppressedJobKeys[0]").value("gh:acme:1"));
    }

    @Test
    void rejectsMalformedRecipientAddress() throws Exception {
        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("not-an-email", List.of(validJob()), false))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.title").value("Invalid alert request"));

        verifyNoInteractions(dispatchService);
    }

    @Test
    void rejectsEmptyJobList() throws Exception {
        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(), false))))
                .andExpect(status().isBadRequest());

        verifyNoInteractions(dispatchService);
    }

    @Test
    void rejectsJobWithBlankRequiredField() throws Exception {
        JobAlertItem invalid =
                new JobAlertItem("", "Acme", "Java Developer", "https://acme.test/1", "Austin, TX", "greenhouse");

        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(invalid), false))))
                .andExpect(status().isBadRequest());

        verifyNoInteractions(dispatchService);
    }

    @Test
    void mapsDeliveryFailureTo502WithoutLeakingInternals() throws Exception {
        when(dispatchService.dispatch(any()))
                .thenThrow(new AlertDeliveryException("smtp: connection refused to 10.0.0.5", new RuntimeException()));

        mockMvc
                .perform(
                        post("/api/v1/alerts")
                                .header(ApiKeyAuthFilter.HEADER, API_KEY)
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(json(new AlertDispatchRequest("dev@example.com", List.of(validJob()), false))))
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.detail").value("The email transport rejected the message. The alert was not recorded."));
    }
}
