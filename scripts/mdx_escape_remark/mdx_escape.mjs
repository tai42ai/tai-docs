// Escapes Markdown text for the MDX pages of the site: the text is read as the Markdown it is and written back
// with the site's own Markdown writer and its MDX, GFM and math extensions, which escape whatever MDX would read
// differently, plus the declarations those extensions lack (`SAFE_WRITING`).
//
// Reads one JSON request per line on stdin,
// `{"op": "text" | "cell" | "code" | "code_cell" | "fences", "text": "..."}`, and writes one JSON reply per line on
// stdout, `{"result": ...}` or `{"error": "..."}`.
//
// The text is read as the site reads Markdown in MDX: GFM, no HTML, no `<…>` autolinks, no indented code.

import { createInterface } from 'node:readline';

import { fromMarkdown } from 'mdast-util-from-markdown';
import { gfmFromMarkdown, gfmToMarkdown } from 'mdast-util-gfm';
import { mathToMarkdown } from 'mdast-util-math';
import { mdxToMarkdown } from 'mdast-util-mdx';
import { defaultHandlers, toMarkdown } from 'mdast-util-to-markdown';
import { gfm } from 'micromark-extension-gfm';
import { mdxMd } from 'micromark-extension-mdx-md';

/** @import {ImageReference, InlineCode, LinkReference, Nodes, Parents, PhrasingContent, TableRow} from 'mdast' */
/** @import {Info, State} from 'mdast-util-to-markdown' */

/**
 * @template {LinkReference | ImageReference} Reference
 * @typedef {((node: Reference, parent: Parents | undefined, state: State, info: Info) => string) & {peek: () => string}} ReferenceHandle
 */

/** @typedef {{read: Nodes[], phrasing: PhrasingContent[]}} SpanReading */

const READING = { extensions: [gfm(), mdxMd()], mdastExtensions: [gfmFromMarkdown()] };

/**
 * What follows a shortcut reference can join it into another construct; the collapsed form reads the same and
 * cannot be joined.
 *
 * @template {LinkReference | ImageReference} Reference
 * @param {ReferenceHandle<Reference>} handle
 * @returns {ReferenceHandle<Reference>}
 */
function writtenCollapsed(handle) {
  return Object.assign(
    /** @type {(node: Reference, parent: Parents | undefined, state: State, info: Info) => string} */
    (node, parent, state, info) =>
      handle(
        node.referenceType === 'shortcut' ? { ...node, referenceType: 'collapsed' } : node,
        parent,
        state,
        info,
      ),
    { peek: handle.peek },
  );
}

const SAFE_WRITING = {
  // MDX reads a line opening with `import ` or `export ` as ESM.
  unsafe: [
    { atBreak: true, character: 'i', after: 'mport ' },
    { atBreak: true, character: 'e', after: 'xport ' },
  ],
  handlers: {
    linkReference: writtenCollapsed(defaultHandlers.linkReference),
    imageReference: writtenCollapsed(defaultHandlers.imageReference),
  },
};
const WRITING = { extensions: [gfmToMarkdown(), mdxToMarkdown(), mathToMarkdown(), SAFE_WRITING] };
// A cell's text is read where it stands, inside a table row.
const CELL_ROW_BEFORE = '| a |\n| - |\n| ';
const CELL_ROW_AFTER = ' |';

/**
 * A fragment of a page carries no line ending of its own: the one the writer ends a document with is dropped.
 *
 * @param {Nodes} node
 */
function write(node) {
  const written = toMarkdown(node, WRITING);
  return written.endsWith('\n') ? written.slice(0, -1) : written;
}

/** @param {string} text */
function escapeText(text) {
  return write(fromMarkdown(text, READING));
}

/**
 * A cell's text read where it stands: the blocks it reads as, and the table's rows under its header where they are
 * that one table.
 *
 * @param {string} written
 * @returns {{blocks: Nodes[], rows: TableRow[]}}
 */
function readCellRows(written) {
  const blocks = fromMarkdown(CELL_ROW_BEFORE + written + CELL_ROW_AFTER, READING).children;
  const [table] = blocks;
  return {
    blocks,
    rows: blocks.length === 1 && table?.type === 'table' ? table.children.slice(1) : [],
  };
}

/**
 * A cell is one line: its whitespace runs are one space. A backslash before a pipe of the text escapes the
 * backslash, so the pipe after it ends the cell: the row's cells are written apart by the delimiter the writer
 * puts between cells.
 *
 * @param {string} text
 */
function escapeCell(text) {
  const line = text.split(/\s+/).filter(Boolean).join(' ');
  const { blocks, rows } = readCellRows(line.replaceAll('|', '\\|'));
  const [row] = rows;
  if (row === undefined)
    throw new Error(`no table row holds ${JSON.stringify(line)}: it reads as ${describe(blocks)}`);
  return row.children.map(write).join(' | ');
}

/**
 * A code span renders a line ending as a space, and a blank line would end it: each line ending is one space.
 *
 * @param {string} text
 * @returns {InlineCode}
 */
function inlineCodeOf(text) {
  return { type: 'inlineCode', value: text.replace(/\r\n|\r|\n/g, ' ') };
}

/**
 * @param {Nodes[]} nodes
 * @returns {string}
 */
function describe(nodes) {
  return nodes
    .map((node) => {
      const value = 'value' in node ? ` ${JSON.stringify(node.value)}` : '';
      return node.type + value + ('children' in node ? `(${describe(node.children)})` : '');
    })
    .join(', ');
}

/**
 * Some values cannot be held by a code span in that place on the site's reader.
 *
 * @param {string} written
 * @param {InlineCode} code
 * @param {(written: string) => SpanReading} readInPlace
 */
function readBack(written, code, readInPlace) {
  const { read, phrasing } = readInPlace(written);
  const [span] = phrasing;
  if (phrasing.length === 1 && span?.type === 'inlineCode' && span.value === code.value)
    return written;
  const value = JSON.stringify(code.value);
  throw new Error(
    `no code span reads back as ${value} here: ${JSON.stringify(written)} reads as ${describe(read)}`,
  );
}

/**
 * A prose span stands alone as one paragraph.
 *
 * @param {string} written
 * @returns {SpanReading}
 */
function readProseSpan(written) {
  const blocks = fromMarkdown(written, READING).children;
  const [paragraph] = blocks;
  return {
    read: blocks,
    phrasing: blocks.length === 1 && paragraph?.type === 'paragraph' ? paragraph.children : [],
  };
}

/**
 * A cell's span stands inside a table row, as the row's one cell.
 *
 * @param {string} written
 * @returns {SpanReading}
 */
function readCellSpan(written) {
  const { blocks, rows } = readCellRows(written);
  const cells = rows.flatMap((row) => row.children);
  const [cell] = cells;
  return {
    read: rows.length > 0 ? rows : blocks,
    phrasing: rows.length === 1 && cells.length === 1 && cell ? cell.children : [],
  };
}

/** @param {string} text */
function writeCodeSpan(text) {
  const code = inlineCodeOf(text);
  return readBack(write(code), code, readProseSpan);
}

/** @param {string} text */
function writeCodeCell(text) {
  const code = inlineCodeOf(text);
  return readBack(write({ type: 'tableCell', children: [code] }), code, readCellSpan);
}

/**
 * The text split at its fenced blocks: the stretches outside them at even indices, the blocks at odd.
 *
 * @param {string} text
 */
function splitAtFencedCode(text) {
  /** @type {string[]} */
  const parts = [];
  let last = 0;
  /** @param {Nodes} node */
  const visit = (node) => {
    if (node.type === 'code') {
      const start = node.position?.start.offset;
      const end = node.position?.end.offset;
      if (start === undefined || end === undefined)
        throw new Error('a fenced block was read without its place');
      parts.push(text.slice(last, start), text.slice(start, end));
      last = end;
    }
    if ('children' in node) node.children.forEach(visit);
  };
  visit(fromMarkdown(text, READING));
  parts.push(text.slice(last));
  return parts;
}

/** @type {Record<string, (text: string) => string | string[]>} */
const OPERATIONS = {
  text: escapeText,
  cell: escapeCell,
  code: writeCodeSpan,
  code_cell: writeCodeCell,
  fences: splitAtFencedCode,
};

for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
  let reply;
  try {
    /** @type {{op: string, text: unknown}} */
    const { op, text } = JSON.parse(line);
    const operation = OPERATIONS[op];
    if (operation === undefined) throw new Error(`unknown operation ${JSON.stringify(op)}`);
    if (typeof text !== 'string')
      throw new Error(`the text of a request is a string, not ${JSON.stringify(text)}`);
    reply = { result: operation(text) };
  } catch (error) {
    reply = { error: String(error instanceof Error ? (error.stack ?? error) : error) };
  }
  process.stdout.write(JSON.stringify(reply) + '\n');
}
