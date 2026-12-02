package com.zjgsu.notification;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;
public interface NotificationRepository extends JpaRepository<Notification,String> {
    List<Notification> findByBuyerId(String buyerId);
    List<Notification> findByOrderId(String orderId);
}
