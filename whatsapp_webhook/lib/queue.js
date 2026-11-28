import { timingSafeEqual } from 'node:crypto';
import { getVercelOidcToken } from '@vercel/oidc';

const topic = 'https://iad1.vercel-queue.com/api/v3/topic/kaabil-whatsapp';

export function matches(actual, expected) {
  if (!expected || typeof actual !== 'string') return false;
  const a = Buffer.from(actual);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}

export async function queue(path, options) {
  const token = await getVercelOidcToken();
  return fetch(topic + path, {
    ...options,
    headers: { ...options.headers, Authorization: 'Bearer ' + token },
    signal: AbortSignal.timeout(10000),
    redirect: 'error',
  });
}
