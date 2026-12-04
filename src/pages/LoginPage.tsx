import { Link } from 'react-router-dom';
import '../components/Website/website.css';

export default function LoginPage() {
  return (
    <main className="project-cover">
      <img className="cover-landscape" src={`${import.meta.env.BASE_URL}landscape.svg`} alt="" />
      <header className="cover-header">
        <Link to="/" className="cover-name">
          nodeai
        </Link>
        <a href="https://github.com/Ekanshthegreat/NodeAI-rework">GitHub</a>
      </header>
      <section className="cover-content">
        <h1>
          a robot fleet simulator
          <br />
          built with TypeScript
        </h1>
        <nav aria-label="Project links">
          <Link to="/app" className="cover-button">
            RUN SIMULATOR
          </Link>
          <a
            className="cover-button cover-button-secondary"
            href={`${import.meta.env.BASE_URL}docs/`}
          >
            READ DOCS
          </a>
        </nav>
      </section>
    </main>
  );
}
