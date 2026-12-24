// Small Markdown renderer. It only creates DOM nodes and text, never HTML strings,
// so model output cannot inject markup or scripts.

function node(tag, text) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  return element;
}

const INLINE = /(`+)([\s\S]+?)\1|\*\*([^\s*](?:[\s\S]*?[^\s])?)\*\*|\*([^\s*](?:[^*\n]*[^\s*])?)\*|\[([^\]\n]+)\]\(([^\s)]+)\)/g;

function appendInline(parent, text) {
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > last) parent.append(text.slice(last, match.index));
    last = match.index + match[0].length;
    if (match[2] !== undefined) {
      parent.append(node("code", match[2].trim()));
    } else if (match[3] !== undefined) {
      const strong = node("strong");
      appendInline(strong, match[3]);
      parent.append(strong);
    } else if (match[4] !== undefined) {
      const emphasis = node("em");
      appendInline(emphasis, match[4]);
      parent.append(emphasis);
    } else if (/^https?:\/\//i.test(match[6])) {
      const link = node("a", match[5]);
      link.href = match[6];
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      parent.append(link);
    } else {
      parent.append(match[0]);
    }
  }
  if (last < text.length) parent.append(text.slice(last));
}

function inlineNode(tag, text) {
  const element = node(tag);
  appendInline(element, text);
  return element;
}

const FENCE = /^\s*(```+|~~~+)/;
const HEADING = /^(#{1,6})\s+(.+?)\s*#*$/;
const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/;

function cells(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function startsBlock(lines, index) {
  const line = lines[index];
  return FENCE.test(line) || HEADING.test(line) || ITEM.test(line) || RULE.test(line) || /^\s*>/.test(line) ||
    (line.includes("|") && TABLE_RULE.test(lines[index + 1] || ""));
}

function parseList(lines, start) {
  const first = lines[start].match(ITEM);
  const indent = first[1].length;
  const ordered = /\d/.test(first[2]);
  const list = node(ordered ? "ol" : "ul");
  if (ordered) list.start = parseInt(first[2], 10);
  let index = start;
  while (index < lines.length) {
    const match = lines[index].match(ITEM);
    if (match && match[1].length > indent && list.lastElementChild) {
      const nested = parseList(lines, index);
      list.lastElementChild.append(nested.list);
      index = nested.next;
    } else if (match && match[1].length === indent && /\d/.test(match[2]) === ordered) {
      list.append(inlineNode("li", match[3]));
      index += 1;
    } else if (!match && lines[index].trim() && /^\s/.test(lines[index]) && !FENCE.test(lines[index])) {
      list.lastElementChild.append(" ");
      appendInline(list.lastElementChild, lines[index].trim());
      index += 1;
    } else if (!lines[index].trim() && ITEM.test(lines[index + 1] || "")) {
      index += 1;
    } else {
      break;
    }
  }
  return { list, next: index };
}

export function renderMarkdown(text) {
  const fragment = document.createDocumentFragment();
  const lines = String(text).replace(/\r\n?/g, "\n").split("\n");
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) { index += 1; continue; }

    const fence = line.match(FENCE);
    if (fence) {
      const code = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith(fence[1])) code.push(lines[index++]);
      index += 1;
      const block = node("pre");
      block.append(node("code", code.join("\n")));
      fragment.append(block);
      continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      fragment.append(inlineNode("h" + Math.min(heading[1].length + 2, 5), heading[2]));
      index += 1;
      continue;
    }

    if (RULE.test(line)) {
      fragment.append(node("hr"));
      index += 1;
      continue;
    }

    if (ITEM.test(line)) {
      const parsed = parseList(lines, index);
      fragment.append(parsed.list);
      index = parsed.next;
      continue;
    }

    if (/^\s*>/.test(line)) {
      const quote = [];
      while (index < lines.length && /^\s*>/.test(lines[index])) quote.push(lines[index++].replace(/^\s*>\s?/, ""));
      const block = node("blockquote");
      block.append(renderMarkdown(quote.join("\n")));
      fragment.append(block);
      continue;
    }

    if (line.includes("|") && TABLE_RULE.test(lines[index + 1] || "")) {
      const table = node("table");
      const head = node("tr");
      const columns = cells(line);
      columns.forEach((cell) => head.append(inlineNode("th", cell)));
      table.append(head);
      index += 2;
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
        const row = node("tr");
        const values = cells(lines[index++]);
        columns.forEach((_, column) => row.append(inlineNode("td", values[column] || "")));
        table.append(row);
      }
      fragment.append(table);
      continue;
    }

    const paragraph = [line];
    index += 1;
    while (index < lines.length && lines[index].trim() && !startsBlock(lines, index)) paragraph.push(lines[index++]);
    fragment.append(inlineNode("p", paragraph.join("\n")));
  }
  return fragment;
}
