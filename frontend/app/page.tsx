"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Activity, LogOut, RefreshCw } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Run = {
  id: string;
  project: string;
  model: string;
  status: string;
  current_epoch: number;
  total_epochs: number;
  started_at: string;
  finished_at?: string | null;
};

type Metric = {
  epoch: number;
  metrics: Record<string, number>;
};

const METRIC_CARDS: [string, string][] = [
  ["Train Loss", "train_loss"],
  ["Val Loss", "val_loss"],
  ["Train Accuracy", "train_accuracy"],
  ["Val Accuracy", "val_accuracy"],
  ["Precision", "val_precision"],
  ["Recall", "val_recall"],
  ["Macro F1", "val_f1"],
];

const STATUS_BADGE: Record<string, string> = {
  running: "bg-blue-500/20 text-blue-300 border-blue-500/40",
  completed: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  failed: "bg-red-500/20 text-red-300 border-red-500/40",
};

export default function Dashboard() {
  const [token, setToken] = useState("");
  const [authenticated, setAuthenticated] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [selected, setSelected] = useState("");
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [error, setError] = useState("");

  const requestWithToken = useCallback(async (path: string, authToken: string) => {
    const response = await fetch(`${API}${path}`, {
      headers: { Authorization: `Bearer ${authToken}` },
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error(`Request failed: ${response.status}`);
    }
    return response.json();
  }, []);

  const request = useCallback(
    (path: string) => requestWithToken(path, token),
    [requestWithToken, token]
  );

  const authenticate = useCallback(
    async (authToken: string) => {
      try {
        const data: Run[] = await requestWithToken("/v1/runs", authToken);
        setToken(authToken);
        setRuns(data);
        setAuthenticated(true);
        localStorage.setItem("monitor_token", authToken);
        setError("");
        if (data.length > 0) setSelected(data[0].id);
      } catch {
        setToken(authToken);
        setError("Invalid token or backend unavailable.");
      }
    },
    [requestWithToken]
  );

  useEffect(() => {
    const saved = localStorage.getItem("monitor_token");
    if (!saved) return;

    let cancelled = false;
    requestWithToken("/v1/runs", saved)
      .then((data: Run[]) => {
        if (cancelled) return;
        setToken(saved);
        setRuns(data);
        setAuthenticated(true);
        setError("");
        if (data.length > 0) setSelected(data[0].id);
      })
      .catch(() => {
        if (cancelled) return;
        setToken(saved);
        setError("Invalid token or backend unavailable.");
      });

    return () => {
      cancelled = true;
    };
  }, [requestWithToken]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    await authenticate(token);
  };

  const logout = () => {
    localStorage.removeItem("monitor_token");
    setToken("");
    setAuthenticated(false);
    setRuns([]);
    setMetrics([]);
    setSelected("");
    setError("");
  };

  useEffect(() => {
    if (!authenticated) return;

    const refresh = async () => {
      try {
        const data: Run[] = await request("/v1/runs");
        setRuns(data);
        setError("");
        if (selected && !data.some((run) => run.id === selected)) {
          setSelected(data[0]?.id ?? "");
        } else if (!selected && data.length > 0) {
          setSelected(data[0].id);
        }
      } catch {
        setError("Unable to refresh experiments.");
      }
    };

    refresh();
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [authenticated, request, selected]);

  useEffect(() => {
    if (!authenticated || !selected) return;

    let active = true;

    const refresh = async () => {
      try {
        const data: Metric[] = await request(`/v1/runs/${selected}/metrics`);
        if (active) setMetrics(data);
      } catch {
        if (active) setError("Unable to load metrics.");
      }
    };

    refresh();
    const timer = setInterval(refresh, 3000);

    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [authenticated, selected, request]);

  const currentRun = runs.find((run) => run.id === selected);
  const displayedMetrics = useMemo(
    () => (authenticated && selected ? metrics : []),
    [authenticated, selected, metrics]
  );
  const latest = displayedMetrics[displayedMetrics.length - 1]?.metrics;

  const progress =
    currentRun && currentRun.total_epochs > 0
      ? Math.min(100, (currentRun.current_epoch / currentRun.total_epochs) * 100)
      : 0;

  const chartData = useMemo(
    () =>
      displayedMetrics.map((m) => ({
        epoch: m.epoch,
        train_loss: m.metrics.train_loss,
        val_loss: m.metrics.val_loss,
        train_accuracy: m.metrics.train_accuracy,
        val_accuracy: m.metrics.val_accuracy,
      })),
    [displayedMetrics]
  );

  if (!authenticated) {
    return (
      <main className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4">
        <form
          onSubmit={handleLogin}
          className="w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-xl"
        >
          <div className="flex items-center gap-2 text-blue-400 mb-2">
            <Activity className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">
              Pluhh Monitor
            </span>
          </div>
          <h1 className="text-2xl font-bold text-white">Kaggle Monitor</h1>
          <p className="text-slate-400 mt-2 text-sm">
            Enter your dashboard access token.
          </p>
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Dashboard token"
            className="mt-6 w-full rounded-lg bg-slate-800 border border-slate-700 p-3 text-white outline-none focus:border-blue-500"
          />
          {error && <p className="text-red-400 text-sm mt-3">{error}</p>}
          <button
            type="submit"
            className="mt-4 w-full rounded-lg bg-blue-600 hover:bg-blue-500 p-3 font-semibold text-white transition-colors"
          >
            Open Dashboard
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 p-4 md:p-8">
      <div className="mx-auto max-w-4xl">
        <header className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <Activity className="h-6 w-6 text-blue-400" />
              Kaggle Monitor
            </h1>
            <p className="text-slate-400 text-sm flex items-center gap-1.5 mt-1">
              <RefreshCw className="h-3.5 w-3.5 text-emerald-400" />
              Live polling every 3s
            </p>
          </div>
          <button
            onClick={logout}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 hover:bg-slate-900 px-3 py-2 text-sm transition-colors"
          >
            <LogOut className="h-4 w-4" />
            Logout
          </button>
        </header>

        {error && <p className="text-amber-400 text-sm mb-4">{error}</p>}

        <section className="mb-6">
          <label className="text-sm text-slate-400">Select experiment</label>
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            className="mt-2 w-full rounded-xl bg-slate-900 border border-slate-800 p-3 text-slate-100 outline-none focus:border-blue-500"
          >
            {runs.length === 0 ? (
              <option value="">No runs available</option>
            ) : (
              runs.map((run) => (
                <option key={run.id} value={run.id}>
                  {run.project} — {run.model} ({run.status})
                </option>
              ))
            )}
          </select>
        </section>

        {!currentRun ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-8 text-center text-slate-400">
            No training experiments yet.
          </div>
        ) : (
          <>
            <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5 mb-5">
              <div className="flex justify-between items-center gap-3">
                <div>
                  <p className="text-slate-400 text-sm">{currentRun.project}</p>
                  <h2 className="text-xl font-bold mt-1">{currentRun.model}</h2>
                </div>
                <span
                  className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                    STATUS_BADGE[currentRun.status] ??
                    "bg-slate-800 text-slate-300 border-slate-700"
                  }`}
                >
                  {currentRun.status.toUpperCase()}
                </span>
              </div>

              <div className="mt-6 flex justify-between text-sm">
                <span className="text-slate-400">Training progress</span>
                <span>
                  {currentRun.current_epoch} / {currentRun.total_epochs}
                </span>
              </div>

              <div className="mt-2 h-3 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-emerald-500 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="text-right text-sm text-emerald-400 mt-2">
                {progress.toFixed(1)}%
              </p>
            </section>

            <section className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
              {METRIC_CARDS.map(([label, key]) => {
                const val = latest?.[key];
                return (
                  <div
                    key={key}
                    className="rounded-xl bg-slate-900 border border-slate-800 p-4"
                  >
                    <p className="text-xs text-slate-400">{label}</p>
                    <p className="text-xl font-bold mt-2">
                      {typeof val === "number" ? val.toFixed(4) : "--"}
                    </p>
                  </div>
                );
              })}
            </section>

            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-4 mb-5">
              <h3 className="font-semibold mb-5">Loss history</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="#334155" />
                    <XAxis dataKey="epoch" stroke="#94A3B8" />
                    <YAxis stroke="#94A3B8" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        borderColor: "#334155",
                        color: "#f8fafc",
                      }}
                    />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="train_loss"
                      name="Train Loss"
                      stroke="#60A5FA"
                      strokeWidth={2}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="val_loss"
                      name="Validation Loss"
                      stroke="#F87171"
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-4">
              <h3 className="font-semibold mb-5">Accuracy history</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="#334155" />
                    <XAxis dataKey="epoch" stroke="#94A3B8" />
                    <YAxis domain={[0, 1]} stroke="#94A3B8" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        borderColor: "#334155",
                        color: "#f8fafc",
                      }}
                    />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="train_accuracy"
                      name="Train Accuracy"
                      stroke="#60A5FA"
                      strokeWidth={2}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="val_accuracy"
                      name="Validation Accuracy"
                      stroke="#4ADE80"
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>
          </>
        )}
      </div>
    </main>
  );
}
