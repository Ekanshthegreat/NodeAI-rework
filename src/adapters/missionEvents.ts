import { z } from 'zod';

const sequence = z.number().int().positive().safe();
const page = z
  .array(
    z.object({
      schema_version: z.literal(1),
      sequence,
      state: z.enum([
        'queued',
        'dispatching',
        'running',
        'unknown',
        'succeeded',
        'cancelled',
        'rejected',
        'failed',
      ]),
      version: sequence,
      detail: z.string(),
      recorded_at: z.string().datetime({ offset: true }),
    })
  )
  .max(100);

// Sequences are global. Other robots may account for gaps between events.
export function parseMissionEvents(input: unknown, after = 0) {
  let cursor = z.number().int().nonnegative().safe().parse(after);
  const events = page.parse(input);
  for (const event of events) {
    if (event.sequence <= cursor) throw new Error('Mission event cursor did not advance');
    cursor = event.sequence;
  }
  return { events, cursor };
}

// Keep credentials in the caller's session. Never forward them on redirects.
export async function fetchMissionEvents(
  id: string,
  token: string,
  after = 0,
  signal?: AbortSignal
) {
  const mission = z.string().uuid().parse(id);
  const cursor = z.number().int().nonnegative().safe().parse(after);
  const response = await fetch(`/missions/${mission}/events?after=${cursor}`, {
    headers: { Authorization: `Bearer ${token}` },
    redirect: 'error',
    mode: 'same-origin',
    cache: 'no-store',
    signal,
  });
  if (!response.ok) throw new Error(`Mission events request failed (${response.status})`);
  return parseMissionEvents(await response.json(), cursor);
}
