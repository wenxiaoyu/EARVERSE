import { useState } from "react";
import { api } from "../api";
import ManboChat, { fetchSseTurn, type ManboSession } from "../components/ManboChat";

/** 场景挑战（实战）：复用 Manbo 老师，按语境 LLM 出题 + 口语对话 + 沟通结构复盘。 */
export default function Scenario({
  domain, embedded = false, onReviewed,
}: {
  domain: string; embedded?: boolean; onReviewed?: (review: any) => void;
}) {
  const [scene, setScene] = useState("");

  const session: ManboSession = {
    context: scene || undefined,
    hint: "Manbo only speaks English. 中文会被拒绝，并引导你用英语重说。",
    start: async () => {
      const r = await api.challengeStart(domain);
      setScene(r.scene || "");
      return { text: r.greeting, mood: r.mood || "curious", gesture: r.gesture || "open_palm" };
    },
    streamTurn: async (text, history, signal, onDelta) => {
      const out = await fetchSseTurn("/api/challenge/turn/stream", { domain, text, history }, signal, onDelta);
      return { ...out, correction: "" };
    },
    end: async (history) => {
      const r = await api.challengeEnd(domain, history);
      onReviewed?.(r);
      return r || null;
    },
  };

  return (
    <div className={embedded ? "embedded-scenario" : "coach-page"}>
      {!embedded && (
        <div className="coach-head">
          <div>
            <div className="eyebrow">SCENE CHALLENGE · MANBO</div>
            <h1>场景挑战。</h1>
            <p className="sub">Manbo 即兴出题并扮演对方，直接用口语把事办成；结束后看沟通结构复盘。</p>
          </div>
          <div className="coach-head-right">
            <span className="coach-only">ENGLISH ONLY</span>
          </div>
        </div>
      )}
      <ManboChat session={session} fullscreen={!embedded} autoLive={!embedded} />
    </div>
  );
}
