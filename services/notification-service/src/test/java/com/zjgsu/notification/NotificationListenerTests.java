package com.zjgsu.notification;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import java.math.BigDecimal;
import static org.mockito.Mockito.*;
import static org.junit.jupiter.api.Assertions.*;

class NotificationListenerTests {
    final NotificationService store=mock(NotificationService.class);
    final JsonMapper json=JsonMapper.builder().build();
    final NotificationListener listener=new NotificationListener(store,json);
    final OrderCreated event=new OrderCreated("11111111-1111-4111-8111-111111111111","OrderCreated",1,
            "2026-12-01T00:00:00Z","22222222-2222-4222-8222-222222222222",
            "33333333-3333-4333-8333-333333333333","44444444-4444-4444-8444-444444444444",
            "Used book",new BigDecimal("25.50"));
    @Test void storesValidEvent(){listener.receive(json.writeValueAsString(event));verify(store).store(event);}
    @Test void duplicateIsNotStoredAgain(){
        when(store.exists(event.eventId())).thenReturn(true);
        listener.receive(json.writeValueAsString(event));verify(store,never()).store(any());
    }
    @Test void invalidEventIsRejected(){assertThrows(tools.jackson.core.JacksonException.class,()->listener.receive("{}"));verifyNoInteractions(store);}
    @Test void transientFailurePropagatesForRetry(){
        doThrow(new IllegalStateException("database unavailable")).when(store).store(event);
        assertThrows(IllegalStateException.class,()->listener.receive(json.writeValueAsString(event)));
    }
}
