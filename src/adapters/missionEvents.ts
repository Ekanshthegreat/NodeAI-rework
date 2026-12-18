import { z } from 'zod';

const pageSize = 100;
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
  .max(pageSize);

// Sequences are global. Other robots may account for gaps between events.
export function parseMissionEvents(input: unknown, after = 0) {
  let cursor = z.number().int().nonnegative().safe().parse(after);
  const events = page.parse(input);
  let previous: number | undefined;
  for (const event of events) {
    if (event.sequence <= cursor) throw new Error('Mission event cursor did not advance');
    if (previous !== undefined && event.version !== previous + 1) {
      throw new Error('Nonconsecutive mission version');
    }
    previous = event.version;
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

// Yield one validated page at a time. Save its cursor only after applying the
// events so a failed request or consumer can resume from the last checkpoint.
export async function* catchUpMissionEvents(
  id: string,
  token: string,
  {
    after = 0,
    maxPages = 5,
    signal,
  }: { after?: number; maxPages?: number; signal?: AbortSignal } = {}
) {
  z.number().int().min(1).max(20).parse(maxPages);
  let cursor = after;
  let nextVersion = after === 0 ? 1 : undefined;
  for (let i = 0; i < maxPages; i++) {
    signal?.throwIfAborted();
    const page = await fetchMissionEvents(id, token, cursor, signal);
    signal?.throwIfAborted();
    if (page.events.length) {
      if (nextVersion !== undefined && page.events[0].version !== nextVersion) {
        throw new Error('Missing mission history at page boundary');
      }
      nextVersion = page.events[page.events.length - 1].version + 1;
    }
    const mayHaveMore = page.events.length === pageSize;
    yield { ...page, mayHaveMore };
    if (!mayHaveMore) return;
    cursor = page.cursor;
  }
}
