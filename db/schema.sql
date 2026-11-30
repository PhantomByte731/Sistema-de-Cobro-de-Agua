-- =============================================================
-- Sistema de Cobro de Agua Potable - esquema MySQL 8
-- =============================================================
SET NAMES utf8mb4;

CREATE TABLE roles (
    id   TINYINT UNSIGNED PRIMARY KEY,
    name VARCHAR(20) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Usuarios que operan el sistema (administrador y cajero)
CREATE TABLE system_users (
    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    full_name     VARCHAR(100) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role_id       TINYINT UNSIGNED NOT NULL,
    active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Titulares del servicio (padron)
CREATE TABLE customers (
    id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    full_name  VARCHAR(120) NOT NULL,
    phone      VARCHAR(20) NULL,
    active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_customers_name (full_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Tomas de agua; un titular puede tener varias
CREATE TABLE connections (
    id                INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id       INT UNSIGNED NOT NULL,
    connection_number VARCHAR(20) NOT NULL UNIQUE,
    meter_number      VARCHAR(30) NOT NULL UNIQUE,
    initial_reading   INT UNSIGNED NOT NULL DEFAULT 0,
    status            ENUM('activa', 'suspendida') NOT NULL DEFAULT 'activa',
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_connections_customer FOREIGN KEY (customer_id) REFERENCES customers(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Historial de tarifas: cada cargo guarda la tarifa con la que se calculo
CREATE TABLE tariffs (
    id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    base_fee       DECIMAL(10,2) NOT NULL,   -- cuota minima (cubre los primeros base_m3)
    base_m3        INT UNSIGNED  NOT NULL,   -- m3 incluidos en la cuota minima
    extra_m3_price DECIMAL(10,2) NOT NULL,   -- precio por m3 despues de base_m3
    step_from_m3   INT UNSIGNED  NOT NULL DEFAULT 0,      -- desde este m3 el precio sube
    step_m3        INT UNSIGNED  NOT NULL DEFAULT 0,      -- cada cuantos m3 sube (0 = fijo)
    step_increase  DECIMAL(10,2) NOT NULL DEFAULT 0.00,   -- cuanto sube en cada escalon
    valid_from     DATE NOT NULL,
    created_by     INT UNSIGNED NULL,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_tariffs_user FOREIGN KEY (created_by) REFERENCES system_users(id),
    CONSTRAINT chk_tariff_values CHECK (base_fee >= 0 AND extra_m3_price >= 0 AND step_increase >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Lecturas mensuales del medidor (periodo = 'YYYY-MM')
CREATE TABLE readings (
    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    connection_id INT UNSIGNED NOT NULL,
    period        CHAR(7) NOT NULL,
    value_m3      INT UNSIGNED NOT NULL,
    captured_by   INT UNSIGNED NOT NULL,
    captured_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_reading_period UNIQUE (connection_id, period),
    CONSTRAINT fk_readings_connection FOREIGN KEY (connection_id) REFERENCES connections(id),
    CONSTRAINT fk_readings_user FOREIGN KEY (captured_by) REFERENCES system_users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Cargo mensual generado a partir de una lectura
CREATE TABLE charges (
    id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    connection_id  INT UNSIGNED NOT NULL,
    reading_id     INT UNSIGNED NOT NULL UNIQUE,
    period         CHAR(7) NOT NULL,
    consumption_m3 INT UNSIGNED NOT NULL,
    amount         DECIMAL(10,2) NOT NULL,
    tariff_id      INT UNSIGNED NOT NULL,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_charge_period UNIQUE (connection_id, period),
    CONSTRAINT fk_charges_connection FOREIGN KEY (connection_id) REFERENCES connections(id),
    CONSTRAINT fk_charges_reading FOREIGN KEY (reading_id) REFERENCES readings(id),
    CONSTRAINT fk_charges_tariff FOREIGN KEY (tariff_id) REFERENCES tariffs(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Pagos (totales o parciales). El folio del recibo es el id.
CREATE TABLE payments (
    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    connection_id INT UNSIGNED NOT NULL,
    amount        DECIMAL(10,2) NOT NULL,
    paid_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    received_by   INT UNSIGNED NOT NULL,
    notes         VARCHAR(200) NULL,
    INDEX idx_payments_paid_at (paid_at),
    CONSTRAINT fk_payments_connection FOREIGN KEY (connection_id) REFERENCES connections(id),
    CONSTRAINT fk_payments_user FOREIGN KEY (received_by) REFERENCES system_users(id),
    CONSTRAINT chk_payment_amount CHECK (amount > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Saldo por toma: total cargado - total pagado
CREATE VIEW connection_balances AS
SELECT c.id AS connection_id,
       COALESCE(ch.total, 0)                         AS total_charged,
       COALESCE(p.total, 0)                          AS total_paid,
       COALESCE(ch.total, 0) - COALESCE(p.total, 0)  AS balance
FROM connections c
LEFT JOIN (SELECT connection_id, SUM(amount) AS total FROM charges  GROUP BY connection_id) ch
       ON ch.connection_id = c.id
LEFT JOIN (SELECT connection_id, SUM(amount) AS total FROM payments GROUP BY connection_id) p
       ON p.connection_id = c.id;
