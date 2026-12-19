import { expect, it, vi, afterEach } from 'vitest';
import { parseMissionEvents, fetchMissionEvents, catchUpMissionEvents } from './missionEvents';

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

const missionId = '123e4567-e89b-42d3-a456-426614174000';
const full = Array.from({ length: 100 }, (_, i) => ({
  ...event,
  sequence: 2 * i + 1,
  version: i + 1,
}));

it('reads past 100 events and stops at the short page', async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json(full))
    .mockResolvedValueOnce(
      Response.json([{ ...event, sequence: 205, version: 101, state: 'succeeded' }])
    );
  vi.stubGlobal('fetch', request);
  const seen = [];
  for await (const page of catchUpMissionEvents(missionId, 'test'))
    seen.push([page.cursor, page.mayHaveMore]);
  expect(seen).toEqual([
    [199, true],
    [205, false],
  ]);
  expect(request.mock.calls[1][0]).toContain('?after=199');
});

it('limits work on a busy stream and rejects invalid budgets before fetching', async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json(full));
  vi.stubGlobal('fetch', request);
  const pages = catchUpMissionEvents(missionId, 'test', { maxPages: 1 });
  expect(await pages.next()).toMatchObject({ value: { cursor: 199, mayHaveMore: true } });
  expect((await pages.next()).done).toBe(true);
  await expect(catchUpMissionEvents(missionId, 'test', { maxPages: 0 }).next()).rejects.toThrow();
  expect(request).toHaveBeenCalledTimes(1);
});

it('resumes from the applied page after a failed request', async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json(full))
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json([]));
  vi.stubGlobal('fetch', request);
  const pages = catchUpMissionEvents(missionId, 'test');
  const first = await pages.next();
  if (first.done) throw new Error('missing first page');
  await expect(pages.next()).rejects.toThrow('503');
  const retry = catchUpMissionEvents(missionId, 'test', { after: first.value.cursor });
  expect(await retry.next()).toMatchObject({
    value: { cursor: 199, events: [], mayHaveMore: false },
  });
  expect(request.mock.calls[2][0]).toBe(request.mock.calls[1][0]);
});

it('does not start another request after the operator leaves', async () => {
  const controller = new AbortController();
  const request = vi.fn().mockResolvedValueOnce(Response.json(full));
  vi.stubGlobal('fetch', request);
  const pages = catchUpMissionEvents(missionId, 'test', { signal: controller.signal });
  await pages.next();
  controller.abort();
  await expect(pages.next()).rejects.toMatchObject({ name: 'AbortError' });
  expect(request).toHaveBeenCalledTimes(1);
});

it('rejects skipped, repeated and reversed mission revisions despite increasing global IDs', () => {
  for (const version of [4, 2, 1]) {
    expect(() => parseMissionEvents([event, { ...event, sequence: 15, version }])).toThrow(
      'Nonconsecutive mission version'
    );
  }
});

it('checks the first revision of each page before yielding it', async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json([event]))
    .mockResolvedValueOnce(Response.json(full))
    .mockResolvedValueOnce(Response.json([{ ...event, sequence: 205, version: 102 }]));
  vi.stubGlobal('fetch', request);
  await expect(catchUpMissionEvents(missionId, 'test').next()).rejects.toThrow('page boundary');
  const pages = catchUpMissionEvents(missionId, 'test');
  await pages.next();
  await expect(pages.next()).rejects.toThrow('page boundary');
});
