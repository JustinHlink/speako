const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
function element(){return {children:[],textContent:'',className:'',value:'',hidden:false,append(...items){this.children.push(...items);},replaceChildren(...items){this.children=[...items];}};}
const lessons=[
  {id:3,scenario:'Buying Coffee',learners_started:5,learners_completed:2,learners_dropped:2,completion_rate:50,drop_off_rate:50,difficult:true},
  {id:4,scenario:'Checking In',learners_started:0,learners_completed:0,learners_dropped:0,completion_rate:null,drop_off_rate:null,difficult:false},
  {id:5,scenario:'Checking Out',learners_started:1,learners_completed:0,learners_dropped:0,completion_rate:null,drop_off_rate:null,difficult:false},
];

async function page(reply={status:200,json:{threshold:60,sort:'map',lessons}}){
  const nodes={threshold:Object.assign(element(),{value:'60'}),sort:Object.assign(element(),{value:'map'})};const calls=[];
  const context=vm.createContext({console,encodeURIComponent,
    document:{getElementById:id=>nodes[id]??=element(),createElement:tag=>Object.assign(element(),{tag})},
    fetch:async url=>{calls.push(url);const next=typeof reply==='function'?await reply(url):reply;return {ok:next.status<300,status:next.status,json:async()=>next.json};}});
  vm.runInContext(fs.readFileSync(__dirname+'/static/practice/analytics.js','utf8'),context);
  await new Promise(setImmediate);
  return {nodes,calls,el:id=>nodes[id]??=element()};
}

(async()=>{
  const p=await page();
  assert.equal(p.calls[0],'/api/curator/analytics/?threshold=60&sort=map');
  const rows=p.el('analytics-rows').children;
  assert.equal(rows.length,3);
  assert.deepEqual(rows[0].children.slice(0,6).map(c=>c.textContent),['Buying Coffee','5','2','2','50%','50%']);
  assert.equal(rows[0].children[6].children[0].textContent,'Difficult');
  assert.equal(rows[1].children[4].textContent,'—');
  assert.equal(rows[1].children[6].textContent,'No attempts yet');
  assert.equal(rows[2].children[6].textContent,'Still in progress');
  assert.match(p.el('analytics-status').textContent,/Threshold: 60%/);

  p.el('sort').value='drop_off';
  await p.el('sort').onchange();
  assert.equal(p.calls.at(-1),'/api/curator/analytics/?threshold=60&sort=drop_off');

  p.el('threshold').value='75';
  await p.el('threshold').onchange();
  assert.equal(p.calls.at(-1),'/api/curator/analytics/?threshold=75&sort=drop_off');

  const before=p.calls.length;
  p.el('threshold').value='0';
  await p.el('threshold').onchange();
  assert.equal(p.calls.length,before);
  assert.equal(p.el('analytics-error').hidden,false);
  assert.match(p.el('analytics-error').textContent,/1 to 100/);
  assert.equal(p.el('analytics-rows').children.length,0);

  const denied=await page({status:403,json:{error:{code:'FORBIDDEN',message:'Insufficient role permissions.'}}});
  assert.equal(denied.el('analytics-error').textContent,'You need a curator account for this.');
  assert.equal(denied.el('analytics-rows').children.length,0);

  let resolveOld;
  const current = await page(url => {
    if (url.includes('threshold=70')) return new Promise(resolve => { resolveOld = resolve; });
    if (url.includes('threshold=80')) return {status:403,json:{}};
    return {status:200,json:{threshold:60,lessons:[{...lessons[0],completion_rate:59.5}]}};
  });
  assert.equal(current.el('analytics-rows').children[0].children[4].textContent,'59.5%');
  current.el('threshold').value='70';
  const pending=current.el('threshold').onchange();
  current.el('threshold').value='80';
  await current.el('threshold').onchange();
  resolveOld({status:200,json:{threshold:70,lessons}});
  await pending;
  assert.equal(current.el('analytics-rows').children.length,0);
  assert.match(current.el('analytics-error').textContent,/curator account/);

  console.log('Analytics page: rates, Difficult label, sort, threshold check and curator-only message passed.');
})().catch(error=>{console.error(error);process.exit(1);});
