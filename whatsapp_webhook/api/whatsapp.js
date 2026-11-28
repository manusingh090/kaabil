import { matches, queue } from '../lib/queue.js';

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') return res.status(405).end();
  if (!matches(req.query.route, process.env.KAABIL_ROUTE)) return res.status(403).end();
  const signature = req.headers['x-twilio-signature'];
  if (typeof signature !== 'string' || !/^[A-Za-z0-9+/]{27}=$/.test(signature)) return res.status(403).end();
  if (req.headers['content-type']?.split(';')[0] !== 'application/x-www-form-urlencoded') return res.status(415).end();
  const fields = req.body;
  if (!fields || typeof fields !== 'object' || Object.values(fields).some(v => typeof v !== 'string')) {
    return res.status(400).end();
  }
  if (fields.AccountSid !== process.env.TWILIO_ACCOUNT_SID) return res.status(403).end();
  if (!fields.MediaContentType0?.toLowerCase().startsWith('audio/')) return res.status(204).end();
  if (!/^(SM|MM)[a-fA-F0-9]{32}$/.test(fields.MessageSid)) return res.status(400).end();
  const body = JSON.stringify({ fields, signature });
  if (Buffer.byteLength(body) > 32768) return res.status(413).end();
  // The local consumer checks Twilio's signature over the complete form and exact public URL.
  // Including the signature in the deduplication key prevents a forgery from hiding a genuine event.
  const result = await queue('', { method: 'POST', body, headers: {
    'Content-Type': 'application/json',
    'Vqs-Retention-Seconds': '86400',
    'Vqs-Idempotency-Key': fields.MessageSid + '-' + signature,
  } });
  return res.status(result.ok ? 204 : 503).end();
}
