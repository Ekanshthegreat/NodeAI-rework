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
          Launch mission control
        </Link>
      </header>
      <section className="node-hero">
        <div className="hero-copy">
          <p className="node-kicker">OPEN SOURCE ROBOT ORCHESTRATION</p>
          <h1>
            A fleet.
            <br />A mission.
            <br />
            <em>A way forward.</em>
          </h1>
          <p className="node-deck">
            Plan the work. Navigate the unexpected.
            <br />
            Keep every robot moving with purpose.
          </p>
          <div className="node-hero-actions">
            <Link to="/app" className="node-button">
              Explore mission control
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
            Explore the system
          </button>
        </div>
      </section>
      <section className="node-playground" id="live">
        <div className="section-heading">
          <div>
            <p className="node-kicker">THE WORK, IN MOTION</p>
            <h2>
              Less explaining.
              <br />
              <em>More exploring.</em>
            </h2>
          </div>
          <p>
            Dispatch a delivery. Share a destination.
            <br />
            Stop a robot and watch the handoff.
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
            <p className="node-kicker">SMALL PARTS. CLEAR BOUNDARIES.</p>
            <h2>
              Follow the mission.
              <br />
              <em>Understand the system.</em>
            </h2>
          </div>
          <a href={`${docs}architecture.html`} className="node-text-link">
            Inside the architecture
          </a>
        </div>
        <div className="system-stages">
          <a href={`${docs}architecture.html#a-mission-from-input-to-replay`}>
            <div className="mini-plan" aria-hidden="true">
              <span>“Deliver supplies to Ward A”</span>
              <div>
                <b>navigate</b>
                <b>pickup</b>
                <b>deliver</b>
              </div>
            </div>
            <h3>Intent becomes a plan.</h3>
            <p>A constrained command becomes typed, validated tasks.</p>
            <span className="stage-link">Mission lifecycle</span>
          </a>
          <a href={`${docs}architecture.html#execution-and-recovery`}>
            <div className="mini-recovery" aria-hidden="true">
              <span>AGV-001</span>
              <i />
              <span>AGV-002</span>
            </div>
            <h3>The work finds a way.</h3>
            <p>Bounded recovery reassigns a mission when a robot stops.</p>
            <span className="stage-link">Recovery & routing</span>
          </a>
          <a href={`${docs}ros2.html`}>
            <div className="mini-bridge" aria-hidden="true">
              <span>Browser</span>
              <b>MQTT</b>
              <span>ROS 2</span>
            </div>
            <h3>Simulation meets ROS.</h3>
            <p>A separate bridge connects mission control to Nav2 actions.</p>
            <span className="stage-link">ROS 2 integration</span>
          </a>
        </div>
      </section>
      <section className="node-closing">
        <p className="node-kicker">YOUR NEXT MISSION</p>
        <h2>
          Go from watching
          <br />
          to <em>understanding.</em>
        </h2>
        <div>
          <a href={docs} className="node-button">
            Open the handbook
          </a>
          <Link to="/app" className="node-text-link">
            Try the simulator
          </Link>
        </div>
        <p className="project-note">
          An engineering project by Ekansh Chawla & Asfand Khan.
          <br />
          Local simulation and a ROS 2 bridge. Hardware validation is still ahead.
        </p>
      </section>
      <footer className="node-footer">
        <Link to="/" className="node-brand">
          nodeai.
        </Link>
        <span>Open source · MIT</span>
        <a href="https://github.com/Ekanshthegreat/NodeAI-rework">Source code</a>
        <a href={docs}>Documentation</a>
      </footer>
    </main>
  );
}
