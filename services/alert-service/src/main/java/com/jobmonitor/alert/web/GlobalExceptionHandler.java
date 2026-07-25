package com.jobmonitor.alert.web;

import com.jobmonitor.alert.service.AlertDeliveryException;
import java.net.URI;
import java.util.stream.Collectors;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/** Maps exceptions to RFC 7807 problem responses without leaking internals. */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ProblemDetail handleValidation(MethodArgumentNotValidException exc) {
        String details =
                exc.getBindingResult().getFieldErrors().stream()
                        .map(error -> "%s %s".formatted(error.getField(), error.getDefaultMessage()))
                        .collect(Collectors.joining("; "));

        ProblemDetail problem = ProblemDetail.forStatus(HttpStatus.BAD_REQUEST);
        problem.setType(URI.create("https://jobmonitor.dev/problems/validation"));
        problem.setTitle("Invalid alert request");
        problem.setDetail(details);
        return problem;
    }

    @ExceptionHandler(AlertDeliveryException.class)
    public ProblemDetail handleDeliveryFailure(AlertDeliveryException exc) {
        log.error("Alert delivery failed", exc);

        ProblemDetail problem = ProblemDetail.forStatus(HttpStatus.BAD_GATEWAY);
        problem.setType(URI.create("https://jobmonitor.dev/problems/delivery"));
        problem.setTitle("Alert delivery failed");
        problem.setDetail("The email transport rejected the message. The alert was not recorded.");
        return problem;
    }
}
