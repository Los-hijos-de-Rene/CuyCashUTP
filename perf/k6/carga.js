// (a) CARGA NORMAL: tráfico sostenido que se espera en la demo y en uso real
// (un aula usando la app a la vez). 20 VUs durante 5 minutos, con 1 minuto de
// subida y 30 s de bajada. Cada VU es una persona: abre la app, mira saldo y
// movimientos y, a veces, envía S/ 1 o vuelve a ingresar con su PIN.
//
// Umbrales = SLA del proyecto (docs/sla-kpi.md) y meta del curso (sesión 27).
// El envío y el ingreso se miden de punta a punta (incluyen la red hasta
// Render); el tiempo de SERVIDOR del envío, que es el que fija el SLA de
// 200 ms, sale de /metrics y del log (`duration_ms`).
import { sleep } from 'k6';
import { preparar, usarLaApp, resumen } from './lib/cuycash.js';

const VUS = parseInt(__ENV.VUS || '20', 10);

export const options = {
  // Preparar N usuarios en Render Free tarda ~2.5 s por alta (argon2 en 0.1 vCPU).
  setupTimeout: '10m',
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  scenarios: {
    carga: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: VUS },
        { duration: __ENV.SOSTENIDO || '5m', target: VUS },
        { duration: '30s', target: 0 },
      ],
      gracefulRampDown: '30s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{expected_response:true}': ['p(95)<500'],
    'http_req_duration{op:lectura}': ['p(95)<300', 'p(99)<800'],
    'http_req_duration{op:envio}': ['p(95)<1000'],
    'http_req_duration{op:ingreso}': ['p(95)<1500'],
  },
};

export function setup() {
  return preparar();
}

export default function (datos) {
  // 10 % de las visitas envían dinero: unos 15 envíos cada 10 min por usuario,
  // por debajo del tope antienumeración de 20 (services/rate_limit.py).
  usarLaApp(datos, { probEnvio: 0.1, probIngreso: 0.05 });
  sleep(1 + Math.random() * 2);
}

export const handleSummary = resumen('carga');
