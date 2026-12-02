package com.zjgsu.notification;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/notifications")
public class NotificationController {
    private final NotificationRepository notifications;
    public NotificationController(NotificationRepository notifications){this.notifications=notifications;}
    @GetMapping("/mine")
    public List<Notification> mine(
            @RequestHeader(value="X-Buyer-Id",required=false) String buyer,
            @RequestHeader(value="X-User-Role",required=false) String role) {
        if(!"BUYER".equals(role) || buyer==null || buyer.isBlank())
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        return notifications.findByBuyerId(buyer);
    }
    @GetMapping("/orders/{orderId}")
    public List<Notification> find(@PathVariable String orderId,
            @RequestHeader(value="X-Buyer-Id",required=false) String buyer,
            @RequestHeader(value="X-User-Role",required=false) String role) {
        if(!"ADMIN".equals(role) && !("BUYER".equals(role) && buyer!=null && !buyer.isBlank()))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        var result=notifications.findByOrderId(orderId);
        if(!"ADMIN".equals(role) && result.stream().anyMatch(n->!n.getBuyerId().equals(buyer)))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        return result;
    }
}
