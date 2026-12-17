package com.zjgsu.fulfillment;

import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import static com.zjgsu.fulfillment.Handoff.State.*;

@RestController
@RequestMapping("/api/handoffs/{orderId}")
class HandoffController {
    private final HandoffService service;

    HandoffController(HandoffService service) {
        this.service = service;
    }

    @PutMapping
    HandoffService.Result book(@PathVariable UUID orderId,
            @RequestHeader(value = "X-User-Role", required = false) String role,
            @RequestHeader(value = "X-Buyer-Id", required = false) String buyer,
            @RequestBody HandoffService.Appointment appointment) {
        return service.book(orderId.toString(), requireBuyer(role, buyer), appointment);
    }

    @GetMapping
    HandoffService.Result find(@PathVariable UUID orderId,
            @RequestHeader(value = "X-User-Role", required = false) String role,
            @RequestHeader(value = "X-Buyer-Id", required = false) String buyer) {
        boolean coordinator = "ADMIN".equals(role);
        return service.find(orderId.toString(), coordinator ? null : requireBuyer(role, buyer), coordinator);
    }

    @PostMapping("/check-in")
    HandoffService.Result checkIn(@PathVariable UUID orderId,
            @RequestHeader(value = "X-User-Role", required = false) String role,
            @RequestHeader(value = "X-Buyer-Id", required = false) String buyer) {
        return service.move(orderId.toString(), requireBuyer(role, buyer), CHECKED_IN);
    }

    @PostMapping("/cancel")
    HandoffService.Result cancel(@PathVariable UUID orderId,
            @RequestHeader(value = "X-User-Role", required = false) String role,
            @RequestHeader(value = "X-Buyer-Id", required = false) String buyer) {
        return service.move(orderId.toString(), requireBuyer(role, buyer), CANCELLED);
    }

    @PostMapping("/complete")
    HandoffService.Result complete(@PathVariable UUID orderId,
            @RequestHeader(value = "X-User-Role", required = false) String role) {
        if (!"ADMIN".equals(role)) throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Coordinator required");
        return service.move(orderId.toString(), null, COMPLETED);
    }

    private static String requireBuyer(String role, String buyer) {
        if (!"BUYER".equals(role) || buyer == null || buyer.isBlank()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Buyer identity required");
        }
        return buyer;
    }
}
