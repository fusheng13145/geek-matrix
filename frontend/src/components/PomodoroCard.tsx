import { useEffect, useRef, useState } from "react";
import { Button, Card, Progress, Segmented, Tag, Typography } from "antd";
import { PauseOutlined, PlayCircleOutlined, ReloadOutlined } from "@ant-design/icons";

/** 番茄钟：25 分钟专注 / 5 分钟休息，完成专注自动记录到本地（供周报展示）。 */

const FOCUS_SEC = 25 * 60;
const BREAK_SEC = 5 * 60;

interface PomoStore {
  date: string;
  sessions: number;
  focusMinutes: number;
}

function loadStore(): PomoStore {
  const today = new Date().toISOString().slice(0, 10);
  try {
    const raw = JSON.parse(localStorage.getItem("gm_pomo") || "{}") as Partial<PomoStore>;
    if (raw.date === today) {
      return { date: today, sessions: raw.sessions ?? 0, focusMinutes: raw.focusMinutes ?? 0 };
    }
  } catch {
    /* fallthrough */
  }
  return { date: today, sessions: 0, focusMinutes: 0 };
}

export function PomodoroCard() {
  const [mode, setMode] = useState<"focus" | "break">("focus");
  const [remaining, setRemaining] = useState(FOCUS_SEC);
  const [running, setRunning] = useState(false);
  const [store, setStore] = useState<PomoStore>(loadStore);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const modeRef = useRef(mode);
  modeRef.current = mode;

  useEffect(() => {
    if (!running) return;
    timerRef.current = setInterval(() => {
      setRemaining((r) => {
        if (r > 1) return r - 1;
        // 倒计时结束
        const finishedMode = modeRef.current;
        if ("Notification" in window && Notification.permission === "granted") {
          new Notification(
            finishedMode === "focus" ? "🍅 专注完成，休息一下" : "☕ 休息结束，开始新一轮专注",
          );
        }
        setStore((prev) => {
          const base = loadStore();
          const next =
            finishedMode === "focus"
              ? { ...base, sessions: base.sessions + 1, focusMinutes: base.focusMinutes + 25 }
              : base;
          localStorage.setItem("gm_pomo", JSON.stringify(next));
          return next;
        });
        const nextMode = finishedMode === "focus" ? "break" : "focus";
        setMode(nextMode);
        return nextMode === "focus" ? FOCUS_SEC : BREAK_SEC;
      });
    }, 1000);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [running]);

  function switchMode(m: "focus" | "break") {
    setRunning(false);
    setMode(m);
    setRemaining(m === "focus" ? FOCUS_SEC : BREAK_SEC);
  }

  function reset() {
    setRunning(false);
    setRemaining(mode === "focus" ? FOCUS_SEC : BREAK_SEC);
  }

  const total = mode === "focus" ? FOCUS_SEC : BREAK_SEC;
  const mm = String(Math.floor(remaining / 60)).padStart(2, "0");
  const ss = String(remaining % 60).padStart(2, "0");

  return (
    <Card
      title="番茄钟"
      size="small"
      className="gm-card"
      extra={<Tag color={mode === "focus" ? "geekblue" : "green"}>{mode === "focus" ? "专注" : "休息"}</Tag>}
    >
      <div style={{ textAlign: "center" }}>
        <Progress
          type="circle"
          size={116}
          percent={Math.round(((total - remaining) / total) * 100)}
          format={() => (
            <span style={{ fontSize: 22, fontWeight: 700, fontFamily: "ui-monospace, monospace" }}>
              {mm}:{ss}
            </span>
          )}
          strokeColor={mode === "focus" ? "#4f6ef2" : "#0e9f74"}
        />
        <div style={{ marginTop: 10, display: "flex", justifyContent: "center", gap: 8 }}>
          <Button
            type="primary"
            size="small"
            icon={running ? <PauseOutlined /> : <PlayCircleOutlined />}
            onClick={() => setRunning(!running)}
          >
            {running ? "暂停" : "开始"}
          </Button>
          <Button size="small" icon={<ReloadOutlined />} onClick={reset}>
            重置
          </Button>
        </div>
        <div style={{ marginTop: 8, display: "flex", justifyContent: "center", alignItems: "center", gap: 8 }}>
          <Segmented
            size="small"
            value={mode}
            onChange={(v) => switchMode(v as "focus" | "break")}
            options={[
              { value: "focus", label: "专注 25 分" },
              { value: "break", label: "休息 5 分" },
            ]}
          />
        </div>
        <Typography.Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 8 }}>
          今日完成 {store.sessions} 个番茄 · 专注 {store.focusMinutes} 分钟
        </Typography.Text>
      </div>
    </Card>
  );
}
