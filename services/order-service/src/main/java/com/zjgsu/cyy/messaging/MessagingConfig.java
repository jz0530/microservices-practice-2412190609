package com.zjgsu.cyy.messaging;

import org.springframework.amqp.core.*;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class MessagingConfig {
    public static final String EXCHANGE = "trade.order.events";
    public static final String QUEUE = "trade.notification.order-created";
    public static final String ROUTING_KEY = "order.created";
    @Bean DirectExchange orderExchange() { return new DirectExchange(EXCHANGE, true, false); }
    @Bean Queue orderCreatedQueue() {
        return QueueBuilder.durable(QUEUE).deadLetterExchange("trade.order.dlx")
                .deadLetterRoutingKey("failed").build();
    }
    @Bean Binding orderBinding() {
        return BindingBuilder.bind(orderCreatedQueue()).to(orderExchange()).with(ROUTING_KEY);
    }
    @Bean DirectExchange deadExchange() { return new DirectExchange("trade.order.dlx", true, false); }
    @Bean Queue deadQueue() { return QueueBuilder.durable("trade.notification.order-created.dead").build(); }
    @Bean Binding deadBinding() { return BindingBuilder.bind(deadQueue()).to(deadExchange()).with("failed"); }
}
