package com.zjgsu.fulfillment;

import feign.FeignException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Set;

import static com.zjgsu.fulfillment.Handoff.State.*;

@Service
class HandoffService {
    private static final Logger log = LoggerFactory.getLogger(HandoffService.class);
    private static final Set<String> LOCATIONS = Set.of("LIBRARY_GATE", "CANTEEN_GATE", "SPORTS_CENTER");
    private final HandoffRepository records;
    private final OrderClient orders;
    private final BookingWriter bookingWriter;

    record Appointment(String location, Instant scheduledAt) {}
    record Result(String orderId, String location, Instant scheduledAt, Handoff.State status, Instant updatedAt) {
        static Result from(Handoff handoff) {
            return new Result(handoff.orderId, handoff.location, handoff.scheduledAt, handoff.state, handoff.updatedAt);
        }
    }

    HandoffService(HandoffRepository records, OrderClient orders, BookingWriter bookingWriter) {
        this.records = records;
        this.orders = orders;
        this.bookingWriter = bookingWriter;
    }

    Result book(String id, String buyer, Appointment request) {
        if (request.location() == null || !LOCATIONS.contains(request.location()) || request.scheduledAt() == null) {
            throw error(HttpStatus.BAD_REQUEST, "Choose a campus location and appointment time");
        }
        Instant scheduled = request.scheduledAt().truncatedTo(ChronoUnit.SECONDS);
        var existing = records.findById(id);
        if (existing.isPresent()) {
            return existingBooking(existing.get(), buyer, request.location(), scheduled);
        }
        Instant now = Instant.now();
        if (!scheduled.isAfter(now) || scheduled.isAfter(now.plus(Duration.ofDays(7)))) {
            throw error(HttpStatus.BAD_REQUEST, "Appointment time must be in the next seven days");
        }
        verifyOrder(id, buyer);
        try {
            // A new entity with an assigned key must use persist. save() would merge an existing row.
            return Result.from(bookingWriter.insert(new Handoff(id, buyer, request.location(), scheduled, now)));
        } catch (DataIntegrityViolationException conflict) {
            var concurrent = records.findById(id).orElseThrow(() -> conflict);
            return existingBooking(concurrent, buyer, request.location(), scheduled);
        }
    }

    private Result existingBooking(Handoff handoff, String buyer, String location, Instant scheduled) {
        requireOwner(handoff, buyer);
        if (handoff.location.equals(location) && handoff.scheduledAt.equals(scheduled)) {
            return Result.from(handoff);
        }
        throw error(HttpStatus.CONFLICT, "An appointment already exists for this order");
    }

    private void verifyOrder(String id, String buyer) {
        OrderClient.OrderSummary order;
        try {
            order = orders.find(id, buyer, "BUYER");
        } catch (FeignException failure) {
            if (failure.status() == 403) throw error(HttpStatus.FORBIDDEN, "Own order only");
            if (failure.status() == 404) throw error(HttpStatus.NOT_FOUND, "Order not found");
            log.warn("Order lookup unavailable orderId={} upstreamStatus={}", id, failure.status());
            throw error(HttpStatus.SERVICE_UNAVAILABLE, "Order service is temporarily unavailable");
        }
        if (order == null || !id.equals(order.id()) || !buyer.equals(order.buyerId())) {
            throw error(HttpStatus.FORBIDDEN, "Own order only");
        }
        if (!"PENDING_PAYMENT".equals(order.status()) && !"PAID".equals(order.status())) {
            throw error(HttpStatus.CONFLICT, "Order status does not allow campus handoff");
        }
    }

    Result find(String id, String buyer, boolean coordinator) {
        Handoff handoff = records.findById(id).orElseThrow(HandoffService::missing);
        if (!coordinator) requireOwner(handoff, buyer);
        return Result.from(handoff);
    }

    @Transactional
    public Result move(String id, String buyer, Handoff.State target) {
        Handoff handoff = records.findForUpdate(id).orElseThrow(HandoffService::missing);
        if (target != COMPLETED) requireOwner(handoff, buyer);
        if (handoff.state == target) return Result.from(handoff);
        Handoff.State required = target == COMPLETED ? CHECKED_IN : BOOKED;
        if (handoff.state != required) throw error(HttpStatus.CONFLICT, "Invalid handoff transition");
        Instant now = Instant.now();
        if (target == CHECKED_IN && now.isBefore(handoff.scheduledAt)) {
            throw error(HttpStatus.CONFLICT, "Appointment has not started");
        }
        handoff.state = target;
        handoff.updatedAt = now.truncatedTo(ChronoUnit.MICROS);
        log.info("Campus handoff orderId={} from={} to={}", id, required, target);
        return Result.from(handoff);
    }

    private static void requireOwner(Handoff handoff, String buyer) {
        if (!handoff.buyerId.equals(buyer)) throw error(HttpStatus.FORBIDDEN, "Own handoff only");
    }

    private static ResponseStatusException missing() {
        return error(HttpStatus.NOT_FOUND, "Campus handoff not found");
    }

    private static ResponseStatusException error(HttpStatus status, String message) {
        return new ResponseStatusException(status, message);
    }
}
