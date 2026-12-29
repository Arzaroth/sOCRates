<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Activity, CircleCheck, CircleDashed, CircleAlert, CircleX, Moon, Sun, Search, ArrowUpRight, Radio, History, GitPullRequest, Clock3 } from '@lucide/vue'
import owl from '../../icon.png'
import { age, attention, key, resolveRevision, reviewLabel, type Revision } from './reviews'
import { useFeed } from './feed'
import Inspector from './Inspector.vue'

const route = useRoute()
const {board, origin, failed, beat, now, outdated, scanning} = useFeed()
const dark = ref(localStorage.theme ? localStorage.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches)
watch(dark, value => document.documentElement.dataset.theme = value ? 'dark' : 'light', {immediate:true})
function toggle() {
  dark.value = !dark.value
  localStorage.theme = dark.value ? 'dark' : 'light'
}

const query = ref('')
const attentionOnly = ref(false)
const history = computed(() => route.path === '/history' || route.query.from === 'history')
const pinned = computed(() => route.path !== '/' && route.path !== '/history' && route.path !== '/health')
const all = computed(() => board.value?.revisions ?? [])
const running = computed(() => all.value.find(r => r.review === 'running' && r.open))
const rows = computed(() => all.value.filter(r => history.value || r.open)
  .sort((a,b) => (history.value ? 0 : Number(attention(b)) - Number(attention(a))) || b.updated - a.updated))
const filtered = computed(() => rows.value.filter(r => (!attentionOnly.value || attention(r))
  && [r.repo,'#'+r.number,r.title,r.head].join(' ').toLowerCase().includes(query.value.toLowerCase().trim())))
const selected = computed(() => pinned.value ? resolveRevision(route.path, all.value) : filtered.value[0])
const stamp = (ms: number) => ms ? new Date(ms).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'}) : 'Unavailable'
const tone = (r: Revision) => r.review === 'failed' ? 'changed' : r.review === 'running' ? 'active'
  : attention(r) ? 'warn' : r.review === 'published' ? 'match' : 'muted'
function clear() {
  query.value = ''
  attentionOnly.value = false
}
watch(() => route.path, () => {
  if (!pinned.value) clear()
})
</script>

<template>
  <header>
    <div class="shell top">
      <RouterLink class="brand" to="/"><img :src="owl" alt="">sOCRates</RouterLink>
      <nav aria-label="Main">
        <RouterLink to="/" :class="{current: pinned && !history}"><GitPullRequest/> Reviews</RouterLink>
        <RouterLink to="/history" :class="{current: pinned && history}"><History/> History</RouterLink>
        <RouterLink to="/health"><Activity/> Health</RouterLink>
      </nav>
      <div class="utility">
        <span v-if="board" class="connection" :class="outdated ? 'warn' : 'match'"><Radio/> {{ outdated ? 'Stale data' : 'Connected' }}</span>
        <button class="theme" :aria-label="dark ? 'Use light theme' : 'Use dark theme'" @click="toggle"><Sun v-if="dark"/><Moon v-else/></button>
      </div>
    </div>
  </header>
  <main class="shell" :class="{pinned}">
    <p v-if="!board" class="empty" role="status">{{ failed ? 'Dashboard data unavailable. Retrying in 5 seconds.' : 'Loading review data…' }}</p>
    <template v-else>
      <div v-if="outdated || board.unavailable.length" role="alert" class="warning">
        {{ outdated ? 'Updates interrupted. Showing the last known state.' : '' }}
        {{ board.unavailable.length ? 'Scan unavailable for ' + board.unavailable.join(', ') : '' }}
      </div>
      <div class="activity">
        <svg class="branches" viewBox="0 0 310 56" fill="none" stroke="currentColor" aria-hidden="true">
          <path d="M0 50h58c32 0 35-40 67-40h64c30 0 38 36 70 36h51 M34 50c32 0 35-40 67-40h24 M158 10c34 0 36 36 68 36h33 M98 50h56c27 0 34-40 66-40h70"/>
          <g stroke-width="2" fill="#07333f"><circle cx="58" cy="50" r="4"/><circle cx="125" cy="10" r="4"/>
          <circle cx="259" cy="46" r="4"/><circle cx="220" cy="10" r="4"/></g>
        </svg>
        <Activity/>
        <template v-if="running">
          <RouterLink :to="'/reviews/' + key(running)">{{ outdated ? 'Last active' : 'Reviewing' }} {{ running.repo }} #{{ running.number }}</RouterLink>
          <code>{{ running.head.slice(0,7) }}</code>
          <span v-if="!outdated"><Clock3/> {{ age(now-running.started) }}</span>
        </template>
        <b v-else>{{ scanning ? 'Scanning repositories' : board.failed ? 'Scan finished with errors' : 'Scan complete' }}</b>
        <span class="last">Last scan {{ stamp(board.finished) }}</span>
      </div>
      <section v-if="route.path === '/health'" class="health">
        <h1>Publisher health</h1>
        <dl>
          <div><dt>Heartbeat</dt><dd :class="outdated ? 'warn' : 'match'">{{ stamp(beat*1000) }}</dd></div>
          <div><dt>Scan started</dt><dd>{{ stamp(board.scan) }}</dd></div>
          <div><dt>Last completed scan</dt><dd>{{ stamp(board.finished) }}</dd></div>
          <div><dt>Last outcome</dt><dd>{{ !board.finished ? 'Pending' : board.failed ? 'Errors' : 'Complete' }}</dd></div>
          <div><dt>Unavailable repositories</dt><dd>{{ board.unavailable.join(', ') || 'None reported' }}</dd></div>
          <div><dt>Refresh interval</dt><dd>{{ scanning || failed ? 5 : 30 }} seconds</dd></div>
        </dl>
        <p class="note">The heartbeat tracks the publisher process. Check the scan times separately for delayed reviews.</p>
      </section>
      <div v-else class="workspace">
        <section class="ledger">
          <div class="heading">
            <h1>{{ history ? 'Revision history' : 'Open reviews' }} <small>{{ filtered.length }}</small></h1>
            <button :aria-pressed="attentionOnly" class="filter" @click="attentionOnly = !attentionOnly"><CircleAlert/> Needs attention <b>{{ rows.filter(attention).length }}</b></button>
          </div>
          <label class="search"><Search/><input v-model="query" type="search" aria-label="Filter pull requests" placeholder="Find repository, PR or commit"></label>
          <div class="columns grid"><span>Pull request</span><span>Review</span><span>{{ history ? 'Updated' : 'Baseline' }}</span><span>Attempts</span></div>
          <div class="scroll">
            <RouterLink v-for="r in filtered" :key="key(r)" :to="{path:'/reviews/' + key(r),query:history ? {from:'history'} : {}}" class="grid row"
              :class="{chosen: selected && key(r) === key(selected)}">
              <div class="name"><b>{{ r.repo }} <span>#{{ r.number }}</span></b>
                <small>{{ history ? r.head.slice(0,10) : r.title || r.head.slice(0,10) }}</small></div>
              <span class="state" :class="tone(r)">
                <component :is="({match:CircleCheck,active:Activity,changed:CircleX,warn:CircleAlert,muted:CircleDashed})[tone(r)]"/>
                {{ reviewLabel(r) }}
              </span>
              <span v-if="history" class="muted date">{{ stamp(r.updated*1000) }}</span>
              <span v-else class="state base" :class="r.baseline" :aria-label="'Baseline ' + r.baseline">
                <component :is="{match:CircleCheck,changed:CircleX,unknown:CircleDashed}[r.baseline]"/>
                {{ {match:'Matches',changed:'Changed',unknown:'Unknown'}[r.baseline] }}
              </span>
              <span class="budget" :aria-label="r.attempts.length + ' of 2 attempts used'"><i v-for="n in 2" :key="n" :class="{used:n<=r.attempts.length}"/>{{ r.attempts.length }}/2</span>
            </RouterLink>
            <div v-if="!filtered.length" class="empty">
              <p>{{ rows.length ? 'No matching reviews' : history ? 'No recorded revisions' : 'No open pull requests' }}</p>
              <button v-if="rows.length" @click="clear">Clear filters</button>
            </div>
          </div>
        </section>
        <Inspector v-if="selected" :row="selected" :origin="origin" :key="key(selected)" />
        <section v-else class="empty detail">
          <h2>{{ pinned ? 'Revision unavailable' : 'No selection' }}</h2>
          <p v-if="pinned">No record matches this repository, PR and commit.</p>
          <RouterLink v-if="pinned" to="/">Open reviews <ArrowUpRight/></RouterLink>
        </section>
      </div>
    </template>
  </main>
</template>
