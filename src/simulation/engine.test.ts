import { describe, it, expect } from 'vitest';
import { ROBOT_SEPARATION } from './traffic';
import {
  createDemoState,
  submitMission,
  submitMissions,
  tickFleet,
  injectFault,
  clearFault,
  setMissionPaused,
  cancelMission,
  type FleetState,
} from './engine';
const delivery = 'Deliver supplies from Pharmacy to Ward A';
function advance(s: FleetState, ticks = 1000): FleetState {
  for (let i = 0; i < ticks; i++) s = tickFleet(s);
  return s;
}
describe('mission execution', () => {
  it('executes a complete delivery and releases its assigned robot', () => {
    const s = advance(submitMission(createDemoState(0), delivery));
    const m = s.missions[0];
    expect(m.status).toBe('completed');
    expect(s.robots.find((r) => r.id === m.robotId)?.status).toBe('IDLE');
    expect(s.events.filter((e) => e.type === 'subtask_completed')).toHaveLength(3);
    expect(s.recordings[m.id].frames.slice(-1)[0].status).toBe('completed');
  });
  it('keeps its input state immutable and the idle fleet stationary', () => {
    const initial = createDemoState(0),
      snapshot = structuredClone(initial);
    const next = advance(initial, 10);
    expect(initial).toEqual(snapshot);
    expect(next.robots.map((r) => r.pose)).toEqual(initial.robots.map((r) => r.pose));
  });
  it('does not move during a mission pause or global pause', () => {
    let s = submitMission(createDemoState(0), 'Go to Loading Dock');
    s = setMissionPaused(s, s.missions[0].id, true);
    const poses = structuredClone(s.robots);
    expect(advance(s, 50).robots).toEqual(poses);
    expect(tickFleet({ ...s, running: false })).toEqual({ ...s, running: false });
  });
  it('resumes and cancels without keeping the robot occupied', () => {
    let s = submitMission(createDemoState(0), delivery);
    s = setMissionPaused(s, 'M001', true);
    s = setMissionPaused(s, 'M001', false);
    s = cancelMission(s, 'M001');
    expect(s.missions[0].status).toBe('cancelled');
    expect(s.robots[0].status).toBe('IDLE');
    expect(advance(s, 100).missions[0].status).toBe('cancelled');
  });
  it('never assigns two active missions to one robot', () => {
    let s = createDemoState(0);
    for (let i = 0; i < 3; i++) s = submitMission(s, 'Inspect Ward B');
    expect(new Set(s.missions.map((m) => m.robotId)).size).toBe(3);
    expect(() => submitMission(s, 'Go to Storage')).toThrow('No idle');
  });
  it('fails invalid submissions without consuming IDs or changing robots', () => {
    const s = createDemoState(0);
    expect(() => submitMission(s, 'Go to Unknown')).toThrow();
    expect(s.nextMission).toBe(1);
    expect(s.missions).toHaveLength(0);
  });
});
describe('bounded fault recovery', () => {
  it('waits for the blocked threshold then reassigns once', () => {
    let s = submitMission(createDemoState(0), delivery);
    const old = s.missions[0].robotId;
    s = injectFault(s, old, 'BLOCKED');
    s = advance(s, 29);
    expect(s.missions[0].robotId).toBe(old);
    s = tickFleet(s);
    expect(s.missions[0].robotId).not.toBe(old);
    expect(s.missions[0].retries).toBe(1);
    expect(advance(s).missions[0].status).toBe('completed');
  });
  it('fails visibly when there is no eligible replacement', () => {
    let s = submitMission(createDemoState(0), delivery);
    for (const r of s.robots) s = injectFault(s, r.id, 'BLOCKED');
    s = advance(s, 35);
    expect(s.missions[0].status).toBe('failed');
    expect(s.missions[0].error).toContain('replacement');
  });
  it('enforces the retry budget rather than looping forever', () => {
    let s = submitMission(createDemoState(0), delivery);
    s = injectFault(s, s.missions[0].robotId, 'LOW_BATTERY');
    s = tickFleet(s);
    s = injectFault(s, s.missions[0].robotId, 'LOW_BATTERY');
    s = tickFleet(s);
    expect(s.missions[0].status).toBe('failed');
    expect(s.missions[0].error).toBe('Retry budget exhausted');
  });
  it('does not transfer a picked-up payload without a handoff route', () => {
    let s = submitMission(createDemoState(0), delivery);
    for (let i = 0; i < 600 && !s.missions[0].hasCargo; i++) s = tickFleet(s);
    expect(s.missions[0].hasCargo).toBe(true);
    const old = s.robots.find((r) => r.id === s.missions[0].robotId)!;
    const pose = { ...old.pose };
    s = injectFault(s, old.id, 'LOW_BATTERY');
    s = tickFleet(s);
    expect(s.missions[0].phase).toBe('handoff-travel');
    const stop = s.missions[0].route.slice(-1)[0];
    expect(Math.hypot(stop.x - pose.x, stop.y - pose.y)).toBeGreaterThanOrEqual(ROBOT_SEPARATION);
    expect(Math.hypot(stop.x - pose.x, stop.y - pose.y)).toBeLessThanOrEqual(2.3);
    s = advance(s);
    expect(s.events.some((e) => e.type === 'cargo_handoff')).toBe(true);
    expect(s.missions[0].status).toBe('completed');
  });
  it('allows a faulted robot to be returned to local service', () => {
    let s = createDemoState(0);
    s = injectFault(s, 'AGV-001', 'LOW_BATTERY');
    s = clearFault(s, 'AGV-001');
    expect(s.robots[0].battery).toBe(0.8);
    expect(s.robots[0].status).toBe('IDLE');
    expect(s.faults['AGV-001']).toBeUndefined();
  });
  it('advances identically for repeated fixed-step inputs', () => {
    const s = submitMission(createDemoState(0), delivery);
    expect(advance(s, 150)).toEqual(advance(s, 150));
  });
});

describe('battery service and bounded retention', () => {
  it('records natural depletion and allows a depleted robot to be serviced', () => {
    let s = submitMission(createDemoState(0), 'Go to Pharmacy');
    s.robots[0].battery = 0.20001;
    s = tickFleet(tickFleet(s));
    expect(s.missions[0].robotId).not.toBe('AGV-001');
    expect(s.faults['AGV-001']).toBe('LOW_BATTERY');
    expect(s.robots[0].status).toBe('ERROR');
    s = clearFault(s, 'AGV-001');
    expect(s.robots[0].status).toBe('IDLE');
    expect(s.robots[0].battery).toBe(0.8);
  });
  it('charges at a named station and only completes after reaching the battery target', () => {
    const initial = createDemoState(0);
    initial.robots.forEach((r, i) => {
      r.battery = 0.5 - i * 0.1;
    });
    const s = advance(submitMission(initial, 'Charge'), 400);
    expect(s.missions[0].status).toBe('completed');
    expect(s.robots[0].battery).toBe(0.95);
    expect(s.robots[0].pose.x).toBe(-5);
    expect(s.robots[0].pose.y).toBe(-3);
  });
  it('retains only ten recordings and does not evict an active run', () => {
    let s = submitMission(createDemoState(0), 'Go to Pharmacy');
    s = setMissionPaused(s, 'M001', true);
    for (let i = 0; i < 15; i++) {
      s = submitMission(s, 'Inspect Ward B');
      s = cancelMission(s, s.missions[s.missions.length - 1].id);
    }
    expect(Object.keys(s.recordings)).toHaveLength(10);
    expect(s.recordings.M001).toBeDefined();
  });
});

describe('recovery disabled', () => {
  it('keeps a blocked mission assigned until its active-time deadline then releases it', () => {
    let s = submitMission({ ...createDemoState(0), selfHealing: false }, delivery);
    s = injectFault(s, s.missions[0].robotId, 'BLOCKED');
    s = advance(s, 1199);
    expect(s.missions[0].status).toBe('active');
    expect(s.missions[0].robotId).toBe('AGV-001');
    s = tickFleet(s);
    expect(s.missions[0].status).toBe('failed');
    expect(s.missions[0].error).toContain('two-minute');
    expect(s.missions[0].retries).toBe(0);
    expect(s.recordings.M001.frames.slice(-1)[0]?.status).toBe('failed');
  });
});

it('preserves earlier replay frames when an active run advances or emits events', () => {
  const original = submitMission(createDemoState(0), 'Inspect Ward B');
  const saved = structuredClone(original);
  const next = advance(original, 20);
  expect(original).toEqual(saved);
  expect(next.recordings.M001.frames.length).toBeGreaterThan(
    original.recordings.M001.frames.length
  );
  const paused = setMissionPaused(next, 'M001', true);
  expect(next.recordings.M001.events.some((e) => e.type === 'mission_paused')).toBe(false);
  expect(paused.recordings.M001.events.some((e) => e.type === 'mission_paused')).toBe(true);
});

it('reuses completed recordings while later missions advance', () => {
  const completed = advance(submitMission(createDemoState(0), 'Go to Pharmacy'), 500);
  expect(completed.missions[0].status).toBe('completed');
  const next = tickFleet(submitMission(completed, 'Inspect Ward B'));
  expect(next.recordings.M001).toBe(completed.recordings.M001);
});

it('turns toward the route before moving and bounds each heading change', () => {
  const initial = createDemoState(0);
  initial.site.obstacles = [];
  initial.site.noGo = [];
  initial.robots[0].pose = { x: -4, y: -4, theta: Math.PI };
  let state = submitMission(initial, 'Go to Pharmacy');
  const next = tickFleet(state);
  expect(next.robots[0].pose.x).toBe(initial.robots[0].pose.x);
  expect(next.robots[0].pose.y).toBe(initial.robots[0].pose.y);
  expect(next.robots[0].speed).toBe(0);
  for (let i = 0; i < 600 && state.missions[0].status === 'active'; i++) {
    const after = tickFleet(state);
    const turn = after.robots[0].pose.theta - state.robots[0].pose.theta;
    expect(Math.abs(Math.atan2(Math.sin(turn), Math.cos(turn)))).toBeLessThanOrEqual(0.2400001);
    expect(
      Math.abs((after.robots[0].speed ?? 0) - (state.robots[0].speed ?? 0))
    ).toBeLessThanOrEqual(0.1200001);
    state = after;
  }
  expect(state.missions[0].status).toBe('completed');
  expect(state.robots[0].speed).toBe(0);
});

it('turns to face a clear route, accelerates, and brakes at the destination', () => {
  const initial = createDemoState(0);
  initial.site.obstacles = [];
  initial.site.noGo = [];
  initial.robots[0].pose = { x: -4, y: -4, theta: Math.PI };
  let state = submitMission(initial, 'Go to Pharmacy');
  const turning = tickFleet(state);
  expect(turning.robots[0].pose.x).toBe(state.robots[0].pose.x);
  expect(turning.robots[0].pose.y).toBe(state.robots[0].pose.y);
  let maximumSpeed = 0;
  for (let i = 0; i < 400 && state.missions[0].status === 'active'; i++) {
    const next = tickFleet(state);
    const robot = next.robots[0],
      previous = state.robots[0];
    const headingChange = Math.atan2(
      Math.sin(robot.pose.theta - previous.pose.theta),
      Math.cos(robot.pose.theta - previous.pose.theta)
    );
    expect(Math.abs(headingChange)).toBeLessThanOrEqual(0.24 + 1e-8);
    expect(Math.abs((robot.speed ?? 0) - (previous.speed ?? 0))).toBeLessThanOrEqual(0.12 + 1e-8);
    maximumSpeed = Math.max(maximumSpeed, robot.speed ?? 0);
    state = next;
  }
  expect(maximumSpeed).toBe(1.5);
  expect(state.missions[0].status).toBe('completed');
  expect(state.robots[0].speed).toBe(0);
});

it('validates the whole fleet submission before publishing any mission', () => {
  const state = createDemoState(0),
    before = structuredClone(state);
  expect(() => submitMissions(state, ['Go to Pharmacy', 'Go to Unknown'])).toThrow();
  expect(state).toEqual(before);
  const next = submitMissions(state, ['Inspect Ward B', 'Go to Pharmacy']);
  expect(next.missions).toHaveLength(2);
  expect(new Set(next.missions.map((m) => m.robotId)).size).toBe(2);
  expect(() => submitMissions(state, [])).toThrow();
});
