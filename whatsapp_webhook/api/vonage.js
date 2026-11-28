import { createHmac } from 'node:crypto';
import { matches, queue } from '../lib/queue.js';

// A dedicated write-only callback URL for the Messages API Sandbox. It can't read the inbox.
export function sandboxRoute(inboxToken) {
  return createHmac('sha256', inboxToken).update('kaabil/vonage-sandbox/inbound/v1').digest('hex');
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') return res.status(405).end();
  const token = process.env.KAABIL_INBOX_TOKEN;
  if (!token || !matches(req.query.route, sandboxRoute(token))) return res.status(403).end();
  if (req.headers['content-type']?.split(';')[0] !== 'application/json') return res.status(415).end();
  const event = req.body;
  if (!event || typeof event !== 'object') return res.status(400).end();
  if (event.channel !== 'whatsapp' || event.message_type !== 'audio') return res.status(200).end();
  const { from, to, message_uuid: id, audio } = event;
  if (typeof id !== 'string' || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id) ||
      typeof from !== 'string' || typeof to !== 'string' ||
      !/^\+?[1-9]\d{5,14}$/.test(from) || !/^\+?[1-9]\d{5,14}$/.test(to) ||
      typeof audio?.url !== 'string' || !audio.url || audio.url.length > 4096) return res.status(400).end();
  const fields = { from, to, message_uuid: id.toLowerCase(), media_url: audio.url };
  const result = await queue('', {
    method: 'POST',
    body: JSON.stringify({ provider: 'vonage', fields }),
    headers: {
      'Content-Type': 'application/json',
      'Vqs-Retention-Seconds': '86400',
      'Vqs-Idempotency-Key': 'vonage-' + fields.message_uuid,
    },
  });
  return res.status(result.ok ? 200 : 503).end();
}
