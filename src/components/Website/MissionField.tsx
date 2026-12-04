import type { FleetState } from '../../simulation/engine';
import { HOSPITAL_ANCHORS } from '../../lib/anchors';

const project = (x: number, y: number) => [410 + (x - y) * 19, 320 + (x + y) * 10];
const path = (points: { x: number; y: number }[]) =>
  points.map((p, i) => `${i ? 'L' : 'M'}${project(p.x, p.y).join(',')}`).join(' ');

export default function MissionField({ fleet }: { fleet: FleetState }) {
  return (
    <svg
      className="mission-field"
      viewBox="0 0 820 680"
      role="img"
      aria-label="Live isometric map of the local robot fleet"
    >
      <defs>
        <radialGradient id="field-glow">
          <stop stopColor="#b5d9a4" stopOpacity=".14" />
          <stop offset="1" stopColor="#b5d9a4" stopOpacity="0" />
        </radialGradient>
        <pattern id="field-dots" width="8" height="8" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r=".6" fill="#a7bfa0" opacity=".3" />
        </pattern>
        <linearGradient id="route-color">
          <stop stopColor="#a5d69a" stopOpacity=".2" />
          <stop offset="1" stopColor="#d4f7b6" />
        </linearGradient>
      </defs>
      <ellipse cx="430" cy="350" rx="390" ry="300" fill="url(#field-glow)" />
      <path
        d={path([
          { x: -11, y: -11 },
          { x: 11, y: -11 },
          { x: 11, y: 11 },
          { x: -11, y: 11 },
          { x: -11, y: -11 },
        ])}
        fill="url(#field-dots)"
        stroke="#839c7d"
        strokeOpacity=".35"
      />
      {Array.from({ length: 23 }, (_, i) => i - 11).map((n) => (
        <g key={n} stroke="#748870" strokeWidth=".6" opacity=".25">
          <path
            d={path([
              { x: n, y: -11 },
              { x: n, y: 11 },
            ])}
          />
          <path
            d={path([
              { x: -11, y: n },
              { x: 11, y: n },
            ])}
          />
        </g>
      ))}
      {fleet.site.obstacles?.map(({ id, rect: r }) => {
        const corners = [
          { x: r.x, y: r.y },
          { x: r.x + r.w, y: r.y },
          { x: r.x + r.w, y: r.y + r.h },
          { x: r.x, y: r.y + r.h },
        ];
        return (
          <g key={id}>
            <path d={path([...corners, corners[0]])} fill="#26372c" stroke="#799271" />
            <path
              d={
                corners
                  .map(
                    (p, i) => `${i ? 'L' : 'M'}${project(p.x, p.y)[0]},${project(p.x, p.y)[1] - 24}`
                  )
                  .join(' ') + 'Z'
              }
              fill="#1b2923"
              stroke="#657d5d"
            />
            {corners.map((p, i) => (
              <path key={i} d={`M${project(p.x, p.y).join(',')}v-24`} stroke="#657d5d" />
            ))}
          </g>
        );
      })}
      {['Pharmacy', 'Ward A', 'Ward B', 'Charging Station'].map((name) => {
        const p = HOSPITAL_ANCHORS[name],
          [x, y] = project(p.x, p.y);
        return (
          <g key={name}>
            <circle cx={x} cy={y} r="6" fill="none" stroke="#718c68" />
            <text x={x + 12} y={y + 4} fill="#91a18d" fontSize="12" fontFamily="monospace">
              {name}
            </text>
          </g>
        );
      })}
      {fleet.missions.map((m) => (
        <path
          key={m.id}
          d={path(m.route)}
          fill="none"
          stroke="url(#route-color)"
          strokeWidth="2"
          strokeDasharray="5 5"
        />
      ))}
      {fleet.robots.map((robot) => {
        const [x, y] = project(robot.pose.x, robot.pose.y);
        return (
          <g
            key={robot.id}
            className="field-robot"
            style={{ transform: `translate(${x}px,${y}px)` }}
          >
            <ellipse
              rx="22"
              ry="12"
              fill={robot.status === 'BLOCKED' ? '#e4a874' : '#c6eca5'}
              opacity=".09"
            />
            <ellipse
              rx="12"
              ry="6"
              fill="none"
              stroke={robot.status === 'BLOCKED' ? '#e4a874' : '#c6eca5'}
              opacity=".5"
            />
            <path d="M-9,-4 0,-9 9,-4 9,3 0,8 -9,3Z" fill="#c6eca5" />
            <path d="M-9,-4 0,1 9,-4M0,1V8" fill="none" stroke="#496145" />
            <text x="17" y="-13" fill="#d9e6d2" fontSize="11" fontFamily="monospace">
              {robot.id}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
