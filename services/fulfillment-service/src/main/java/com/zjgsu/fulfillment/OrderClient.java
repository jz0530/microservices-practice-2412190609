package com.zjgsu.fulfillment;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;

@FeignClient(name = "order-service")
interface OrderClient {
    record OrderSummary(String id, String buyerId, String status) {}

    @GetMapping("/api/orders/{id}")
    OrderSummary find(@PathVariable("id") String id,
                      @RequestHeader("X-Buyer-Id") String buyer,
                      @RequestHeader("X-User-Role") String role);
}
