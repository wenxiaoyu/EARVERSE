export const STRUCTURE_LABELS: Record<string, string> = {
  opening: "开场",
  asking: "询问",
  clarifying: "澄清",
  opinion: "观点",
  agreeing: "赞同",
  disagreeing: "异议",
  requesting: "请求",
  handling_objections: "处理异议",
  summarizing: "总结",
  closing: "收尾",
};

export type StructureItem = { fn: string; used: boolean; quote?: string; note?: string };

/** 沟通结构复盘清单：逐项展示 10 个沟通功能是否用到。 */
export default function StructureList({ structure }: { structure: StructureItem[] }) {
  return (
    <div className="cs-structure">
      {structure.map((s, i) => (
        <div key={i} className={`cs-fn ${s.used ? "used" : "missed"}`}>
          <span className="cs-fn-mark">{s.used ? "✓" : "○"}</span>
          <span className="cs-fn-name">{STRUCTURE_LABELS[s.fn] || s.fn}</span>
          {s.used
            ? (s.quote ? <span className="cs-fn-quote">“{s.quote}”</span> : null)
            : (s.note ? <span className="cs-fn-note">{s.note}</span> : null)}
        </div>
      ))}
    </div>
  );
}
