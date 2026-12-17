package com.zjgsu.fulfillment;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import java.util.Optional;

interface HandoffRepository extends JpaRepository<Handoff, String> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select h from Handoff h where h.orderId = :orderId")
    Optional<Handoff> findForUpdate(@Param("orderId") String orderId);
}
