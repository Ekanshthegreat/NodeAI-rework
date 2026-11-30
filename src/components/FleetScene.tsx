import { Component, Suspense, lazy, type ComponentProps, type ReactNode } from 'react';

const Canvas3D = lazy(() =>
  import('./Canvas3D/Canvas3D').then((module) => ({ default: module.Canvas3D }))
);
class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <p className="empty-state" role="status">
        The 3D view could not load. Switch to the 2D map to continue.
      </p>
    ) : (
      this.props.children
    );
  }
}
export default function FleetScene(props: ComponentProps<typeof Canvas3D>) {
  return (
    <div className="three-view">
      <SceneBoundary>
        <Suspense fallback={<p className="empty-state">Loading 3D view…</p>}>
          <Canvas3D {...props} />
        </Suspense>
      </SceneBoundary>
    </div>
  );
}
