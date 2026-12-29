/* Offline Vue fixtures. No API, model, server or phone is used. */
const vue = require('vue');
const assert = require('node:assert/strict');
let component;
global.Vue = {...vue, createApp: opts => ({mount(){component = opts;}})};
let approved = false;
const confirmations = [];
global.window = {confirm: message => { confirmations.push(message); return approved; }};
const runtime = {allow_sample:false, allow_usb:false, loaded:false, cpu:true, threads:4, busy:false};
const mutations = [];
let resourcesRead = 0;
let countGraphs = 7;
let denyLoad = false;
let paired = false;
let usbOnline = false;
const phoneId='fixture-phone';
global.fetch = async (path, options) => {
  assert.equal(options.headers.Authorization, 'Bearer fixture');
  assert.equal(options.redirect,'error');
  assert.equal(options.method,'POST');
  const method = path.slice(5);
  const body = JSON.parse(options.body);
  const response = data => ({ok:true, json:async()=>structuredClone(data)});
  switch (method) {
    case 'get_cluster_resources':
      resourcesRead++;
      return response({runtime, benchmarks:[{host:'cpu',link:'local',seconds:1.5,local:31,
        remote:0,decode_tps:10.3,ttft_ms:150}]});
    case 'list_cluster_nodes':
      return response({nodes:paired ? [{node_id:phoneId,online:true,
        links:[{link:'wifi',online:true},{link:'usb',online:usbOnline}]}] : []});
    case 'pair_usb':
      mutations.push(method);
      assert.deepEqual(body,{});
      paired=true;
      return response({node_id:phoneId,paired:true});
    case 'revoke_usb':
      mutations.push(method);
      assert.deepEqual(body,{node_id:phoneId});
      paired=false;
      return response({revoked:true});
    case 'list_inference_engines':
      return response({engines:runtime.loaded?[{engine:'llama_cpp'}]:[]});
    case 'list_models':
      assert.deepEqual(body,{engine:'llama_cpp'});
      return response({models:[{id:'smol'}]});
    case 'load_sample':
      mutations.push(method);
      assert.deepEqual(body,{threads:3});
      if (denyLoad) return {ok:false,status:403,json:async()=>({error:'not_enabled'})};
      runtime.loaded=true;
      runtime.threads=body.threads;
      return response({loaded:true,threads:body.threads});
    case 'network_task':
      mutations.push(method);
      assert.equal(body.mode,'probe');
      assert.ok(body.approved && body.phone && body.usb);
      assert.ok(body.wan && body.wide && body.automatic && !body.laptop && !body.prompt);
      return response({links:[{peer:'phone',via:'usb',path:'',threads:2,memory:1024,rtt_ms:2,joint:true}]});
    case 'benchmark_node':
      mutations.push(method);
      assert.deepEqual(body,{});
      return response({ttft_ms:15,decode_tps:71.2});
    case 'unload_model':
      mutations.push(method);
      assert.deepEqual(body,{engine:'llama_cpp',model:'smol'});
      runtime.loaded=false;
      return response({unloaded:true});
    case 'start_distributed_inference':
      mutations.push(method);
      assert.deepEqual(body,{model:'smol',link:'usb'});
      return response({layers:{CUDA0:16,RPC0:15},trials:[{ttft_ms:25,decode_tps:50}],
        remote_graphs:countGraphs});
    default:
      assert.fail(method);
  }
};

require('./app.js');
const render = component.setup();
function find(type, text) {
  function seek(tree) {
    if (!tree || typeof tree!=='object') return;
    if (Array.isArray(tree)) return tree.map(seek).find(Boolean);
    if (tree.type===type && (!text || tree.children?.includes(text))) return tree;
    return seek(tree.children);
  }
  return seek(render());
}
const button = title => find('button',title);
async function click(title) {
  const b = button(title);
  assert.ok(b && !b.props.disabled, title);
  await b.props.onClick();
}
(async () => {
  assert.equal(button('加载样例'),undefined);
  find('input').props.onInput({target:{value:'fixture'}});
  await click('连接');
  assert.ok(find('h2','分层推理实测'));
  assert.ok(find('p','未开放'));
  assert.equal(button('USB 联合测试'),undefined);
  assert.equal(button('登记 USB 手机'),undefined);
  assert.equal(button('加载样例'),undefined);
  assert.deepEqual(mutations,[]);

  runtime.allow_sample=true;
  runtime.allow_usb=true;
  runtime.busy=true;
  await click('刷新概览');
  assert.ok(button('加载样例').props.disabled && button('USB 联合测试').props.disabled);
  assert.ok(button('登记 USB 手机').props.disabled);
  runtime.busy=false;
  await click('刷新概览');
  const select = find('select');
  assert.deepEqual(select.children.map(o=>o.props.value),[1,2,3,4]);
  for (const value of [0,5,2.1]) {
    select.props.onChange({target:{value}});
    assert.ok(button('加载样例').props.disabled);
  }
  select.props.onChange({target:{value:'3'}});
  denyLoad=true;
  const before = resourcesRead;
  await click('加载样例');
  assert.ok(find('p','本次会话未开放此操作'));
  assert.equal(resourcesRead,before+1);
  denyLoad=false;
  await click('加载样例');
  assert.ok(find('p','3 个 CPU 线程'));
  assert.ok(button('USB 联合测试').props.disabled);
  assert.equal(button('加载样例'),undefined);
  await click('本机测试');
  assert.ok(find('b','71.2 token/s'));

  await click('卸载样例');
  assert.ok(confirmations.at(-1).includes('取消'));
  assert.ok(runtime.loaded);
  approved=true;
  await click('卸载样例');
  assert.equal(runtime.loaded,false);
  approved=false;
  assert.ok(button('USB 联合测试').props.disabled);
  assert.ok(find('p','登记已授权的 USB 手机'));
  await click('登记 USB 手机');
  assert.ok(confirmations.at(-1).includes('一台自有 Android 手机'));
  assert.equal(paired,false);
  approved=true;
  await click('登记 USB 手机');
  assert.ok(find('p','已在本机登记'));
  assert.ok(find('code',phoneId));
  // A live Wi-Fi route must not authorize a test on a stale USB route.
  assert.ok(button('USB 联合测试').props.disabled);
  assert.ok(find('p','USB 链路离线'));
  usbOnline=true;
  await click('刷新概览');
  approved=false;
  await click('USB 联合测试');
  assert.ok(confirmations.at(-1).includes('一台已授权'));
  assert.deepEqual(mutations,['load_sample','load_sample','benchmark_node','unload_model','pair_usb']);
  approved=true;
  await click('USB 联合测试');
  assert.ok(find('p','GPU 16 层 · 手机 15 层 · 远端计算 7 次'));
  assert.ok(find('b','50.0 token/s'));
  assert.ok(find('h2','分层推理实测'));

  countGraphs=0;
  await click('USB 联合测试');
  assert.ok(find('p','未确认双方分层'));
  assert.equal(find('b','USB 联合测试记录'),undefined);
  runtime.allow_usb=false;
  await click('刷新概览');
  assert.equal(button('USB 联合测试'),undefined);
  assert.equal(button('登记 USB 手机'),undefined);
  assert.ok(button('撤销 USB 登记').props.disabled);
  runtime.allow_usb=true;
  await click('刷新概览');
  approved=false;
  await click('撤销 USB 登记');
  assert.ok(confirmations.at(-1).includes(phoneId));
  assert.ok(paired);
  approved=true;
  await click('撤销 USB 登记');
  assert.equal(mutations.at(-1),'revoke_usb');
  assert.equal(find('code',phoneId),undefined);
  assert.ok(find('p','已撤销此手机'));
  assert.ok(button('USB 联合测试').props.disabled);
  assert.equal(button('撤销 USB 登记'),undefined);
  runtime.mesh=true;
  await click('刷新概览');
  assert.ok(button('检测连接').props.disabled);
  find('label','手机').children[0].props.onChange({target:{checked:true}});
  assert.ok(button('联合推理').props.disabled);
  approved=false;
  await click('检测连接');
  assert.equal(mutations.at(-1),'revoke_usb');
  approved=true;
  await click('检测连接');
  assert.equal(mutations.at(-1),'network_task');
  assert.ok(find('p','手机 · USB'));
  console.log('Dashboard lifecycle, limits, USB registration and revocation fixtures passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
