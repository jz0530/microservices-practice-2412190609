package com.zjgsu.cyy.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import tools.jackson.databind.json.JsonMapper;

@Component
public class OrderEventPublisher {
    private static final Logger log = LoggerFactory.getLogger(OrderEventPublisher.class);
    private final RabbitTemplate rabbit;
    private final JsonMapper json;
    public OrderEventPublisher(RabbitTemplate rabbit, JsonMapper json) {
        this.rabbit = rabbit;
        this.json = json;
    }
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void publish(OrderCreated event) {
        try {
            rabbit.convertAndSend(MessagingConfig.EXCHANGE, MessagingConfig.ROUTING_KEY,
                    json.writeValueAsString(event));
            log.info("SENT OrderCreated eventId={} orderId={} buyerId={}",
                    event.eventId(), event.orderId(), event.buyerId());
        } catch (RuntimeException failure) {
            // The order has committed. Log the failure; never claim that the order rolled back.
            log.error("SEND_FAILED OrderCreated eventId={} orderId={}; order committed, notification not guaranteed",
                    event.eventId(), event.orderId(), failure);
        }
    }
}
