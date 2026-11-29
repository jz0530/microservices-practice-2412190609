package com.zjgsu.cyy.controller;

import com.zjgsu.cyy.config.OrderSettings;
import com.zjgsu.cyy.exception.ApiFailure;
import java.lang.management.ManagementFactory;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@RestController
public class OrderConfigController {
    private final OrderSettings settings;
    private final String environment;
    private final String instanceId;

    public OrderConfigController(OrderSettings settings,
            @Value("${spring.profiles.active:dev}") String environment,
            @Value("${INSTANCE_ID:order-service-1}") String instanceId) {
        this.settings = settings;
        this.environment = environment;
        this.instanceId = instanceId;
    }

    // Allowlisted non-sensitive values only. The gateway verifies JWT and rebuilds identity headers.
    @GetMapping("/api/orders/config")
    public Map<String, Object> current(
            @RequestHeader(value="X-User-Role", required=false) String role) {
        if (!"ADMIN".equals(role)) throw new ApiFailure(HttpStatus.FORBIDDEN, "Admin role required");
        return Map.of("dataId", "order-service-" + environment + ".yaml",
                "group", "PERSONAL_CONFIG_" + environment,
                "environment", environment, "instanceId", instanceId,
                "ordersEnabled", settings.enabled(),
                "processStartedAt", ManagementFactory.getRuntimeMXBean().getStartTime());
    }
}
