-- Datos base que necesita cualquier instalación (demo o real).
-- La tarifa es la de la tarjeta de control de la comisión; el administrador
-- puede registrar otra desde la pantalla Tarifa.
SET NAMES utf8mb4;

INSERT INTO roles (id, name) VALUES (1, 'admin'), (2, 'cajero');

INSERT INTO tariffs (id, base_fee, base_m3, extra_m3_price, step_from_m3, step_m3, step_increase, valid_from, created_by) VALUES
  (1, 50.00, 10, 5.00, 30, 10, 1.00, '2025-01-01', NULL);
