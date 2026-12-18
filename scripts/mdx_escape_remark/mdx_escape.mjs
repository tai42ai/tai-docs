// Escapes Markdown text for the MDX pages of the site: the text is read as the Markdown it is and written back
// with the site's own Markdown writer and its MDX, GFM and math extensions, which escape whatever MDX would read
// differently, plus the declarations those extensions lack (`SAFE_WRITING`).
//
// Reads one JSON request per line on stdin,
// `{"op": "text" | "cell" | "code" | "code_cell" | "fences", "text": "..."}`, and writes one JSON reply per line on
// stdout, `{"result": ...}` or `{"error": "..."}`.
//
// The text is read as the site reads Markdown in MDX: GFM, no HTML, no `<…>` autolinks, no indented code.

import {createInterface} from 'node:readline'
import {fromMarkdown} from 'mdast-util-from-markdown'
import {gfmFromMarkdown, gfmToMarkdown} from 'mdast-util-gfm'
import {mathToMarkdown} from 'mdast-util-math'
import {mdxToMarkdown} from 'mdast-util-mdx'
import {defaultHandlers, toMarkdown} from 'mdast-util-to-markdown'
import {gfm} from 'micromark-extension-gfm'
import {mdxMd} from 'micromark-extension-mdx-md'

const READING = {extensions: [gfm(), mdxMd()], mdastExtensions: [gfmFromMarkdown()]}
// What follows a shortcut reference can join it into another construct; the collapsed form reads the same and
// cannot be joined.
function writtenCollapsed(handle) {
  const writeCollapsed = (node, parent, state, info) =>
    handle(node.referenceType === 'shortcut' ? {...node, referenceType: 'collapsed'} : node, parent, state, info)
  writeCollapsed.peek = handle.peek
  return writeCollapsed
}

const SAFE_WRITING = {
  // MDX reads a line opening with `import ` or `export ` as ESM.
  unsafe: [
    {atBreak: true, character: 'i', after: 'mport '},
    {atBreak: true, character: 'e', after: 'xport '}
  ],
  handlers: {
    linkReference: writtenCollapsed(defaultHandlers.linkReference),
    imageReference: writtenCollapsed(defaultHandlers.imageReference)
  }
}
const WRITING = {extensions: [gfmToMarkdown(), mdxToMarkdown(), mathToMarkdown(), SAFE_WRITING]}
// A cell's text is read where it stands, inside a table row.
const CELL_ROW_BEFORE = '| a |\n| - |\n| '
const CELL_ROW_AFTER = ' |'

// A fragment of a page carries no line ending of its own: the one the writer ends a document with is dropped.
function write(node) {
  const written = toMarkdown(node, WRITING)
  return written.endsWith('\n') ? written.slice(0, -1) : written
}

function escapeText(text) {
  return write(fromMarkdown(text, READING))
}

// A cell is one line: its whitespace runs are one space. A backslash before a pipe of the text escapes the
// backslash, so the pipe after it ends the cell: the row's cells are written apart by the delimiter the writer
// puts between cells.
function escapeCell(text) {
  const line = text.split(/\s+/).filter(Boolean).join(' ')
  const [table] = fromMarkdown(CELL_ROW_BEFORE + line.replaceAll('|', '\\|') + CELL_ROW_AFTER, READING).children
  return table.children[1].children.map(write).join(' | ')
}

// A code span renders a line ending as a space, and a blank line would end it: each line ending is one space.
function inlineCodeOf(text) {
  return {type: 'inlineCode', value: text.replace(/\r\n|\r|\n/g, ' ')}
}

function describe(nodes) {
  return nodes
    .map(node => {
      const value = node.value === undefined ? '' : ` ${JSON.stringify(node.value)}`
      return node.type + value + (node.children ? `(${describe(node.children)})` : '')
    })
    .join(', ')
}

// Some values cannot be held by a code span in that place on the site's reader.
function readBack(written, code, readInPlace) {
  const {read, phrasing} = readInPlace(written)
  if (phrasing.length === 1 && phrasing[0].type === 'inlineCode' && phrasing[0].value === code.value) return written
  const value = JSON.stringify(code.value)
  throw new Error(`no code span reads back as ${value} here: ${JSON.stringify(written)} reads as ${describe(read)}`)
}

// A prose span stands alone as one paragraph.
function readProseSpan(written) {
  const blocks = fromMarkdown(written, READING).children
  return {read: blocks, phrasing: blocks.length === 1 && blocks[0].type === 'paragraph' ? blocks[0].children : []}
}

// A cell's span stands inside a table row, as the row's one cell.
function readCellSpan(written) {
  const blocks = fromMarkdown(CELL_ROW_BEFORE + written + CELL_ROW_AFTER, READING).children
  const rows = blocks.length === 1 && blocks[0].type === 'table' ? blocks[0].children.slice(1) : []
  const [row] = rows
  return {
    read: rows.length > 0 ? rows : blocks,
    phrasing: rows.length === 1 && row.children.length === 1 ? row.children[0].children : []
  }
}

function writeCodeSpan(text) {
  const code = inlineCodeOf(text)
  return readBack(write(code), code, readProseSpan)
}

function writeCodeCell(text) {
  const code = inlineCodeOf(text)
  return readBack(write({type: 'tableCell', children: [code]}), code, readCellSpan)
}

// The text split at its fenced blocks: the stretches outside them at even indices, the blocks at odd.
function splitAtFencedCode(text) {
  const parts = []
  let last = 0
  const visit = node => {
    if (node.type === 'code') {
      const {start, end} = node.position
      parts.push(text.slice(last, start.offset), text.slice(start.offset, end.offset))
      last = end.offset
    }
    node.children?.forEach(visit)
  }
  visit(fromMarkdown(text, READING))
  parts.push(text.slice(last))
  return parts
}

const OPERATIONS = {
  text: escapeText,
  cell: escapeCell,
  code: writeCodeSpan,
  code_cell: writeCodeCell,
  fences: splitAtFencedCode
}

for await (const line of createInterface({input: process.stdin, crlfDelay: Infinity})) {
  let reply
  try {
    const {op, text} = JSON.parse(line)
    const operation = OPERATIONS[op]
    if (operation === undefined) throw new Error(`unknown operation ${JSON.stringify(op)}`)
    if (typeof text !== 'string') throw new Error(`the text of a request is a string, not ${JSON.stringify(text)}`)
    reply = {result: operation(text)}
  } catch (error) {
    reply = {error: String(error?.stack ?? error)}
  }
  process.stdout.write(JSON.stringify(reply) + '\n')
}
