const BGBridgesView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], relayers: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    relayersByBridge() {
      const map = {};
      for (const r of this.relayers) {
        (map[r.bridge_id] = map[r.bridge_id] || []).push(r);
      }
      return map;
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>跨链桥 · 跨链桥控页</h2>
        <p class="hint">桥路由状态与中继健康：中继离线时释放链路须拦截；铸赎写口径按桥归集核对。</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 跨链桥控页</summary>
        <p>细项 · 中继离线释放拦截：桥下属中继全部离线/降级时，原链释放与赎回入账须先确认中继可用性。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>open / throttled / closed 三态桥控</li>
          <li>赎回入账仅认 active 正式铸证，防止账实漂移</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="table-wrap">
        <table class="data-table" v-if="filtered.length">
          <thead>
            <tr>
              <th>ID</th><th>桥码</th><th>名称</th><th>源链→目标链</th>
              <th>日上限(wei)</th><th>桥状态</th><th>挑战期(h)</th>
              <th>中继在线/总数</th><th>释放拦截</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ r.bridge_code }}</td>
              <td>{{ r.title }}</td>
              <td class="mono">{{ r.src_chain_id }} → {{ r.dst_chain_id }}</td>
              <td class="mono">{{ r.daily_cap_wei }}</td>
              <td>
                <span class="badge" :class="r.status === 'open' ? 'badge-ok' : (r.status === 'closed' ? 'badge-bad' : 'badge-warn')">
                  {{ r.status }}
                </span>
              </td>
              <td>{{ r.challenge_hours }}</td>
              <td>
                <span class="badge" :class="relayOnlineCount(r.id) > 0 ? 'badge-ok' : 'badge-bad'">
                  {{ relayOnlineCount(r.id) }} / {{ (relayersByBridge[r.id] || []).length }}
                </span>
              </td>
              <td>
                <span v-if="relayOnlineCount(r.id) === 0" class="badge badge-bad">中继离线·释放拦截</span>
                <span v-else class="badge badge-ok">链路可用</span>
              </td>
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
    relayOnlineCount(bridgeId) {
      return (this.relayersByBridge[bridgeId] || []).filter(x => x.status === 'online').length;
    },
    async reload() {
      try {
        const [bridges, relayers] = await Promise.all([
          BridgeAPI.list_bridges(),
          BridgeAPI.list_relayers(),
        ]);
        this.rows = bridges;
        this.relayers = relayers;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};
