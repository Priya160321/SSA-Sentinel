import { Line } from 'react-chartjs-2';
import {
  Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend, Title,
} from 'chart.js';
import type { RiskAssessment } from '../types/api';
import { readThemeColor } from '../styles/theme';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend, Title);

export function RiskHistoryChart({ history }: { history: RiskAssessment[] }) {
  const data = {
    labels: history.map((h) => new Date(h.assessed_at).toLocaleString()),
    datasets: [
      {
        label: 'Risk score',
        data: history.map((h) => h.score),
        borderColor: readThemeColor('--app-accent-hover'),
        backgroundColor: readThemeColor('--app-chart-fill'),
        tension: 0.2,
        fill: true,
      },
    ],
  };

  const options = {
    responsive: true,
    plugins: {
      legend: { display: false },
      title: { display: false },
    },
    scales: {
      y: { min: 0, max: 100, ticks: { color: readThemeColor('--app-muted') }, grid: { color: readThemeColor('--app-border') } },
      x: { ticks: { color: readThemeColor('--app-muted'), maxRotation: 0, autoSkip: true }, grid: { color: readThemeColor('--app-border') } },
    },
  };

  return <Line data={data} options={options} />;
}
