// Cliente mínimo de la API de CuyCash para k6.
//
// Usuarios SINTÉTICOS: DNI 000020NN, reservados para pruebas de carga (no son
// de RENIEC). El PIN llega por K6_PIN y nunca se escribe en el repositorio ni
// en el reporte. Cada usuario usa siempre el mismo X-Device-Id, así que tras el
// registro su teléfono es "de confianza" y el ingreso no pide OTP.
import http from 'k6/http';
import { check, fail } from 'k6';
import { uuidv4 } from 'https://jslib.k6.io/k6-utils/1.4.0/index.js';

export const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8001').replace(/\/$/, '');
export const PIN = __ENV.K6_PIN || '';
// Primer DNI del bloque reservado y cuántos usuarios se preparan.
const DNI_BASE = parseInt(__ENV.DNI_BASE || '2001', 10);
export const USUARIOS = parseInt(__ENV.USUARIOS || '20', 10);
// Saldo mínimo que se garantiza a cada usuario antes de empezar (céntimos).
const SALDO_MINIMO = 50000;

export function dniDe(i) {
  return String(DNI_BASE + i).padStart(8, '0');
}

function dispositivoDe(dni) {
  return `k6-carga-${dni}`;
}

export function cabeceras(usuario, extra) {
  const h = {
    'Content-Type': 'application/json',
    'X-Device-Id': dispositivoDe(usuario.dni),
    'X-Device-Name': 'k6|carga',
    // Mismo id en k6 y en el log de Render: se puede buscar una petición lenta.
    'X-Request-ID': `k6-${uuidv4()}`,
  };
  if (usuario.token) h.Authorization = `Bearer ${usuario.token}`;
  return Object.assign(h, extra || {});
}

// Ingreso con PIN desde el teléfono de confianza: una sola petición.
export function ingresar(usuario, tags) {
  const r = http.post(
    `${BASE_URL}/v1/auth/authenticate`,
    JSON.stringify({ identifier: usuario.dni, pin: PIN }),
    { headers: cabeceras({ dni: usuario.dni }), tags: Object.assign({ op: 'ingreso' }, tags) },
  );
  const ok = check(r, { 'ingreso 200 con sesión': (x) => x.status === 200 && x.json('result') === 'session' });
  return ok ? r.json('session_token') : null;
}

// Prepara (o reutiliza) un usuario: registro si no existe, ingreso si ya existe.
function prepararUsuario(i) {
  const dni = dniDe(i);
  const alta = http.post(
    `${BASE_URL}/v1/auth/register`,
    JSON.stringify({
      dni,
      nombres: 'Carga',
      apellidos: `Sintetico ${i + 1}`,
      email: `cuycash-carga-${dni}@example.org`,
      pin: PIN,
    }),
    {
      headers: cabeceras({ dni }),
      tags: { op: 'preparacion' },
      // Un 400 IDENTIFIER_TAKEN es lo esperado al reutilizar usuarios: no es un error.
      responseCallback: http.expectedStatuses(201, 400),
    },
  );
  let token;
  if (alta.status === 201) {
    token = alta.json('session_token');
  } else if (alta.status === 400 && alta.json('code') === 'IDENTIFIER_TAKEN') {
    token = ingresar({ dni }, { op: 'preparacion' });
  }
  if (!token) fail(`no se pudo preparar el usuario ${dni}: HTTP ${alta.status}`);

  const usuario = { dni, token };
  const cuentas = http.get(`${BASE_URL}/v1/accounts`, { headers: cabeceras(usuario), tags: { op: 'preparacion' } });
  const cuenta = cuentas.json('cuentas.0');
  if (cuenta.saldo_disponible < SALDO_MINIMO) {
    http.post(
      `${BASE_URL}/v1/topups`,
      JSON.stringify({ cuenta_id: cuenta.id, monto_centimos: 100000, idempotency_key: `k6-recarga-${uuidv4()}` }),
      { headers: cabeceras(usuario), tags: { op: 'preparacion' } },
    );
  }
  usuario.cuenta = cuenta.id;
  return usuario;
}

export function preparar() {
  if (!PIN) fail('Falta K6_PIN (el PIN de los usuarios sintéticos).');
  const salud = http.get(`${BASE_URL}/health`, { tags: { op: 'preparacion' }, timeout: '90s' });
  if (salud.status !== 200) fail(`/health respondió ${salud.status}`);
  const usuarios = [];
  for (let i = 0; i < USUARIOS; i++) usuarios.push(prepararUsuario(i));
  return { usuarios, version: salud.json('version') };
}

// Una "sesión de uso" de la app: lo que hace alguien al abrirla.
export function usarLaApp(datos, opciones) {
  const n = datos.usuarios.length;
  const i = (__VU - 1) % n;
  const yo = datos.usuarios[i];
  const otro = datos.usuarios[(i + 1) % n];

  const inicio = http.get(`${BASE_URL}/v1/accounts`, { headers: cabeceras(yo), tags: { op: 'lectura' } });
  check(inicio, { 'cuentas 200': (r) => r.status === 200 });

  const ultimos = http.get(`${BASE_URL}/v1/movements?limit=5`, { headers: cabeceras(yo), tags: { op: 'lectura' } });
  check(ultimos, { 'últimos movimientos 200': (r) => r.status === 200 });

  const detalle = http.get(`${BASE_URL}/v1/accounts/${yo.cuenta}/movements`, {
    headers: cabeceras(yo),
    tags: { op: 'lectura' },
  });
  check(detalle, { 'movimientos de la cuenta 200': (r) => r.status === 200 });

  if (Math.random() < opciones.probEnvio) {
    const envio = http.post(
      `${BASE_URL}/v1/transfers`,
      JSON.stringify({
        cuenta_origen_id: yo.cuenta,
        cuenta_destino_id: otro.cuenta,
        monto_centimos: 100,
        motivo: 'k6',
        pin: PIN,
        idempotency_key: `k6-${uuidv4()}`,
      }),
      { headers: cabeceras(yo), tags: { op: 'envio' } },
    );
    check(envio, { 'envío 201': (r) => r.status === 201 });
  }

  if (Math.random() < opciones.probIngreso) {
    ingresar(yo, {});
  }
}

// Resumen en JSON (para la tabla del informe) y en texto en la consola.
export function resumen(nombre) {
  return function (data) {
    const salida = __ENV.SALIDA || 'resultados';
    return {
      [`${salida}/${nombre}-resumen.json`]: JSON.stringify(data, null, 2),
      stdout: textoResumen(data),
    };
  };
}

function textoResumen(data) {
  const m = data.metrics;
  const fila = (etiqueta, clave) => {
    const v = m[clave] && m[clave].values;
    if (!v || (v.max === 0 && v.avg === 0)) return `${etiqueta.padEnd(34)} sin muestras\n`;
    return `${etiqueta.padEnd(34)} media ${v.avg.toFixed(0)} ms · p95 ${v['p(95)'].toFixed(0)} ms · p99 ${v['p(99)'].toFixed(0)} ms · máx ${v.max.toFixed(0)} ms\n`;
  };
  const reqs = m.http_reqs ? m.http_reqs.values : { count: 0, rate: 0 };
  const err = m.http_req_failed ? m.http_req_failed.values.rate * 100 : 0;
  const vus = m.vus_max ? m.vus_max.values.max : 0;
  return (
    '\n── CuyCash · resumen k6 ──\n' +
    fila('Todas las peticiones', 'http_req_duration{expected_response:true}') +
    fila('Lecturas (cuentas, movimientos)', 'http_req_duration{op:lectura}') +
    fila('Envío de dinero', 'http_req_duration{op:envio}') +
    fila('Ingreso con PIN', 'http_req_duration{op:ingreso}') +
    `Peticiones: ${reqs.count} · ${reqs.rate.toFixed(1)} RPS · errores HTTP ${err.toFixed(2)} % · VUs máx ${vus}\n`
  );
}
