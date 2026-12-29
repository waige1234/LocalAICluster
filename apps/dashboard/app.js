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
    settings:'M3 6h5M12 6h9M3 18h10M17 18h4M8 3h4v6H8zM13 15h4v6h-4z',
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
  const validThreads = n => Number.isInteger(n) && n>=1 && n<=4;
  const usbNode = n => Array.isArray(n.links) && n.links.some(l=>l.link==='usb');
  const usbLive = n => usbNode(n) && n.links.some(l=>l.link==='usb' && l.online===true);
  const operationAllowed = (r,action) => {
    if (!r || r.busy!==false) return false;
    if (action==='usb') return r.allow_usb===true && r.loaded===false;
    return r.allow_sample===true && r.loaded===(action!=='load');
  };
  const results = (data, usb) => {
    const trials = usb ? data.trials : [data];
    const valid = n => Number.isFinite(n) && n>0;
    if (!Array.isArray(trials) || !trials.length || !trials.every(t=>valid(t?.ttft_ms) && valid(t?.decode_tps)))
      throw Error('测试结果缺少有效的首字延迟或生成速度。');
    let evidence = '';
    if (usb) {
      const {CPU, CUDA0, RPC0} = data.layers || {};
      const host = CUDA0 || CPU;
      if (![host,RPC0,data.remote_graphs].every(n=>Number.isInteger(n) && n>0))
        throw Error('未确认双方分层和手机计算记录，请检查设备与测试日志。');
      evidence = (CUDA0?'GPU':'CPU')+' '+host+' 层 · 手机 '+RPC0+' 层 · 远端计算 '+data.remote_graphs+' 次';
    }
    return {usb, evidence, trials, time:new Date().toLocaleTimeString('zh-CN')};
  };
  const date = t => Number.isFinite(t) ? new Date(t*1000).toLocaleTimeString('zh-CN') : '—';
  const section = (cls, ico, title, content, action=null) => h('section', {class:cls},
    [div('bar',[h('h2',[icon(ico),title]),action]), ...content]);

  createApp({
    setup() {
      const key = ref('');
      const state = reactive({ nodes:[], resources:{}, engines:[], engine:'', models:[], model:'',
        prompt:'', id:'', job:null, logs:[], output:null, link:null, updated:'', connected:false,
        error:'', busy:false, threads:2, operation:'', latest:null, registration:'' });
      const api = async (name, params={}) => {
        const res = await fetch('/api/'+name, {method:'POST', cache:'no-store',
          credentials:'omit', redirect:'error',
          signal:AbortSignal.timeout(name==='network_task'?650000:name==='start_distributed_inference'?240000:75000),
          headers:{'Content-Type':'application/json', Authorization:'Bearer '+key.value.trim()},
          body:JSON.stringify(params)});
        let data;
        try { data = await res.json(); } catch { data = {}; }
        if (!res.ok) {
          if (res.status===401) throw Error('请检查访问令牌。');
          if (res.status===403) throw Error('本次会话未开放此操作，或服务当前无法执行。');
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
      const overview = async () => {
        const [nodes, resources, engines] = await Promise.all([
          api('list_cluster_nodes'), api('get_cluster_resources'), api('list_inference_engines')]);
        Object.assign(state, {nodes:nodes.nodes, resources, engines:engines.engines, connected:true,
          updated:new Date().toLocaleTimeString('zh-CN')});
        if (resources.runtime?.loaded && validThreads(resources.runtime.threads))
          state.threads=resources.runtime.threads;
        if (!state.engines.some(e=>e.engine===state.engine)) state.engine = state.engines[0]?.engine || '';
        await loadModels();
      };
      const refresh = run(async () => { state.registration=''; await overview(); });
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
      const canRegister = () => state.connected && state.resources.runtime?.allow_usb===true &&
        state.resources.runtime.busy===false;
      const canRevoke = id => canRegister() && state.nodes.some(n=>n.node_id===id && usbNode(n));
      const registration = id => run(async () => {
        const pairing = id===undefined;
        if (!(pairing ? canRegister() : canRevoke(id))) return;
        if (!window.confirm(pairing ?
          '请确认仅连接一台自有 Android 手机，且已在手机上授权此主机进行 USB 调试。此次操作只在本机登记这台设备。确认登记？' :
          '确认从本机撤销节点 '+id+' 的 USB 登记？此操作不会关闭手机上的 USB 调试授权。')) return;
        state.registration='';
        let result;
        try {
          result = pairing ? await api('pair_usb') : await api('revoke_usb',{node_id:id});
        } finally {
          // A lost reply must not leave stale approval controls enabled.
          state.nodes=[];
          await overview();
        }
        const exists = state.nodes.some(n=>usbNode(n) && n.node_id===(pairing ? result.node_id : id));
        if (pairing ? result.paired!==true || !exists : result.revoked!==true || exists)
          throw Error('未能核实 USB 登记状态，请刷新节点列表。');
        state.registration = pairing ? '已在本机登记 USB 手机。' : '已撤销此手机在本机的 USB 登记。';
      });
      const operate = action => run(async () => {
        if (!state.connected || !operationAllowed(state.resources.runtime,action)) return;
        if (action==='usb' && !state.nodes.some(usbLive)) return;
        if (action==='load' && !validThreads(state.threads)) throw Error('请选择 1 至 4 个 CPU 线程。');
        if (action==='unload' && !window.confirm('卸载本地样例会取消正在运行及排队中的任务。确认卸载？')) return;
        if (action==='usb' && !window.confirm('请确认仅连接一台已授权 USB 调试且已在本机登记的 Android 手机。此次测试将通过 ADB 临时启动手机计算进程，与主机共同运行 SmolLM2 样例，测量分层和推理性能。确认开始？')) return;
        const [method, body, message] = {
          load:['load_sample',{threads:state.threads},'正在加载本地样例…'],
          unload:['unload_model',{engine:'llama_cpp',model:'smol'},'正在停止任务并卸载样例…'],
          local:['benchmark_node',{},'正在测试本地模型…'],
          usb:['start_distributed_inference',{model:'smol',link:'usb'},'正在联合测试，请保持手机连接…'],
        }[action];
        state.operation = message;
        state.latest = null;
        try {
          const response = await api(method,body);
          if (action==='local' || action==='usb') state.latest=results(response,action==='usb');
        } finally {
          state.operation = '';
          // Never retry mutations. Re-read actual service state even after a timeout.
          state.resources.runtime=null;
          state.models=[]; state.model='';
          await overview();
          if (action==='unload' && state.job) await inspect();
        }
      });
      const controls = r => {
        const ready = r?.allow_sample===true || r?.allow_usb===true;
        const paired = state.nodes.some(usbNode);
        const online = state.nodes.some(usbLive);
        const disabled = action => state.busy || !operationAllowed(r,action);
        const latest = state.latest;
        const statusText = state.operation || (r?.busy ? '服务忙，请稍后刷新。' :
          !r ? '暂未读取到服务权限。' : !ready ? '本次会话未开放模型启停和 USB 联合测试。' :
          r.loaded ? '已加载 · '+(r.cpu?'CPU':'GPU')+' · '+r.threads+' 个 CPU 线程' :
          '本地样例未加载');
        return section('runtime','settings','样例服务',[
          h('p',{class:'muted',role:'status'},statusText),
          r?.allow_sample===true && div('runtime-actions', r.loaded ? [
            btn('本机测试',operate('local'),disabled('local'),'primary','play'),
            btn('卸载样例',operate('unload'),disabled('unload'),'danger'),
          ] : [
            label('本机 CPU 线程上限',h('select',{value:state.threads,disabled:disabled('load'),
              onChange:e=>{state.threads=Number(e.target.value);}},
              [1,2,3,4].map(n=>h('option',{value:n},String(n))))),
            btn('加载样例',operate('load'),disabled('load')||!validThreads(state.threads),'primary','play'),
          ]),
          r?.allow_usb===true && div('usb-run',[
            note(!paired?'请先在「计算节点」中登记已授权的 USB 手机。':
              !online?'已登记的 USB 链路离线。请检查手机连接和授权，再刷新概览。':
              r.loaded?'请先卸载本地样例，再进行 USB 联合测试。':'请保持一台已登记的手机连接，测试主机与手机分层推理。'),
            btn('USB 联合测试',operate('usb'),!online || disabled('usb')),
          ]),
          latest && div('latest',[
            div('bar',[h('b',latest.usb?'USB 联合测试记录':'本机测试记录'),h('time',latest.time)]),
            latest.evidence && note(latest.evidence),
            ...latest.trials.map((t,i)=>div('bar',[h('small','第 '+(i+1)+' 次 · 首字 '+unit(t.ttft_ms,1,'ms')),
              h('b',unit(t.decode_tps,1,'token/s'))])),
          ]),
        ],ready?h('span',{class:'offline'},'SmolLM2 135M'):null);
      };
      const m=reactive({phone:false,laptop:false,usb:true,wan:false,wide:false,
        phone_lan:'',laptop_lan:'',phone_wan:'',laptop_wan:'',prompt:'',code:'',info:'',result:null});
      const peerName = n=>n==='phone'?'手机':'笔记本';
      const check = (name,title,disabled=false)=>h('label',{class:'toggle'},[
        h('input',{type:'checkbox',checked:m[name],disabled:disabled||state.busy,
          onChange:e=>{m[name]=e.target.checked;m.result=null;}}),title]);
      const field = (name,title,len=15)=>label(title,h('input',{value:m[name],maxlength:len,
        disabled:state.busy,autocomplete:'off',onInput:e=>{m[name]=e.target.value.trim();m.result=null;}}));
      const pair = action=>run(async()=>{
        if(action==='forget'&&!window.confirm('解除本机与手机的网络配对？手机端请另行解除。')) return;
        m.info='';
        const data=await api('pair_network_phone',{action,code:m.code.replaceAll(' ','')});
        m.info=data.desktop?'台式机识别码 '+data.desktop+'。请核对手机后填写手机本机码。':
          data.paired?'已配对。请在手机上信任本机并启动节点。':'已解除网络配对。';
        m.code='';
      });
      const dispatch = mode=>run(async()=>{
        const names=['laptop','phone'].filter(n=>m[n]).map(peerName).join('、');
        const title={probe:'检测连接',joint:'与台式机联合推理',independent:'自动选择一台独立推理'}[mode];
        if(!window.confirm(names+' · '+title+'？'+(mode==='probe'?'':' 仅运行 SmolLM2 135M。首次独立任务会缓存约 105 MB 模型。失败最多重试两次。')+
            (m.wan?' 允许使用 Tailscale，可能产生流量。':''))) return;
        m.result=null;
        const {phone,laptop,usb,wan,phone_lan,laptop_lan}=m;
        m.result=await api('network_task',{mode,approved:true,phone,laptop,usb,wan,phone_lan,laptop_lan,
          wide:wan&&m.wide,phone_wan:wan?m.phone_wan:'',laptop_wan:wan?m.laptop_wan:'',
          prompt:mode==='probe'?'':m.prompt});
      });
      const network = r=>{
        const locked=state.busy||r.loaded||r.busy||!(m.phone||m.laptop);
        const result=m.result;
        return section('mesh','network','多机调度',[
          note('实测 USB 和局域网，优先选择传输快、延迟低的链路。无本地链路时可走私网。独立模式按线程、内存和延迟选一台，联合模式要求所选节点全部参与。'),
          h('details',[h('summary','手机首次配对 · 请连接 USB 并解锁'),
            div('runtime-actions',[btn('打开手机配对页',pair('open'),state.busy),
              field('code','手机本机码',19),btn('核对并配对',pair('confirm'),state.busy),
              btn('解除配对',pair('forget'),state.busy,'danger')]),m.info&&note(m.info)]),
          div('runtime-actions',[check('laptop','笔记本'),check('phone','手机'),check('usb','允许 USB',!m.phone)]),
          div('runtime-actions',[check('wan','允许 Tailscale 私网'),check('wide','允许跨网联合推理',!m.wan)]),
          ...['laptop','phone'].filter(n=>m[n]).map(n=>div('fields',[
            field(n+'_lan',peerName(n)+' · 局域网 IPv4'),m.wan&&field(n+'_wan',peerName(n)+' · 私网 IPv4')])),
          note('不使用的地址留空。跨网联合需要双方同意、直连和低延迟。断线后重新检测并整次重算。'),
          label('SmolLM2 135M · 最多生成 16 个 token',h('textarea',{rows:2,maxlength:400,
            disabled:state.busy,value:m.prompt,onInput:e=>{m.prompt=e.target.value;}})),
          div('runtime-actions',[btn('检测连接',dispatch('probe'),locked),
            btn('独立任务',dispatch('independent'),locked||!m.prompt.trim(),'primary'),
            btn('联合推理',dispatch('joint'),locked||!m.prompt.trim())]),
          result&&div('latest',[
            ...(result.links||[]).map(x=>note(peerName(x.peer)+' · '+x.via.toUpperCase()+' '+x.path+
              ' · '+x.rtt_ms+' ms'+(x.up_mbps?' · 上行 / 下行 '+x.up_mbps+' / '+x.down_mbps+' Mbps':'')+(x.legacy?' · 旧版仅支持联合推理，资源未知':' · '+x.threads+' 线程 · '+x.memory+' MiB'+(x.joint?'':' · 仅独立')))),
            result.offline?.length>0&&note('未连通或不符合条件 · '+result.offline.map(peerName).join('、')),
            result.error&&h('p',{class:'error'},result.error),
            result.attempts&&note('尝试 '+result.attempts+' 次 · '+result.failures.join(' / ')),
            result.graphs&&note('GPU '+result.layers.gpu+' 层 · '+Object.entries(result.graphs).map(
              ([k,v])=>peerName(k)+' '+result.layers[k]+' 层 / '+v+' 次计算').join(' · ')+
              ' · '+result.decode_tps+' token/s'),
            result.seconds&&note((result.cached?'命中节点缓存':'已传输模型')+' · '+result.seconds+' 秒'),
            result.text&&h('pre',result.text)])
        ]);
      };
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
        const name=x=>{
          if(x.link==='trio') return '三机联合 · '+(x.gpu_parts ? x.gpu_parts+'∶1∶1' : '默认分层');
          if(x.link==='laptop' && x.mode==='remote') return '笔记本 CPU · 远程分层';
          const base=(x.host==='cuda'?'GPU':'CPU')+({local:' 单机',usb:' + 手机',laptop:' + 笔记本'}[x.link] || '');
          if(x.link!=='laptop' || x.host!=='cuda') return base;
          return base+(x.mode==='joint'?' · '+(x.gpu_parts || 1)+'∶1':' · 默认分层');
        };
        const history=section('measured','network','分层推理实测',rows.length ? [
          note('SmolLM2 135M · 每组 3 次，生成 16 个 token。按请求耗时中位数排列。'),
          div('best',[h('strong',name(rows[0])), ' 在本次样例中耗时最短，约 '+Math.round(rows[0].seconds*1000)+' ms。']),
          ...rows.map(x=>div('sample',[
            div('bar',[h('b',name(x)),h('b',x.decode_tps.toFixed(1)+' token/s')]),
            div('bar',[h('small',x.link==='trio' ?
              'GPU '+x.local+' 层 · 笔记本 '+x.laptop+' 层 · 手机 '+x.phone+' 层' :
              '主机 '+x.local+' 层 · 远端 '+x.remote+' 层'),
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
                section('nodes','server','计算节点',[
                  ...s.nodes.map(n=>div('node',[
                    div('bar',[h('code',n.node_id),h('span',{class:n.online?'online':'offline'},n.online?'在线':'离线')]),
                    div('links',[
                      ...(n.links?.length ? n.links.map(l=>h('span',l.link+' · '+(l.online?'已连接':'离线'))) : ['暂无链路']),
                      usbNode(n) && btn('撤销 USB 登记',registration(n.node_id),s.busy||!canRevoke(n.node_id),'danger'),
                    ])])),
                  !s.nodes.length && div('empty',[icon('cluster'),note(empty)]),
                  (r.runtime?.allow_usb===true || s.nodes.some(usbNode)) &&
                    note('登记仅对本机生效。连接前仍须在手机上授权 USB 调试。'),
                  s.registration && h('p',{class:'registration',role:'status'},s.registration),
                ],r.runtime?.allow_usb===true && btn('登记 USB 手机',registration(),s.busy||!canRegister())),
                section('bench','network','连接性能',[
                  div('stats',[['往返延迟',unit(b.rtt_ms,1,'ms')],['抖动',unit(b.jitter_ms,1,'ms')],
                    ['上行',unit(b.upload_bps,1e6,'Mbps')],['下行',unit(b.download_bps,1e6,'Mbps')]]
                    .map(([name,value])=>div('datum',[h('small',name),h('b',value)]))),
                  r.usb_sample && div('best',[
                    h('strong','USB 历史实测 · '+new Date(r.usb_sample.measured*1000).toLocaleDateString('zh-CN')),
                    h('p','往返 '+unit(r.usb_sample.rtt_ms,1,' ms')+' · 抖动 '+unit(r.usb_sample.jitter_ms,1,' ms')),
                    h('p','上行 '+unit(r.usb_sample.upload_bps,1e6,' Mbps')+' · 下行 '+unit(r.usb_sample.download_bps,1e6,' Mbps'))
                  ]),
                  note(s.link?'结果仅反映主机回环，不代表手机或笔记本链路。':'短时测试仅测主机回环。设备实测见下方历史记录。')
                ],btn('测试连接',measure,locked)),
                s.connected && history,
              ]),
              div('stack',[
                s.connected && r.runtime?.mesh && network(r.runtime),
                s.connected && controls(r.runtime),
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
