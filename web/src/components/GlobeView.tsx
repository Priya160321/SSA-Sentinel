import { useEffect, useRef, useState } from 'react';
import * as Cesium from 'cesium';
import { readThemeColor } from '../styles/theme';

interface Props {
  satelliteName: string;
  latitudeDeg: number;
  longitudeDeg: number;
  altitudeKm: number;
}

export function GlobeView({ satelliteName, latitudeDeg, longitudeDeg, altitudeKm }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewerRef = useRef<Cesium.Viewer | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!containerRef.current) return;
    try {
      // No Ion token required: use an open imagery provider and disable
      // Ion-dependent widgets (base layer picker, geocoder) so the globe
      // still renders for a fresh clone with no credentials configured.
      const viewer = new Cesium.Viewer(containerRef.current, {
        baseLayer: new Cesium.ImageryLayer(
          new Cesium.OpenStreetMapImageryProvider({ url: 'https://tile.openstreetmap.org/' }),
        ),
        baseLayerPicker: false,
        geocoder: false,
        homeButton: false,
        sceneModePicker: false,
        navigationHelpButton: false,
        animation: false,
        timeline: false,
        fullscreenButton: false,
        infoBox: false,
        selectionIndicator: false,
      });
      viewerRef.current = viewer;
    } catch (err) {
      // Spec section 41: if Cesium fails to initialize, show a useful
      // fallback rather than crashing the entire dashboard.
      console.error('Cesium failed to initialize:', err);
      setFailed(true);
    }

    return () => {
      viewerRef.current?.destroy();
      viewerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const viewer = viewerRef.current;
    if (!viewer || failed) return;
    try {
      viewer.entities.removeAll();
      const position = Cesium.Cartesian3.fromDegrees(longitudeDeg, latitudeDeg, altitudeKm * 1000);
      viewer.entities.add({
        name: satelliteName,
        position,
        point: { pixelSize: 10, color: Cesium.Color.fromCssColorString(readThemeColor('--app-accent')) ?? Cesium.Color.CYAN },
        label: {
          text: satelliteName,
          font: '12px sans-serif',
          pixelOffset: new Cesium.Cartesian2(0, -16),
          fillColor: Cesium.Color.fromCssColorString(readThemeColor('--app-text')) ?? Cesium.Color.WHITE,
        },
      });
      viewer.camera.flyTo({ destination: Cesium.Cartesian3.fromDegrees(longitudeDeg, latitudeDeg, altitudeKm * 1000 + 5_000_000) });
    } catch (err) {
      console.error('Cesium entity update failed:', err);
      setFailed(true);
    }
  }, [satelliteName, latitudeDeg, longitudeDeg, altitudeKm, failed]);

  if (failed) {
    return (
      <div className="flex h-80 items-center justify-center rounded-lg border border-dashed border-slate-700 text-sm text-slate-500">
        3D globe unavailable in this environment. Position: {latitudeDeg.toFixed(2)}°, {longitudeDeg.toFixed(2)}°,{' '}
        {altitudeKm.toFixed(0)} km altitude.
      </div>
    );
  }

  return <div ref={containerRef} className="h-80 w-full overflow-hidden rounded-lg" />;
}
