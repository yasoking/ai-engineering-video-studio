import json, re, subprocess, os, tempfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
lock = Lock()
def write_text_atomic(folder, name, text):
    fd, tmp = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(text+'\n')
        os.chmod(tmp, 0o644)
        os.replace(tmp,folder/name)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def stamp(frame,fps):
    ms=round(frame*1000/fps); sec,ms=divmod(ms,1000); minute,sec=divmod(sec,60); hour,minute=divmod(minute,60)
    return f'{hour:02}:{minute:02}:{sec:02}.{ms:03}'

def metadata_files(folder,pid,metadata):
    m=json.loads((folder/'assembly_manifest.json').read_text(encoding='utf-8'))['assemblyManifest']
    if m['productionId']!=pid or not m['manifestValidation']['passed']: raise ValueError('Manifest identity or validation failed')
    if not isinstance(metadata,dict): raise ValueError('Invalid metadata')
    p=metadata.get('publishing')
    if p is None: p={}
    if not isinstance(p,dict): raise ValueError('Invalid publishing object')
    def field(k):
        v=p.get(k)
        return v if isinstance(v,str) and v.strip() else '[Not supplied by ChatGPT; manual completion required]'
    guide=['EDITING GUIDE — '+m['title'],'Frame ranges are start-inclusive, end-exclusive. Preserve narration and timing.']
    suggestions=p.get('sceneVisuals',{})
    if not isinstance(suggestions,dict): raise ValueError('sceneVisuals must be an object keyed by scene ID')
    fps=m['resolution']['fps']; end=0
    for scene in m['scenes']:
        start=scene['startFrame']; stop=scene['endFrameExclusive']
        if start!=end or stop<=start: raise ValueError('Invalid scene timeline')
        end=stop
        guide.extend(['',f"{scene['sceneId']} | {scene['title']} | {stamp(start,fps)} - {stamp(stop,fps)} | frames {start}:{stop}",scene['narration'], 'Visual suggestion: '+str(suggestions.get(scene['sceneId'],'Review existing visuals; replace only if necessary.'))])
    if end!=m['totalFrames']: raise ValueError('Timeline frame mismatch')
    sources=['Research references (not media reuse permissions):',json.dumps(metadata.get('sources',[]),ensure_ascii=False,indent=2),'','External media candidates (licenses must be verified before use):',field('mediaLicenses')]
    credits=folder.parent/'model-credits'
    if credits.is_dir():
        for f in sorted(credits.glob('*.json')): sources.extend(['',f.name,f.read_text(encoding='utf-8')])
    outputs={'youtube_metadata.txt':field('youtube'),'tiktok_metadata.txt':field('tiktok'),'thumbnail_prompt.txt':field('thumbnail'),'editing_guide.txt':'\n'.join(guide),'sources_and_licenses.txt':'\n'.join(sources)}
    for name,text in outputs.items(): write_text_atomic(folder,name,text)
    return list(outputs)

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, obj):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        self.reply(200 if self.path == '/health' else 404, {'status':'healthy'} if self.path == '/health' else {'error':'not found'})
    def do_POST(self):
        if self.path != '/package':
            return self.reply(404, {'error':'not found'})
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 2*1024*1024: raise ValueError('Invalid request size')
            body = json.loads(self.rfile.read(size))
            pid = body.get('productionId','')
            if not isinstance(pid,str) or not re.fullmatch(r'video-[0-9]+',pid): raise ValueError('Invalid productionId')
            folder = Path('/output') / pid / 'final'
            if not folder.resolve().is_relative_to(Path('/output').resolve()): raise ValueError('Invalid output path')
            source = folder / 'final_video.mp4'
            if not source.is_file(): raise ValueError('Final video missing')
            with lock:
                fd, temp = tempfile.mkstemp(suffix='.m4a',dir=folder)
                os.close(fd)
                try:
                    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',str(source),'-map','0:a:0','-vn','-c:a','copy',temp],check=True,timeout=300,capture_output=True)
                    probe = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,codec_type,duration','-of','json',temp],timeout=30))
                    streams = probe['streams']
                    if len(streams)!=1 or streams[0]['codec_type']!='audio' or float(streams[0]['duration'])<=0: raise ValueError('Audio verification failed')
                    os.chmod(temp, 0o644)
                    os.replace(temp,folder/'narration.m4a')
                    generated=metadata_files(folder,pid,body.get('metadata',{}))
                finally:
                    if os.path.exists(temp): os.unlink(temp)
            self.reply(200,{'success':True,'productionId':pid,'narrationPath':str(folder/'narration.m4a'),'audio':streams[0],'metadataFiles':generated,'publishingSupplied':bool(body.get('metadata',{}).get('publishing'))})
        except Exception as e:
            self.reply(400,{'success':False,'error':str(e)})
ThreadingHTTPServer(('0.0.0.0',8009),Handler).serve_forever()
