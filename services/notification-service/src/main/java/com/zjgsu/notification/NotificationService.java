package com.zjgsu.notification;
import jakarta.persistence.EntityManager;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class NotificationService {
    private final EntityManager entities;
    private final NotificationRepository repository;
    public NotificationService(EntityManager entities, NotificationRepository repository) {
        this.entities=entities;this.repository=repository;
    }
    @Transactional
    public void store(OrderCreated event) {
        entities.persist(new Notification(event.eventId(), event.orderId(), event.buyerId(),
                "Order created: " + event.productTitle() + "; amount=" + event.amount()));
        entities.flush();
    }
    @Transactional(readOnly=true)
    public boolean exists(String eventId){return repository.existsById(eventId);}
}
