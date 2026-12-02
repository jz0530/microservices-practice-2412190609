package com.zjgsu.notification;

import jakarta.persistence.*;
@Entity
@Table(name="order_notifications")
public class Notification {
    @Id @Column(length=36) private String eventId;
    @Column(nullable=false, length=36) private String orderId;
    @Column(nullable=false, length=36) private String buyerId;
    @Column(nullable=false, length=500) private String message;
    protected Notification() {}
    public Notification(String eventId, String orderId, String buyerId, String message) {
        this.eventId=eventId;this.orderId=orderId;this.buyerId=buyerId;this.message=message;
    }
    public String getEventId(){return eventId;}
    public String getOrderId(){return orderId;}
    public String getBuyerId(){return buyerId;}
    public String getMessage(){return message;}
}
