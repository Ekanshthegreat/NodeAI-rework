import { expect, it, vi, afterEach } from 'vitest';
import { parseMissionEvents, fetchMissionEvents } from './missionEvents';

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

afterEach(() => {
  vi.unstubAllGlobals();
});

it('passes the cursor and rejects stale responses and HTTP errors', async () => {
  const id = '123e4567-e89b-42d3-a456-426614174000';
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json([event]))
    .mockResolvedValueOnce(new Response(null, { status: 401 }));
  vi.stubGlobal('fetch', request);
  await expect(fetchMissionEvents(id, 'test', 9)).rejects.toThrow('cursor');
  expect(request).toHaveBeenCalledWith(
    `/missions/${id}/events?after=9`,
    expect.objectContaining({ headers: { Authorization: 'Bearer test' }, redirect: 'error' })
  );
  await expect(fetchMissionEvents(id, 'test')).rejects.toThrow('401');
});
