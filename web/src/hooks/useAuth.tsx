import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { login as apiLogin, getMe, setUnauthorizedHandler } from '../services/apiClient';

interface AuthState {
  username: string | null;
  role: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [username, setUsername] = useState<string | null>(null);
  const [role, setRole] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const logout = () => {
    localStorage.removeItem('ssa_token');
    setUsername(null);
    setRole(null);
  };

  useEffect(() => {
    setUnauthorizedHandler(logout);
    const token = localStorage.getItem('ssa_token');
    if (!token) {
      setIsLoading(false);
      return;
    }
    getMe()
      .then((me) => {
        setUsername(me.username);
        setRole(me.role);
      })
      .catch(() => logout())
      .finally(() => setIsLoading(false));
  }, []);

  const login = async (u: string, p: string) => {
    const token = await apiLogin(u, p);
    localStorage.setItem('ssa_token', token);
    const me = await getMe();
    setUsername(me.username);
    setRole(me.role);
  };

  return (
    <AuthContext.Provider
      value={{ username, role, isLoading, isAuthenticated: !!username, login, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
