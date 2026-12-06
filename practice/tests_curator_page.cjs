// curator page (US-19). same fake DOM idea as tests_reviewer_page.cjs
const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
function element(){return {children:[],textContent:'',className:'',value:'',hidden:false,disabled:false,style:{},setAttribute(){},append(...items){for(const item of items){item.parent=this;this.children.push(item);}},replaceChildren(...items){this.children=[];this.append(...items);},querySelectorAll(){let result=[];for(const child of this.children){if(child.tag==='button')result.push(child);result.push(...(child.querySelectorAll?.() || []));}return result;}};}
const texts=node=>[node.textContent || node.text || '',...(node.children || []).flatMap(texts)];

async function page(){
  const nodes={};const calls=[];let lessons=[{id:1,scenario:'Passing Customs',grammar_goal:'Questions',turn_limit:5,target_words:['passport'],opening_line:'',opening:'Hello! Can I see your passport, please?',status:'Published'}];
  let next=null; // next response for a write call
  const location={};const asked=[];let answer=true;
  const context=vm.createContext({console,AbortController,setTimeout:()=>0,clearTimeout(){},location,
    confirm:text=>{asked.push(text);return answer;},
    document:{cookie:'csrftoken=token',getElementById:id=>nodes[id]??=element(),createElement:tag=>Object.assign(element(),{tag}),createTextNode:text=>({text})},
    fetch:async(url,options={})=>{
      calls.push({url,method:options.method||'GET',headers:options.headers||{},body:options.body?JSON.parse(options.body):null});
      if (url === '/api/curator/lessons/1/' && options.method === 'GET') {
        return {ok:true,status:200,json:async()=>({corrections:[
          {original:'Here is your juice.',reason:'Wrong drink.',corrected_reply:'Here is your water.'},
        ]})};
      }
      if((options.method||'GET')==='GET')return {ok:true,status:200,json:async()=>({lessons})};
      const reply=next||{status:200,json:{}};next=null;
      if(reply.lesson)lessons=lessons.filter(l=>l.id!==reply.lesson.id).concat(reply.lesson);
      return {ok:reply.status<300,status:reply.status,json:async()=>reply.json||{lesson:reply.lesson}};
    }});
  vm.runInContext(fs.readFileSync(__dirname+'/static/practice/curator.js','utf8'),context);
  await new Promise(setImmediate);
  return {nodes,calls,location,asked,el:id=>nodes[id]??=element(),respond(r){next=r;},answer(v){answer=v;}};
}

(async()=>{
  const p=await page();
  // first load shows the published customs lesson with no buttons
  assert.equal(p.el('lesson-list').children.length,1);
  assert.ok(texts(p.el('lesson-list')).includes('Passing Customs'));
  assert.equal(p.el('lesson-list').querySelectorAll().length,0);
  const corrections = p.el('lesson-list').children[0].children.find(child => child.tag === 'details');
  corrections.open = true;
  await corrections.ontoggle();
  assert.ok(texts(corrections).includes('Reason: Wrong drink.'));
  assert.ok(texts(corrections).includes('Corrected reply: Here is your water.'));

  // empty words -> 400, the field goes red with the message
  p.el('scenario').value='Checking into a Hotel';p.el('grammar_goal').value='I have a ...';p.el('target_words').value=' ';p.el('turn_limit').value='6';
  p.respond({status:400,json:{error:{code:'INVALID_FIELDS',message:'Fix the highlighted fields.',fields:{target_words:'Add at least one vocabulary word.'}}}});
  await p.el('lesson-form').onsubmit({preventDefault(){}});
  const sent=p.calls.at(-1);
  assert.equal(sent.url,'/api/curator/lessons/');assert.equal(sent.method,'POST');assert.equal(sent.headers['X-CSRFToken'],'token');
  assert.equal(sent.body.turn_limit,6); // number, not "6"
  assert.match(p.el('target_words').className,/field-error/);
  assert.equal(p.el('error-target_words').textContent,'Add at least one vocabulary word.');
  assert.doesNotMatch(p.el('scenario').className,/field-error/);

  // US-24: an opening line with words outside the lists -> its own field goes red
  p.el('target_words').value='room, key';p.el('opening_line').value='Hello! Is your suitcase heavy?';
  p.respond({status:400,json:{error:{code:'INVALID_FIELDS',message:'Fix the highlighted fields.',fields:{opening_line:'These words are not in the vocabulary or the shared beginner list: suitcase, heavy.'}}}});
  await p.el('lesson-form').onsubmit({preventDefault(){}});
  assert.equal(p.calls.at(-1).body.opening_line,'Hello! Is your suitcase heavy?');
  assert.match(p.el('opening_line').className,/field-error/);
  assert.match(p.el('error-opening_line').textContent,/suitcase, heavy/);

  // fixed and saved -> draft row with Edit + Publish, old error cleared
  p.el('opening_line').value='Hello! Here is your key.';
  const draft={id:7,scenario:'Checking into a Hotel',grammar_goal:'I have a ...',turn_limit:6,target_words:['room','key'],opening_line:'Hello! Here is your key.',status:'Draft'};
  p.respond({status:201,lesson:draft});
  await p.el('lesson-form').onsubmit({preventDefault(){}});
  assert.equal(p.calls.at(-2).body.opening_line,'Hello! Here is your key.');
  assert.doesNotMatch(p.el('opening_line').className,/field-error/);
  assert.equal(p.el('opening_line').value,''); // form reset after save
  assert.ok(texts(p.el('lesson-list')).includes('Opening line: Hello! Here is your key.'));
  // customs has no curator line, the list shows the one learners hear
  assert.ok(texts(p.el('lesson-list')).includes('Opening line: Hello! Can I see your passport, please?'));
  assert.doesNotMatch(p.el('target_words').className,/field-error/);
  assert.equal(p.el('error-target_words').textContent,'');
  assert.match(p.el('curator-status').textContent,/Draft saved/);
  assert.equal(p.el('lesson-list').children.length,2);
  const buttons=p.el('lesson-list').querySelectorAll();
  assert.deepEqual(buttons.map(b=>b.textContent),['Edit','Publish']);

  // edit fills the form and the next save is a PATCH
  buttons[0].onclick();
  assert.equal(p.el('scenario').value,'Checking into a Hotel');assert.equal(p.el('target_words').value,'room, key');
  assert.equal(p.el('opening_line').value,'Hello! Here is your key.');
  p.respond({status:200,lesson:{...draft,turn_limit:8}});
  p.el('turn_limit').value='8';
  await p.el('lesson-form').onsubmit({preventDefault(){}});
  assert.equal(p.calls.at(-2).url,'/api/curator/lessons/7/');assert.equal(p.calls.at(-2).method,'PATCH');

  // publish
  p.respond({status:200,lesson:{...draft,turn_limit:8,status:'Published'}});
  await p.el('lesson-list').querySelectorAll()[1].onclick();
  const pub=p.calls.find(c=>c.url==='/api/curator/lessons/7/publish/');
  assert.ok(pub);assert.equal(pub.method,'POST');assert.equal(pub.headers['X-CSRFToken'],'token');
  assert.match(p.el('curator-status').textContent,/learning map/);
  assert.equal(p.el('lesson-list').querySelectorAll().length,0);

  // 409 from another tab shows the server message
  const q=await page();
  q.el('scenario').value='Hotel';q.el('grammar_goal').value='x';q.el('target_words').value='room';q.el('turn_limit').value='5';
  q.respond({status:201,lesson:{id:9,scenario:'Hotel',grammar_goal:'x',turn_limit:5,target_words:['room'],status:'Draft'}});
  await q.el('lesson-form').onsubmit({preventDefault(){}});
  q.respond({status:409,json:{error:{code:'ALREADY_PUBLISHED',message:'This lesson was already published.'}}});
  await q.el('lesson-list').querySelectorAll()[1].onclick();
  assert.equal(q.el('curator-error').textContent,'This lesson was already published.');
  assert.equal(q.el('curator-error').hidden,false);

  // US-24: publish refused because of the opening line -> the box names the words
  const o=await page();
  o.el('scenario').value='Hotel';o.el('grammar_goal').value='x';o.el('target_words').value='room';o.el('turn_limit').value='5';
  o.respond({status:201,lesson:{id:12,scenario:'Hotel',grammar_goal:'x',turn_limit:5,target_words:['room'],opening_line:'Hello! Where is the elevator?',status:'Draft'}});
  await o.el('lesson-form').onsubmit({preventDefault(){}});
  o.respond({status:400,json:{error:{code:'INVALID_FIELDS',message:'Fix the highlighted fields.',fields:{opening_line:'These words are not in the vocabulary or the shared beginner list: elevator.'}}}});
  await o.el('lesson-list').querySelectorAll()[1].onclick();
  assert.match(o.el('curator-error').textContent,/Can't publish "Hotel"\..*elevator/);
  assert.equal(o.el('curator-error').hidden,false);

  // review fix: publish while the same lesson is open in the form -> nothing published, asks to save first
  const e=await page();
  e.el('scenario').value='Hotel';e.el('grammar_goal').value='x';e.el('target_words').value='room';e.el('turn_limit').value='5';
  e.respond({status:201,lesson:{id:11,scenario:'Hotel',grammar_goal:'x',turn_limit:5,target_words:['room'],status:'Draft'}});
  await e.el('lesson-form').onsubmit({preventDefault(){}});
  e.el('lesson-list').querySelectorAll()[0].onclick(); // Edit
  const before=e.calls.length;
  await e.el('lesson-list').querySelectorAll()[1].onclick(); // Publish
  assert.equal(e.calls.filter((c,i)=>i>=before&&c.method==='POST').length,0);
  assert.match(e.el('curator-error').textContent,/Save or cancel your edit first/);

  // review fix: publish asks first, and cancel means no request
  e.el('cancel-edit').onclick();
  e.answer(false);
  const before2=e.calls.length;
  await e.el('lesson-list').querySelectorAll()[1].onclick();
  assert.equal(e.calls.filter((c,i)=>i>=before2&&c.method==='POST').length,0);
  assert.match(e.asked.at(-1),/can't be changed/);
  e.answer(true);

  // review fix: 409 while editing (published in another tab) -> form leaves edit mode and the list reloads
  e.el('lesson-list').querySelectorAll()[0].onclick(); // Edit again
  e.respond({status:409,json:{error:{code:'PUBLISHED',message:"This lesson is published already, so it can't be changed."}}});
  const before3=e.calls.length;
  await e.el('lesson-form').onsubmit({preventDefault(){}});
  assert.match(e.el('curator-error').textContent,/published already/);
  assert.equal(e.el('save-lesson').textContent,'Save draft');
  assert.equal(e.el('cancel-edit').hidden,true);
  assert.ok(e.calls.slice(before3).some(c=>c.method==='GET'));

  // text only, no html injection
  const src=fs.readFileSync(__dirname+'/static/practice/curator.js','utf8');
  assert.ok(!src.includes('innerHTML'));
  console.log('curator page tests ok');
})().catch(err=>{console.error(err);process.exit(1);});
