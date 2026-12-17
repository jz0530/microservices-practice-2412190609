package com.zjgsu.fulfillment;

import jakarta.persistence.EntityManager;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

@Repository
class BookingWriter {
    private final EntityManager database;

    BookingWriter(EntityManager database) {
        this.database = database;
    }

    @Transactional
    public Handoff insert(Handoff handoff) {
        database.persist(handoff);
        database.flush();
        return handoff;
    }
}
