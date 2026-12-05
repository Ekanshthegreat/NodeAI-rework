import { useEffect, useRef, useState } from 'react';
import { createDemoState, submitMissions } from '../../simulation/engine';
import { HOSPITAL_ANCHORS } from '../../lib/anchors';

const fleet = submitMissions(createDemoState(0), ['Inspect Ward B']);
const project = (x: number, y: number) => [810 + x * 30, 410 - y * 27];
const route = fleet.missions[0].route;
const routePath = route
  .map((point, index) => `${index ? 'L' : 'M'}${project(point.x, point.y).join(',')}`)
  .join(' ');
const first = project(fleet.robots[0].pose.x, fleet.robots[0].pose.y);

export default function SitePlan() {
  const [paused, setPaused] = useState(
    () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
  const drawing = useRef<SVGSVGElement>(null);
  useEffect(() => {
    if (paused) drawing.current?.pauseAnimations();
    else drawing.current?.unpauseAnimations();
  }, [paused]);
  return (
    <div className="site-plan">
      <svg
        ref={drawing}
        viewBox="0 0 1280 820"
        role="img"
        aria-label="Hospital Alpha plan with a clearance-checked route from AGV-001 to Ward B"
      >
        <defs>
          <pattern
            id="plan-grid"
            width="30"
            height="27"
            patternUnits="userSpaceOnUse"
            x="510"
            y="140"
          >
            <path d="M30 0H0V27" fill="none" stroke="#d8d9d2" strokeWidth=".55" />
          </pattern>
          <pattern
            id="plan-hatch"
            width="7"
            height="7"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(40)"
          >
            <path d="M0 0V7" stroke="#a6aaa0" strokeWidth="1" />
          </pattern>
        </defs>
        <rect x="480" y="113" width="660" height="594" fill="url(#plan-grid)" stroke="#c0c4b9" />
        {[-10, -5, 0, 5, 10].map((value) => (
          <g key={value} fill="#8a9187" fontFamily="monospace" fontSize="10">
            <text x={project(value, 0)[0]} y="101" textAnchor="middle">
              {value}
            </text>
            <text x="1157" y={project(0, value)[1] + 3}>
              {value}
            </text>
          </g>
        ))}
        <path d="M465 113h-13v594h13M510 722v13h600v-13" stroke="#b0b6a8" fill="none" />
        <text
          x="810"
          y="753"
          textAnchor="middle"
          fill="#8a9187"
          fontFamily="monospace"
          fontSize="10"
        >
          20 m
        </text>
        {fleet.site.obstacles?.map(({ id, rect }) => {
          const [x, y] = project(rect.x, rect.y + rect.h);
          return (
            <g key={id}>
              <rect x={x + 5} y={y + 5} width={rect.w * 30} height={rect.h * 27} fill="#dce0d4" />
              <rect
                x={x}
                y={y}
                width={rect.w * 30}
                height={rect.h * 27}
                fill="#e8ebe1"
                stroke="#66725d"
                strokeWidth="1.5"
              />
            </g>
          );
        })}
        {fleet.site.noGo?.map((zone) => (
          <polygon
            key={zone.id}
            points={zone.poly.map((point) => project(point.x, point.y).join(',')).join(' ')}
            fill="url(#plan-hatch)"
            stroke="#929b87"
            strokeDasharray="3 3"
          />
        ))}
        {['Pharmacy', 'Ward B', 'Ward A', 'Charging Station'].map((name) => {
          const p = HOSPITAL_ANCHORS[name],
            [x, y] = project(p.x, p.y);
          return (
            <g key={name}>
              <circle cx={x} cy={y} r="4" fill="#f4f5ee" stroke="#7e8b72" />
              <text x={x + 11} y={y - 9} fill="#727d69" fontSize="11" fontFamily="monospace">
                {name.toUpperCase()}
              </text>
            </g>
          );
        })}
        <path d={routePath} fill="none" stroke="#bd542f" strokeWidth="1.8" />
        {fleet.robots.slice(1).map((robot) => {
          const [x, y] = project(robot.pose.x, robot.pose.y);
          return (
            <g key={robot.id}>
              <rect x={x - 5} y={y - 5} width="10" height="10" fill="#d4dace" stroke="#7d8872" />
              <text x={x + 12} y={y + 4} fill="#8a9187" fontSize="10" fontFamily="monospace">
                {robot.id}
              </text>
            </g>
          );
        })}
        <g className="route-robot">
          <title>AGV-001 following the planned route</title>
          <ellipse
            rx="19.5"
            ry="17.55"
            fill="#bd542f"
            fillOpacity=".035"
            stroke="#bd542f"
            strokeOpacity=".22"
            strokeWidth=".7"
          />
          <rect x="-7" y="-5" width="14" height="10" rx="2" fill="#bd542f" />
          <path d="M3-3V3" stroke="#f0f2e9" strokeWidth="1.5" />
          <animateMotion dur="18s" repeatCount="indefinite" path={routePath} rotate="auto" />
        </g>
        <circle
          cx={first[0]}
          cy={first[1]}
          r="12"
          fill="none"
          stroke="#bd542f"
          strokeOpacity=".35"
        />
      </svg>
      <div className="plan-caption">
        <span>HOSPITAL ALPHA / PLANNED ROUTE</span>
        <button type="button" aria-pressed={paused} onClick={() => setPaused(!paused)}>
          {paused ? 'Play route' : 'Pause route'}
        </button>
      </div>
    </div>
  );
}
