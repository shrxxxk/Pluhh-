"use client";

import { useEffect, useMemo, useState } from "react";
import { Activity, Cpu, Wifi, WifiOff } from "lucide-react";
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
const WS_URL = API.replace(/^http/, "ws") + "/ws/runs";

type Run = {
  run_id: string;
  run_name: string;
  platform: "kaggle" | "colab" | "local";
  status: "running" | "completed" | "failed" | "stalled";
  current_epoch: number;
  total_epochs: number | null;
  latest_metrics: Record<string, number>;
  gpu_mem_mb: number | null;
  last_heartbeat: number;
};

type MetricPoint = {
  epoch: number;
  step?: number | null;
  metrics: Record<string, number>;
  timestamp?: number;
};

const STANDARD_CARDS: [string, string[]][] = [
  ["Train Loss", ["train_loss", "loss"]],
  ["Val Loss", ["val_loss"]],
  ["Train Accuracy", ["train_accuracy", "train_acc"]],
  ["Val Accuracy", ["val_accuracy", "val_acc"]],
  ["Precision", ["val_precision", "precision"]],
  ["Recall", ["val_recall", "recall"]],
  ["Macro F1", ["val_f1", "f1"]],
];

const STATUS_BADGE: Record<string, string> = {
  running: "bg-blue-500/20 text-blue-300 border-blue-500/40",
  stalled: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  completed: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  failed: "bg-red-500/20 text-red-300 border-red-500/40",
};

const PLATFORM_BADGE: Record<string, string> = {
  kaggle: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  colab: "bg-orange-500/20 text-orange-300 border-orange-500/40",
  local: "bg-slate-800 text-slate-300 border-slate-700",
};

function pickMetric(
  metrics: Record<string, number> | undefined,
  keys: string[]
): number | undefined {
  if (!metrics) return undefined;
  for (const key of keys) {
    if (typeof metrics[key] === "number") return metrics[key];
  }
  return undefined;
}

export default function Dashboard() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [selected, setSelected] = useState("");
  const [history, setHistory] = useState<MetricPoint[]>([]);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [nowSec, setNowSec] = useState<number | null>(null);

  useEffect(() => {
    const init = window.setTimeout(() => {
      setNowSec(Math.floor(Date.now() / 1000));
    }, 0);
    const tick = window.setInterval(() => {
      setNowSec(Math.floor(Date.now() / 1000));
    }, 5000);
    return () => {
      clearTimeout(init);
      clearInterval(tick);
    };
  }, []);

  useEffect(() => {
    let unmounted = false;

    fetch(`${API}/api/runs`, { cache: "no-store" })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data: Run[]) => {
        if (unmounted) return;
        setRuns(data);
        setError("");
        if (data.length > 0) {
          setSelected((prev) =>
            prev && data.some((r) => r.run_id === prev) ? prev : data[0].run_id
          );
        }
      })
      .catch(() => {
        if (!unmounted) setError("Unable to reach ML Pulse backend.");
      });

    let ws: WebSocket;
    let reconnectTimer: number;

    const connect = () => {
      if (unmounted) return;
      ws = new WebSocket(WS_URL);
      ws.onopen = () => {
        if (!unmounted) {
          setConnected(true);
          setError("");
        }
      };
      ws.onclose = () => {
        if (!unmounted) {
          setConnected(false);
          reconnectTimer = window.setTimeout(connect, 3000);
        }
      };
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "metric_update") {
          const incoming: Run = msg.run;
          setRuns((prev) => {
            const exists = prev.some((r) => r.run_id === incoming.run_id);
            if (!exists) return [incoming, ...prev];
            return prev.map((r) => (r.run_id === incoming.run_id ? incoming : r));
          });
          setSelected((prev) => prev || incoming.run_id);
          setHistory((prev) => {
            // Append live point if it belongs to the currently selected run.
            if (prev.length === 0) return prev;
            return prev;
          });
        } else if (msg.type === "status_change") {
          setRuns((prev) =>
            prev.map((r) =>
              r.run_id === msg.run_id ? { ...r, status: msg.status } : r
            )
          );
        }
      };
    };

    connect();
    return () => {
      unmounted = true;
      clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  const currentRun = runs.find((run) => run.run_id === selected);
  const currentEpoch = currentRun?.current_epoch;
  const currentHeartbeat = currentRun?.last_heartbeat;

  useEffect(() => {
    if (!selected) return;

    let active = true;
    fetch(`${API}/api/runs/${selected}/history`, { cache: "no-store" })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data: MetricPoint[]) => {
        if (active) setHistory(data);
      })
      .catch(() => {
        if (active) setError("Unable to load metric history.");
      });

    return () => {
      active = false;
    };
  }, [selected, currentEpoch, currentHeartbeat]);

  const displayedHistory = useMemo(
    () => (selected ? history : []),
    [selected, history]
  );

  const latest =
    currentRun?.latest_metrics ??
    displayedHistory[displayedHistory.length - 1]?.metrics;

  const progress =
    currentRun && currentRun.total_epochs && currentRun.total_epochs > 0
      ? Math.min(100, (currentRun.current_epoch / currentRun.total_epochs) * 100)
      : 0;

  const chartData = useMemo(
    () =>
      displayedHistory.map((m) => ({
        epoch: m.epoch,
        train_loss: pickMetric(m.metrics, ["train_loss", "loss"]),
        val_loss: pickMetric(m.metrics, ["val_loss"]),
        train_accuracy: pickMetric(m.metrics, ["train_accuracy", "train_acc"]),
        val_accuracy: pickMetric(m.metrics, ["val_accuracy", "val_acc"]),
      })),
    [displayedHistory]
  );

  const secondsAgo =
    currentRun && nowSec !== null
      ? Math.max(0, Math.round(nowSec - currentRun.last_heartbeat))
      : null;

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 p-4 md:p-8">
      <div className="mx-auto max-w-4xl">
        <header className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <Activity className="h-6 w-6 text-blue-400" />
              ML Pulse
            </h1>
            <p className="text-slate-400 text-sm mt-1">
              Kaggle &amp; Colab Live Training Monitor
            </p>
          </div>
          <span className="flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium">
            {connected ? (
              <>
                <Wifi className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-emerald-300">Live</span>
              </>
            ) : (
              <>
                <WifiOff className="h-3.5 w-3.5 text-amber-400" />
                <span className="text-amber-300">Reconnecting</span>
              </>
            )}
          </span>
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
              <option value="">No training runs yet</option>
            ) : (
              runs.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  [{run.platform.toUpperCase()}] {run.run_name} ({run.status})
                </option>
              ))
            )}
          </select>
        </section>

        {!currentRun ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-8 text-center text-slate-400">
            No training experiments yet. Start a Kaggle or Colab run with{" "}
            <code className="text-slate-200">TrainingMonitor</code>.
          </div>
        ) : (
          <>
            <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5 mb-5">
              <div className="flex justify-between items-start gap-3">
                <div>
                  <div className="flex items-center gap-2 mb-1.5">
                    <span
                      className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                        PLATFORM_BADGE[currentRun.platform] ??
                        PLATFORM_BADGE.local
                      }`}
                    >
                      {currentRun.platform}
                    </span>
                    {secondsAgo !== null && (
                      <span className="text-xs text-slate-400">
                        Heartbeat {secondsAgo}s ago
                      </span>
                    )}
                  </div>
                  <h2 className="text-xl font-bold">{currentRun.run_name}</h2>
                  <p className="text-xs font-mono text-slate-500 mt-0.5">
                    {currentRun.run_id}
                  </p>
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
                  {currentRun.current_epoch}
                  {currentRun.total_epochs ? ` / ${currentRun.total_epochs}` : ""}
                </span>
              </div>

              <div className="mt-2 h-3 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-emerald-500 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="text-right text-sm text-emerald-400 mt-2">
                {currentRun.total_epochs ? `${progress.toFixed(1)}%` : "Running"}
              </p>
            </section>

            <section className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
              {STANDARD_CARDS.map(([label, keys]) => {
                const val = pickMetric(latest, keys);
                return (
                  <div
                    key={label}
                    className="rounded-xl bg-slate-900 border border-slate-800 p-4"
                  >
                    <p className="text-xs text-slate-400">{label}</p>
                    <p className="text-xl font-bold mt-2">
                      {typeof val === "number" ? val.toFixed(4) : "--"}
                    </p>
                  </div>
                );
              })}
              <div className="rounded-xl bg-slate-900 border border-slate-800 p-4">
                <p className="text-xs text-slate-400 flex items-center gap-1">
                  <Cpu className="h-3.5 w-3.5 text-slate-400" />
                  GPU VRAM
                </p>
                <p className="text-xl font-bold mt-2">
                  {currentRun.gpu_mem_mb !== null
                    ? `${currentRun.gpu_mem_mb} MB`
                    : "--"}
                </p>
              </div>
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
