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
