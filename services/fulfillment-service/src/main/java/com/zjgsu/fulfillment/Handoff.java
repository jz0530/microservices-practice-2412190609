package com.zjgsu.fulfillment;

import jakarta.persistence.*;
import java.time.Instant;
import java.time.temporal.ChronoUnit;

@Entity
@Table(name = "campus_handoffs")
class Handoff {
    enum State { BOOKED, CHECKED_IN, COMPLETED, CANCELLED }

    @Id @Column(length = 36)
    String orderId;
    @Column(nullable = false, length = 36, updatable = false)
    String buyerId;
    @Column(nullable = false, length = 30)
    String location;
    @Column(nullable = false)
    Instant scheduledAt;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    State state;
    @Column(nullable = false)
    Instant updatedAt;

    protected Handoff() {}

    Handoff(String orderId, String buyerId, String location, Instant scheduledAt, Instant now) {
        this.orderId = orderId;
        this.buyerId = buyerId;
        this.location = location;
        this.scheduledAt = scheduledAt;
        this.state = State.BOOKED;
        this.updatedAt = now.truncatedTo(ChronoUnit.MICROS);
    }
}
