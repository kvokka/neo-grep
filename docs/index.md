---
layout: page
sidebar: false
title: Code search for developers and agents
description: Find a line, a call or the code behind a question with one local search tool.
---

<script setup>
import { withBase } from "vitepress"
</script>

<SearchHome>
  <video controls playsinline preload="none" width="1920" height="1080"
    aria-label="Which line charges the order? First search with neo-grep"
    :poster="withBase('/videos/introduction.jpg')" :src="withBase('/videos/introduction.mp4')">
  </video>
</SearchHome>
