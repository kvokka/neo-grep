import DefaultTheme from 'vitepress/theme'
import Home from './Home.vue'
import Layout from './Layout.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('SearchHome', Home)
  }
}
