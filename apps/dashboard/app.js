'use strict';
(() => {
  const { h, createApp, reactive, ref } = Vue;
  const paths = {
    cluster:'M12 6v4M5 15v-3h14v3M9 2h6v4H9zM2 15h6v6H2zM16 15h6v6h-6z',
    server:'M3 3h18v7H3zM3 14h18v7H3zM7 6.5h1M7 17.5h1',
    chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3',
    network:'M2 12h5l3-8 4 16 3-8h5',
    play:'M6 4l13 8-13 8z',
    refresh:'M20 10a8 8 0 1 0-1 6M20 4v6h-6',
    clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  };
  const icon = name => h('svg', {viewBox:'0 0 24 24', fill:'none', stroke:'currentColor',
    'stroke-width':1.7, 'stroke-linejoin':'round', 'stroke-linecap':'round', 'aria-hidden':true},
    [h('path', {d:paths[name]})]);
  const label = (text, control) => h('label', [h('span', text), control]);
  const div = (cls, children) => h('div', {class:cls}, children);
  const btn = (text, fn, disabled=false, cls='', glyph='') => h('button',
    {type:'button', class:cls, onClick:fn, disabled}, [glyph && icon(glyph), text]);
  const note = message => h('p', {class:'muted'}, message);
  const status = {queued:'等待中', running:'运行中', succeeded:'已交付', canceled:'已取消',
    timed_out:'超时', failed:'失败'};
  const unit = (n,d,u) => Number.isFinite(n) ? (n/d).toFixed(1)+' '+u : '—';
  const memory = n => unit(n, 2**30, 'GiB');
  const date = t => Number.isFinite(t) ? new Date(t*1000).toLocaleTimeString('zh-CN') : '—';
  const section = (cls, ico, title, content, action=null) => h('section', {class:cls},
    [div('bar',[h('h2',[icon(ico),title]),action]), ...content]);

  createApp({
    setup() {
      const key = ref('');
      const state = reactive({ nodes:[], resources:{}, engines:[], engine:'', models:[], model:'',
        prompt:'', id:'', job:null, logs:[], output:null, link:null, updated:'', connected:false,
        error:'', busy:false });
      const api = async (name, params={}) => {
        const res = await fetch('/api/'+name, {method:'POST', cache:'no-store',
          credentials:'omit', redirect:'error', signal:AbortSignal.timeout(65000),
          headers:{'Content-Type':'application/json', Authorization:'Bearer '+key.value.trim()},
          body:JSON.stringify(params)});
        let data;
        try { data = await res.json(); } catch { data = {}; }
        if (!res.ok) {
          if ([401,403].includes(res.status)) throw Error('请检查访问令牌。');
          const code = /^[a-z0-9_]{1,48}$/.test(data.error) ? data.error : 'HTTP '+res.status;
          throw Error('操作失败 · '+code);
        }
        return data;
      };
      const run = fn => async () => {
        if(state.busy) return;
        state.error = '';
        state.busy = true;
        try { await fn(); }
        catch(e) { state.error = e.name === 'Error' ? e.message : '连接失败或超时，请检查本地服务。'; }
        finally { state.busy = false; }
      };
      const loadModels = async () => {
        const previous = state.model;
        state.models = []; state.model = '';
        if (!state.engine) return;
        state.models = (await api('list_models',{engine:state.engine})).models;
        state.model = state.models.some(m=>m.id===previous) ? previous : state.models[0]?.id || '';
      };
      const refresh = run(async () => {
        const [nodes, resources, engines] = await Promise.all([
          api('list_cluster_nodes'), api('get_cluster_resources'), api('list_inference_engines')]);
        Object.assign(state, {nodes:nodes.nodes, resources, engines:engines.engines, connected:true,
          updated:new Date().toLocaleTimeString('zh-CN')});
        if (!state.engines.some(e=>e.engine===state.engine)) state.engine = state.engines[0]?.engine || '';
        await loadModels();
      });
      const inspect = async () => {
        const params = {task_id:state.id.trim()};
        state.output = null;
        state.job = await api('get_task_status',params);
        state.logs = (await api('get_task_logs',params)).logs;
        state.output = await api('get_task_result',params);
      };
      const clearJob = () => {state.job=null; state.logs=[]; state.output=null;};
      const submit = run(async () => {
        const {engine,model,prompt} = state;
        const result = await api('submit_task',{engine,model,prompt});
        clearJob(); state.id = result.task_id;
        await inspect();
      });
      const cancel = run(async () => {
        await api('cancel_task',{task_id:state.id.trim()});
        await inspect();
      });
      const measure = run(async () => {state.link = null; state.link = await api('benchmark_connection');});
      const meter = (title, free, total) => div('metric', [
        h('span',title), h('strong',memory(free)), h('small','总量 '+memory(total)),
        Number.isFinite(free) && total>0 && h('meter',{max:total,value:free,'aria-label':title})]);
      const select = (title, value, keys, empty, change) => label(title,h('select',
        {value,disabled:state.busy || !keys.length,onChange:e=>change(e.target.value)},
        keys.length ? keys.map(v=>h('option',{value:v},v)) : [h('option',{value:''}, empty)]));
      return () => {
        const s=state, r=s.resources, b=s.link || {};
        const locked = s.busy || !s.connected;
        const empty = s.connected ? '暂无已注册节点' : '连接后显示节点及可用链路';
        const rows=r.benchmarks || [];
        const name=x=>(x.host==='cuda'?'GPU':'CPU')+({local:' 单机',usb:' + 手机',laptop:' + 笔记本'}[x.link] || '');
        const history=section('measured','network','分层推理实测',rows.length ? [
          note('SmolLM2 135M · 每组 3 次，生成 16 个 token。按请求耗时中位数排列。'),
          div('best',[h('strong',name(rows[0])), ' 在本次样例中耗时最短，约 '+Math.round(rows[0].seconds*1000)+' ms。']),
          ...rows.map(x=>div('sample',[
            div('bar',[h('b',name(x)),h('b',x.decode_tps.toFixed(1)+' token/s')]),
            div('bar',[h('small','主机 '+x.local+' 层 · 远端 '+x.remote+' 层'),
                       h('small','首字 '+x.ttft_ms.toFixed(1)+' ms')])
          ])),note('历史结果不代表当前节点在线，正式任务需重新核对可用资源。')
        ] : [note('暂无已核验的本机基准记录。')]);
        const running = ['queued','running'].includes(s.job?.status);
        return [
          h('header',[div('wrap top',[
            div('brand',[div('logo',[icon('cluster')]),'LocalAICluster']),
            div('auth',[icon('lock'),h('input',{type:'password',autocomplete:'off',placeholder:'输入本地访问令牌',
              'aria-label':'访问令牌', value:key.value, disabled:s.busy || s.connected,
              onInput:e=>{key.value=e.target.value;}, onKeydown:e=>{
                if(e.key==='Enter' && key.value.trim()) refresh();}}),
              s.connected ? btn('断开',()=>{key.value=''; location.reload();},s.busy)
                : btn('连接',refresh,s.busy || !key.value.trim(),'primary')])])]),
          h('main',{class:'wrap'},[
            div('bar hero',[
              div('title',[h('h1','集群概览'),div('meta',[div('dot'+(s.connected?' live':'')),
                s.connected ? '本地控制台已连接 · 更新于 '+s.updated : '等待连接 · 令牌仅保存在当前页面'])]),
              btn(s.busy?'处理中…':'刷新概览', refresh, locked, '', 'refresh')]),
            s.error && h('p',{class:'error',role:'alert'},s.error),
            div('metrics',[
              div('metric',[h('span','在线节点'),h('strong',s.connected?String(s.nodes.filter(n=>n.online).length):'—'),
                h('small',s.connected?'共 '+s.nodes.length+' 个节点':'尚未读取')]),
              meter('可用内存',r.ram_available,r.ram_total), meter('可用显存',r.vram_free,r.vram_total),
              div('metric',[h('span','已配置引擎'),h('strong',s.connected?String(s.engines.length):'—'),
                h('small',s.engines.map(e=>e.engine).join(' / ')||'暂无引擎信息')])]),
            div('grid',[
              div('stack',[
                section('nodes','server','计算节点',s.nodes.length ? s.nodes.map(n=>div('node',[
                  div('bar',[h('code',n.node_id),h('span',{class:n.online?'online':'offline'},n.online?'在线':'离线')]),
                  div('links',n.links?.length?n.links.map(l=>h('span',l.link+' · '+(l.online?'已连接':'离线'))):'暂无链路')]))
                    : [div('empty',[icon('cluster'),note(empty)])]),
                section('bench','network','连接性能',[
                  div('stats',[['往返延迟',unit(b.rtt_ms,1,'ms')],['抖动',unit(b.jitter_ms,1,'ms')],
                    ['上行',unit(b.upload_bps,1e6,'Mbps')],['下行',unit(b.download_bps,1e6,'Mbps')]]
                    .map(([name,value])=>div('datum',[h('small',name),h('b',value)]))),
                  note(s.link?'结果仅反映主机回环，不代表手机或笔记本链路。':'短时测试仅测主机回环。设备实测见下方历史记录。')
                ],btn('测试连接',measure,locked)),
                s.connected && history,
              ]),
              div('stack',[
                section('submit','chip','独立推理',[
                  div('fields',[
                    select('引擎',s.engine,s.engines.map(e=>e.engine),'暂无可用引擎',
                      v=>{s.engine=v;run(loadModels)();}),
                    select('模型',s.model,s.models.map(m=>m.id),'暂无获准模型',v=>{s.model=v;})]),
                  label('提示词',h('textarea',{rows:3,maxlength:12000,placeholder:'输入要提交给本地模型的内容',
                    value:s.prompt,onInput:e=>{s.prompt=e.target.value;}})),
                  div('actions',[note('仅向选定引擎发送文本。'),
                    btn('提交任务',submit,locked||!s.model||!s.prompt.trim(),'primary','play')])]),
                section('tasks','clock','任务详情',[
                  div('query',[h('input',{'aria-label':'任务 ID',placeholder:'输入任务 ID，或先提交任务',
                    value:s.id,disabled:s.busy,onInput:e=>{s.id=e.target.value;clearJob();}}),
                    btn('查询',run(inspect),locked||!s.id.trim()),
                    running && btn('取消任务',cancel,locked,'danger')]),
                  s.job ? div('history',[
                    h('b',status[s.job.status]||s.job.status),note(s.job.engine+' / '+s.job.model),
                    s.logs.map(log=>div('event',[h('time',date(log.timestamp)),status[log.status]||log.status])),
                    s.output?.error && h('p',{class:'error'},s.output.error),
                    s.output?.result && h('pre',s.output.result),
                    s.output?.tool_calls?.length>0 && note('返回了工具请求，尚未执行。'),
                    running && note('点击查询以获取最新状态。')]) : note('暂无已选任务。')])
              ])
            ])
          ])
        ];
      };
    }
  }).mount('#app');
})();
