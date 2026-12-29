import { Fragment, type ReactNode } from "react";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "paragraph"; lines: string[] };

/** `**đậm**` → <strong>; phần còn lại là chữ thường (React tự escape, không dùng innerHTML). */
function inline(text: string, key: string): ReactNode[] {
  return text
    .split(/(\*\*[^*\n]+\*\*)/g)
    .filter(Boolean)
    .map((part, i) =>
      part.length > 4 && part.startsWith("**") && part.endsWith("**") ? (
        <strong key={`${key}-${i}`} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      ) : (
        <Fragment key={`${key}-${i}`}>{part}</Fragment>
      ),
    );
}

function parse(source: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];
  let items: string[] = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ kind: "paragraph", lines: paragraph });
    if (items.length) blocks.push({ kind: "list", items });
    paragraph = [];
    items = [];
  };
  for (const raw of source.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trim();
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    const bullet = /^[*•-]\s+(.+)$/.exec(line);
    if (!line) {
      flush();
    } else if (bullet) {
      if (paragraph.length) flush();
      items.push(bullet[1]);
    } else if (heading) {
      flush();
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
    } else {
      if (items.length) flush();
      paragraph.push(line);
    }
  }
  flush();
  return blocks;
}

function BulletList({ items, id, className = "" }: { items: string[]; id: string; className?: string }) {
  return (
    <ul className={`list-disc space-y-1 pl-5 ${className}`}>
      {items.map((item, j) => (
        <li key={j}>{inline(item, `${id}-${j}`)}</li>
      ))}
    </ul>
  );
}

/** Câu trả lời của trợ lý: cùng cú pháp, nhưng thừa hưởng cỡ chữ và màu của khung chứa, không sinh thẻ tiêu đề. */
export function RichText({ source }: { source: string }) {
  return (
    <div className="space-y-2 break-words">
      {parse(source).map((block, i) =>
        block.kind === "list" ? (
          <BulletList key={i} items={block.items} id={`l${i}`} />
        ) : (
          <p key={i} className={`whitespace-pre-line ${block.kind === "heading" ? "font-semibold" : ""}`}>
            {(block.kind === "heading" ? [block.text] : block.lines).map((line, j) => (
              <Fragment key={j}>
                {j > 0 && "\n"}
                {inline(line, `p${i}-${j}`)}
              </Fragment>
            ))}
          </p>
        ),
      )}
    </div>
  );
}

/**
 * Markdown tối giản cho nội dung giáo dục từ API (`EducationContent.body_md`): tiêu đề (`#`), chữ đậm (`**…**`),
 * gạch đầu dòng và đoạn văn (giữ xuống dòng). Ký hiệu khác hiển thị nguyên văn; không render HTML từ dữ liệu.
 */
export function SimpleMarkdown({ source }: { source: string }) {
  return (
    <div className="space-y-3">
      {parse(source).map((block, i) =>
        block.kind === "heading" ? (
          block.level <= 3 ? (
            <h3 key={i} className="pt-2 text-base font-semibold text-slate-900">
              {inline(block.text, `h${i}`)}
            </h3>
          ) : (
            <h4 key={i} className="pt-1 text-sm font-semibold text-slate-900">
              {inline(block.text, `h${i}`)}
            </h4>
          )
        ) : block.kind === "list" ? (
          <BulletList key={i} items={block.items} id={`l${i}`} className="max-w-prose text-base leading-relaxed text-slate-700" />
        ) : (
          <p key={i} className="max-w-prose whitespace-pre-line text-base leading-relaxed text-slate-700">
            {block.lines.map((line, j) => (
              <Fragment key={j}>
                {j > 0 && "\n"}
                {inline(line, `p${i}-${j}`)}
              </Fragment>
            ))}
          </p>
        ),
      )}
    </div>
  );
}
