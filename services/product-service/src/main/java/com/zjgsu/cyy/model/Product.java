package com.zjgsu.cyy.model;
import jakarta.persistence.*;
import java.math.BigDecimal;

@Entity
@Table(name = "products")
public class Product {
    @Id @Column(length=36) private String id;
    @Column(nullable=false, length=120) private String title;
    @Column(nullable=false, length=2000) private String description;
    @Column(nullable=false, precision=12, scale=2) private BigDecimal price;
    @Column(nullable=false, length=24) private String status;
    @Column(length = 36) private String reservationId;
    protected Product() {}
    public Product(String id, String title, String description, BigDecimal price, String status) {
        this.id=id; this.title=title; this.description=description; this.price=price; this.status=status;
    }
    public String id() { return id; }
    public String getId() { return id; }
    public String title() { return title; }
    public String description() { return description; }
    public BigDecimal price() { return price; }
    public String status() { return status; }
    public boolean reservedBy(String reservationId) {
        return "RESERVED".equals(status) && reservationId != null && reservationId.equals(this.reservationId);
    }

    public void reserve(String reservationId) {
        status = "RESERVED";
        this.reservationId = reservationId;
    }

    public void release() {
        status = "AVAILABLE";
        reservationId = null;
    }
}
