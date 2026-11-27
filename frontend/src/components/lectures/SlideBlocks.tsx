import type { Block } from "../../types/api";

interface BulletNode {
  text: string;
  children: BulletNode[];
}

function buildBulletTree(bullets: Block[]): BulletNode[] {
  const root: BulletNode = { text: "", children: [] };
  const stack: { level: number; node: BulletNode }[] = [{ level: -1, node: root }];
  for (const bullet of bullets) {
    const level = bullet.level ?? 0;
    while (stack[stack.length - 1].level >= level) stack.pop();
    const node: BulletNode = { text: bullet.text, children: [] };
    stack[stack.length - 1].node.children.push(node);
    stack.push({ level, node });
  }
  return root.children;
}

function BulletList({ nodes }: { nodes: BulletNode[] }) {
  return (
    <ul className="list-disc space-y-0.5 pl-5">
      {nodes.map((node, i) => (
        <li key={i}>
          {node.text}
          {node.children.length > 0 ? <BulletList nodes={node.children} /> : null}
        </li>
      ))}
    </ul>
  );
}

function Table({ rows }: { rows: string[][] }) {
  const [head, ...body] = rows;
  return (
    <div className="overflow-x-auto">
      <table className="border-collapse text-sm">
        {head ? (
          <thead>
            <tr>
              {head.map((cell, i) => (
                <th key={i} scope="col" className="border border-line bg-paper-2 px-2 py-1 text-left font-medium">
                  {cell}
                </th>
              ))}
            </tr>
          </thead>
        ) : null}
        <tbody>
          {body.map((row, r) => (
            <tr key={r}>
              {row.map((cell, c) => (
                <td key={c} className="border border-line px-2 py-1">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SlideBlocks({ blocks }: { blocks: Block[] }) {
  if (blocks.length === 0) {
    return <p className="text-sm text-ink-muted">No text found on this slide.</p>;
  }

  const out: React.ReactNode[] = [];
  for (let i = 0; i < blocks.length; i++) {
    const block = blocks[i];
    if (block.type === "bullet") {
      const run: Block[] = [];
      while (i < blocks.length && blocks[i].type === "bullet") run.push(blocks[i++]);
      i--;
      out.push(<BulletList key={i} nodes={buildBulletTree(run)} />);
    } else if (block.type === "heading") {
      out.push(
        <h3 key={i} className="font-serif text-base font-semibold">
          {block.text}
        </h3>,
      );
    } else if (block.type === "code") {
      out.push(
        <pre key={i} className="overflow-x-auto rounded-sm border border-line bg-paper-2 p-2 font-mono text-xs">
          <code>{block.text}</code>
        </pre>,
      );
    } else if (block.type === "table") {
      out.push(<Table key={i} rows={block.rows ?? []} />);
    } else {
      out.push(
        <p key={i} className="text-sm">
          {block.text}
        </p>,
      );
    }
  }
  return <div className="space-y-2 [overflow-wrap:anywhere]">{out}</div>;
}
