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

export default defineConfig({
  title: 'neo-grep',
  description: 'Search code by text, syntax or meaning with ng.',
  base: site.pathname,
  markdown: { anchor: { slugify: text => text.trim().toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu, "").replace(/ +/g, "-") } },
  srcExclude: ['README.md'],
  sitemap: { hostname: site.href },
  vite: { plugins: [llms()] },
  vue: { template: { transformAssetUrls: { includeAbsolute: false } } },
  head: [['link', { rel: 'icon', href: site.pathname + 'mark.svg' }]],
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
    editLink: { pattern: repository + '/edit/main/docs/:path' },
    socialLinks: [{ icon: 'github', link: repository }],
    nav: [start, commands, { text: 'v' + version, link: repository + '/releases' }],
    sidebar: [
      { text: 'Start here', items: [page('Installation', 'install'), start] },
      { text: 'Guides', items: [
        page('Choose a search', 'queries'), page('Connect an agent', 'agents'),
        page('Troubleshooting', 'troubleshooting')
      ] },
      { text: 'Reference', items: [commands, page('Indexes and settings', 'indexes')] }
    ]
  }
})
