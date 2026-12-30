<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight, GitCompare, GitPullRequest, GitCommitHorizontal, ChevronLeft } from '@lucide/vue'
import { key, mergeval, reviewLabel, trail, type Revision } from './reviews'

const props = defineProps<{ row: Revision, origin: string | null }>()
const heads = computed(() => trail(props.row))
const repo = computed(() => 'https://github.com/' + props.row.owner + '/' + props.row.repo)
const counterpart = computed(() => mergeval(props.origin, props.row))
const link = (head: string) => '/reviews/' + key({...props.row, head})
const point = (i: number) => 180 + (i - (heads.value.length - 1) / 2) * (heads.value.length === 2 ? 200 : 120)
const covered = computed(() => props.row.review === 'published')
const previous = computed(() => heads.value.at(-2))
const note = computed(() => {
  const r = props.row
  if (r.error && !['cached','failed','retry'].includes(r.review)) return 'The scan encountered an error. Verify publication on GitHub.'
  return {
    published: r.findings ? 'Check the reported findings on GitHub.' : 'No findings reported for this review range.',
    baseline: r.attempts.length >= 2 ? 'Both attempts are spent. Inspect the remaining changes manually.' : 'Only the managed files were checked. No model review covers this revision.',
    failed: 'The worker did not publish a complete review. Failed attempts count toward the limit.',
    retry: 'The first request failed. The same head can use the second attempt on the next eligible scan.',
    draft: 'Drafts need an explicit review request for this commit.',
    large: 'Too many files or tokens to review. This range did not use an attempt. Try a smaller PR.',
    skipped: 'The PR description requested a skip. The baseline is independent.',
    interrupted: 'The previous scan stopped before recording a result. Verify the review on GitHub.',
    running: 'Waiting for the worker. File and finding counts arrive with the report.',
    cached: 'Saved for publication. The publisher can reuse the result without another model call.',
    empty: 'The worker found no reviewable files in this range.',
    waiting: 'No matching review in the local ledger. Check eligibility and the GitHub discussion.',
  }[r.review]
})
</script>

<template>
  <article class="inspector">
    <RouterLink class="back" :to="$route.query.from === 'history' ? '/history' : '/'"><ChevronLeft/> {{ $route.query.from === 'history' ? 'History' : 'All reviews' }}</RouterLink>
    <div class="identity">
      <h2>{{ row.repo }} <span>#{{ row.number }}</span></h2>
      <span class="muted">{{ row.open ? 'Open' : 'Archived' }}</span>
    </div>
    <p class="subject">{{ row.title || 'Untitled pull request' }}</p>
    <div class="plot">
      <svg viewBox="0 0 360 112" role="img" aria-label="Published review history and selected commit">
        <defs>
          <pattern id="stars" width="12" height="12" patternUnits="userSpaceOnUse">
            <circle cx="6" cy="6" r=".8" fill="#528893"/>
          </pattern>
        </defs>
        <rect width="360" height="112" fill="url(#stars)" opacity=".42"/>
        <g :key="key(row)" class="path">
          <path :d="`M0 58 H${point(0)}`" stroke="#54818a" stroke-dasharray="3 5"/>
          <g v-for="(head,i) in heads" :key="head" :transform="`translate(${point(i)} 0)`">
            <path v-if="i" :d="`M${point(i-1)-point(i)+8} 58 H0`" stroke-width="2.5"
              :stroke="head === row.head && !covered ? '#ffc057' : '#89e6b1'"
              :stroke-dasharray="head === row.head && !covered ? '5 5' : 'none'" />
            <circle class="target" v-if="head === row.head" cy="58" r="16" stroke-width="1" :stroke="covered ? '#89e6b1' : '#ffbd45'" fill="#103f49"/>
            <circle cy="58" r="7" stroke-width="3" :stroke="head === row.head && !covered ? '#ffbd45' : '#89e6b1'" fill="#07333f"/>
            <text y="25">{{ head === row.head ? (row.open ? 'Current head' : 'Selected') : i ? 'Follow-up' : 'First report' }}</text>
            <text y="94" class="hash">{{ head.slice(0,7) }}</text>
          </g>
        </g>
      </svg>
      <div class="points">
        <RouterLink v-for="(head,i) in heads" :key="head" :to="link(head)"
          :style="{left: point(i)/3.6 + '%'}" :aria-label="'Inspect ' + head" />
      </div>
    </div>
    <dl>
      <div><dt>Model review</dt><dd>{{ reviewLabel(row) }}</dd></div>
      <div><dt>Managed baseline</dt><dd :class="row.baseline">{{ {match:'Matches',changed:'Changed',unknown:'Unverified'}[row.baseline] }}</dd></div>
      <div><dt>Attempts on this PR</dt><dd>{{ row.attempts.length }} of 2</dd></div>
      <div v-if="covered"><dt>Reported files</dt><dd>{{ row.files || 'Unknown' }}</dd></div>
      <div v-for="(head,i) in row.attempts" :key="i">
        <dt>Attempt {{ i+1 }}</dt>
        <dd><RouterLink :to="link(head)"><GitCommitHorizontal/>{{ head.slice(0,10) }}</RouterLink></dd>
      </div>
    </dl>
    <p class="note">{{ note }}</p>
    <div class="actions">
      <a v-if="previous" :href="repo + '/compare/' + previous + '..' + row.head"><GitCompare/> Compare changes</a>
      <a :href="repo + '/pull/' + row.number"><GitPullRequest/> GitHub <ArrowUpRight/></a>
      <a v-if="counterpart" :href="counterpart">Mergeval <ArrowUpRight/></a>
    </div>
  </article>
</template>
