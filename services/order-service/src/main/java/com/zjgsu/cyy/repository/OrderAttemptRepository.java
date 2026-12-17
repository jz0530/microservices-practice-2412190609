package com.zjgsu.cyy.repository;

import com.zjgsu.cyy.model.OrderAttempt;
import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;

public interface OrderAttemptRepository extends JpaRepository<OrderAttempt, String> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select a from OrderAttempt a where a.id = :id")
    Optional<OrderAttempt> lock(String id);

    @Query("select a.id from OrderAttempt a where a.recoverAfter <= :now order by a.recoverAfter, a.id")
    List<String> findDue(Instant now, Pageable page);
}
