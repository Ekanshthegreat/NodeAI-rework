import { Link } from 'react-router-dom';
import '../components/Website/website.css';

const root = import.meta.env.BASE_URL;
const run = root + 'demos/openrmf/';
const repository = 'https://github.com/Ekanshthegreat/NodeAI-rework';
const views = [
  ['office', 'Gazebo', 'The robot approaches the lounge through the office.'],
  ['rviz', 'RViz', 'The same patrol on the fleet traffic map.'],
];

export default function ProjectPage() {
  const autoplay = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  return (
    <main className="project-page">
      <header>
        <h1>NodeAI</h1>
        <p>Robot mission scheduling and simulation with ROS 2</p>
        <nav aria-label="Project links">
          [<Link to="/app">Run simulator</Link>] [<a href={repository}>Source</a>] [
          <a href={root + 'docs/'}>Manual</a>] [<a href={root + 'docs/operator.html'}>Python SDK</a>
          ] [<a href={root + 'docs/ros2.html'}>ROS 2 setup</a>]
        </nav>
      </header>
      <section>
        <h2>Office patrol</h2>
        <p>
          NodeAI’s{' '}
          <a
            href={
              repository +
              '/blob/414c8f3b60c14e188c1db57187aefb89653e0505/integrations/openrmf/office_client.py'
            }
          >
            Python client
          </a>{' '}
          requested a single visit to the lounge. Open-RMF assigned the task to{' '}
          <code>tinyRobot1</code>. Both recordings show the same 39-second simulation at original
          speed.
        </p>
        <div className="patrol-views">
          {views.map(([file, name, description], index) => (
            <figure key={file}>
              <video
                autoPlay={autoplay}
                muted
                playsInline
                controls
                preload="metadata"
                aria-label={name + ' office patrol'}
                src={run + file + '.mp4'}
                poster={run + file + '.jpg'}
              />
              <figcaption>
                <em>Fig. 1{index === 0 ? 'a' : 'b'}.</em> <a href={run + file + '.mp4'}>{name}</a>.{' '}
                {description}
              </figcaption>
            </figure>
          ))}
        </div>
        <p>
          The robot traveled 11.6 m and stopped 0.25 m from the goal.
          <Link to="/recording"> Switch views at the same timestamp</Link> or inspect the{' '}
          <a href={run + 'evidence.json'}>request and arrival check</a>.
        </p>
        <p>
          Recorded on Artefacts using the{' '}
          <a href="https://github.com/open-rmf/rmf_demos">Open-RMF office world</a>, Gazebo Harmonic
          and ROS 2 Jazzy. [<a href={run + 'run-data.zip'}>ROS bag and logs</a>] [
          <a href={root + 'docs/openrmf.html'}>Reproduction notes</a>]
        </p>
      </section>
      <section>
        <h2>Try a robot handoff</h2>
        <p>
          Open the <Link to="/app">browser simulator</Link> and enter{' '}
          <em>Deliver supplies from Pharmacy to Ward A</em>. Block the assigned robot after pickup,
          then open Replay to inspect the handoff. This example runs locally without ROS.
        </p>
        <h2>Implementation</h2>
        <p>
          The <a href={root + 'docs/missions.html'}>mission service</a> stores assignments in
          PostgreSQL. A worker claims a mission and sends its waypoints through the{' '}
          <a href={root + 'docs/ros2.html'}>Nav2 bridge</a>. If the worker loses its lease, the
          robot stays reserved until the outcome is known.
        </p>
      </section>
      <footer>
        <a href={root + 'docs/architecture.html'}>Architecture</a> ·{' '}
        <a href={repository + '/blob/main/LICENSE'}>MIT license</a>
      </footer>
    </main>
  );
}
