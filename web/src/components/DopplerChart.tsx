import { Line } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend } from 'chart.js';
import { readThemeColor } from '../styles/theme';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend);

export function DopplerChart({ points }: { points: Array<{ time: string; doppler_hz: number }> }) {
  return <Line data={{
    labels: points.map((point) => new Date(point.time).toLocaleTimeString()),
    datasets: [{ label: 'Predicted Doppler offset (Hz)', data: points.map((point) => point.doppler_hz),
      borderColor: readThemeColor('--app-accent-hover'), pointRadius: 0, tension: 0.15 }],
  }} options={{ responsive: true, plugins: { legend: { labels: { color: readThemeColor('--app-muted') } } },
    scales: { x: { ticks: { color: readThemeColor('--app-muted'), maxTicksLimit: 8 }, grid: { color: readThemeColor('--app-border') } },
      y: { title: { display: true, text: 'Hz', color: readThemeColor('--app-muted') }, ticks: { color: readThemeColor('--app-muted') }, grid: { color: readThemeColor('--app-border') } } } }} />;
}
