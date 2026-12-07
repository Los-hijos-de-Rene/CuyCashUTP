-- Filas EXACTAS por tabla del esquema public, en CSV (tabla,filas).
-- Lo usa el simulacro de restauración: el conteo del origen al respaldar debe
-- coincidir con el de la base restaurada. Solo lectura.
\pset format csv
\pset tuples_only on
SELECT table_name,
       (xpath('/row/c/text()',
              query_to_xml(format('SELECT count(*) AS c FROM %I.%I', table_schema, table_name),
                           false, true, '')))[1]::text::bigint AS filas
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name;
