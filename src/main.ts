import { createApp } from 'vue'
import App from './App.vue'
import '@fontsource-variable/outfit'
import './styles/tokens.css'
import './styles/base.css'
import '../backend/app/static/reading.css'

const root = document.getElementById('app') ?? document.getElementById('reading-header')
if (root) createApp(App).mount(root)
