import Lottie from 'lottie-react';
import save from '../assets/lottie/save.json';
import success from '../assets/lottie/success.json';
import empty from '../assets/lottie/empty.json';
import { useAccessibility } from '../lib/AccessibilityContext';
import SceneBoundary from './SceneBoundary';

type Props = { type: 'save' | 'success' | 'empty'; label?: string };

const animations = { save, success, empty };

/** A small state animation. With reduced motion, or if the animation cannot render, a static mark is shown instead. */
export default function LottieState({ type, label }: Props) {
  const { reducedMotion } = useAccessibility();
  const glyph = <span className="lottie-static" aria-hidden="true">{type === 'empty' ? '–' : '✓'}</span>;
  return (
    <div className="lottie-state">
      {reducedMotion ? (
        glyph
      ) : (
        <SceneBoundary fallback={glyph}>
          {/* The empty state breathes forever; saving and success play once. */}
          <Lottie animationData={animations[type]} loop={type === 'empty'} autoplay />
        </SceneBoundary>
      )}
      {label && <span className="sr-only">{label}</span>}
    </div>
  );
}
