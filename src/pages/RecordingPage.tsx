import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import '../components/Website/recording.css';

const assets = `${import.meta.env.BASE_URL}demos/openrmf/`;
const views = [
  { id: 'office', label: 'Gazebo · angled view' },
  { id: 'rviz', label: 'RViz · map & traffic' },
];

export default function RecordingPage() {
  const [view, setView] = useState(views[0]);
  const video = useRef<HTMLVideoElement>(null);
  const position = useRef(0);

  return (
    <main className="recording-page">
      <header>
        <Link to="/">← NodeAI</Link>
        <a href={`${import.meta.env.BASE_URL}docs/openrmf.html`}>Run notes</a>
      </header>
      <section>
        <p className="recording-label">ROS 2 JAZZY / OPEN-RMF</p>
        <h1>Office patrol</h1>
        <p className="recording-description">
          NodeAI’s task client sends a robot to the lounge. Two views of the same simulation.
        </p>
        <nav aria-label="Recording view">
          {views.map((option) => (
            <button
              key={option.id}
              type="button"
              aria-pressed={view.id === option.id}
              onClick={() => {
                if (option.id === view.id) return;
                position.current = video.current?.currentTime ?? 0;
                video.current?.pause();
                setView(option);
              }}
            >
              {option.label}
            </button>
          ))}
        </nav>
        <video
          ref={video}
          key={view.id}
          controls
          playsInline
          preload="metadata"
          poster={`${assets}${view.id}.jpg`}
          src={`${assets}${view.id}.mp4`}
          aria-label={view.label}
          onLoadedMetadata={() => {
            if (video.current) {
              video.current.currentTime = Math.min(position.current, video.current.duration);
            }
          }}
        />
        <footer>
          <span>
            Office world & robots by <a href="https://github.com/open-rmf/rmf_demos">Open-RMF</a>.
            Recorded on Artefacts.
          </span>
          <span>
            <a href={`${assets}evidence.json`}>Task evidence</a> ·{' '}
            <a href={`${assets}run-data.zip`}>ROS bag & run data ↗</a>
          </span>
        </footer>
      </section>
    </main>
  );
}
