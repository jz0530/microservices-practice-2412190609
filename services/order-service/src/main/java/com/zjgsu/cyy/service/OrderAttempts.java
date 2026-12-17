package com.zjgsu.cyy.service;

import com.zjgsu.cyy.client.TradeClient;
import com.zjgsu.cyy.exception.ApiFailure;
import com.zjgsu.cyy.model.OrderAttempt;
import com.zjgsu.cyy.model.TradeOrder;
import com.zjgsu.cyy.repository.OrderAttemptRepository;
import java.time.Instant;
import java.util.UUID;
import java.util.function.Supplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.PageRequest;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class OrderAttempts {
    private static final Logger log = LoggerFactory.getLogger(OrderAttempts.class);
    private final OrderAttemptRepository attempts;
    private final TradeClient products;
    private final TransactionTemplate transaction;

    public OrderAttempts(OrderAttemptRepository attempts, TradeClient products, PlatformTransactionManager manager) {
        this.attempts = attempts;
        this.products = products;
        this.transaction = new TransactionTemplate(manager);
        this.transaction.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRES_NEW);
    }

    public String begin(String productId) {
        String id = UUID.randomUUID().toString();
        transaction.executeWithoutResult(ignored ->
                attempts.saveAndFlush(new OrderAttempt(id, productId, Instant.now().plusSeconds(60))));
        return id;
    }

    public TradeOrder complete(String id, Supplier<TradeOrder> place) {
        return transaction.execute(ignored -> {
            // Hold the same row lock as the recovery worker until the local outcome is known.
            var attempt = attempts.lock(id).orElseThrow(() ->
                    new ApiFailure(HttpStatus.SERVICE_UNAVAILABLE, "Order attempt already recovered"));
            TradeOrder order = place.get();
            attempts.delete(attempt);
            return order;
        });
    }

    public void compensate(String id) {
        try {
            transaction.executeWithoutResult(ignored -> attempts.lock(id).ifPresent(attempt -> {
                // A committed order removes the attempt in the same transaction.
                // Only a pending attempt can reach this release call.
                try {
                    products.release(attempt.getProductId(), id);
                } catch (RuntimeException failure) {
                    attempt.retryAfter(Instant.now().plusSeconds(30));
                    log.warn("Order compensation deferred attemptId={} productId={}", id, attempt.getProductId());
                    return;
                }
                attempts.delete(attempt);
                log.info("Order compensation acknowledged attemptId={} productId={}", id, attempt.getProductId());
            }));
        } catch (RuntimeException failure) {
            log.warn("Order compensation needs a later attempt attemptId={} error={}", id,
                    failure.getClass().getSimpleName());
        }
    }

    @Scheduled(fixedDelayString = "${trade.orders.recovery-interval-ms:5000}")
    public void recover() {
        for (String id : attempts.findDue(Instant.now(), PageRequest.of(0, 10))) {
            compensate(id);
        }
    }
}
