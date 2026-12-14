import { useEffect } from "react";
import { api } from "../api";
import ManboChat, { fetchSseTurn, type ManboSession } from "./ManboChat";

/** 全局「问 Manbo」抽屉：右侧滑出、置顶覆盖，任意页面可用（English-only）。 */
export default function GlobalManboDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const session: ManboSession = {
    context: "Ask Manbo",
    hint: "Manbo only speaks English. 中文会被拒绝，并引导你用英语重说。",
    start: async () => {
      const r = await api.manboStart();
      return { text: r.greeting || "Hey, I'm Manbo!", mood: r.mood, gesture: r.gesture };
    },
    streamTurn: (text, history, signal, onDelta) =>
      fetchSseTurn("/api/manbo/turn/stream", { text, history }, signal, onDelta),
  };

  return (
    <div className="manbo-drawer-backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="manbo-drawer">
        <div className="manbo-drawer-head">
          <span className="manbo-drawer-title">问 Manbo</span>
          <button className="mini" onClick={onClose} aria-label="关闭">✕</button>
        </div>
        <ManboChat session={session} />
      </div>
    </div>
  );
}
