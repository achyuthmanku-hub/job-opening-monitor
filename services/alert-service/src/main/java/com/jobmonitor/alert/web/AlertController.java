package com.jobmonitor.alert.web;

import com.jobmonitor.alert.service.AlertDispatchService;
import com.jobmonitor.alert.web.dto.AlertDispatchRequest;
import com.jobmonitor.alert.web.dto.AlertDispatchResponse;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/alerts")
public class AlertController {

    private final AlertDispatchService dispatchService;

    public AlertController(AlertDispatchService dispatchService) {
        this.dispatchService = dispatchService;
    }

    @PostMapping
    public ResponseEntity<AlertDispatchResponse> dispatch(
            @Valid @RequestBody AlertDispatchRequest request) {
        AlertDispatchResponse response = dispatchService.dispatch(request);
        HttpStatus status = response.sent() > 0 ? HttpStatus.CREATED : HttpStatus.OK;
        return ResponseEntity.status(status).body(response);
    }

    @PostMapping("/purge")
    public ResponseEntity<PurgeResponse> purge() {
        return ResponseEntity.ok(new PurgeResponse(dispatchService.purgeExpiredRecords()));
    }

    public record PurgeResponse(long removed) {}
}
