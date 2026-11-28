import { matches, queue } from '../lib/queue.js';

const group = '/consumer/kaabil-local';

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  const token = process.env.KAABIL_INBOX_TOKEN;
  if (!token || !matches(req.headers.authorization, 'Bearer ' + token)) return res.status(403).end();
  if (req.method !== 'POST') return res.status(405).end();
  if (req.body?.ack !== undefined) {
    const handle = req.body.ack;
    if (typeof handle !== 'string' || !handle || handle.length > 4096) return res.status(400).end();
    const result = await queue(group + '/lease/' + encodeURIComponent(handle), { method: 'DELETE' });
    return res.status(result.ok ? 204 : 503).end();
  }
  const result = await queue(group, { method: 'POST', headers: {
    'Accept': 'application/x-ndjson', 'Vqs-Max-Messages': '1',
  } });
  if (result.status === 204) return res.status(204).end();
  if (!result.ok) return res.status(503).end();
  const row = JSON.parse((await result.text()).trim());
  const event = JSON.parse(Buffer.from(row.body, 'base64').toString('utf8'));
  return res.status(200).json({ ...event, receipt: row.receiptHandle });
}
