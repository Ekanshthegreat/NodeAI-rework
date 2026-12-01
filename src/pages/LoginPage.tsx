import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Pause, Play, RotateCcw } from 'lucide-react';
import FleetScene from '../components/FleetScene';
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
  const [fleet, setFleet] = useState(() => preview('Delivery'));
  const [paused, setPaused] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  );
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
  return (
    <main className="project-home">
      <header className="home-nav">
        <Link to="/" className="home-wordmark">
          NodeAI
        </Link>
        <nav aria-label="Project links">
          <Link to="/app/ros">ROS 2</Link>
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework">Source</a>
        </nav>
      </header>
      <section className="home-heading">
        <div>
          <p className="eyebrow">Hospital Alpha · Interactive preview</p>
          <h1>Robot mission control.</h1>
          <p>ROS 2 navigation and a local fleet simulator.</p>
        </div>
        <Link className="primary-button" to="/app">
          Open simulator
        </Link>
      </section>
      <section className="home-preview" aria-label="Interactive fleet preview">
        <div className="preview-topline">
          <div className="segmented" role="group" aria-label="Preview scenario">
            {(['Delivery', 'Shared destination', 'Recovery'] as const).map((name) => (
              <button key={name} aria-pressed={scenario === name} onClick={() => choose(name)}>
                {name}
              </button>
            ))}
          </div>
          <span>Local simulation · {(fleet.elapsedMs / 1000).toFixed(1)} s</span>
        </div>
        <FleetScene
          site={fleet.site}
          robots={fleet.robots}
          missions={fleet.missions}
          controls={false}
        />
        <div className="preview-bottomline">
          <div className="preview-fleet">
            {fleet.robots.map((robot) => (
              <span key={robot.id}>
                <i
                  className={
                    robot.status === 'BLOCKED'
                      ? 'robot-blocked'
                      : robot.status === 'ACTIVE'
                        ? 'robot-moving'
                        : ''
                  }
                />
                {robot.id}
                <small>{robot.status.toLowerCase()}</small>
              </span>
            ))}
          </div>
          <div className="preview-actions">
            <button
              className="quiet-button"
              aria-label={paused ? 'Play preview' : 'Pause preview'}
              onClick={() => setPaused(!paused)}
            >
              {paused ? <Play size={16} /> : <Pause size={16} />}
            </button>
            <button
              className="quiet-button"
              aria-label="Restart preview"
              onClick={() => setFleet(preview(scenario))}
            >
              <RotateCcw size={16} />
            </button>
          </div>
        </div>
      </section>
      <footer className="home-footer">
        <span>{fleet.events[fleet.events.length - 1]?.message ?? 'Ready'}</span>
        <div>
          <Link to="/app/ros">Connect a ROS 2 bridge</Link>
          <a href="https://github.com/Ekanshthegreat/NodeAI-rework/blob/main/docs/ROS2.md">
            Bridge setup
          </a>
        </div>
      </footer>
    </main>
  );
}
