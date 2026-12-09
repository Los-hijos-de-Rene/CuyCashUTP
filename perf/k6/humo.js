// Humo: 1 VU durante 1 minuto. Confirma que el entorno responde y que los
// usuarios sintéticos están listos antes de una prueba larga.
import { sleep } from 'k6';
import { preparar, usarLaApp, resumen } from './lib/cuycash.js';

export const options = {
  // Preparar N usuarios en Render Free tarda ~2.5 s por alta (argon2 en 0.1 vCPU).
  setupTimeout: '10m',
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  vus: 1,
  duration: __ENV.DURACION || '1m',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{expected_response:true}': ['p(95)<1000'],
    'http_req_duration{op:lectura}': ['p(95)<300'],
    'http_req_duration{op:envio}': ['p(95)<1000'],
    'http_req_duration{op:ingreso}': ['p(95)<1500'],
  },
};

export function setup() {
  return preparar();
}

export default function (datos) {
  usarLaApp(datos, { probEnvio: 0.3, probIngreso: 0.2 });
  sleep(1);
}

export const handleSummary = resumen('humo');
