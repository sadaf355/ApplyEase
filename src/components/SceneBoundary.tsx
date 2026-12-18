import { Component, ReactNode } from 'react';

type Props = { children: ReactNode; fallback?: ReactNode };

/**
 * 3D scenes and animations are decoration. If WebGL is unavailable, an asset fails to load or the lazy chunk
 * cannot be fetched, show the fallback (or nothing) instead of taking the whole app down.
 */
export default class SceneBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.warn('Decorative scene disabled:', error);
  }

  render() {
    return this.state.failed ? (this.props.fallback ?? null) : this.props.children;
  }
}
