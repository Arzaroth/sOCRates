import { computed, onMounted, onUnmounted, ref } from 'vue'
import { stale, validBoard, type Board } from './reviews'

async function read(name: string) {
  const response = await fetch('/data/' + name + '.json', {cache: 'no-store', signal: AbortSignal.timeout(8000)})
  if (!response.ok) throw Error()
  return response
}

export function useFeed() {
  const board = ref<Board>()
  const origin = ref<string | null>(null)
  const failed = ref(false)
  const beat = ref(0)
  const now = ref(Date.now() / 1000)
  const scanning = computed(() => !!board.value && board.value.scan > board.value.finished)
  const outdated = computed(() => failed.value || stale(now.value, beat.value)
    || (!scanning.value && now.value - (board.value?.finished ?? 0) / 1000 > 120))
  let timer: number
  let clock: number
  let closed = false

  async function refresh() {
    try {
      const [response, heartbeat] = await Promise.all([read('reviews'), read('heartbeat')])
      const data = await response.json()
      const pulse = await heartbeat.json()
      if (!validBoard(data) || !Number.isSafeInteger(pulse)) throw Error()
      board.value = data
      origin.value = response.headers.get('X-Mergeval-Origin')
      beat.value = pulse
      failed.value = false
    } catch {
      failed.value = true
    }
    if (!closed) timer = window.setTimeout(refresh, scanning.value || failed.value ? 5000 : 30000)
  }

  onMounted(() => {
    refresh()
    clock = window.setInterval(() => { now.value = Date.now() / 1000 }, 1000)
  })
  onUnmounted(() => {
    closed = true
    clearTimeout(timer)
    clearInterval(clock)
  })
  return {board, origin, failed, beat, now, outdated, scanning}
}
