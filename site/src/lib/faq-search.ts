// search only reads markdown nodes: a question lives in an attribute, and results must point at its accordion
interface Node {
  type: string;
  name?: string | null;
  value?: unknown;
  attributes?: { name?: string; value?: unknown }[];
  children?: Node[];
  data?: Record<string, unknown>;
}

const text = (node: Node): string =>
  typeof node.value === 'string' ? node.value : (node.children ?? []).map(text).join('');

function blocks(node: Node): string[] {
  if (node.type === 'paragraph' || node.type === 'code') return [text(node)];
  return (node.children ?? []).flatMap(blocks);
}

export function remarkFaqSearch() {
  return function visit(node: Node) {
    if (node.name !== 'Accordion') return node.children?.forEach(visit);
    const attribute = (name: string) => String(node.attributes?.find((a) => a.name === name)?.value ?? '');
    const id = attribute('id');
    node.data = {
      ...node.data,
      structuredData: {
        contents: [{ id, content: attribute('title') }, ...blocks(node).map((content) => ({ heading: id, content }))],
      },
    };
  };
}
