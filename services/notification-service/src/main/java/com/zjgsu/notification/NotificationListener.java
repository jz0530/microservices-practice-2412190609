package com.zjgsu.notification;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;
import java.time.Instant;
import java.util.UUID;

@Component
public class NotificationListener {
    private static final Logger log=LoggerFactory.getLogger(NotificationListener.class);
    private final NotificationService notifications;
    private final JsonMapper json;
    public NotificationListener(NotificationService notifications, JsonMapper json) {
        this.notifications=notifications;this.json=json;
    }
    @RabbitListener(queues=MessagingConfig.QUEUE)
    public void receive(String payload) {
        OrderCreated event=json.readValue(payload,OrderCreated.class);
        if(event==null || !"OrderCreated".equals(event.eventType()) || event.schemaVersion()!=1
                || event.productTitle()==null || event.productTitle().isBlank() || event.productTitle().length()>120
                || event.amount()==null || event.amount().signum()<=0) {
            throw new IllegalArgumentException("Invalid OrderCreated payload");
        }
        UUID.fromString(event.eventId());UUID.fromString(event.orderId());
        UUID.fromString(event.buyerId());UUID.fromString(event.productId());Instant.parse(event.occurredAt());
        if(notifications.exists(event.eventId())) {
            log.info("DUPLICATE OrderCreated eventId={}",event.eventId());return;
        }
        try {
            notifications.store(event);
            log.info("CONSUMED OrderCreated eventId={} orderId={} buyerId={}",
                    event.eventId(),event.orderId(),event.buyerId());
        } catch(DataIntegrityViolationException failure) {
            if(!notifications.exists(event.eventId())) throw failure;
            log.info("DUPLICATE OrderCreated eventId={}",event.eventId());
        }
        // Other errors propagate: bounded listener retries, then dead-letter routing and error logs.
    }
}
