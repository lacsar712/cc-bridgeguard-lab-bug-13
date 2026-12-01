const BGLocksView = {
  props: ["refreshKey"],
  data() {
    return {
      rows: [],
      error: '',
      filter: '',
      newKey: 'duel_bug_redeem_no_mint:intent:demo',
      reason: '修链redeem_no_mint争用',
      busy: false,
    };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    duelTraces() {
      return this.rows.filter(r => (r.resource_key || '').includes('duel_bug_redeem_no_mint'));
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>写闸争用 · 写闸争用页</h2>
        <p class="hint">中继写闸资源锁：并发位「修链redeem_no_mint争用」双抢时一胜一负，败方干净 409 不伪装终局，争用痕单列。</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 写闸争用页</summary>
        <p>赎回过账按意图串行：资源键 duel_bug_redeem_no_mint:intent:{id}，acquire/release 成对留痕 lock_events。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>败方禁伪装终局：不得留正式赎回行、不得 500</li>
          <li>争用痕单列可钩稽，主闸判句与业务校验分段</li>
        </ul>
      </details>

      <div class="stat-grid">
        <div class="stat"><span>duel 争用痕条数</span><b>{{ duelTraces.length }}</b></div>
      </div>

      <div class="actions">
        <input class="filter-input" v-model="newKey" placeholder="resource_key" style="max-width:320px" />
        <input class="filter-input" v-model="reason" placeholder="原因" style="max-width:220px" />
        <button class="btn btn-sm" type="button" :disabled="busy" @click="acquire">占用写闸</button>
        <button class="btn ghost btn-sm" type="button" :disabled="busy" @click="release">释放写闸</button>
      </div>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="table-wrap">
        <table class="data-table" v-if="filtered.length">
          <thead>
            <tr><th>ID</th><th>资源键</th><th>持有者</th><th>动作</th><th>原因/争用位</th><th>时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id" :class="{ 'row-duel': (r.resource_key || '').includes('duel_bug_redeem_no_mint') }">
              <td>{{ r.id }}</td>
              <td class="mono">{{ r.resource_key }}</td>
              <td>{{ r.holder }}</td>
              <td>
                <span class="badge" :class="r.action === 'acquire' ? 'badge-ok' : 'badge-warn'">{{ r.action }}</span>
              </td>
              <td class="mono">{{ r.reason || '—' }}</td>
              <td class="mono">{{ new Date(r.created_at * 1000).toLocaleString() }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="hint">暂无记录</p>
      </div>
    </section>
  `,
  async mounted() { await this.reload(); },
  watch: { refreshKey() { this.reload(); } },
  methods: {
    async reload() {
      try {
        this.rows = await BridgeAPI.list_locks();
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
    async acquire() {
      this.busy = true;
      try {
        await BridgeAPI.acquire_lock(this.newKey, this.reason);
        await this.reload();
      } catch (e) { this.error = e.message; } finally { this.busy = false; }
    },
    async release() {
      this.busy = true;
      try {
        await BridgeAPI.release_lock(this.newKey);
        await this.reload();
      } catch (e) { this.error = e.message; } finally { this.busy = false; }
    },
  },
};
