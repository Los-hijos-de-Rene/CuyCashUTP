// (b) ESTRÉS: subir los usuarios por escalones hasta pasar el punto de
// saturación y ver qué cede primero (latencia, errores o el servicio).
// Escalones de 2 minutos: 10 → 25 → 50 → 75 → 100 → 150 VUs, y bajada.
// Sin pausa entre visitas: cada VU pide lo más rápido que el sistema responda.
//
// Los umbrales NO abortan la prueba: el objetivo es encontrar dónde se rompe.
// El punto de saturación es el primer escalón en que la p95 de lecturas pasa
// de 1 s o los errores pasan del 5 % (se lee en el reporte HTML).
import { sleep } from 'k6';
import { preparar, usarLaApp, resumen } from './lib/cuycash.js';

const TOPE = parseInt(__ENV.VUS_MAX || '150', 10);
const escalon = __ENV.ESCALON || '2m';
const nivel = (f) => Math.max(1, Math.round(TOPE * f));

export const options = {
  // Preparar N usuarios en Render Free tarda ~2.5 s por alta (argon2 en 0.1 vCPU).
  setupTimeout: '10m',
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  scenarios: {
    estres: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '30s', target: nivel(10 / 150) },
        { duration: escalon, target: nivel(10 / 150) },
        { duration: '30s', target: nivel(25 / 150) },
        { duration: escalon, target: nivel(25 / 150) },
        { duration: '30s', target: nivel(50 / 150) },
        { duration: escalon, target: nivel(50 / 150) },
        { duration: '30s', target: nivel(75 / 150) },
        { duration: escalon, target: nivel(75 / 150) },
        { duration: '30s', target: nivel(100 / 150) },
        { duration: escalon, target: nivel(100 / 150) },
        { duration: '30s', target: TOPE },
        { duration: escalon, target: TOPE },
        { duration: '30s', target: 0 },
      ],
      gracefulRampDown: '30s',
    },
  },
  thresholds: {
    http_req_failed: [{ threshold: 'rate<0.05', abortOnFail: false }],
    'http_req_duration{expected_response:true}': ['p(95)<1000'],
    'http_req_duration{op:lectura}': ['p(95)<1000'],
    'http_req_duration{op:envio}': ['p(95)<2000'],
    'http_req_duration{op:ingreso}': ['p(95)<3000'],
  },
};

export function setup() {
  return preparar();
}

export default function (datos) {
  // Pocos envíos: con varios VUs por usuario el tope antienumeración (20 cada
  // 10 min por titular) daría 429, y eso mediría el límite y no la capacidad.
  usarLaApp(datos, { probEnvio: 0.02, probIngreso: 0.02 });
  sleep(0.2);
}

export const handleSummary = resumen('estres');
