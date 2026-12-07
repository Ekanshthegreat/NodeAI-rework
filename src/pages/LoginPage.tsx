import { Link } from 'react-router-dom';
import SitePlan from '../components/Website/SitePlan';
import '../components/Website/website.css';
import '../components/Website/recording.css';

export default function LoginPage() {
  return (
    <main className="node-cover">
      <header className="node-masthead">
        <Link to="/" aria-label="NodeAI home">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <path d="M6 26V6L26 26V6" />
            <circle cx="6" cy="6" r="2.5" />
            <circle cx="26" cy="26" r="2.5" />
          </svg>
          <span>NODEAI</span>
        </Link>
        <a href="https://github.com/Ekanshthegreat/NodeAI-rework">GitHub</a>
      </header>
      <SitePlan />
      <section className="node-intro">
        <h1>NodeAI</h1>
        <p>
          Robot fleet simulation
          <br />
          and ROS 2 control.
        </p>
        <nav aria-label="Project links">
          <Link to="/app" className="node-open">
            Open simulator
          </Link>
          <a href={`${import.meta.env.BASE_URL}docs/`}>Documentation</a>
        </nav>
        <Link to="/recording" className="node-film-link">
          Gazebo / RViz recording ↗
        </Link>
      </section>
      <footer className="node-colophon">
        <span>TypeScript / React / ROS 2</span>
        <a href="https://github.com/Ekanshthegreat/NodeAI-rework/blob/main/LICENSE">MIT license</a>
      </footer>
    </main>
  );
}
