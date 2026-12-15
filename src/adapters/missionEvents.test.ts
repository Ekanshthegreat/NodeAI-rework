import { expect, it } from 'vitest';
import { parseMissionEvents } from './missionEvents';

const event = {
  schema_version: 1,
  sequence: 9,
  version: 2,
  state: 'running',
  detail: '',
  recorded_at: '2026-12-14T12:00:00+00:00',
};

it('continues across gaps and preserves the cursor on an empty poll', () => {
  const { cursor } = parseMissionEvents([event, { ...event, sequence: 21, version: 3 }], 5);
  expect(cursor).toBe(21);
  expect(parseMissionEvents([], cursor).cursor).toBe(21);
});

it('rejects stale, duplicate or incompatible events before advancing', () => {
  expect(() => parseMissionEvents([event], 9)).toThrow();
  expect(() => parseMissionEvents([event, event])).toThrow();
  for (const change of [{ schema_version: 2 }, { sequence: 2 ** 53 }, { state: 'lost' }]) {
    expect(() => parseMissionEvents([{ ...event, ...change }])).toThrow();
  }
});
