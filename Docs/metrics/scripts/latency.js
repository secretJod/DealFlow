// k6 latency baseline for DealFlow. Usage (see Docs/metrics/baseline.md):
//   k6 run -e BASE_URL=http://127.0.0.1:8000 -e TARGET=listings -e VUS=1 -e ITER=300 latency.js
//   k6 run -e BASE_URL=http://127.0.0.1:8000 -e TARGET=chat     -e VUS=1 -e ITER=30  latency.js
import http from 'k6/http';
import { check } from 'k6';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const TARGET = __ENV.TARGET || 'listings';

// Fixed prompt set so chat runs are comparable across phases (one per intent).
const PROMPTS = [
  'show me phones',            // product_search
  'do you have any bikes?',    // product_search
  'how much is my laptop worth?', // selling_help
  'what is your return policy?',  // policy_search
];

export const options = {
  scenarios: {
    baseline: {
      executor: 'shared-iterations',
      vus: Number(__ENV.VUS || 1),
      iterations: Number(__ENV.ITER || 300),
      maxDuration: '15m',
    },
  },
  summaryTrendStats: ['min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max', 'avg'],
};

export default function () {
  let res;
  if (TARGET === 'chat') {
    const msg = PROMPTS[__ITER % PROMPTS.length];
    res = http.post(`${BASE}/api/ai/chat/`, JSON.stringify({ message: msg }), {
      headers: { 'Content-Type': 'application/json' },
      timeout: '30s',
    });
  } else {
    res = http.get(`${BASE}/api/listings/`);
  }
  check(res, { 'status 200': (r) => r.status === 200 });
}
