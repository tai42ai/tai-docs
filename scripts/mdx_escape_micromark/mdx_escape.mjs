// Escapes Markdown text for the MDX pages of the site, reading it with the site's own micromark chain.
//
// Reads one JSON request per line on stdin, `{"op": "text" | "cell" | "fences", "text": "..."}`, and
// writes one JSON reply per line on stdout, `{"result": ...}` or `{"error": "..."}`.
//
// The text is read as the site reads Markdown in MDX (GFM, no HTML, no `<…>` autolinks, no indented
// code), and only what MDX would read differently is rewritten: `{ } < > $` in text become
// character references, as MDX reads them as an expression, a tag or math; a line opening with
// `import ` or `export ` has its first letter as a reference, as MDX reads it as ESM; and a code
// span is written on one line, as MDX reads a line opening with `<` as a tag even inside one.
// Everything else stays as written, but for the autolink literals the escaped text, read again,
// reads otherwise: one it no longer reads as it stands is written as a link to the address the site
// gives it, and one it reads where the text held none has its first letter as a reference.

import {createInterface} from 'node:readline'
import {parse, postprocess, preprocess} from 'micromark'
import {gfm} from 'micromark-extension-gfm'
import {mdxMd} from 'micromark-extension-mdx-md'
import {classifyCharacter} from 'micromark-util-classify-character'

const EXTENSIONS = [gfm(), mdxMd()]
const REFERENCES = {'{': '&#123;', '}': '&#125;', '<': '&lt;', '>': '&gt;', $: '&#36;'}
const ESM_KEYWORD = /(?:import|export) /y
const LINE_ENDING = /\r\n|\r|\n/g
const ASCII_PUNCTUATION = /[!-/:-@[-`{-~]/g
// A backslash and the backslash or pipe after it are one pair, as a table row reads them.
const LINK_TEXT_PUNCTUATION = /\\[\\|]|[!-/:-@[-`{-~]/g
const MARK_BEFORE_LINK = /^[!\\\]*_~]$/
const MARK_AFTER_LINK = /^[*_~]$/
const LINK_PREFIX = {literalAutolinkHttp: '', literalAutolinkWww: 'http://', literalAutolinkEmail: 'mailto:'}
// Text with none of these holds no autolink literal.
const MAY_HOLD_LITERAL = /www|http|@/i
// A cell is read inside a table row, so no block construct opens in it.
const CELL_ROW_BEFORE = '| a |\n| - |\n| '
const CELL_ROW_AFTER = ' |'

function readEvents(text) {
  return postprocess(parse({extensions: EXTENSIONS}).document().write(preprocess()(text, undefined, true)))
}

function exitIndex(events, enterIndex) {
  const token = events[enterIndex][1]
  let index = enterIndex + 1
  while (events[index][1] !== token) index++
  return index
}

function slice(text, token) {
  return text.slice(token.start.offset, token.end.offset)
}

function readLiterals(text) {
  const literals = new Map()
  for (const [kind, token] of readEvents(text)) {
    if (kind === 'enter' && token.type === 'literalAutolink') literals.set(token.start.offset, token.end.offset)
  }
  return literals
}

function opensWithEsmKeyword(text, token) {
  ESM_KEYWORD.lastIndex = token.start.offset
  return token.start.column === 1 && ESM_KEYWORD.test(text)
}

// Each character of a data token as written: an MDX character, a letter opening ESM and a letter in
// `referenced` as a character reference.
function writeDataCharacters(text, token, referenced) {
  const esm = opensWithEsmKeyword(text, token)
  const written = []
  for (let offset = token.start.offset; offset < token.end.offset; offset++) {
    const character = text[offset]
    if (!(esm && offset === token.start.offset) && !referenced.has(offset)) {
      written.push(REFERENCES[character] ?? character)
      continue
    }
    const code = text.codePointAt(offset)
    written.push(`&#${code};`)
    // The low half of a surrogate pair is written with its reference.
    if (code > 0xffff) {
      written.push('')
      offset++
    }
  }
  return written
}

// A line ending in the span is a space, as it renders; the container prefix after it is dropped.
function writeCodeSpan(text, events, enterIndex, exit) {
  let written = ''
  for (let index = enterIndex + 1; index < exit; index++) {
    const [kind, token] = events[index]
    if (kind !== 'enter') continue
    if (token.type === 'lineEnding' || token.type.startsWith('codeText')) {
      written += slice(text, token).replace(LINE_ENDING, ' ')
    }
  }
  return written
}

// Punctuation is backslash-escaped but a backtick, a reference as a backslash does not end a code span. A table
// splits a row at a pipe no backslash escapes, so the text keeps each pipe as escaped or bare as the address
// held it, and the URL holds none.
function writeLinkText(address) {
  return address.replace(LINK_TEXT_PUNCTUATION, written => {
    if (written === '`') return '&#96;'
    if (written === '|') return written
    return written.length === 2 ? `\\${written[0]}\\${written[1]}` : `\\${written}`
  })
}

function writeLinkUrl(url) {
  return url.replace(ASCII_PUNCTUATION, character => {
    if (character === '`') return '&#96;'
    return character === '|' ? '&#124;' : `\\${character}`
  })
}

// A link or image whose label is all of it: no resource and no reference follows the label.
function isShortcutReference(events, enterIndex) {
  const [, token] = events[enterIndex]
  return ['link', 'image'].includes(token.type) && events[exitIndex(events, enterIndex + 1) + 1][1] === token
}

function writeAutolinkLiteral(text, events, enterIndex) {
  const value = events[enterIndex + 1][1]
  const address = slice(text, value)
  return `[${writeLinkText(address)}](${writeLinkUrl(LINK_PREFIX[value.type] + address)})`
}

// Writes the text escaped, the autolink literals that start at an offset in `linked` as links and the others as
// they stand. Returns the text written, each literal written as it stands by where it starts in it (with its end
// there and its start in the text), and the text's offset of each character written for a data token.
function writeEscaped(text, events, linked, referenced) {
  const out = []
  const literals = new Map()
  const dataOffsets = new Map()
  const collapsed = new Set()
  let length = 0
  let last = 0
  let linkEnd = -1
  const write = part => {
    out.push(part)
    length += part.length
  }
  for (let index = 0; index < events.length; index++) {
    const [kind, token] = events[index]
    if (kind !== 'enter') continue
    const exit = exitIndex(events, index)
    const start = token.start.offset
    if (token.type === 'literalAutolink' && !linked.has(start)) {
      literals.set(length + start - last, {end: length + token.end.offset - last, start})
    }
    // A shortcut reference a link follows would read the link's label as its own: it is written collapsed.
    if (linked.has(token.end.offset) && isShortcutReference(events, index)) collapsed.add(token.end.offset)
    if (!['codeFenced', 'codeText', 'literalAutolink', 'data'].includes(token.type)) continue
    write(text.slice(last, start))
    if (token.type === 'codeFenced') write(slice(text, token))
    else if (token.type === 'codeText') write(writeCodeSpan(text, events, index, exit))
    else if (token.type === 'literalAutolink' && !linked.has(start)) write(slice(text, token))
    else if (token.type === 'literalAutolink') {
      if (collapsed.has(start)) write('[]')
      write(writeAutolinkLiteral(text, events, index))
      linkEnd = token.end.offset
    } else {
      // Before a link's `[`, a `!` would open an image, a backslash escape it and a `]` close a label, and next
      // to the link an emphasis or strikethrough mark of the text could open or close.
      const characters = writeDataCharacters(text, token, referenced)
      if (linked.has(token.end.offset)) {
        for (let position = characters.length - 1; position >= 0 && MARK_BEFORE_LINK.test(characters[position]); position--) {
          characters[position] = `\\${characters[position]}`
        }
      }
      if (start === linkEnd) {
        for (let position = 0; position < characters.length && MARK_AFTER_LINK.test(characters[position]); position++) {
          characters[position] = `\\${characters[position]}`
        }
      }
      characters.forEach((written, position) => {
        dataOffsets.set(length, start + position)
        write(written)
      })
    }
    last = token.end.offset
    index = exit
  }
  write(text.slice(last))
  return {written: out.join(''), literals, dataOffsets}
}

// The offset of the letter of the text right before the emphasis or strikethrough marks that open right before
// `start`, if any: a mark between a letter and a link's `[` opens nothing, but one after a reference does.
function letterBeforeOpeningMarks(text, start, data) {
  let marks = start
  while (marks > 0 && '*~'.includes(text[marks - 1]) && !data.has(marks - 1)) marks--
  if (marks === start || marks === 0) return undefined
  const letter = /[\udc00-\udfff]/.test(text[marks - 1]) && marks > 1 ? marks - 2 : marks - 1
  return data.has(letter) && classifyCharacter(text.codePointAt(letter)) === undefined ? letter : undefined
}

function escapeText(text) {
  const events = readEvents(text)
  const linked = new Set()
  const referenced = new Set()
  for (;;) {
    const pass = writeEscaped(text, events, linked, referenced)
    if (!MAY_HOLD_LITERAL.test(pass.written)) return pass.written
    const reread = readLiterals(pass.written)
    const size = linked.size + referenced.size
    const data = new Set(pass.dataOffsets.values())
    for (const [at, literal] of pass.literals) {
      if (reread.get(at) === literal.end) continue
      linked.add(literal.start)
      const letter = letterBeforeOpeningMarks(text, literal.start, data)
      if (letter !== undefined) referenced.add(letter)
    }
    for (const start of reread.keys()) {
      if (pass.literals.has(start)) continue
      const offset = pass.dataOffsets.get(start)
      if (offset === undefined) throw new Error(`the escaped text reads an address at ${start} that no text of ${JSON.stringify(text)} opens`)
      referenced.add(offset)
    }
    if (linked.size + referenced.size === size) return pass.written
  }
}

function escapeCell(text) {
  const row = escapeText(CELL_ROW_BEFORE + text.replaceAll('|', '\\|') + CELL_ROW_AFTER)
  return row.slice(CELL_ROW_BEFORE.length, row.length - CELL_ROW_AFTER.length)
}

// The text split at its fenced blocks: the stretches outside them at even indices, the blocks at odd.
function splitAtFencedCode(text) {
  const parts = []
  let last = 0
  for (const [kind, token] of readEvents(text)) {
    if (kind !== 'enter' || token.type !== 'codeFenced') continue
    parts.push(text.slice(last, token.start.offset), slice(text, token))
    last = token.end.offset
  }
  parts.push(text.slice(last))
  return parts
}

const OPERATIONS = {text: escapeText, cell: escapeCell, fences: splitAtFencedCode}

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
