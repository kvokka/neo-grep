import { readFileSync } from 'node:fs'
import { defineConfig } from 'vitepress'
import llms from 'vitepress-plugin-llms'
import { fixBundle } from './links.js'

const toml = path => Bun.TOML.parse(readFileSync(path, 'utf8'))
const site = new URL((process.env.DOCS_URL || toml('site.toml').address) + '/')
const repository = 'https://github.com/kvokka/neo-grep'
const version = toml('../Cargo.toml').package.version
const page = (text, name) => ({ text, link: '/' + name + '.md' })
const start = page('First search', 'first-search')
const commands = page('Commands and exit codes', 'commands')

// The llms plugin puts nested groups last and drops the site base from their links.
// Give it the same reading order without nesting the command pages.
function entries({ text, link, items = [] }) {
  return [{ text, link }, ...items.flatMap(entries)]
}

const sidebar = sections => sections.map(({ text, items }) => ({ text, items: items.flatMap(entries) }))

const tree = JSON.parse(readFileSync('.vitepress/commands.json', 'utf8')).cmd
function branch(cmd) {
  return Object.values(cmd.subcommands).filter(child => !child.hide).map(child => {
    const name = child.full_cmd.join('/')
    const entry = page('ng ' + child.full_cmd.join(' '), 'cli/' + (name === 'index' ? 'build-index' : name))
    const items = branch(child)
    return items.length ? { ...entry, collapsed: true, items } : entry
  })
}

export default defineConfig({
  title: 'neo-grep',
  description: 'Search code by text, syntax or meaning with ng.',
  base: site.pathname,
  markdown: { anchor: { slugify: text => text.trim().toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu, "").replace(/ +/g, "-") } },
  srcExclude: ['README.md'],
  sitemap: { hostname: site.href },
  vite: { plugins: [llms({ sidebar })] },
  vue: { template: { transformAssetUrls: { includeAbsolute: false } } },
  head: [['link', { rel: 'icon', href: site.pathname + 'mark.svg' }]],
  transformPageData({ relativePath, frontmatter }) {
    const command = relativePath.match(/^cli\/([^/.]+)/)?.[1]
    const source = { ast: 'ast', grep: 'grep', search: 'search/mod', mcp: 'mcp' }[command] ?? 'main'
    const path = /^cli[/.]/.test(relativePath) ? 'src/' + source + '.rs' : 'docs/' + relativePath
    frontmatter.editUrl = repository + '/edit/main/' + path
  },
  transformHead({ pageData, title, description }) {
    const path = pageData.relativePath
    if (path === '404.md') return
    const { description: summary, type, tags } = pageData.frontmatter
    if (!summary?.trim()) throw new Error(path + ' needs a description')
    // Engineering Principles indexes typed pages when a session starts.
    if (type && (!Array.isArray(tags) || !tags.length || !tags.every(tag => typeof tag === 'string' && tag.trim()))) {
      throw new Error(path + ' needs a nonempty list of tags')
    }
    const address = new URL(path === 'index.md' ? '' : path.replace(/\.md$/, '.html'), site).href
    const social = { title, description, url: address, image: new URL('mark.svg', site).href, type: 'website' }
    return [
      ['link', { rel: 'canonical', href: address }],
      ...Object.entries(social).map(([key, content]) => ['meta', { property: 'og:' + key, content }]),
    ]
  },
  buildEnd({ outDir, pages }) {
    fixBundle(outDir, site, pages.filter(name => name !== "index.md"))
  },
  themeConfig: {
    logo: '/mark.svg',
    outline: [2, 3],
    search: { provider: 'local' },
    editLink: { pattern: ({ frontmatter }) => frontmatter.editUrl },
    socialLinks: [{ icon: 'github', link: repository }],
    nav: [start, commands, { text: 'v' + version, link: repository + '/releases' }],
    sidebar: [
      { text: 'Start here', items: [page('Installation', 'install'), start] },
      { text: 'Guides', items: [
        page('Choose a search', 'queries'), page('Connect an agent', 'agents'),
        page('Troubleshooting', 'troubleshooting')
      ] },
      { text: 'Reference', items: [
        { ...page('Command reference', 'cli'), collapsed: true, items: branch(tree) },
        commands, page('Indexes and settings', 'indexes')
      ] }
    ]
  }
})
