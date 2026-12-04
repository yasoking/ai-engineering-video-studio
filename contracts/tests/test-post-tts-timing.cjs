const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(process.argv[2] || path.join(__dirname,'..'));
const read = name => fs.readFileSync(path.join(root,name),'utf8').replace(/^\uFEFF/,'');
const workflow = JSON.parse(read('professional-v2.json'));
const nodes = (Array.isArray(workflow)?workflow[0]:workflow).nodes;
const code = name => nodes.find(n=>n.name===name).parameters.jsCode;
const run = (source,items,lookup={}) => new Function('$input','$','$execution',source)({all:()=>items,first:()=>items[0]},name=>({all:()=>{assert.ok(lookup[name],name);return lookup[name];}}),{id:'900099'});
const reference = JSON.parse(read('production.example.json'));
const timingCode = read('prepare-scene-timeline.js');
const checkCode = read('post-tts-timing-check.js');
function fixture(quality='draft',fps=30,durations=[12.4,15.2,18.1]) {
 const p=structuredClone(reference);p.quality=quality;p.resolution.fps=fps;
 const validated=run(code('Parse and Validate Production JSON'),[{json:{'Production JSON':JSON.stringify(p)}}]);
 const scenes=run(code('Split Scenes for Production'),validated);
 const audio=scenes.map(({json:s},i)=>({json:{success:true,productionId:s.productionId,sceneId:s.sceneId,audioStatus:'GENERATED',audioDurationSeconds:durations[i],audioSizeBytes:1000,audioPath:s.files.audio,voice:p.voice}}));
 return run(timingCode,audio,{'Split Scenes for Production':scenes});
}
const results=[];
function test(name,fn){try{fn();results.push({name,passed:true});console.log('PASS:',name);}catch(e){results.push({name,passed:false,error:e.message});console.log('FAIL:',name,e.message);}}
function positive(items){const before=structuredClone(items);const out=run(checkCode,items);assert.deepEqual(items,before);assert.equal(out.length,items.length);out.forEach((o,i)=>{assert.equal(o.json.postTTSValidation.success,true);assert.equal(o.json.postTTSValidation.predictionOnly,true);const {postTTSValidation,...rest}=o.json;assert.deepEqual(rest,items[i].json);});return out;}
function negative(name,mutate,pattern){test(name,()=>{const items=fixture();mutate(items);assert.throws(()=>run(checkCode,items),pattern);});}
for(const quality of ['draft','standard','professional','premium']) for(const fps of [24,25,30,60]) test(`${quality} / ${fps} FPS`,()=>positive(fixture(quality,fps)));
negative('Discontinuous timeline',a=>a[1].json.timing.globalStartFrame++,/Discontinuous/);
negative('Duplicate scene order',a=>a[1].json.sceneOrder=1,/scene order/);
negative('Narration exceeds scene',a=>a[0].json.audioDurationSeconds=999,/Narration does not fit/);
negative('Invalid fade',a=>a[0].json.layers[0].fadeInFrames=99999,/fade timing/);
negative('Unsupported playback rate',a=>Object.assign(a[0].json.layers.find(l=>l.type==='asset'),{playbackMode:'normal',playbackRate:5}),/playback rate/);
negative('Normal playback too short',a=>Object.assign(a[0].json.layers.find(l=>l.type==='asset'),{playbackMode:'normal',playbackRate:1}),/too short/);
negative('Invalid source offset',a=>a[0].json.layers.find(l=>l.type==='asset').sourceStartFrame=99999,/source offset/);
negative('Inconsistent resolution',a=>a[1].json.resolution.fps=25,/FPS mismatch/);
test('Automatic stretch fallback',()=>{const a=fixture('draft',30,[40,15,18]);const out=positive(a);assert.equal(out[0].json.postTTSValidation.playbackReport[0].playbackMode,'hold');assert.ok(out[0].json.postTTSValidation.warnings.length);});
test('Recovery after invalid requests',()=>positive(fixture()));
const failed=results.filter(r=>!r.passed).length;console.log(`Total tests: ${results.length}\nPassed: ${results.length-failed}\nFailed: ${failed}`);fs.writeFileSync(path.join(root,'tests','post-tts-regression-report.json'),JSON.stringify({totalTests:results.length,passedTests:results.length-failed,failedTests:failed,results},null,2));process.exitCode=failed?1:0;
