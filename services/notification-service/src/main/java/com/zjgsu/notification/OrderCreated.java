package com.zjgsu.notification;

import java.math.BigDecimal;

public record OrderCreated(String eventId, String eventType, int schemaVersion,
        String occurredAt, String orderId, String buyerId, String productId,
        String productTitle, BigDecimal amount) {}
