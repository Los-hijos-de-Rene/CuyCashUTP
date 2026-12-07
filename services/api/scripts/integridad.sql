-- Integridad del dinero tras una restauración. Devuelve UNA fila con tres
-- conteos que deben ser 0 (mismas reglas que monitoreo.sql, consultas 6 y 7).
-- Solo lectura.
\pset format csv
\pset tuples_only on
WITH descuadre_por_transaccion AS (
    SELECT transaction_id
    FROM ledger_entries
    GROUP BY transaction_id
    HAVING sum(CASE WHEN direccion = 'debito'  THEN monto ELSE 0 END)
        <> sum(CASE WHEN direccion = 'credito' THEN monto ELSE 0 END)
),
saldo_distinto AS (
    SELECT a.id
    FROM accounts a
    LEFT JOIN ledger_entries e ON e.account_id = a.id
    GROUP BY a.id, a.saldo_contable
    HAVING a.saldo_contable
        <> coalesce(sum(CASE WHEN e.direccion = 'credito' THEN e.monto ELSE -e.monto END), 0)
),
total AS (
    -- Partida doble global: la suma de débitos es igual a la de créditos.
    SELECT sum(CASE WHEN direccion = 'debito' THEN monto ELSE -monto END) AS diferencia
    FROM ledger_entries
)
SELECT (SELECT count(*) FROM descuadre_por_transaccion) AS transacciones_descuadradas,
       (SELECT count(*) FROM saldo_distinto)            AS cuentas_con_saldo_distinto,
       coalesce((SELECT diferencia FROM total), 0)      AS diferencia_global_centimos;
