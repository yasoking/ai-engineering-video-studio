import {bundle} from '@remotion/bundler';
import {selectComposition, renderMedia, renderStill} from '@remotion/renderer';
import path from 'node:path';
import fs from 'node:fs';
const out='/output/integration-benchmark';
fs.mkdirSync(out,{recursive:true});
const serveUrl=await bundle({entryPoint:path.resolve('/app/src/professional/integration-entry.jsx'),publicDir:'/app/public'});
const browserExecutable='/usr/bin/chromium';
const composition=await selectComposition({serveUrl,id:'IntegrationBenchmark',browserExecutable});
await renderStill({serveUrl,composition,browserExecutable,frame:150,output:path.join(out,'integration_preview.png')});
console.log('INTEGRATION_PREVIEW_OK');
if(process.argv.includes('--video')) {
 await renderMedia({serveUrl,composition,browserExecutable,codec:'h264',audioCodec:'aac',pixelFormat:'yuv420p',concurrency:2,outputLocation:path.join(out,'integration_benchmark.mp4'),onProgress:({progress})=>process.stdout.write(`\rProgress: ${Math.round(progress*100)}%`)});
 console.log('\nINTEGRATION_VIDEO_OK');
}