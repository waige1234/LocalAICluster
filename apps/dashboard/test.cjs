/* In-memory Vue render and action checks. No browser, model or server is contacted. */
const vue = require('vue');
const assert = require('node:assert/strict');
const { renderToString } = require('vue/server-renderer');
let component;
let canceled = false;
global.Vue = {...vue, createApp: opts => ({mount() { component = opts; }})};
global.fetch = async (path, opts) => {
  assert.equal(opts.headers.Authorization, 'Bearer fixture');
  assert.equal(opts.redirect, 'error');
  const tool = path.slice(5);
  if (tool === 'cancel_task') canceled = true;
  const state = canceled ? 'canceled' : 'running';
  const data = {
    list_cluster_nodes:{nodes:[{node_id:'fixture',online:true,links:[{link:'USB',online:true}]}]},
    get_cluster_resources:{ram_available:2**30,ram_total:2**31,vram_free:null,vram_total:null,
      benchmarks:[{host:'cuda',link:'laptop',mode:'joint',gpu_parts:7,local:28,remote:3,
                   decode_tps:20,ttft_ms:70,seconds:0.8},
                   {host:'cuda',link:'trio',gpu_parts:18,local:28,laptop:2,phone:1,
                   decode_tps:22,ttft_ms:85,seconds:0.81}]},
    list_inference_engines:{engines:[{engine:'fixture',mode:'independent'}]},
    list_models:{models:[{id:'unit'}]},
    submit_task:{task_id:'test',status:'queued'},
    get_task_status:{status:state,engine:'fixture',model:'unit'},
    get_task_logs:{logs:[{status:state,timestamp:1}]},
    get_task_result:{status:state,result:null},
    cancel_task:{status:'canceled'},
    benchmark_connection:{rtt_ms:0.56,jitter_ms:0.15,upload_bps:1000000,download_bps:2000000},
  }[tool];
  assert.ok(data, tool);
  return {ok:true, json:async()=>data};
};
require('./app.js');
const render = component.setup();

function query(type, text) {
  function seek(tree) {
    if(!tree || typeof tree!=='object') return;
    if(Array.isArray(tree)) return tree.map(seek).find(Boolean);
    if(tree.type===type && (!text || tree.children.includes(text))) return tree;
    return seek(tree.children);
  }
  const el = seek(render());
  assert.ok(el, text || type);
  return el;
}

async function click(text) {
  const button = query('button', text);
  assert.ok(!button.props.disabled, text);
  await button.props.onClick();
}

(async () => {
  const html = await renderToString(vue.createSSRApp(component));
  assert.ok(html.includes('集群概览') && html.includes('暂无已选任务'));
  assert.ok(query('button', '提交任务').props.disabled);
  query('input').props.onInput({target:{value:'fixture'}});
  await click('连接');
  query('b','GPU + 笔记本 · 7∶1');
  query('b','三机联合 · 18∶1∶1');
  query('small','GPU 28 层 · 笔记本 2 层 · 手机 1 层');
  query('textarea').props.onInput({target:{value:'test'}});
  await click('提交任务');
  await click('取消任务');
  assert.equal(canceled, true);
  query('b','已取消');
  await click('测试连接');
  query('b','2.0 Mbps');
  console.log('Vue fixture checks passed');
})().catch(e => {
  console.error(e);
  process.exitCode = 1;
});
