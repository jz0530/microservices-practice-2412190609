package com.zjgsu.cyy.service;

import com.zjgsu.cyy.client.TradeClient;
import com.zjgsu.cyy.model.TradeOrder;
import com.zjgsu.cyy.repository.OrderRepository;

import java.util.*;
import com.zjgsu.cyy.messaging.OrderCreated;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final com.zjgsu.cyy.config.OrderSettings settings;
    private final ApplicationEventPublisher events;
    private final TradeClient client;
    private final OrderRepository orders;
    private final OrderAttempts attempts;

    /*
     * client：负责通过 HTTP 调用用户服务、商品服务。
     * orders：负责读写自己的订单数据库。
     */
    public OrderService(TradeClient client, OrderRepository orders, com.zjgsu.cyy.config.OrderSettings settings, ApplicationEventPublisher events, OrderAttempts attempts) {
        this.attempts = attempts;
        this.events = events;
        this.settings = settings;
        this.client = client;
        this.orders = orders;
    }

    public TradeOrder create(String buyerId, String productId) {
        validateId(buyerId);
        validateId(productId);
        if (!settings.enabled()) {
            throw new com.zjgsu.cyy.exception.ApiFailure(
                    org.springframework.http.HttpStatus.SERVICE_UNAVAILABLE,
                    "Ordering temporarily disabled by configuration");
        }
        client.requireUser(buyerId);
        String id = attempts.begin(productId);
        try {
            return attempts.complete(id, () -> writeOrder(id, buyerId, productId));
        } catch (RuntimeException failure) {
            attempts.compensate(id);
            throw failure;
        }
    }

    private TradeOrder writeOrder(String id, String buyerId, String productId) {
        var product = client.reserve(productId, id);
        TradeOrder order = orders.saveAndFlush(
                new TradeOrder(id, buyerId, productId, product.title(), product.price()));
        events.publishEvent(new OrderCreated(UUID.randomUUID().toString(), "OrderCreated", 1,
                order.getCreatedAt().toString(), order.getId(), buyerId, productId,
                order.getProductTitle(), order.getAmount()));
        return order;
    }

    private void validateId(String id) {
        if (id == null || !UUID.fromString(id).toString().equalsIgnoreCase(id))
            throw new IllegalArgumentException("A valid UUID is required");
    }

    public List<TradeOrder> list() {
        return orders.findAll();
    }

    public TradeOrder find(String id) {
        return orders.findById(id).orElseThrow(() -> new NoSuchElementException("Order not found"));
    }
}
