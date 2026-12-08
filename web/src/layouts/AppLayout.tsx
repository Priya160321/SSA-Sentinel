import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

const navItems = [
  { to: '/', label: 'Dashboard' },
  { to: '/satellites', label: 'Satellite Explorer' },
  { to: '/records', label: 'Orbital Records' },
  { to: '/passes', label: 'Pass Planner' },
  { to: '/alerts', label: 'Alert Center' },
  { to: '/providers', label: 'System Health' },
  { to: '/admin', label: 'Admin' },
];

export function AppLayout() {
  const { username, role, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="flex w-60 flex-col border-r border-slate-800 bg-slate-950/60 p-4">
        <div className="mb-6">
          <h1 className="text-lg font-bold tracking-tight text-sky-400">SSA Sentinel</h1>
          <p className="text-xs text-slate-500">Space Situational Awareness</p>
        </div>
        <nav className="flex-1 space-y-1" aria-label="Main navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `block rounded-md px-3 py-2 text-sm font-medium transition ${
                  isActive ? 'bg-sky-500/15 text-sky-300' : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-800 pt-3 text-xs text-slate-500">
          <p className="font-medium text-slate-300">{username}</p>
          <p>{role}</p>
          <button
            onClick={handleLogout}
            className="mt-2 w-full rounded-md border border-slate-700 px-3 py-1.5 text-left text-slate-400 hover:bg-slate-800"
          >
            Log out
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto p-6">
        <Outlet />
      </main>
    </div>
  );
}
