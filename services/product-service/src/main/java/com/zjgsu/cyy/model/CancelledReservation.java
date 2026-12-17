package com.zjgsu.cyy.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

@Entity
@Table(name = "cancelled_reservations")
public class CancelledReservation {
    @Id
    @Column(length = 73)
    private String id;

    protected CancelledReservation() {}

    public CancelledReservation(String id) {
        this.id = id;
    }
}
