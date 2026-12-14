import { useState } from "react";
import { api } from "../api";
import ManboChat, { fetchSseTurn, type ManboSession } from "../components/ManboChat";

/** Live Coach（和 Manbo 聊聊）：English-only 陪练，复用通用 ManboChat。 */
export default function Coach({ domain, onExit }: { domain: string; onExit: () => void }) {
  const [contextStr, setContextStr] = useState("");

  const session: ManboSession = {
    context: contextStr || undefined,
    hint: "Manbo only speaks English. 中文会被拒绝，并引导你用英语重说。",
    start: async () => {
      const r = await api.coachStart(domain);
      const b = r.brief || {};
      const focus = b.focus
        || (b.today_goal?.words?.length ? b.today_goal.words.slice(0, 2).join(" · ") : "")
        || (b.weak_hearing?.[0]?.rule || "");
      const parts = [
        focus && `Focus · ${focus}`,
        b.active_days_this_week != null ? `${b.active_days_this_week} active days this week` : "",
        b.recitation_level ? `Recitation L${b.recitation_level}` : "",
      ].filter(Boolean);
      setContextStr(parts.join(" · "));
      return { text: r.greeting || "Hey, I'm Manbo. Tell me about your day — in English.", mood: r.mood || "warm", gesture: r.gesture || "wave" };
    },
    streamTurn: async (text, history, signal, onDelta) => {
      const out = await fetchSseTurn("/api/coach/turn/stream", { domain, text, history }, signal, onDelta);
      return { ...out, correction: out.correction || "" };
    },
    end: async (history) => {
      const r = await api.coachEnd(domain, history);
      return r || null;
    },
  };

  return (
    <div className="coach-page">
      <div className="coach-head">
        <div>
          <div className="eyebrow">LIVE COACH · MANBO</div>
          <h1>和 Manbo 聊聊。</h1>
          <p className="sub">它了解你的练习状态，记得你们聊过什么；只用英语和你说话。</p>
        </div>
        <div className="coach-head-right">
          <span className="coach-only">ENGLISH ONLY</span>
        </div>
      </div>
      <ManboChat session={session} onExit={onExit} fullscreen autoLive />
    </div>
  );
}
