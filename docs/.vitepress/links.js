import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fromMarkdown } from 'mdast-util-from-markdown'
import { deepStrictEqual, ok } from 'node:assert'

// Use source offsets so that code blocks and examples stay byte for byte intact.
function links(markdown) {
  const found = []
  function walk(node) {
    if (['link', 'definition', 'image'].includes(node.type)) {
      const { start, end } = node.position
      const offset = markdown.slice(start.offset, end.offset).lastIndexOf(node.url)
      ok(offset >= 0, 'Cannot locate ' + node.url)
      found.push({ url: node.url, at: start.offset + offset })
    }
    node.children?.forEach(walk)
  }
  walk(fromMarkdown(markdown))
  return found
}

export function fixBundle(dir, site, pages) {
  const file = join(dir, 'llms-full.txt')
  const bundle = readFileSync(file, 'utf8')
  const sections = bundle.split(/(?=^---\nurl: )/m)
  ok(sections.length && bundle.startsWith('---\nurl: '), 'Missing page metadata')
  const index = links(readFileSync(join(dir, 'llms.txt'), 'utf8'))
  deepStrictEqual(index.length, sections.length, 'Page count in llms.txt')
  const remaining = new Set(pages)
  const fixed = sections.map((section, i) => {
    const name = section.split('\n', 2)[1].slice('url: '.length)
    const page = new URL(name, site)
    ok(page.href.startsWith(site.href), 'Unexpected page URL ' + page)
    deepStrictEqual(new URL(index[i].url, site).href, page.href, 'Expected sidebar order in llms.txt')
    const path = page.pathname.slice(site.pathname.length)
    ok(remaining.delete(path), 'Unexpected or duplicate page ' + path)
    const copy = readFileSync(join(dir, path), 'utf8')
    const expected = links(copy).map(({ url }) => new URL(url, page).href)
    for (const { url, at } of links(section).reverse()) {
      const target = new URL(url, page)
      if (target.origin === site.origin) {
        section = section.slice(0, at) + target.href.slice(site.origin.length) + section.slice(at + url.length)
      }
    }
    deepStrictEqual(links(section).map(({ url }) => new URL(url, site).href), expected, path)
    return section
  })
  deepStrictEqual([...remaining], [], 'Missing Markdown pages')
  writeFileSync(file, fixed.join(''))
}
