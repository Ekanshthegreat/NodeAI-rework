import { useEffect, type RefObject } from 'react';

export default function usePointerDepth(target: RefObject<SVGSVGElement>) {
  useEffect(() => {
    if (
      !window.matchMedia('(hover: hover) and (pointer: fine)').matches ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    )
      return;
    let frame = 0;
    const move = (event: PointerEvent) => {
      if (frame) cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const x = Math.max(-1, Math.min(1, (event.clientX / window.innerWidth) * 2 - 1));
        const y = Math.max(-1, Math.min(1, (event.clientY / window.innerHeight) * 2 - 1));
        target.current?.style.setProperty('--depth-x', `${(-y * 2).toFixed(2)}deg`);
        target.current?.style.setProperty('--depth-y', `${(x * 2.5).toFixed(2)}deg`);
        frame = 0;
      });
    };
    const reset = () => {
      cancelAnimationFrame(frame);
      frame = 0;
      target.current?.style.removeProperty('--depth-x');
      target.current?.style.removeProperty('--depth-y');
    };
    window.addEventListener('pointermove', move, { passive: true });
    window.addEventListener('blur', reset);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('blur', reset);
      reset();
    };
  }, [target]);
}
