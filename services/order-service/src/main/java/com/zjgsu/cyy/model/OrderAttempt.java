package com.zjgsu.cyy.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Index;
import java.time.Instant;

@Entity
@Table(name = "order_attempts", indexes = @Index(name = "idx_attempt_due", columnList = "recover_after"))
public class OrderAttempt {
    @Id
    @Column(length = 36)
    private String id;
    @Column(nullable = false, length = 36)
    private String productId;
    @Column(name = "recover_after", nullable = false)
    private Instant recoverAfter;

    protected OrderAttempt() {}

    public OrderAttempt(String id, String productId, Instant recoverAfter) {
        this.id = id;
        this.productId = productId;
        this.recoverAfter = recoverAfter;
    }

    public String getId() { return id; }
    public String getProductId() { return productId; }

    public void retryAfter(Instant time) {
        recoverAfter = time;
    }
}
