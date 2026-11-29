import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** 匹配 [mm:ss - mm:ss] 形式的时间戳（转 Markdown 链接以支持点击回看） */
const SEEK_RE = /\[(\d{1,3}):([0-5]?\d)\s*-\s*(\d{1,3}):([0-5]?\d)\]/g;
const SEEK_HREF = "gm-seek://";

function toSeconds(min: string, sec: string) {
  return Number(min) * 60 + Number(sec);
}

export function MarkdownView({
  content,
  onSeek,
}: {
  content: string;
  /** 提供后，笔记内的时间戳变为可点击（跳转视频回看） */
  onSeek?: (start: number, end?: number) => void;
}) {
  const processed =
    onSeek !== undefined
      ? content.replace(SEEK_RE, (_m, m1: string, s1: string, m2: string, s2: string) => {
          const start = toSeconds(m1, s1);
          const end = toSeconds(m2, s2);
          return `[${m1}:${s1} - ${m2}:${s2}](${SEEK_HREF}${start}-${end})`;
        })
      : content;

  return (
    <div className="markdown-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            if (onSeek && href && href.startsWith(SEEK_HREF)) {
              const [s, e] = href.slice(SEEK_HREF.length).split("-").map(Number);
              return (
                <a
                  href="#"
                  onClick={(ev) => {
                    ev.preventDefault();
                    onSeek(s, Number.isFinite(e) ? e : undefined);
                  }}
                  style={{ color: "#4f6ef2", textDecoration: "underline dotted", cursor: "pointer" }}
                >
                  {children}
                </a>
              );
            }
            return (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {processed}
      </ReactMarkdown>
    </div>
  );
}
