import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Pause, Play, RotateCcw } from 'lucide-react';
import FleetScene from '../components/FleetScene';
import MissionField from '../components/Website/MissionField';
import '../components/Website/website.css';
import {
  createDemoState,
  injectFault,
  submitMissions,
  tickFleet,
  type FleetState,
} from '../simulation/engine';

type Scenario = 'Delivery' | 'Shared destination' | 'Recovery';
function preview(scenario: Scenario): FleetState {
  return submitMissions(
    createDemoState(0),
    scenario === 'Shared destination'
      ? Array(3).fill('Inspect Ward B')
      : ['Deliver supplies from Pharmacy to Ward A']
  );
}
export default function LoginPage() {
  const [scenario, setScenario] = useState<Scenario>('Delivery');
  const [sceneReady, setSceneReady] = useState(false);
  const [fleet, setFleet] = useState(() => preview('Delivery'));
  const [paused, setPaused] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  );
  useEffect(() => {
    if (!('IntersectionObserver' in window)) {
      setSceneReady(true);
      return;
    }
    const target = document.querySelector('.live-workspace');
    if (!target) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setSceneReady(true);
          observer.disconnect();
        }
      },
      { rootMargin: '200px' }
    );
    observer.observe(target);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (paused) return;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      setFleet((current) => {
        let next = tickFleet(current);
        if (scenario === 'Recovery' && next.elapsedMs >= 7000 && !next.faults['AGV-001'])
          next = injectFault(next, 'AGV-001', 'BLOCKED');
        const complete = next.missions.every((m) => ['completed', 'failed'].includes(m.status));
        const finished = Math.max(...next.missions.map((m) => m.finishedAt ?? next.elapsedMs));
        return complete && next.elapsedMs - finished > 3500 ? preview(scenario) : next;
      });
    }, 100);
    return () => window.clearInterval(timer);
  }, [paused, scenario]);
  const choose = (next: Scenario) => {
    setScenario(next);
    setFleet(preview(next));
  };
  const docs = `${import.meta.env.BASE_URL}docs/`;
  const showPlayground = () => {
    document.getElementById('live')?.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    });
  };
  return (
    <main className="node-website">
      <header className="node-nav">
        <Link to="/" className="node-brand">
          <span className="node-symbol" aria-hidden="true">
            n
          </span>
          nodeai<span className="brand-period">.</span>
        </Link>
        <nav aria-label="Project navigation">
          <button type="button" onClick={showPlayground}>
            Playground
          </button>
          <a href={docs}>Documentation</a>
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework">GitHub</a>
        </nav>
        <Link to="/app" className="node-nav-cta">
          Open simulator
        </Link>
      </header>
      <section className="node-hero">
        <div className="hero-copy">
          <p className="node-kicker">OPEN SOURCE ROBOT ORCHESTRATION</p>
          <h1>
            Robot fleet
            <br />
            <em>simulation.</em>
          </h1>
          <p className="node-deck">
            A TypeScript simulator and a ROS 2 navigation bridge.
            <br />
            Typed missions, path planning, fault recovery, and replay.
          </p>
          <div className="node-hero-actions">
            <Link to="/app" className="node-button">
              Run the simulator
            </Link>
            <a className="node-text-link" href={docs}>
              Read the docs
            </a>
          </div>
          <div className="hero-stack">
            <span>TypeScript</span>
            <span>ROS 2 / Nav2</span>
            <span>React + Three.js</span>
          </div>
        </div>
        <div className="hero-field">
          <MissionField fleet={fleet} />
          <div className="field-caption">
            <span className="live-indicator" />
            SIMULATED FLEET <span>{(fleet.elapsedMs / 1000).toFixed(1)}s</span>
          </div>
        </div>
        <div className="hero-bottom">
          <span>TypeScript simulator · ROS 2 navigation bridge</span>
          <button type="button" onClick={showPlayground}>
            View the simulation
          </button>
        </div>
      </section>
      <section className="node-playground" id="live">
        <div className="section-heading">
          <div>
            <p className="node-kicker">BROWSER SIMULATOR</p>
            <h2>Local fleet simulation.</h2>
          </div>
          <p>
            Three scenarios using the same state machine.
            <br />
            No backend or robot hardware required.
          </p>
        </div>
        <section className="live-workspace" aria-label="Interactive fleet preview">
          <div className="live-toolbar">
            <div className="live-scenarios" role="group" aria-label="Preview scenario">
              {(['Delivery', 'Shared destination', 'Recovery'] as const).map((name) => (
                <button key={name} aria-pressed={scenario === name} onClick={() => choose(name)}>
                  {name}
                </button>
              ))}
            </div>
            <div className="live-actions">
              <span>LOCAL SIMULATION</span>
              <button
                aria-label={paused ? 'Play preview' : 'Pause preview'}
                onClick={() => setPaused(!paused)}
              >
                {paused ? <Play size={17} /> : <Pause size={17} />}
              </button>
              <button aria-label="Restart preview" onClick={() => setFleet(preview(scenario))}>
                <RotateCcw size={17} />
              </button>
            </div>
          </div>
          {sceneReady ? (
            <FleetScene
              site={fleet.site}
              robots={fleet.robots}
              missions={fleet.missions}
              controls={false}
            />
          ) : (
            <div
              className="playground-placeholder"
              aria-label="Fleet playground loading on approach"
            >
              <span>3D mission view</span>
            </div>
          )}
          <div className="live-status">
            <div>
              {fleet.robots.map((robot) => (
                <span key={robot.id}>
                  <i
                    className={
                      robot.status === 'BLOCKED'
                        ? 'is-blocked'
                        : robot.status === 'ACTIVE'
                          ? 'is-active'
                          : ''
                    }
                  />
                  {robot.id}
                  <small>{robot.status.toLowerCase()}</small>
                </span>
              ))}
            </div>
            <p>{fleet.events[fleet.events.length - 1]?.message ?? 'Ready'}</p>
          </div>
        </section>
      </section>
      <section className="node-system">
        <div className="section-heading">
          <div>
            <p className="node-kicker">IMPLEMENTATION</p>
            <h2>How a mission runs.</h2>
          </div>
          <a href={`${docs}architecture.html`} className="node-text-link">
            Architecture guide
          </a>
        </div>
        <div className="system-stages">
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework/blob/main/src/lib/planner.ts">
            <div className="mini-plan" aria-hidden="true">
              <span>“Deliver supplies to Ward A”</span>
              <div>
                <b>navigate</b>
                <b>pickup</b>
                <b>deliver</b>
              </div>
            </div>
            <h3>Command parser</h3>
            <p>A constrained grammar produces a Zod-validated mission plan.</p>
            <span className="stage-link">src/lib/planner.ts</span>
          </a>
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework/blob/main/src/simulation/engine.ts">
            <div className="mini-recovery" aria-hidden="true">
              <span>AGV-001</span>
              <i />
              <span>AGV-002</span>
            </div>
            <h3>Fleet state machine</h3>
            <p>Immutable state transitions handle navigation, faults, and one reassignment.</p>
            <span className="stage-link">src/simulation/engine.ts</span>
          </a>
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework/tree/main/ros2/nodeai_bridge">
            <div className="mini-bridge" aria-hidden="true">
              <span>Browser</span>
              <b>MQTT</b>
              <span>ROS 2</span>
            </div>
            <h3>ROS 2 bridge</h3>
            <p>MQTT transports commands to a separate Nav2 action runtime.</p>
            <span className="stage-link">ros2/nodeai_bridge</span>
          </a>
        </div>
      </section>
      <section className="node-start">
        <div>
          <p className="node-kicker">RUN LOCALLY</p>
          <h2>Start with the simulator.</h2>
          <p>Node.js 22.12 or newer. No credentials required.</p>
          <a href={`${docs}quickstart.html`} className="node-text-link">
            Setup instructions
          </a>
        </div>
        <pre>
          <code>{`git clone https://github.com/Ekanshthegreat/NodeAI-rework.git
cd NodeAI-rework
npm ci
npm run dev`}</code>
        </pre>
      </section>
      <footer className="node-footer">
        <Link to="/" className="node-brand">
          nodeai.
        </Link>
        <span>Ekansh Chawla & Asfand Khan · MIT</span>
        <a href="https://github.com/Ekanshthegreat/NodeAI-rework">Source code</a>
        <a href={docs}>Documentation</a>
      </footer>
    </main>
  );
}
