package com.zjgsu.cyy;
import com.zjgsu.cyy.messaging.*;
import org.junit.jupiter.api.Test;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import tools.jackson.databind.json.JsonMapper;
import java.math.BigDecimal;
import static org.mockito.Mockito.*;
import static org.junit.jupiter.api.Assertions.*;

class OrderEventPublisherTests {
    @Test void sendsJsonToBusinessExchange(){
        var rabbit=mock(RabbitTemplate.class);var json=JsonMapper.builder().build();
        var event=event();new OrderEventPublisher(rabbit,json).publish(event);
        verify(rabbit).convertAndSend(MessagingConfig.EXCHANGE,MessagingConfig.ROUTING_KEY,json.writeValueAsString(event));
    }
    @Test void sendFailureDoesNotPretendCommittedOrderRolledBack(){
        var rabbit=mock(RabbitTemplate.class);
        doThrow(new AmqpException("broker offline")).when(rabbit).convertAndSend(anyString(),anyString(),any(Object.class));
        assertDoesNotThrow(()->new OrderEventPublisher(rabbit,JsonMapper.builder().build()).publish(event()));
        verify(rabbit,times(1)).convertAndSend(anyString(),anyString(),any(Object.class));
    }
    OrderCreated event(){return new OrderCreated("11111111-1111-4111-8111-111111111111","OrderCreated",1,
            "2026-12-01T00:00:00Z","22222222-2222-4222-8222-222222222222",
            "33333333-3333-4333-8333-333333333333","44444444-4444-4444-8444-444444444444",
            "Used book",new BigDecimal("25.50"));}
}
