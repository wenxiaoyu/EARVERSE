import { api } from "../api";
import ManboChat, { fetchSseTurn, type ManboSession } from "./ManboChat";

/** 单词卡内的 Manbo 会话：讲义稿开场 + 单词导师追问（中英混合）。 */
export default function WordManboChat({ word }: { word: string }) {
  const session: ManboSession = {
    context: `Word · ${word}`,
    hint: "Manbo 中英文都可以，用中文提问它会用中文回答。",
    start: async () => {
      const r = await api.wordsLecture(word);
      if (r?.spoken && Array.isArray(r?.lines) && r.lines.length) {
        return { text: r.spoken, spoken: r.spoken, lines: r.lines };
      }
      const g = await api.wordsChatStart(word);
      if (g?.reply) return { text: g.reply, spoken: g.spoken || g.reply, mood: g.mood, gesture: g.gesture };
      return null;
    },
    streamTurn: (text, history, signal, onDelta) =>
      fetchSseTurn(`/api/words/${encodeURIComponent(word)}/chat/turn/stream`, { text, history }, signal, onDelta),
  };

  return <ManboChat session={session} />;
}
