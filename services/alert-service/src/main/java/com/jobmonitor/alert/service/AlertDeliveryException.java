package com.jobmonitor.alert.service;

/** Thrown when the email transport rejects or fails to deliver an alert. */
public class AlertDeliveryException extends RuntimeException {

    public AlertDeliveryException(String message, Throwable cause) {
        super(message, cause);
    }
}
